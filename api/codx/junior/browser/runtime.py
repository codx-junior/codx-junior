"""One persistent browser runtime per session.

Why this exists
---------------
The original tools opened a Playwright driver, connected over CDP, performed a
single action and disconnected on every call.  Measured cost: ~0.45-0.55 s of
pure overhead per action, plus a Node driver process per call.  For a 20-step
automation that is 10+ seconds before the model even starts thinking.

``BrowserRuntime`` owns the connection instead:

* one Playwright connection per session, lazily created;
* a per-session ``asyncio.Lock`` so two chats (or the human and the AI) never
  interleave half-finished actions;
* one place to apply download behavior, keep-alive tab and the page recorder;
* a 1 s watcher that drains the in-page user-event buffer into the activity
  log, which is what makes ``browser_activity`` truthful about VNC input;
* an idle disconnect so a forgotten session does not keep a driver process
  forever;
* deterministic ``run_steps`` for scripts/batches, all on the same connection.

The runtime is stored on the (cached) ``BrowserManager``; tools and API
handlers resolve it with ``manager.get_runtime(session)``.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from codx.junior.browser.browser import Browser
from codx.junior.browser.actions import READ_ONLY_ACTIONS, run_steps
from codx.junior.browser import tabs as browser_tabs

logger = logging.getLogger(__name__)

#: Disconnect the Playwright driver after this many seconds without use.  The
#: Chromium page stays alive; the next action reconnects in ~0.4 s.  A long
#: window keeps the human-event recorder active during long reading sessions.
DEFAULT_IDLE_SECONDS = 900

#: How long the AI waits for a human to pause before giving up.  Waiting is
#: cheaper than failing: a failed action costs a whole extra model turn (~5 s),
#: while the AI normally slips in ~1.5 s after the last keystroke.
DEFAULT_USER_WAIT_SECONDS = 15

#: Quiet gap that means "the human stopped feeding events".  Kept short on
#: purpose: the 10 s ``user_active_until`` cooldown protects the UI, not the
#: AI's ability to interleave one action while co-driving.
USER_QUIET_SECONDS = 1.5

#: Poll cadence while waiting for the human.  Fast enough to feel immediate,
#: cheap enough to leave a turn parked for seconds.
CONTROL_POLL_SECONDS = 0.15

#: How long after an AI action a URL change is attributed to the AI.
AI_NAVIGATION_GRACE_SECONDS = 2.5

#: Prepare the next snapshot/screenshot while the model is still thinking.
#: This is the "the browser is warm before the model asks" optimization: after
#: every page change the runtime captures a compact snapshot (and optionally a
#: viewport screenshot) in the background, so a later ``snapshot`` /
#: ``get_screenshot`` tool call is served from memory instead of CDP.
PREFETCH_QUIET_SECONDS = float(os.environ.get("CODX_BROWSER_PREFETCH_QUIET", "0.7") or 0.7)
PREFETCH_TTL_SECONDS = float(os.environ.get("CODX_BROWSER_PREFETCH_TTL", "20") or 20)
PREFETCH_SCREENSHOT = os.environ.get("CODX_BROWSER_PREFETCH_SCREENSHOT", "1").lower() not in (
    "0", "false", "no", "off",
)
#: Background "browser image": a cheap, continuously refreshed view of what is
#: open (tabs, active tab text and viewport screenshot) so the model can see the
#: page without paying a CDP round-trip (and often without an extra model turn).
IMAGE_INTERVAL_SECONDS = max(0.5, float(os.environ.get("CODX_BROWSER_IMAGE_INTERVAL", "1.0") or 1.0))
IMAGE_SCREENSHOT_MIN_SECONDS = 2.0
IMAGE_TEXT_CHARS = 6000
#: Age under which a cached text/screenshot is served instead of a live call.
IMAGE_FRESH_SECONDS = 3.0
#: Mutation counter: one integer read tells the loop whether the tab changed.
IMAGE_VERSION_SCRIPT = """
() => {
  if (window.__codxPageVersion === undefined) {
    window.__codxPageVersion = 0;
    let scheduled = false;
    const bump = () => { window.__codxPageVersion = (window.__codxPageVersion || 0) + 1; };
    try {
      new MutationObserver(() => {
        if (scheduled) return;
        scheduled = true;
        setTimeout(() => { scheduled = false; bump(); }, 80);
      }).observe(document.documentElement || document, { subtree: true, childList: true });
    } catch (error) { /* not available */ }
    document.addEventListener('visibilitychange', bump);
    window.addEventListener('load', bump);
  }
  return window.__codxPageVersion || 0;
}
"""

PREFETCH_DISABLED = os.environ.get("CODX_BROWSER_PREFETCH", "1").lower() in (
    "0", "false", "no", "off",
)

#: Actions whose result is worth an inline page brief for the model.
PAGE_BRIEF_ACTIONS = {
    "navigate", "click", "execute", "back", "forward", "refresh",
    "press", "select", "batch", "new_tab", "switch_tab", "close_tab",
}


class BrowserControlError(RuntimeError):
    """The AI is not allowed to act because the human owns the page."""


class BrowserRuntime:
    """Persistent, serialized access to one shared Chromium session."""

    def __init__(self, manager, session, idle_seconds: int = DEFAULT_IDLE_SECONDS):
        self.manager = manager
        self.session = session
        self.idle_seconds = max(30, int(idle_seconds or DEFAULT_IDLE_SECONDS))
        self._browser: Optional[Browser] = None
        self._lock = asyncio.Lock()
        self._closed = False
        self._connected_at = 0.0
        self._last_used = 0.0
        self._last_ai_action = 0.0
        self._watch_task: Optional[asyncio.Task] = None
        self._last_url = (getattr(session, "current_url", None) or "").strip()
        self._recorded_pages: set = set()
        self._user_event_seq = 0
        self.user_wait_seconds = self._configured_user_wait_seconds()
        self.loop = None
        # Prefetch cache: one snapshot + one viewport screenshot of the page as
        # it was after the last change.  Guarded by the runtime lock.
        self._prefetch: Dict[str, Any] = {}
        self._prefetch_task: Optional[asyncio.Task] = None
        self._prefetch_event: Optional[asyncio.Event] = None
        # Background browser image (see IMAGE_* above): per-page cached summary
        # and viewport screenshot, keyed by page identity.
        self._image_tabs: Dict[int, Dict[str, Any]] = {}
        self._image_at = 0.0
        self._image_task: Optional[asyncio.Task] = None
        self._connects = 0

    @staticmethod
    def _configured_user_wait_seconds() -> float:
        """Deadline for waiting on a busy human (env override, 15 s default)."""
        raw = os.environ.get("CODX_BROWSER_USER_WAIT_SECONDS", "")
        try:
            value = float(raw or DEFAULT_USER_WAIT_SECONDS)
        except (TypeError, ValueError):
            value = DEFAULT_USER_WAIT_SECONDS
        return max(1.0, min(value, 120.0))

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------
    async def _ensure_browser(self) -> Browser:
        if self._browser is not None and self._browser.is_alive():
            return self._browser
        await self._disconnect_browser()
        browser = Browser(self.session, self.manager.docker_manager)
        try:
            await browser.connect()
        except Exception as ex:
            # Same recovery contract as the old connect_browser(): a dead
            # window/DevTools endpoint is fixed by relaunching the container
            # entrypoint once, keeping the mounted Chromium profile.
            if not getattr(self.session, "container_id", None):
                raise
            logger.warning(
                "Browser of session %s is not reachable (%s); restarting it",
                str(self.session.id)[:8], ex,
            )
            await browser.close()
            self.session = await asyncio.to_thread(
                self.manager._restart_browser, self.session
            )
            browser = Browser(self.session, self.manager.docker_manager)
            await browser.connect()
        try:
            self.loop = asyncio.get_running_loop()
        except RuntimeError:
            self.loop = None
        self._browser = browser
        self._connects += 1
        self._connected_at = time.monotonic()
        self._last_used = time.monotonic()
        self._last_url = (self.session.current_url or "").strip()
        # These are browser-wide / one-per-connection concerns.  Doing them
        # here (not on every action) is part of why actions are fast now.
        await self.manager._apply_downloads_path(browser, self.session)
        await self.manager._ensure_keep_alive_tab(browser, self.session)
        await browser.install_recorder()
        self._start_watcher()
        self._start_prefetch()
        self._start_image()
        return browser

    async def _disconnect_browser(self) -> None:
        self._stop_watcher()
        self._stop_prefetch()
        self._stop_image()
        self._prefetch.clear()
        self._image_tabs.clear()
        self._image_at = 0.0
        self._recorded_pages.clear()
        browser, self._browser = self._browser, None
        if browser is not None:
            try:
                await browser.close()
            except Exception as ex:
                logger.debug("Could not close browser runtime: %s", ex)

    async def close(self) -> None:
        """Disconnect the runtime (the Chromium container keeps running)."""
        self._closed = True
        await self._disconnect_browser()

    def _touch(self) -> None:
        self._last_used = time.monotonic()

    def _start_watcher(self) -> None:
        if self._watch_task is not None and not self._watch_task.done():
            return
        try:
            self._watch_task = asyncio.get_running_loop().create_task(self._watch())
        except RuntimeError:
            self._watch_task = None

    def _stop_watcher(self) -> None:
        task, self._watch_task = self._watch_task, None
        if task is None or task.done():
            return
        try:
            if task is asyncio.current_task():
                # The watcher itself is disconnecting the idle browser; it will
                # exit after this call, so cancelling it here would interrupt
                # the close sequence.
                return
            task.cancel()
        except RuntimeError:
            pass

    # ------------------------------------------------------------------
    # Prefetch: prepare the next snapshot/screenshot before the model asks
    # ------------------------------------------------------------------
    def _start_prefetch(self) -> None:
        """Start the background capture task (idempotent)."""
        if PREFETCH_DISABLED:
            return
        if self._prefetch_task is not None and not self._prefetch_task.done():
            return
        try:
            self._prefetch_event = asyncio.Event()
            self._prefetch_task = asyncio.get_running_loop().create_task(
                self._prefetch_loop()
            )
        except RuntimeError:
            self._prefetch_task = None
            self._prefetch_event = None

    def _stop_prefetch(self) -> None:
        task, self._prefetch_task = self._prefetch_task, None
        self._prefetch_event = None
        if task is None or task.done():
            return
        try:
            if task is not asyncio.current_task():
                task.cancel()
        except RuntimeError:
            pass

    def _schedule_prefetch(self) -> None:
        """Ask the prefetch task for a fresh capture after the page changes."""
        event = self._prefetch_event
        if event is None:
            return
        try:
            event.set()
        except Exception:
            pass

    async def _prefetch_loop(self) -> None:
        """Debounced capture after human/AI activity.

        The loop waits for a short quiet gap so typing does not trigger a
        screenshot on every keystroke, then stores one snapshot + viewport
        screenshot.  The next tool call is served from that cache.
        """
        while not self._closed and self._browser is not None:
            event = self._prefetch_event
            if event is None:
                break
            try:
                await event.wait()
                event.clear()
            except asyncio.CancelledError:
                break
            await asyncio.sleep(max(0.05, PREFETCH_QUIET_SECONDS))
            if self._closed or self._browser is None:
                break
            # A human mid-keystroke has nothing stable to capture yet.
            try:
                if self.session.user_is_typing(quiet_seconds=PREFETCH_QUIET_SECONDS):
                    self._schedule_prefetch()
                    await asyncio.sleep(0.25)
                    continue
                async with self._lock:
                    if self._browser is None:
                        break
                    await self._capture_prefetch_locked()
            except asyncio.CancelledError:
                break
            except Exception as ex:
                logger.debug("Browser prefetch failed: %s", ex)
        self._prefetch_task = None

    async def _capture_prefetch_locked(self) -> None:
        """Capture the compact page state (called under the runtime lock)."""
        browser = self._browser
        if browser is None or not browser.is_alive():
            return
        snapshot = None
        previous = self._prefetch or {}
        # ``page_brief`` may have captured the snapshot milliseconds ago while
        # the action's ToolResponse was being built. Reuse it: only the
        # screenshot is still missing.
        try:
            if previous.get("snapshot") and time.monotonic() - float(previous.get("at") or 0) < 2.5:
                snapshot = previous.get("snapshot")
        except (TypeError, ValueError):
            snapshot = None
        if snapshot is None:
            try:
                snapshot = await asyncio.wait_for(browser.get_snapshot(), timeout=8.0)
            except Exception as ex:
                logger.debug("Prefetch snapshot failed: %s", ex)
                return
        if not isinstance(snapshot, dict):
            return
        screenshot = None
        if PREFETCH_SCREENSHOT:
            try:
                screenshot = await asyncio.wait_for(
                    browser.get_screenshot(full_page=False), timeout=15.0
                )
            except Exception as ex:
                logger.debug("Prefetch screenshot failed: %s", ex)
        url = (snapshot.get("url") or "").strip()
        title = (snapshot.get("title") or "").strip()
        self._prefetch = {
            "snapshot": snapshot,
            "screenshot": screenshot,
            "url": url,
            "title": title,
            "at": time.monotonic(),
            "captured_at": datetime.now(timezone.utc).isoformat(),
        }

    # ------------------------------------------------------------------
    # Background browser image (tabs + active text + viewport screenshot)
    # ------------------------------------------------------------------
    def _start_image(self) -> None:
        """Start the image loop (idempotent; one task per runtime)."""
        if self._image_task is not None and not self._image_task.done():
            return
        try:
            self._image_task = asyncio.get_running_loop().create_task(self._image_loop())
        except RuntimeError:
            self._image_task = None

    def _stop_image(self) -> None:
        task, self._image_task = self._image_task, None
        if task is None or task.done():
            return
        try:
            if task is not asyncio.current_task():
                task.cancel()
        except RuntimeError:
            pass

    async def _image_loop(self) -> None:
        """Keep a cheap, always-current picture of the browser in memory.

        Every tick reads the tab list and, for the active tab, a single
        mutation-counter integer. Text and a viewport screenshot are refreshed
        only when that counter or the URL changed, and the loop yields while an
        action is in flight so it never competes with the user's/AI's call.
        """
        try:
            while not self._closed:
                browser = self._browser
                if browser is None or not browser.is_alive():
                    break
                try:
                    await self._refresh_image(browser)
                except asyncio.CancelledError:
                    raise
                except Exception as ex:
                    logger.debug("Browser image refresh failed: %s", ex)
                await asyncio.sleep(IMAGE_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            pass
        finally:
            self._image_task = None

    async def _refresh_image(self, browser) -> None:
        """Refresh the cached tab list/text/screenshot (one short CDP pass)."""
        context = getattr(browser, "context", None)
        if context is None or self._lock.locked():
            return
        try:
            pages = list(context.pages)
        except Exception:
            return
        if not pages:
            return
        active = getattr(browser, "page", None)
        now = time.monotonic()
        seen = set()
        entries: List[Dict[str, Any]] = []
        for index, page in enumerate(pages):
            try:
                url = page.url or ""
                title = await page.title() or ""
            except Exception:
                continue
            key = id(page)
            seen.add(key)
            entry = self._image_tabs.get(key) or {}
            entry.update({"index": index, "url": url, "title": title, "active": page is active})
            entry.setdefault("text", "")
            entry.setdefault("text_at", 0.0)
            entry.setdefault("screenshot", "")
            entry.setdefault("screenshot_at", 0.0)
            if page is active:
                version = None
                try:
                    version = await page.evaluate(IMAGE_VERSION_SCRIPT)
                except Exception:
                    version = None
                changed = version is not None and (
                    entry.get("version") != version or entry.get("url") != url
                )
                entry["version"] = version
                if changed or not entry.get("text"):
                    try:
                        text = await page.evaluate(
                            "() => (document.body ? document.body.innerText : '')"
                        )
                        entry["text"] = str(text or "")[:IMAGE_TEXT_CHARS]
                        entry["text_at"] = now
                    except Exception as ex:
                        logger.debug("Image text capture failed: %s", ex)
                fresh_enough = now - float(entry.get("screenshot_at") or 0) < IMAGE_SCREENSHOT_MIN_SECONDS
                if not fresh_enough and (changed or not entry.get("screenshot")):
                    try:
                        raw = await page.screenshot(type="jpeg", quality=55)
                        entry["screenshot"] = (
                            "data:image/jpeg;base64," + base64.b64encode(raw).decode("utf-8")
                        )
                        entry["screenshot_at"] = now
                    except Exception as ex:
                        logger.debug("Image screenshot capture failed: %s", ex)
            self._image_tabs[key] = entry
            entries.append(entry)
        for key in list(self._image_tabs):
            if key not in seen:
                del self._image_tabs[key]
        self._image_at = now

    def image(self) -> Dict[str, Any]:
        """Return the cached browser image (no CDP call, no lock).

        The payload is what the model needs to decide its next step: every tab
        with URL/title, the active tab's text summary, the age of each piece and
        the last viewport screenshot of the active tab.
        """
        now = time.monotonic()
        tabs: List[Dict[str, Any]] = []
        for entry in self._image_tabs.values():
            text_at = float(entry.get("text_at") or 0)
            shot_at = float(entry.get("screenshot_at") or 0)
            tabs.append({
                "index": entry.get("index"),
                "url": entry.get("url") or "",
                "title": entry.get("title") or "",
                "active": bool(entry.get("active")),
                "text": entry.get("text") or "",
                "text_age_ms": int((now - text_at) * 1000) if text_at else None,
                "screenshot": entry.get("screenshot") or "",
                "screenshot_age_ms": int((now - shot_at) * 1000) if shot_at else None,
            })
        tabs.sort(key=lambda tab: tab.get("index") if tab.get("index") is not None else 0)
        return {
            "age_ms": int((now - self._image_at) * 1000) if self._image_at else None,
            "connected": bool(self._browser is not None and self._browser.is_alive()),
            "connected_for_s": (
                round(now - self._connected_at, 1) if self._connected_at else None
            ),
            "reconnects": max(0, self._connects - 1),
            "tabs": tabs,
        }

    def cached_text(self, max_age: float = IMAGE_FRESH_SECONDS) -> str:
        """Active tab text from the image, when it is fresh enough."""
        now = time.monotonic()
        for entry in self._image_tabs.values():
            if entry.get("active") and entry.get("text"):
                if now - float(entry.get("text_at") or 0) <= max_age:
                    return str(entry.get("text") or "")
        return ""

    def cached_screenshot(self, max_age: float = IMAGE_FRESH_SECONDS) -> str:
        """Active tab viewport screenshot from the image, when it is fresh."""
        now = time.monotonic()
        for entry in self._image_tabs.values():
            if entry.get("active") and entry.get("screenshot"):
                if now - float(entry.get("screenshot_at") or 0) <= max_age:
                    return str(entry.get("screenshot") or "")
        return ""

    def _cached_prefetch(self, max_age: float = PREFETCH_TTL_SECONDS) -> Dict[str, Any]:
        """Return the prefetch cache when it is still about the current page."""
        data = self._prefetch
        if not data:
            return {}
        try:
            if time.monotonic() - float(data.get("at") or 0) > max_age:
                return {}
        except (TypeError, ValueError):
            return {}
        cached_url = (data.get("url") or "").strip()
        page_url = ""
        try:
            page_url = (self._browser.page.url or "").strip() if self._browser and self._browser.page else ""
        except Exception:
            page_url = ""
        if cached_url and page_url and cached_url != page_url:
            return {}
        return data

    def prefetch_info(self) -> Dict[str, Any]:
        """Cheap diagnostics for ``browser_status`` and tests."""
        data = self._prefetch or {}
        return {
            "enabled": not PREFETCH_DISABLED,
            "has_snapshot": bool(data.get("snapshot")),
            "has_screenshot": bool(data.get("screenshot")),
            "captured_at": data.get("captured_at"),
            "url": data.get("url"),
        }

    async def _watch(self) -> None:
        """Drain human events and disconnect an idle driver.

        Runs while a browser connection exists.  The lock keeps a drain from
        racing with an action; a 1 s cadence is fast enough to feel live and
        cheap enough to leave open.
        """
        while not self._closed and self._browser is not None:
            try:
                await asyncio.sleep(1.0)
                if self._browser is None:
                    break
                async with self._lock:
                    if self._browser is None:
                        break
                    await self._drain_user_events_locked()
                    if self.session.user_is_active():
                        # Keep the recorder alive while the human is working,
                        # even if the AI has not acted for a while.
                        self._touch()
                    if time.monotonic() - self._last_used > self.idle_seconds:
                        logger.info(
                            "Idle browser runtime for session %s; disconnecting driver",
                            str(self.session.id)[:8],
                        )
                        await self._disconnect_browser()
                        break
            except asyncio.CancelledError:
                break
            except Exception as ex:
                logger.debug("Browser runtime watcher error: %s", ex)
        self._watch_task = None

    # ------------------------------------------------------------------
    # Control lease
    # ------------------------------------------------------------------
    def _refresh_session(self) -> None:
        """Reload the control fields written by the REST/UI layer."""
        latest = self.manager.get_session(getattr(self.session, "id", ""))
        if latest is not None:
            self.session = latest
            if self._browser is not None:
                self._browser.session = latest

    async def _wait_for_control(self, read_only: bool = False) -> None:
        self._refresh_session()
        if read_only:
            return
        if self.session.controller == "user":
            reason = self.session.handoff_reason or "the user is controlling the page"
            raise BrowserControlError(
                f"The AI does not have control of this browser: {reason}. "
                "Wait for the user to give control back."
            )
        if self.session.controller == "none":
            raise BrowserControlError(
                "The browser session is paused (controller='none'). "
                "Take control back before acting."
            )
        if self.session.ai_may_act_now(quiet_seconds=USER_QUIET_SECONDS):
            return
        # The human touched the page recently.  In a co-driving session the two
        # actors alternate, so wait for the page to go quiet for a moment
        # instead of failing on the first 3 seconds (which burned an extra model
        # turn and made the session feel stuck).  A real hand-off (controller
        # 'user') still fails immediately above.
        deadline = time.monotonic() + self.user_wait_seconds
        while time.monotonic() < deadline:
            await asyncio.sleep(CONTROL_POLL_SECONDS)
            self._refresh_session()
            if self.session.controller == "user":
                reason = self.session.handoff_reason or "the user is controlling the page"
                raise BrowserControlError(
                    f"The AI does not have control of this browser: {reason}. "
                    "Wait for the user to give control back."
                )
            if self.session.controller == "none":
                raise BrowserControlError(
                    "The browser session is paused (controller='none'). "
                    "Take control back before acting."
                )
            if self.session.ai_may_act_now(quiet_seconds=USER_QUIET_SECONDS):
                return
        raise BrowserControlError(
            f"The user is still interacting with the page after "
            f"{self.user_wait_seconds:.0f}s of waiting. Call browser_activity to see "
            "what changed, then retry — or ask the user to press 'Give back to AI'."
        )

    def request_handoff(self, reason: str, chat_id: Optional[str] = None) -> None:
        """Pause the AI and ask the human to take over."""
        raised = self.session.request_handoff(reason, chat_id=chat_id)
        self.manager.save_session(self.session)
        self.manager.log_activity(
            self.session,
            actor="system",
            action="handoff",
            chat_id=chat_id,
            params={"reason": reason},
            url=self.session.current_url,
            title=self.session.current_title,
        )
        if raised:
            # One warning per hand-off: ``needs_user`` stays persisted until the
            # control returns, so a reload keeps blinking without a new ping.
            self.manager.notify_needs_user(
                self.session, reason=reason, chat_id=chat_id
            )

    def release(self, chat_id: Optional[str] = None) -> None:
        """Give control back to the AI."""
        self.session.set_controller("ai", chat_id=chat_id)
        self.manager.save_session(self.session)
        self.manager.log_activity(
            self.session, actor="system", action="resume", chat_id=chat_id
        )

    def take_control(self, chat_id: Optional[str] = None, reason: Optional[str] = None) -> None:
        """Move the control lease to the human."""
        self.session.set_controller("user", chat_id=chat_id, reason=reason)
        self.session.mark_user_active(seconds=600)
        self.manager.save_session(self.session)
        self.manager.log_activity(
            self.session, actor="user", action="take_control", chat_id=chat_id,
            params={"reason": reason},
        )

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    async def run(self, method: str, *args, read_only: bool = False, force: bool = False, **kwargs):
        """Run one browser method on the shared connection.

        Args:
            method: ``Browser`` method name (``navigate``, ``click``...).
            read_only: Read actions are allowed while the human is active.
            *args/**kwargs: Forwarded to the method.
        """
        if self._closed:
            raise RuntimeError("Browser runtime is closed")
        read_only = read_only or method in {
            "get_text", "get_links", "get_snapshot", "get_content", "get_screenshot"
        } or method in READ_ONLY_ACTIONS
        if not force:
            await self._wait_for_control(read_only=read_only)
        async with self._lock:
            browser = await self._ensure_browser()
            self._touch()
            # A state-changing action invalidates the prefetched page: serving
            # the old snapshot afterwards would make the model act on a stale
            # DOM (SPA updates often keep the same URL).
            if method not in {
                "get_text", "get_links", "get_snapshot", "get_content", "get_screenshot"
            }:
                self._prefetch = {}
            await browser.set_actor("ai")
            try:
                result = await getattr(browser, method)(*args, **kwargs)
            except Exception:
                if not browser.is_alive():
                    await self._disconnect_browser()
                raise
            finally:
                try:
                    await browser.set_actor("user")
                except Exception:
                    pass
            # Mark the AI action before draining so a navigation it caused is
            # not attributed to the human.
            self._last_ai_action = time.monotonic()
            await self._drain_user_events_locked()
            if method not in {
                "get_text", "get_links", "get_snapshot", "get_content", "get_screenshot"
            }:
                self._schedule_prefetch()
            return result

    async def begin_external_ai(self) -> None:
        """
        Reserve the shared browser for an external agent run (browser-use).

        The external agent talks CDP to the same Chromium, so it cannot use
        :meth:`run` for every step.  This performs the two checks :meth:`run`
        does around an action - wait for the human/AI control lease and tag the
        page recorder as ``ai`` - once for the whole run.  Pair it with
        :meth:`end_external_ai`.
        """
        if self._closed:
            raise RuntimeError("Browser runtime is closed")
        await self._wait_for_control(read_only=False)
        async with self._lock:
            browser = await self._ensure_browser()
            self._touch()
            # The agent will change the page: never serve the old snapshot.
            self._prefetch = {}
            await browser.set_actor("ai")

    async def end_external_ai(self) -> None:
        """Release the ``ai`` actor marker after an external agent run."""
        browser = self._browser
        if browser is None:
            return
        try:
            await browser.set_actor("user")
        except Exception as ex:  # pragma: no cover - best effort
            logger.debug("Could not reset the browser actor: %s", ex)
        self._touch()

    async def run_steps(
        self,
        steps: List[Dict[str, Any]],
        variables: Optional[Dict[str, Any]] = None,
        *,
        read_only: bool = False,
        force: bool = False,
        on_step: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Execute a whole action list on one connection under one lease."""
        if self._closed:
            raise RuntimeError("Browser runtime is closed")
        if not force:
            await self._wait_for_control(read_only=read_only)
        async with self._lock:
            browser = await self._ensure_browser()
            self._touch()
            if not read_only:
                self._prefetch = {}
            await browser.set_actor("ai")
            try:
                result = await run_steps(
                    browser, steps, variables, on_step=on_step, stop_on_error=True
                )
            except Exception:
                if not browser.is_alive():
                    await self._disconnect_browser()
                raise
            finally:
                try:
                    await browser.set_actor("user")
                except Exception:
                    pass
            # Mark the AI action before draining so a navigation it caused is
            # not attributed to the human.
            self._last_ai_action = time.monotonic()
            await self._drain_user_events_locked()
            self._schedule_prefetch()
            return result

    async def run_tabs(
        self,
        action: str,
        url: Optional[str] = None,
        index: Optional[int] = None,
    ) -> Any:
        """Run a tab operation under the same lock/lease as page actions."""
        await self._wait_for_control(read_only=action == "tabs")
        async with self._lock:
            browser = await self._ensure_browser()
            self._touch()
            if action in ("new_tab", "switch_tab", "close_tab"):
                self._prefetch = {}
            await browser.set_actor("ai")
            try:
                if action == "tabs":
                    result = await browser_tabs.list_tabs(browser)
                elif action == "new_tab":
                    result = await browser_tabs.open_tab(browser, url)
                elif action == "switch_tab":
                    result = await browser_tabs.switch_tab(browser, index)
                elif action == "close_tab":
                    result = await browser_tabs.close_tab(browser, index)
                else:
                    raise ValueError(f"unknown tab action '{action}'")
                self._last_ai_action = time.monotonic()
                if action in ("new_tab", "switch_tab", "close_tab"):
                    self._schedule_prefetch()
                return result
            finally:
                try:
                    await browser.set_actor("user")
                except Exception:
                    pass

    async def drain(self) -> Dict[str, Any]:
        """Public drain used by the activity endpoint (no action performed)."""
        async with self._lock:
            browser = await self._ensure_browser()
            self._touch()
            await self._drain_user_events_locked()
            return {
                "url": self.session.current_url,
                "title": self.session.current_title,
                "controller": self.session.controller,
            }

    async def wait_for_change(
        self,
        timeout_ms: int = 20000,
        include_activity: bool = True,
        include_snapshot: bool = True,
    ) -> Dict[str, Any]:
        """Block until the human acts or the page navigates, then return state.

        This is the co-driving primitive the tools were missing.  Instead of the
        model polling with ``browser_activity`` (one LLM turn per poll), it can
        park a single call: "wait until the user does something, then tell me
        what happened and where we are".  Read-only, so it also works while the
        human owns the control lease.

        Args:
            timeout_ms: Maximum wait (250 ms .. 60 s).  Returns ``changed=False``
                on timeout instead of raising, so the AI can decide what next.
            include_activity: Include the activity entries recorded during the
                wait (the recorder drains every second anyway).
            include_snapshot: On a real change, append the compact page snapshot
                so the model can act on the new state without another turn.

        Returns:
            Dict with ``changed``, ``reason`` (``user``/``navigation``/``timeout``),
            ``url``, ``title``, ``waited_ms``, ``activity`` and, on a change,
            ``page`` (compact snapshot).
        """
        try:
            timeout_ms = int(timeout_ms or 20000)
        except (TypeError, ValueError):
            timeout_ms = 20000
        timeout_ms = max(250, min(timeout_ms, 60000))
        started_seq = self._user_event_seq
        started_url = (self.session.current_url or "").strip()
        started_title = (self.session.current_title or "").strip()
        started_at = time.monotonic()
        since = datetime.now(timezone.utc).isoformat()

        reason = "timeout"
        changed = False
        while True:
            remaining = timeout_ms / 1000.0 - (time.monotonic() - started_at)
            if remaining <= 0:
                break
            await asyncio.sleep(min(0.2, remaining))
            try:
                state = await self.drain()
            except Exception as ex:
                logger.debug("wait_for_change drain failed: %s", ex)
                state = {}
            url = (state.get("url") or self.session.current_url or "").strip()
            title = (state.get("title") or self.session.current_title or "").strip()
            user_event = self._user_event_seq != started_seq
            navigated = bool(url and url != started_url)
            retitled = bool(title and title != started_title)
            if user_event:
                reason, changed = "user", True
                break
            if navigated or retitled:
                reason, changed = "navigation", True
                break

        result: Dict[str, Any] = {
            "changed": changed,
            "reason": reason,
            "url": self.session.current_url or started_url,
            "title": self.session.current_title or started_title,
            "waited_ms": round((time.monotonic() - started_at) * 1000),
            "controller": self.session.controller,
        }
        if include_activity:
            try:
                entries = self.manager.get_activity(self.session.id, limit=60)
                result["activity"] = [
                    entry for entry in entries
                    if (entry.get("ts") or "") >= since
                ][-20:]
            except Exception as ex:
                logger.debug("wait_for_change activity read failed: %s", ex)
                result["activity"] = []
        if include_snapshot and changed:
            try:
                result["page"] = await self.snapshot()
            except Exception as ex:
                logger.debug("wait_for_change snapshot failed: %s", ex)
        return result

    async def snapshot(self, prefer_cached: bool = True) -> Dict[str, Any]:
        """Compact page snapshot (read-only, allowed while the human drives).

        The background prefetch usually has a snapshot ready from just after
        the last action, so this returns from memory instead of paying another
        CDP round-trip.  Pass ``prefer_cached=False`` to force a fresh read.
        """
        if prefer_cached:
            cached = self._cached_prefetch()
            if cached.get("snapshot"):
                snapshot = dict(cached["snapshot"])
                snapshot["cached"] = True
                return snapshot
        return await self.run("get_snapshot", read_only=True)

    async def screenshot(
        self, full_page: bool = False, prefer_cached: bool = True
    ) -> str:
        """Return a screenshot, using the cached viewport when possible."""
        if prefer_cached and not full_page:
            cached = self._cached_prefetch()
            if cached.get("screenshot"):
                return str(cached["screenshot"])
            image = self.cached_screenshot()
            if image:
                return image
        return await self.run("get_screenshot", full_page=full_page, read_only=True)

    async def text(self, prefer_cached: bool = True) -> str:
        """Visible page text, served from the browser image when it is fresh."""
        if prefer_cached:
            cached = self.cached_text()
            if cached:
                return cached
        return await self.run("get_text", read_only=True)

    async def page_brief(self) -> Dict[str, Any]:
        """Return a tiny page summary for the tool result after an action.

        It costs one snapshot evaluation (or is served from the prefetch cache)
        and saves the model a whole follow-up turn: it sees the new URL, title,
        a bounded list of clickable refs and the beginning of the page text in
        the same result as the action it just performed.
        """
        cached = self._cached_prefetch()
        snapshot = cached.get("snapshot")
        from_cache = bool(snapshot)
        if not snapshot:
            try:
                snapshot = await self.run("get_snapshot", read_only=True)
            except Exception as ex:
                logger.debug("Could not build page brief: %s", ex)
                return {}
            # Seed the prefetch cache: the background task only needs the
            # screenshot now, and a follow-up snapshot call is already warm.
            if isinstance(snapshot, dict):
                self._prefetch = {
                    "snapshot": snapshot,
                    "screenshot": (self._prefetch or {}).get("screenshot"),
                    "url": (snapshot.get("url") or self.session.current_url),
                    "title": (snapshot.get("title") or self.session.current_title),
                    "at": time.monotonic(),
                    "captured_at": datetime.now(timezone.utc).isoformat(),
                }
        if not isinstance(snapshot, dict):
            return {}
        interactive = []
        for item in (snapshot.get("interactive") or [])[:30]:
            if not isinstance(item, dict):
                continue
            interactive.append({
                key: item.get(key)
                for key in ("ref", "tag", "role", "type", "name", "text", "href", "disabled")
                if item.get(key) not in (None, "")
            })
        return {
            "url": snapshot.get("url") or self.session.current_url,
            "title": snapshot.get("title") or self.session.current_title,
            "interactive": interactive,
            "text": (snapshot.get("text") or "")[:1200],
            "cached": from_cache,
        }

    async def state(self) -> Dict[str, Any]:
        """Return cheap status for the diagnostics/status tools."""
        self._refresh_session()
        connected = bool(self._browser is not None and self._browser.is_alive())
        tabs = []
        if connected:
            try:
                async with self._lock:
                    tabs = [tab.get("index") for tab in await browser_tabs.list_tabs(self._browser)]
            except Exception:
                tabs = []
        return {
            "session_id": self.session.id,
            "status": self.session.status,
            "connected": connected,
            "controller": self.session.controller,
            "handoff_reason": self.session.handoff_reason,
            "user_active": self.session.user_is_active(),
            # The actionable pair for co-driving: ``user_active`` is the UI
            # cooldown, ``ai_may_act`` is true as soon as the page is quiet.
            "user_typing": self.session.user_is_typing(USER_QUIET_SECONDS),
            "ai_may_act": self.session.ai_may_act_now(USER_QUIET_SECONDS),
            "user_active_until": self.session.user_active_until,
            "current_url": self.session.current_url,
            "current_title": self.session.current_title,
            "tabs": tabs,
            "prefetch": self.prefetch_info(),
            "connection_age_s": round(time.monotonic() - self._connected_at, 1) if connected else None,
            "last_used_s": round(time.monotonic() - self._last_used, 1) if self._last_used else None,
        }

    # ------------------------------------------------------------------
    # Human event capture
    # ------------------------------------------------------------------
    async def _drain_user_events_locked(self) -> None:
        """Read the in-page recorder buffers and persist human actions.

        The user can switch tabs in the VNC view, so every page is drained (not
        just the one the AI last drove).  The visible page becomes the AI's
        active page: following the human's tab is the whole point of
        co-browsing.  Called under the runtime lock.
        """
        browser = self._browser
        if browser is None or not browser.is_alive():
            return
        try:
            pages = list(browser.context.pages) if browser.context else [browser.page]
        except Exception:
            pages = [browser.page]

        visible = None
        all_events = []
        captured = False
        url = ""
        title = ""
        for page in pages:
            if page is None:
                continue
            try:
                is_visible = await asyncio.wait_for(
                    page.evaluate("document.visibilityState === 'visible'"), timeout=1.0
                )
                if is_visible:
                    visible = page
            except Exception:
                continue
            if id(page) not in self._recorded_pages:
                try:
                    await asyncio.wait_for(browser.install_recorder_on(page), timeout=1.5)
                except Exception:
                    pass
                self._recorded_pages.add(id(page))
            try:
                data = await asyncio.wait_for(browser.drain_events(page), timeout=1.5)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            all_events.extend(data.get("events") or [])
            if page is browser.page:
                url = (data.get("url") or "").strip()
                title = (data.get("title") or "").strip()
                if url:
                    self.session.current_url = url
                if title:
                    self.session.current_title = title

        # The human switched tabs in the live view: follow the visible tab.
        if visible is not None and visible is not browser.page:
            try:
                if not browser_tabs.is_keep_alive_page(visible) and not visible.is_closed():
                    browser.page = visible
                    self._recorded_pages.add(id(visible))
                    await browser.install_recorder_on(visible)
                    await browser._sync_location()
                    url = browser.session.current_url or url
                    title = browser.session.current_title or title
                    self.session.mark_user_active(seconds=10)
                    self._user_event_seq += 1
                    captured = True
                    self.manager.log_activity(
                        self.session,
                        actor="user",
                        action="switch_tab",
                        params={"url": url},
                        url=url,
                        title=title,
                    )
            except Exception as ex:
                logger.debug("Could not follow the user's visible tab: %s", ex)

        seen = set()
        for event in all_events:
            if not isinstance(event, dict):
                continue
            target = event.get("target") or {}
            dedupe_key = (
                event.get("kind"),
                int(float(event.get("ts") or 0) // 500),
                (target or {}).get("selector"),
                (target or {}).get("text"),
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            params = {
                "target": {
                    "tag": target.get("tag"),
                    "id": target.get("id"),
                    "name": target.get("name"),
                    "role": target.get("role"),
                    "type": target.get("type"),
                    "text": (target.get("text") or "")[:120],
                    "selector": target.get("selector"),
                }
            }
            if target.get("value") is not None and not target.get("sensitive"):
                # Keep enough text to replay a note/post body; the activity
                # log still truncates at a bounded length.
                params["value"] = str(target.get("value"))[:4000]
            if target.get("value_length") is not None:
                params["value_length"] = target.get("value_length")
            if target.get("sensitive"):
                params["sensitive"] = True
            if event.get("x") is not None or event.get("y") is not None:
                params.update({"x": event.get("x"), "y": event.get("y")})
            self.session.mark_user_active(seconds=10)
            self._user_event_seq += 1
            captured = True
            self.manager.log_activity(
                self.session,
                actor="user",
                action=str(event.get("kind") or "input"),
                params=params,
                url=event.get("url") or url,
                title=title,
                result={"client_ts": event.get("ts")},
            )

        # Detect a user navigation that happened while no AI action was running.
        if (
            url
            and url != self._last_url
            and time.monotonic() - self._last_ai_action > AI_NAVIGATION_GRACE_SECONDS
        ):
            self.session.mark_user_active(seconds=10)
            self._user_event_seq += 1
            captured = True
            self.manager.log_activity(
                self.session,
                actor="user",
                action="navigate",
                params={"url": url},
                url=url,
                title=title,
            )
        self._last_url = url or self._last_url

        if captured:
            # The human changed the page: whatever we prefetched is stale.
            self._prefetch = {}
            self._schedule_prefetch()

        # ``log_activity`` already persists the session for each event.
