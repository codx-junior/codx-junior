"""
DockerBrowserManager — manages the Chromium co-browsing container lifecycle.

Each ``BrowserSession`` gets its own LinuxServer.io Chromium container.  The
container serves two endpoints:

* **Live view / user control** – the Selkies web desktop on port ``3000``,
  published through Traefik at ``/browser/<session_id>/``.  Users can click,
  type and navigate exactly like a local browser.
* **DevTools automation** – Chromium's CDP endpoint.  Chromium binds it to
  ``127.0.0.1`` only, so a small TCP proxy (``browser/cdp_proxy.py``) listens
  on the container network at port ``9223`` and forwards to ``9222``.  The API
  container (same Docker network) uses it through Playwright.

Lifecycle semantics
-------------------
- ``stop_container(session, remove=True)``  : stop + remove (full teardown).
- ``stop_container(session, remove=False)`` : stop only — the container is kept
  so it can be started again with ``restart_container`` (state preserved).
- ``restart_container(session)``            : starts an existing (stopped)
  container, or recreates it if the container no longer exists.

Project folder sharing
----------------------
``configure_share`` maps any number of project folders into the container before
the ``docker run`` command is built, so the user (live view) and the AI exchange
files with the project:

- every selected folder is bind mounted under a single tree,
  ``/home/<project_name>/<folder>`` (the project root, when mounted, *is*
  ``/home/<project_name>``), optionally read-only per folder;
- the downloads folder is a project folder too: when it lives inside one of the
  mounted folders the browser writes there directly, otherwise it gets its own
  bind at ``/downloads``.  ``Browser.setDownloadBehavior`` points Chromium to it.

Configuration (environment variables)
-------------------------------------
``CODX_BROWSER_IMAGE``            Chromium image (default
                                  ``lscr.io/linuxserver/chromium:latest``).
``CODX_BROWSER_NETWORK``          Docker network (default
                                  ``codx-junior_default``).
``CODX_BROWSER_AUTO_PULL``        Pull the image when missing (default ``1``).
``CODX_DOCKER_PATH_MAP``          ``container=daemon`` bind-path pairs for a
                                  daemon that sees different paths than this
                                  process (DIND).  Auto-detected when unset.
``CODX_COMPUTER_RUN_TIMEOUT``     Seconds ``docker run`` may block before the
                                  container it created is recovered by name
                                  (default ``600``).
``CODX_COMPUTER_START_TIMEOUT``   Seconds ``docker start`` may take while that
                                  recovery runs (default ``240``).
``CODX_BROWSER_SHARE_PROJECT``    Mount project folders (default ``1``).
``CODX_BROWSER_HOME_ROOT``        Container root of the project tree
                                  (default ``/home``).
``CODX_BROWSER_PUBLIC_BASE_URL``  Override the public VNC base URL.
``CODX_BROWSER_AUTH_MIDDLEWARE``  Traefik auth middleware name
                                  (default ``codx-junior-auth``; empty disables).
``CODX_BROWSER_CDP_PROXY_PORT``   Proxy listen port inside the container
                                  (default ``9223``).
"""

import base64
import json
import logging
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional, List, Tuple
from urllib.parse import urlparse

from codx.junior.browser.model import BrowserSession, SharedFolder, normalize_size
from codx.junior.computer import identity
from codx.junior.computer.images import browser_image_profile, web_app_image_profile
from codx.junior.traefik.discovery import DISCOVERY_LABEL, discovery_labels

logger = logging.getLogger(__name__)

#: Default browser image.  Chromium (not Firefox) is required because
#: Playwright drives the shared browser through the Chrome DevTools Protocol.
#:
#: The official ``browseruse/browseruse`` image is offered in the image library
#: (see ``codx.junior.computer.images.BROWSERUSE_IMAGE``) but is NOT the default:
#: it is headless, publishes neither a CDP port nor a noVNC live view, so the
#: shared browser would lose both the Playwright connection and the live
#: screen.  It stays opt-in through ``CODX_BROWSER_IMAGE``.
DEFAULT_BROWSER_IMAGE = "lscr.io/linuxserver/chromium:latest"
#: Default Linux desktop image (Selkies web desktop + Xvfb + xdotool).
DEFAULT_LINUX_IMAGE = "lscr.io/linuxserver/webtop:debian-kde"
#: Default Windows VM image (QEMU, VNC on 5900, noVNC on 8006).
DEFAULT_WINDOWS_IMAGE = "dockurr/windows"
#: Default macOS VM image (QEMU, VNC on 5900, noVNC on 8006).
DEFAULT_MACOS_IMAGE = "dockurr/macos"
DEFAULT_DOCKER_NETWORK = "codx-junior_default"
DEFAULT_CDP_PROXY_PORT = 9223
DEFAULT_VNC_PORT = 3000
#: ``docker run -d`` returns as soon as the daemon has started the container,
#: but on a slow host (cold image, busy disk, first boot of a desktop image)
#: the client can block for minutes. The run is recovered by name when it
#: exceeds this budget instead of failing with a raw client timeout.
DEFAULT_RUN_TIMEOUT = 600
#: Budget for the ``docker start`` issued while recovering a timed out run.
DEFAULT_START_TIMEOUT = 240
DEFAULT_VM_VNC_PORT = 5900
DEFAULT_VM_WEB_PORT = 8006
CONTAINER_PREFIX = "browser_"
CONTAINER_DESKTOP_PREFIX = "computer_"
CONTAINER_LABEL = "codx-junior.browser"
CONTAINER_DESKTOP_LABEL = "codx-junior.computer"
CONTAINER_PROJECT_LABEL = "codx-junior.browser.project"
CONTAINER_SESSION_LABEL = "codx-junior.browser.session"
MAX_SESSIONS = 10
DOCKER_READY_TIMEOUT = 60
DOCKER_VM_READY_TIMEOUT = 300
#: Readiness budget of the web IDEs (code-server, VSCodium Web).  Their entry
#: point chowns the whole bundled application on the first boot (LinuxServer's
#: ``lsiown -R /app/<app>``), which is minutes on a slow disk.  With the 60 s
#: budget of a plain browser the start was reported as a failure while the image
#: was still preparing itself, and the container was removed, so the machine
#: could never come up.
DOCKER_WEB_READY_TIMEOUT = 600
#: Seconds between two progress lines while a readiness wait keeps polling.
READY_PROGRESS_INTERVAL = 20
#: Status line while a **web IDE** (code-server, VSCodium Web) prepares its own
#: files.  Nothing is left for the human to do: the readiness wait keeps the
#: container and :meth:`refresh_web_app_readiness` promotes the session to
#: ``running`` as soon as the application answers, so a "retry the start"
#: instruction would contradict the card one poll later.
#:
#: This string is the ONLY place the card explains the wait: the client used to
#: hardcode a second hint below it ("the web IDE unpacks its own files on the
#: first start ..."), so the reason WHY it is slow lives here now and
#: ``DesktopViewer.vue`` only renders ``session.status_message``.
WEB_IDE_PREPARING_MESSAGE = (
    "The machine is still preparing itself: a web IDE unpacks its own files on"
    " the first start. The container is kept and the window opens by itself as"
    " soon as it answers, no retry or reload needed."
)
#: Status line for a machine without an HTTP readiness probe (a desktop image
#: booting X11, a QEMU VM).  Nothing promotes it on its own, so the human really
#: has to retry once the boot finished.
MACHINE_PREPARING_MESSAGE = (
    "The machine is still preparing itself; the container is kept, retry the"
    " start once it finished."
)

#: Container root holding the project folders (``/home/<project_name>/...``).
DEFAULT_HOME_ROOT = "/home"
#: Container path given to the downloads folder when it needs its own mount.
DEFAULT_DOWNLOADS_MOUNT = "/downloads"
#: Project folder (relative to the project root) receiving the downloads.
DEFAULT_DOWNLOADS_FOLDER = ".codx/browser_downloads"
#: Project folder receiving files saved by a desktop VM (Windows/macOS).
DEFAULT_COMPUTER_DOWNLOADS_FOLDER = ".codx/computer_downloads"
#: Hard cap on the number of folders mounted in one session.
MAX_SHARED_FOLDERS = 20
#: Environment variables owned by codx-junior.  Extra image variables from the
#: advanced settings cannot override them: they carry the live-view routing and
#: the AI control channel.
RESERVED_BROWSER_ENV = {
    "PUID", "PGID", "TZ", "SUBFOLDER", "TITLE",
    # The browser CLI is owned by codx-junior (CDP + start URL): one per image.
    "CHROME_CLI", "BRAVE_CLI", "EDGE_CLI", "OPERA_CLI", "VIVALDI_CLI",
    "FIREFOX_CLI", "LIBREWOLF_CLI",
}
RESERVED_LINUX_ENV = {
    "PUID", "PGID", "TZ", "SUBFOLDER", "TITLE", "DISPLAY", "START_DOCKER",
    "SELKIES_MANUAL_WIDTH", "SELKIES_MANUAL_HEIGHT",
    "SELKIES_MANUAL_RESOLUTION", "SELKIES_IS_MANUAL_RESOLUTION_MODE",
    "SELKIES_ENABLE_RESIZE",
}
#: Web-app images (code-server, VSCodium Web): the base path is derived from
#: the session route, so the advanced settings cannot change it.
RESERVED_WEB_ENV = {
    "PUID", "PGID", "TZ", "TITLE", "SUBFOLDER", "CODE_ARGS",
    "PROXY_DOMAIN", "DEFAULT_WORKSPACE",
}
RESERVED_VM_ENV = {
    "VERSION", "RAM_SIZE", "CPU_CORES", "DISK_SIZE", "USERNAME", "PASSWORD",
}
RESERVED_KASM_ENV = {
    "TZ", "DISPLAY", "VNC_PW", "VNC_VIEW_ONLY_PW", "VNC_RESOLUTION",
    "KVNC_DESKTOP_ALLOW_RESIZE",
    "KVNC_SERVER_ALLOW_ENVIRONMENT_VARIABLES_TO_OVERRIDE_CONFIG_SETTINGS",
}


def _env_flag(name: str, default: bool = True) -> bool:
    """Read a boolean environment flag."""
    value = (os.environ.get(name) or "").strip().lower()
    if not value:
        return default
    return value not in ("0", "false", "no", "off")


def _env_int(name: str, default: int) -> int:
    """Read an integer environment variable with a safe fallback."""
    try:
        return int((os.environ.get(name) or "").strip() or default)
    except ValueError:
        return default


def _parse_path_map(value: Optional[str]) -> List[Tuple[str, str]]:
    """
    Parse ``CODX_DOCKER_PATH_MAP`` (``container=daemon,container=daemon``).

    Args:
        value: Raw environment value (``None``/empty means "auto-detect").

    Returns:
        List of ``(container_path, daemon_path)`` pairs, longest first.
    """
    pairs: List[Tuple[str, str]] = []
    for entry in (value or "").split(","):
        entry = entry.strip()
        if not entry or entry.count("=") != 1:
            continue
        container_path, daemon_path = (part.strip() for part in entry.split("=", 1))
        if not container_path or not daemon_path:
            continue
        pairs.append(
            (
                container_path.rstrip("/") or "/",
                daemon_path.rstrip("/") or "/",
            )
        )
    # A nested mount (``/home/x/project``) must win over its parent (``/home/x``).
    pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    return pairs


def _public_base_url() -> Optional[str]:
    """Return the configured public base URL for browser views (if any)."""
    return (os.environ.get("CODX_BROWSER_PUBLIC_BASE_URL") or "").strip().rstrip("/") or None


def _normalize_domain(value: str) -> str:
    """Accept ``host`` or ``https://host`` and return a clean scheme+host."""
    domain = (value or "").strip().rstrip("/")
    if domain.startswith(("http://", "https://")):
        return domain
    return f"http://{domain}"


def _safe_name(value: Optional[str], fallback: str = "project") -> str:
    """
    Turn a project name into a valid single folder name.

    Slashes, spaces and other unsafe characters become ``-`` so the value is
    always usable as ``/home/<name>``.

    Example:
        >>> _safe_name("My Project/v2")
        'My-Project-v2'
    """
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", (value or "").strip()).strip("-._")
    return name or fallback


def _container_path(value: Optional[str], label: str = "path") -> str:
    """
    Validate and normalize an absolute container path.

    Args:
        value: Path given by the caller (``/downloads``, ``downloads``...).
        label: Name used in the error message.

    Returns:
        str: Normalized absolute path without a trailing slash.

    Raises:
        ValueError: When the path is empty or contains ``..``.

    Example:
        >>> _container_path("work/docs/")
        '/work/docs'
    """
    path = (value or "").strip().replace("\\", "/")
    parts = [part for part in path.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise ValueError(f"{label} '{value}' cannot contain '..'")
    return "/" + "/".join(parts)


class DockerBrowserManager:
    #: Exposed as a class attribute for callers enforcing the session quota.
    MAX_SESSIONS = MAX_SESSIONS

    """
    Orchestrates the Chromium containers used for co-browsing.

    A session's container has:

    - a persistent Chromium profile mounted at ``/config``,
    - a Traefik route for the Selkies live view (no path stripping; the image
      is started with ``SUBFOLDER=/browser/<session_id>/``),
    - the CDP proxy mounted read-only at ``/cdp_proxy.py``,
    - every selected project folder mounted under ``/home/<project_name>`` and
      the downloads folder (see :meth:`configure_share`).
    """

    def __init__(
        self,
        browser_sessions_path: str,
        traefik_domain: Optional[str] = None,
        project_id: Optional[str] = None,
        project_root_path: Optional[str] = None,
        project_name: Optional[str] = None,
        home_root: Optional[str] = None,
        project_readonly: bool = False,
    ):
        """
        Initialize the Docker manager.

        Args:
            browser_sessions_path: Base path for browser session data
                (e.g. ``.codx/browser_sessions/``).
            traefik_domain: Domain used in Traefik rules (defaults to
                ``CODX_JUNIOR_DOMAIN`` or ``localhost``).
            project_id: Project identifier used to scope container cleanup.
            project_root_path: Host folder of the project; when set (and sharing
                is not disabled) its folders can be mounted inside the sessions.
            project_name: Name used to build the container home folder
                (defaults to the project folder name).
            home_root: Container root of the project tree (default ``/home``).
            project_readonly: Mount the shared folders read-only by default.
        """
        self.browser_sessions_path = browser_sessions_path
        self.traefik_domain = (traefik_domain or os.environ.get("CODX_JUNIOR_DOMAIN") or "localhost").strip()
        self.project_id = project_id
        self.project_root_path = (project_root_path or "").strip() or None
        self.home_root = (home_root or os.environ.get("CODX_BROWSER_HOME_ROOT") or DEFAULT_HOME_ROOT).strip()
        self.project_readonly = bool(project_readonly)
        self.project_name = _safe_name(
            project_name or (os.path.basename(self.project_root_path or "") or "")
        )
        self.share_project_enabled = _env_flag("CODX_BROWSER_SHARE_PROJECT", True)
        self.image = (os.environ.get("CODX_BROWSER_IMAGE") or DEFAULT_BROWSER_IMAGE).strip()
        self.linux_image = (os.environ.get("CODX_COMPUTER_LINUX_IMAGE") or DEFAULT_LINUX_IMAGE).strip()
        self.windows_image = (os.environ.get("CODX_COMPUTER_WINDOWS_IMAGE") or DEFAULT_WINDOWS_IMAGE).strip()
        self.macos_image = (os.environ.get("CODX_COMPUTER_MACOS_IMAGE") or DEFAULT_MACOS_IMAGE).strip()
        # The network is resolved against the daemon on first use: the
        # configured (or default) name may not exist on this host — a project
        # moved from another machine, a compose stack that renamed its network.
        self._network_override = (os.environ.get("CODX_BROWSER_NETWORK") or "").strip()
        self._resolved_network: Optional[str] = None
        # The Docker daemon resolves ``-v`` sources in ITS filesystem. When the
        # API runs in a nested container (DIND) those paths are the wrapper's
        # (``/data/projects``), not this process's (``/home/codx-junior-projects``):
        # the daemon would silently create an empty directory and the session
        # would get no profile, no CDP proxy and no project. The mapping is
        # auto-detected from this container's own mounts; the env var is an
        # escape hatch for a remote daemon with custom mounts.
        self._path_map_override = _parse_path_map(
            os.environ.get("CODX_DOCKER_PATH_MAP")
        )
        self._path_map_cache: Optional[List[Tuple[str, str]]] = None
        self.cdp_proxy_port = _env_int("CODX_BROWSER_CDP_PROXY_PORT", DEFAULT_CDP_PROXY_PORT)
        self.vnc_port = _env_int("CODX_BROWSER_VNC_PORT", DEFAULT_VNC_PORT)
        self.display = (os.environ.get("CODX_COMPUTER_DISPLAY") or ":1").strip()
        self.vm_vnc_port = _env_int("CODX_COMPUTER_VNC_PORT", DEFAULT_VM_VNC_PORT)
        self.vm_web_port = _env_int("CODX_COMPUTER_WEB_PORT", DEFAULT_VM_WEB_PORT)
        self.auth_middleware = (os.environ.get("CODX_BROWSER_AUTH_MIDDLEWARE") or "codx-junior-auth").strip()
        self.auto_pull = _env_flag("CODX_BROWSER_AUTO_PULL", True)
        self.vm_auto_pull = _env_flag("CODX_COMPUTER_VM_AUTO_PULL", self.auto_pull)
        # A container start is not atomic: the daemon may need minutes before
        # it reports the container as running. These budgets are configurable
        # because they depend on the host, not on the session.
        self.run_timeout = _env_int("CODX_COMPUTER_RUN_TIMEOUT", DEFAULT_RUN_TIMEOUT)
        self.start_timeout = _env_int(
            "CODX_COMPUTER_START_TIMEOUT", DEFAULT_START_TIMEOUT
        )
        # A web IDE prepares its own files before it listens (VSCodium Web
        # chowns its bundle): its readiness budget cannot be the browser one.
        self.web_ready_timeout = _env_int(
            "CODX_COMPUTER_WEB_READY_TIMEOUT", DOCKER_WEB_READY_TIMEOUT
        )
        self.publish_vnc = _env_flag("CODX_COMPUTER_PUBLISH_VNC", True)
        self._image_ready: dict = {}
        self._image_checked_at: dict = {}
        os.makedirs(browser_sessions_path, exist_ok=True)
        logger.debug(
            "DockerBrowserManager initialized at '%s' (domain: %s, browser: %s, linux: %s, windows: %s, macos: %s, project: %s, home: %s)",
            browser_sessions_path,
            self.traefik_domain,
            self.image,
            self.linux_image,
            self.windows_image,
            self.macos_image,
            self.project_root_path or "-",
            self.home_path,
        )

    # -------------------------------------------------------------------------
    # Docker network (resolved against the daemon of THIS host)
    # -------------------------------------------------------------------------

    @property
    def network(self) -> str:
        """Docker network the session containers join, resolved on this host."""
        return self.resolve_network()

    def _listed_networks(self) -> List[str]:
        """Names of the Docker networks the daemon knows (``[]`` when unknown)."""
        try:
            result = subprocess.run(
                ["docker", "network", "ls", "--format", "{{.Name}}"],
                capture_output=True,
                text=True,
                timeout=15,
            )
        except Exception as ex:  # pragma: no cover - docker client missing
            logger.debug("Could not list the Docker networks: %s", ex)
            return []
        if result.returncode != 0:
            logger.debug("docker network ls failed: %s", (result.stderr or "").strip())
            return []
        return [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]

    def _own_networks(self) -> List[str]:
        """
        Networks of the container running this API.

        Joining one of them is what makes a session reachable by name over CDP
        or VNC, which is the only property that matters here.  Empty when the
        API does not run in a container (host install, tests).
        """
        try:
            result = subprocess.run(
                ["docker", "inspect", socket.gethostname(),
                 "--format", "{{json .NetworkSettings.Networks}}"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode != 0:
                return []
            networks = json.loads((result.stdout or "").strip() or "{}")
        except Exception as ex:
            logger.debug("Could not inspect the networks of this API container: %s", ex)
            return []
        ignored = {"host", "none", "bridge"}
        return [name for name in (networks or {}) if name not in ignored]

    # -------------------------------------------------------------------------
    # Bind-mount paths (the daemon does not necessarily see our filesystem)
    # -------------------------------------------------------------------------

    def _own_bind_mounts(self) -> List[Tuple[str, str]]:
        """
        Return ``(container_path, daemon_path)`` for this API container's binds.

        Docker resolves a ``-v <source>:<target>`` source in the **daemon's**
        filesystem.  In a DIND deployment the daemon lives in the wrapper while
        the API runs in the nested container, so a path that exists here
        (``/home/codx-junior-projects``) does not exist there
        (``/data/projects``).  Docker then creates an empty directory and the
        coworking container gets no profile, no CDP proxy and no project: the
        session starts but is unusable.

        The daemon itself tells us the mapping: inspect this container.  When
        the API does not run in a container (host install, tests) there is
        nothing to translate and the list is empty.

        Returns:
            Pairs sorted by container path length (longest first), so a nested
            mount wins over its parent.
        """
        if self._path_map_override:
            return self._path_map_override
        if self._path_map_cache is not None:
            return self._path_map_cache
        try:
            result = subprocess.run(
                ["docker", "inspect", socket.gethostname(),
                 "--format", "{{json .Mounts}}"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode != 0:
                # Host install (no container): nothing to translate. Do not
                # cache, so a transient daemon error is retried next time.
                return []
            mounts = json.loads((result.stdout or "").strip() or "[]")
        except Exception as ex:
            logger.debug("Could not inspect the mounts of this API container: %s", ex)
            return []
        pairs: List[Tuple[str, str]] = []
        for mount in mounts or []:
            if str(mount.get("Type") or "").lower() != "bind":
                continue
            destination = (mount.get("Destination") or "").strip().rstrip("/")
            source = (mount.get("Source") or "").strip().rstrip("/")
            if destination and source:
                pairs.append((destination, source))
        pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
        self._path_map_cache = pairs
        if pairs:
            logger.debug(
                "Docker daemon paths resolved from this container's mounts: %s",
                ", ".join(f"{destination} -> {source}" for destination, source in pairs),
            )
        return pairs

    def daemon_path(self, path: str) -> str:
        """
        Translate a path this process sees into the Docker daemon's path.

        A path outside every bind mount is returned unchanged (identity
        install, host daemon, or a path already in daemon coordinates).

        Args:
            path: Absolute path as seen from the API process.

        Returns:
            The same path as the daemon sees it for a bind mount source.
        """
        value = str(path or "")
        if not value:
            return value
        for container_path, daemon_path in self._own_bind_mounts():
            if value == container_path:
                return daemon_path
            if container_path != "/" and value.startswith(container_path + "/"):
                suffix = value[len(container_path):]
                return (daemon_path.rstrip("/") + suffix) or "/"
        return value

    def _translate_bind_sources(self, cmd: List[str]) -> List[str]:
        """
        Rewrite every ``-v`` source of a ``docker run`` command for the daemon.

        Only the sources are touched: container destinations, labels and
        arguments stay exactly as built, so the container sees the paths the
        session records (``/config``, ``/cdp_proxy.py``, ``/home/<project>``).

        Args:
            cmd: Fully built ``docker run`` argv.

        Returns:
            A copy with each bind source translated by :meth:`daemon_path`.
        """
        translated = list(cmd)
        for index, arg in enumerate(translated):
            if arg in ("-v", "--volume") and index + 1 < len(translated):
                spec = translated[index + 1]
                source, separator, rest = spec.partition(":")
                if not separator:
                    continue
                mapped = self.daemon_path(source)
                if mapped != source:
                    translated[index + 1] = f"{mapped}:{rest}"
            elif arg.startswith("--volume="):
                spec = arg[len("--volume="):]
                source, separator, rest = spec.partition(":")
                if separator and self.daemon_path(source) != source:
                    translated[index] = f"--volume={self.daemon_path(source)}:{rest}"
        return translated

    def resolve_network(self, refresh: bool = False) -> str:
        """
        Return the Docker network to join on this machine.

        ``CODX_BROWSER_NETWORK`` always wins: it is the operator's decision.
        Otherwise the network is discovered, because a hard-coded name is wrong
        as soon as the deployment changes (compose project renamed, project
        moved to another host, dev stack):

        1. a network this API container is attached to — reachability is what
           the endpoints need — ``*internal*`` first, then the ``codx-*`` ones;
        2. :data:`DEFAULT_DOCKER_NETWORK`, when this host really has it;
        3. any ``codx-*`` network of the deployment;
        4. ``bridge`` as the last resort.

        Args:
            refresh: Forget the cached network and resolve it again.

        Returns:
            Name of an existing Docker network, ready for ``docker run``.
        """
        if not refresh and self._resolved_network:
            return self._resolved_network
        if self._network_override:
            resolved = self._network_override
        else:
            available = self._listed_networks()
            own = sorted(
                self._own_networks(),
                key=lambda name: (0 if "internal" in name else 1, name),
            )
            if own:
                resolved = own[0]
            elif DEFAULT_DOCKER_NETWORK in available:
                resolved = DEFAULT_DOCKER_NETWORK
            else:
                codx = sorted(name for name in available if name.startswith("codx-"))
                resolved = codx[0] if codx else "bridge"
        if self._resolved_network and self._resolved_network != resolved:
            logger.warning(
                "Docker network changed from '%s' to '%s'", self._resolved_network, resolved
            )
        elif not self._resolved_network and resolved != DEFAULT_DOCKER_NETWORK:
            logger.info(
                "Sessions join the Docker network '%s' of this deployment (default was '%s')",
                resolved,
                DEFAULT_DOCKER_NETWORK,
            )
        self._resolved_network = resolved
        return resolved

    @staticmethod
    def _with_network(cmd: List[str], network: str) -> List[str]:
        """Return *cmd* with its ``--network`` value replaced by *network*."""
        patched = list(cmd)
        if "--network" in patched:
            patched[patched.index("--network") + 1] = network
        return patched

    @staticmethod
    def _is_missing_network(output: str) -> bool:
        """True when a ``docker run`` failed because the network is not there."""
        text = (output or "").lower()
        return "network" in text and "not found" in text

    def describe_error(self, ex: BaseException) -> str:
        """
        Human (and UI) facing detail of a failed container start.

        The daemon message is kept verbatim — the settings screen shows it —
        and a remediation hint is appended when the cause is known. Long
        outputs are truncated, because the record travels to the browser.

        Args:
            ex: Exception raised while starting the container.

        Returns:
            Error detail suitable for ``session.error``.
        """
        if isinstance(ex, subprocess.TimeoutExpired):
            return self._timeout_detail(ex)[:4000]
        detail = str(ex).strip() or ex.__class__.__name__
        if self._is_missing_network(detail):
            network = self.network
            detail += (
                f"\nDocker network '{network}' does not exist on this host."
                f" Create it (docker network create {network}) or set"
                f" CODX_BROWSER_NETWORK to the network of this deployment."
            )
        return detail[:4000]

    def _report_progress(
        self, session: BrowserSession, message: str, persist: bool = True
    ) -> None:
        """
        Record what the machine is doing right now, for the session card.

        A container start spends most of its time on a phase the user cannot
        see (image pull, ``docker run``, boot, readiness polling). The line is
        written to the session record as well, so a client polling the record
        explains the wait even when the status did not change yet.

        Args:
            session: Session being started / stopped.
            message: Human-readable phase (``'Waiting for the machine…'``).
            persist: Write the record so a polling client sees the phase at
                once. Never raises: a status line must not break a lifecycle.
        """
        session.status_message = message
        logger.info(
            "%s session %s: %s",
            (session.kind or "computer").title(),
            (session.id or "?")[:8],
            message,
        )
        if not persist:
            return
        # The persister belongs to the owner (BrowserManager): this manager is a
        # standalone container driver, so a session-backed sink is injected.
        sink = getattr(self, "progress_sink", None)
        if sink is None:
            return
        try:
            sink(session)
        except Exception as ex:  # pragma: no cover - disk trouble only
            logger.debug(
                "Could not persist the progress of session %s: %s",
                (session.id or "?")[:8],
                ex,
            )

    def _preparing_message(self, session: BrowserSession) -> str:
        """
        Pick the "still preparing" line that matches the session transport.

        Only a web IDE is promoted automatically once it answers (see
        :meth:`refresh_web_app_readiness`), so telling its owner to retry the
        start is wrong: the card leaves the preparing state on its own one poll
        later.  A desktop or a VM has no HTTP probe, so there the retry
        instruction is the truth.
        """
        if session.kind == "linux" and session.live_view == "web":
            return WEB_IDE_PREPARING_MESSAGE
        return MACHINE_PREPARING_MESSAGE

    def image_for(self, session: BrowserSession) -> str:
        """Return the Docker image that runs *session*."""
        if session.image:
            return session.image
        return {
            "browser": self.image,
            "linux": self.linux_image,
            "windows": self.windows_image,
            "macos": self.macos_image,
        }.get(session.kind, self.image)

    @property
    def sessions_dir(self) -> str:
        """Legacy alias used by callers that still say ``browser_sessions_path``."""
        return self.browser_sessions_path

    # -------------------------------------------------------------------------
    # Project folder sharing
    # -------------------------------------------------------------------------

    @property
    def home_path(self) -> str:
        """Container folder holding the project tree (``/home/<project_name>``)."""
        return f"{self.home_root.rstrip('/')}/{self.project_name}"

    def can_share_project(self) -> bool:
        """Return True when a project folder is known and sharing is enabled."""
        return bool(
            self.share_project_enabled
            and self.project_root_path
            and os.path.isdir(self.project_root_path)
        )

    def configure_share(
        self,
        session: BrowserSession,
        share_project: Optional[bool] = None,
        share_folders: Optional[List[Any]] = None,
        readonly: Optional[bool] = None,
        downloads_folder: Optional[str] = None,
        downloads_mount: Optional[str] = None,
    ) -> BrowserSession:
        """
        Attach the folder mapping (and the downloads folder) to a session.

        Every selected project folder is bind mounted under
        ``/home/<project_name>``; the mapping is stored on the session and
        consumed by :meth:`_build_run_command` when the container is created.

        Args:
            session: Session being created or started.
            share_project: Mount the project root at ``/home/<project_name>``.
                ``None`` mounts it only when no specific folder was listed.
            share_folders: Folders to mount. Each entry is either a project
                relative path (``"docs"``, ``"docs/api"``) or a dict with
                ``folder``/``name``/``mount_path``/``readonly``.
            readonly: Mount the listed folders read-only (``None`` keeps the
                manager setting; a per-folder ``readonly`` wins).
            downloads_folder: Project-relative folder receiving the downloads
                (default ``.codx/browser_downloads/<session_id>``).
            downloads_mount: Container path forcing a dedicated downloads mount.
                ``None`` reuses the shared folder that already contains it.

        Returns:
            The session with ``shared_folders``/``downloads_*`` filled in.

        Raises:
            RuntimeError: When sharing is explicitly requested but the project
                folder is unknown or ``CODX_BROWSER_SHARE_PROJECT`` is disabled.
            ValueError: When a folder is missing, outside the project, or the
                mapping exceeds :data:`MAX_SHARED_FOLDERS`.
        """
        specs = [spec for spec in (share_folders or []) if spec]
        if session.kind in ("windows", "macos"):
            return self._configure_vm_share(
                session,
                share_project=share_project,
                share_folders=specs,
                readonly=readonly,
                downloads_folder=downloads_folder,
                downloads_mount=downloads_mount,
            )
        if share_project is True and not self.can_share_project():
            raise RuntimeError(
                "Cannot share project folders with the browser session: "
                "the project path is unknown or CODX_BROWSER_SHARE_PROJECT is disabled"
            )
        if len(specs) > MAX_SHARED_FOLDERS:
            raise ValueError(
                f"At most {MAX_SHARED_FOLDERS} folders can be mounted in one session"
            )

        if share_project is None:
            # Default: the whole project, unless the caller picked folders
            share_root = self.can_share_project() and not specs
        else:
            share_root = bool(share_project)

        shares: List[SharedFolder] = []
        if self.can_share_project():
            if share_root:
                shares.append(self._build_share("", readonly=readonly))
            for spec in specs:
                share = self._build_share_from_spec(spec, readonly=readonly)
                # A mounted parent already exposes the same files
                if any(existing.contains(share.host_path) for existing in shares):
                    continue
                if any(existing.mount_path == share.mount_path for existing in shares):
                    continue
                shares.append(share)

        session.project_name = self.project_name
        session.home_path = self.home_path
        session.shared_folders = shares
        # "No project access" means the browser must not write into the
        # project either: keep the downloads in the session folder.  An explicit
        # downloads folder still wins (the caller asked for that mapping).
        use_project = None
        if share_project is False and not specs and not downloads_folder:
            use_project = False
        self._configure_downloads(
            session,
            downloads_folder=downloads_folder,
            downloads_mount=downloads_mount,
            use_project=use_project,
        )
        logger.info(
            "Session %s mounts %d folder(s) under %s: %s; downloads: %s -> %s",
            str(session.id)[:8],
            len(shares),
            self.home_path,
            ", ".join(f"{share.host_path}->{share.mount_path}" for share in shares) or "-",
            session.downloads_path or "-",
            session.downloads_mount or "-",
        )
        return session

    def _build_share_from_spec(self, spec: Any, readonly: Optional[bool] = None) -> SharedFolder:
        """
        Build a :class:`SharedFolder` from a string or a dict/model spec.

        Accepted shapes: ``"docs"``, ``{"folder": "docs", "name": "Docs",
        "mount_path": "/work/docs", "readonly": True}``.
        """
        data = spec.model_dump() if hasattr(spec, "model_dump") else spec
        if isinstance(data, dict):
            folder = data.get("folder") or data.get("path") or ""
            name = data.get("name")
            mount_path = data.get("mount_path") or data.get("mount")
            share_readonly = data.get("readonly")
        else:
            folder, name, mount_path, share_readonly = str(data), None, None, None
        return self._build_share(
            folder=folder,
            name=name,
            mount_path=mount_path,
            readonly=readonly if share_readonly is None else bool(share_readonly),
        )

    def _build_share(
        self,
        folder: str = "",
        name: Optional[str] = None,
        mount_path: Optional[str] = None,
        readonly: Optional[bool] = None,
    ) -> SharedFolder:
        """
        Resolve and validate one folder of the project.

        Args:
            folder: Project-relative folder (``""`` for the project root).
            name: Optional label (defaults to the folder name).
            mount_path: Container path override (default
                ``/home/<project_name>/<folder>``).
            readonly: Read-only mount (``None`` keeps the manager setting).

        Raises:
            ValueError: When the folder is outside the project or missing.
        """
        if not self.can_share_project():
            raise RuntimeError("The project folder is not available for sharing")

        base = os.path.abspath(self.project_root_path)
        parts = [
            part for part in (folder or "").strip().replace("\\", "/").split("/")
            if part not in ("", ".")
        ]
        if any(part == ".." for part in parts):
            raise ValueError(f"share folder '{folder}' is outside the project")
        relative = "/".join(parts)
        host_path = os.path.abspath(os.path.join(base, relative)) if relative else base
        if host_path != base and not host_path.startswith(base + os.sep):
            raise ValueError(f"share folder '{folder}' is outside the project")
        if not os.path.isdir(host_path):
            raise ValueError(f"share folder '{folder}' does not exist in the project")

        target = (
            _container_path(mount_path, "mount_path")
            if mount_path
            else (self.home_path if not relative else f"{self.home_path}/{relative}")
        )
        return SharedFolder(
            name=(name or "").strip() or (relative or self.project_name),
            folder=relative,
            host_path=host_path,
            mount_path=target,
            readonly=self.project_readonly if readonly is None else bool(readonly),
        )

    def _configure_downloads(
        self,
        session: BrowserSession,
        downloads_folder: Optional[str] = None,
        downloads_mount: Optional[str] = None,
        use_project: Optional[bool] = None,
    ) -> None:
        """
        Decide where the browser downloads are written.

        The downloads folder is a project folder: when it lives inside one of the
        mounted folders it is reachable without an extra bind, otherwise it gets
        its own mount (``/downloads`` unless ``downloads_mount`` is given).

        Raises:
            ValueError: When ``downloads_folder`` is outside the project.
        """
        can_use_project = self.can_share_project() if use_project is not False else False
        base = os.path.abspath(self.project_root_path) if can_use_project else None
        folder = (downloads_folder or "").strip().replace("\\", "/").strip("/")
        # The user picked this folder explicitly (a default is derived below).
        requested = bool(folder)

        if base:
            folder = folder or f"{DEFAULT_DOWNLOADS_FOLDER}/{session.id}"
            host_path = os.path.abspath(os.path.join(base, folder))
            if host_path != base and not host_path.startswith(base + os.sep):
                raise ValueError(
                    f"downloads folder '{downloads_folder}' is outside the project"
                )
            relative = os.path.relpath(host_path, base).replace(os.sep, "/")
            parts = [part for part in relative.split("/") if part not in ("", ".")]
            if any(part == ".." for part in parts):
                raise ValueError(
                    f"downloads folder '{downloads_folder}' is outside the project"
                )
            relative = "/".join(parts)
        else:
            host_path = os.path.join(self._get_session_folder(session.id), "downloads")
            relative = None

        os.makedirs(host_path, exist_ok=True)
        session.downloads_path = host_path
        session.downloads_folder = relative

        if downloads_mount:
            session.downloads_mount = _container_path(downloads_mount, "downloads mount")
            session.downloads_own_mount = True
            return

        covering = session.covering_share(host_path, writable_only=True)
        if covering:
            inside = os.path.relpath(host_path, covering.host_path).replace(os.sep, "/")
            session.downloads_mount = covering.container_path(
                "" if inside == "." else inside
            )
            session.downloads_own_mount = False
        elif requested and relative is not None:
            # The selected folder is a project folder that none of the shares
            # already exposes (selective mounts).  Mount it at its project path
            # instead of the generic ``/downloads``, so the folder the user
            # picked keeps the same location inside the machine as in the
            # project (``/home/<project_name>/<folder>``).
            session.downloads_mount = (
                self.home_path if not relative else f"{self.home_path}/{relative}"
            )
            session.downloads_own_mount = True
        else:
            session.downloads_mount = DEFAULT_DOWNLOADS_MOUNT
            session.downloads_own_mount = True

    def _build_share_mounts(self, session: BrowserSession) -> List[str]:
        """
        Build the ``-v`` values mapping the project folders and the downloads.

        Folders are mounted with their own read-only flag; the downloads folder
        is always writable (that is where the user and the AI save what they
        download) and only gets a bind when it is not already inside a mount.
        """
        mounts: List[str] = []
        for share in session.shared_folders:
            os.makedirs(share.host_path, exist_ok=True)
            suffix = ":ro" if share.readonly else ""
            mounts.append(f"{share.host_path}:{share.mount_path}{suffix}")
        if session.downloads_path and session.downloads_mount and session.downloads_own_mount:
            os.makedirs(session.downloads_path, exist_ok=True)
            mounts.append(f"{session.downloads_path}:{session.downloads_mount}")
        return mounts

    def _configure_vm_share(
        self,
        session: BrowserSession,
        share_project: Optional[bool] = None,
        share_folders: Optional[List[Any]] = None,
        readonly: Optional[bool] = None,
        downloads_folder: Optional[str] = None,
        downloads_mount: Optional[str] = None,
    ) -> BrowserSession:
        """
        Map the project into a Windows/macOS VM.

        dockurr images expose exactly one host folder inside the guest
        (``/shared``, seen as ``Z:\\`` on Windows).  Multi-folder layouts cannot
        be guaranteed through the 9p share, so the VM mounts the project root
        (or, when the caller disabled project access, the session downloads
        folder) and the AI tells the model the guest path via
        ``guest_share_path``.
        """
        use_project = self.can_share_project() and (share_project is not False)
        if use_project:
            host_path = os.path.abspath(self.project_root_path)
            label = self.project_name
            readonly_value = self.project_readonly if readonly is None else bool(readonly)
        else:
            host_path = os.path.join(self._get_session_folder(session.id), "shared")
            label = "Shared"
            readonly_value = False
        os.makedirs(host_path, exist_ok=True)

        session.project_name = self.project_name
        session.home_path = "/shared"
        session.shared_folders = [
            SharedFolder(
                name=label,
                folder="" if use_project else None,
                host_path=host_path,
                mount_path="/shared",
                readonly=readonly_value,
            )
        ]

        folder = (downloads_folder or "").strip().strip("/")
        if use_project and folder:
            # Caller explicitly chose a project folder for the VM files.
            target = os.path.abspath(os.path.join(host_path, folder))
            if target != host_path and not target.startswith(host_path + os.sep):
                raise ValueError(f"downloads folder '{folder}' is outside the project")
        elif use_project:
            folder = f"{DEFAULT_COMPUTER_DOWNLOADS_FOLDER}/{session.id}"
            target = os.path.abspath(os.path.join(host_path, folder))
        else:
            target = host_path
        os.makedirs(target, exist_ok=True)

        relative = os.path.relpath(target, host_path).replace(os.sep, "/")
        session.downloads_path = target
        session.downloads_folder = None if relative == "." else relative
        inside = "" if relative == "." else f"/{relative}"
        session.downloads_mount = f"/shared{inside}"
        # The VM has exactly one host folder (/shared); the downloads folder
        # lives inside it, so it must not be mounted a second time.
        session.downloads_own_mount = False
        if session.kind == "windows":
            windows_inside = "" if not inside else inside.replace("/", "\\")
            session.guest_share_path = "Z:\\" + windows_inside.lstrip("\\")
        else:
            session.guest_share_path = session.downloads_mount
        logger.info(
            "VM session %s shares %s at /shared (guest: %s); downloads: %s",
            str(session.id)[:8],
            host_path,
            session.guest_share_path,
            session.downloads_mount,
        )
        return session

    # -------------------------------------------------------------------------
    # Container lifecycle
    # -------------------------------------------------------------------------

    def start_container(self, session: BrowserSession) -> BrowserSession:
        """
        Start the container backing *session* and resolve its endpoints.

        The container flavour depends on ``session.kind``:

        - ``browser``: LinuxServer Chromium + CDP proxy + Selkies live view;
        - ``linux``: LinuxServer webtop desktop + Selkies live view;
        - ``windows`` / ``macos``: dockurr QEMU VM + VNC (AI) and noVNC (human,
          proxied by the API WebSocket bridge).

        Args:
            session: BrowserSession with ``id`` set.

        Returns:
            Updated BrowserSession with container id and connection endpoints.

        Raises:
            RuntimeError: If the container cannot be started or does not become
                ready within the kind-specific timeout.
        """
        is_browser = session.kind == "browser"
        if is_browser:
            profile_path = self._profile_path(session.id)
            container_name = f"{CONTAINER_PREFIX}{session.id[:8]}"
            router_name = f"codx-browser-{session.id[:8]}"
        else:
            profile_path = (
                self._vm_storage_path(session.id)
                if session.kind in ("windows", "macos")
                else self._desktop_profile_path(session.id)
            )
            container_name = f"{CONTAINER_DESKTOP_PREFIX}{session.id[:8]}"
            router_name = f"codx-computer-{session.id[:8]}"
        # The session folder holds the record and every bind source the daemon
        # mounts (``/config``, the agent script): create it here, as this
        # process, so it is never left owned by the daemon (a root-owned folder
        # cannot be written by the API and the session would lose its record).
        self._ensure_session_folder(session.id)
        os.makedirs(profile_path, exist_ok=True)
        self._ensure_owned(profile_path)
        if session.kind in ("browser", "linux"):
            # The profile (and the download Preferences written by this root
            # process) belong to the container user: Chromium cannot start
            # with a root-owned profile and exits before exposing CDP.
            self._ensure_session_writable(session, profile_path)

        if not session.shared_folders and not session.downloads_path:
            # Session built by hand (or created before folder sharing): never
            # enable sharing implicitly, only provide a downloads folder.
            self.configure_share(session, share_project=False)

        path_prefix = self._path_prefix(session.id, session.kind)
        if not getattr(session, "library_item_id", None):
            # Saved computers carry a committed image plus its resolved
            # provider/live-view profile; resolving the image name again would
            # canonicalise it back to the upstream base image.
            self._apply_image_profile(session)
        image = self.image_for(session)
        # LinuxServer re-owns its whole /app on every start (``lsiown -R``),
        # which is the entire boot on this storage: 17 minutes for VSCodium.
        # A warmed derivative (ownership baked at build time, the recursive
        # chown replaced by a check) starts in seconds.  It never blocks: when
        # the derivative does not exist yet the original image is used and the
        # build runs in background (see codx.junior.computer.warm).
        warm_image = None
        uid, gid = self._runtime_user()
        try:
            from codx.junior.computer.warm import warm_image_for

            warm_image = warm_image_for(image, uid=uid, gid=gid)
        except Exception as ex:  # pragma: no cover - warming never blocks a start
            logger.warning("Cannot resolve the warmed image for %s: %s", image, ex)
        if warm_image and warm_image != image:
            logger.info("Using the warmed image %s for %s", warm_image, image)
            image = warm_image

        self._report_progress(
            session,
            f"Preparing the image {image} (the first pull may take minutes)…",
        )

        try:
            # Inside the try: a pull/inspect failure is a start failure and must
            # land in ``session.error`` (the caller clears the phase message).
            self._ensure_image(image)
            self._report_progress(session, "Creating the container…")
            self._remove_same_named_container(container_name)
            cmd = self._build_run_command(
                session=session,
                container_name=container_name,
                profile_path=profile_path,
                path_prefix=path_prefix,
                router_name=router_name,
            )
            # The daemon resolves bind sources in its own filesystem (DIND,
            # remote daemon): translate them or it silently mounts empty
            # directories and the machine has no profile/proxy/project.
            cmd = self._translate_bind_sources(cmd)
            logger.info(
                "Starting %s container: %s (image: %s, network: %s, path: %s)",
                session.kind,
                container_name,
                image,
                self.network,
                path_prefix,
            )
            result = self._run_container(cmd, session, container_name)
            if result.returncode != 0 and self._is_missing_network(
                result.stderr or result.stdout
            ):
                # The network recorded for the session (or the default one) does
                # not exist on this host — typically a project migrated from
                # another machine. The daemon knows which network this
                # deployment uses, so re-resolve it and retry once.
                previous = self.network
                self.resolve_network(refresh=True)
                network = self.network
                if network != previous:
                    logger.warning(
                        "Docker network '%s' is missing on this host: retrying with '%s'",
                        previous,
                        network,
                    )
                    cmd = self._with_network(cmd, network)
                    result = self._run_container(cmd, session, container_name)
            if result.returncode != 0:
                raise RuntimeError(f"Docker run failed: {result.stderr.strip() or result.stdout.strip()}")

            container_id = (result.stdout or "").strip()
            if not container_id:
                raise RuntimeError("Docker run returned an empty container id")

            session.container_id = container_id
            session.container_name = container_name
            session.browser_profile_path = profile_path
            session.profile_path = profile_path
            session.image = image
            if is_browser:
                browser_profile = browser_image_profile(image)
                supports_cdp = browser_profile.supports_cdp if browser_profile else True
                session.engine = browser_profile.engine if browser_profile else "chromium"
                # A Firefox-based image has no CDP: the session is live-view
                # only and the AI must hand the page to the human.
                session.control = "cdp" if supports_cdp else "none"
                if not supports_cdp:
                    session.capabilities = [
                        capability for capability in (session.capabilities or [])
                        if capability not in ("browser", "mouse", "keyboard")
                    ] or ["screenshot", "files"]
            else:
                session.engine = "desktop"
                session.control = session.control or (
                    "docker" if session.kind == "linux" else "vnc"
                )
            session.traefik_domain = self.traefik_domain
            session.traefik_path_prefix = path_prefix
            if session.kind == "linux":
                session.display = self.display
                if (session.live_view or "selkies") in ("selkies", "kasmvnc", "web"):
                    session.vnc_url = self._build_vnc_url(session.id, path_prefix)
                    session.vnc_path = path_prefix
                    if session.live_view == "web":
                        # The embedded application *is* the live view: the AI
                        # keeps the project files and a shell, but there is no
                        # shared desktop to screenshot or click.
                        session.control = "none"
                        session.vnc_host = None
                        session.capabilities = ["files", "shell"]
                else:
                    # Unknown desktop image: no web live view; the UI falls
                    # back to screenshot polling.
                    session.vnc_url = None
                    session.vnc_path = None
            elif session.kind in ("windows", "macos"):
                # The AI reaches QEMU's raw VNC port over the Docker network;
                # the human uses the API's WebSocket VNC bridge (same screen).
                session.vnc_host = container_name
                session.vnc_port = self.vm_vnc_port
                session.vnc_url = None
                session.vnc_path = None
                session.vnc_public_port = self._published_vnc_port(container_id)
            else:
                session.vnc_url = self._build_vnc_url(session.id, path_prefix)
                session.vnc_path = path_prefix
            session.status = "running"
            session.error = None
            session.mark_active()

            self._report_progress(session, "Waiting for the machine to answer…")
            self._wait_until_ready(session, container_name)
            self._resolve_session_endpoints(session, container_name)
            session.current_url = session.current_url or None
            self._report_progress(session, "Machine ready")
            logger.info(
                "%s session %s ready (live view: %s, control: %s, debug: %s)",
                session.kind.title(),
                session.id[:8],
                session.vnc_url or f"ws-vnc:{session.vnc_host}:{session.vnc_port}",
                session.control,
                session.debug_url,
            )
            return session

        except Exception as ex:
            logger.exception("Failed to start %s container", session.kind)
            if session.container_id and isinstance(ex, TimeoutError):
                # The container exists and is still preparing itself: a web IDE
                # chowns its bundle on the first boot, a desktop image boots
                # X11.  Removing it would throw away minutes of work and the
                # next attempt would start from zero, so the machine could never
                # come up.  Keep it, say what it is doing and let the caller
                # decide: a web IDE is promoted automatically once it answers,
                # a desktop/VM keeps the manual retry instruction.
                session.status = "starting"
                session.error = self.describe_error(ex)
                self._report_progress(session, self._preparing_message(session))
                raise
            if session.container_id:
                # Don't leave a half-broken container behind
                self.stop_container(session, remove=True)
                session.container_id = None
            session.status = "error"
            session.error = self.describe_error(ex)
            self._report_progress(session, "Start failed")
            raise

    def stop_container(
        self,
        session: BrowserSession,
        remove: bool = True,
        fast: bool = True,
    ) -> None:
        """
        Stop a browser container, optionally removing it.

        Args:
            session: BrowserSession with ``container_id`` set.
            remove: When True (default) stop **and remove**. When False only
                stop, so :meth:`restart_container` can start it again.
            fast: Delete/stop without waiting for Chromium's graceful shutdown.
                Docker's default 10 s grace period blocks the request path (and
                used to block the whole API event loop).  ``docker rm -f`` is
                the right tool for a browser container: the profile is on disk,
                so killing Chromium loses nothing.
        """
        if not session:
            return
        if not session.container_id:
            logger.warning(
                "Cannot stop session %s: no container_id",
                session.id[:8] if session.id else "?",
            )
            session.status = "stopped"
            return

        try:
            logger.info(
                "Stopping container: %s (remove=%s)",
                str(session.container_id)[:12],
                remove,
            )
            if remove and fast:
                # One command, immediate SIGKILL, no 10 s grace period.
                subprocess.run(
                    ["docker", "rm", "-f", session.container_id],
                    capture_output=True,
                    timeout=20,
                )
            else:
                stop_cmd = ["docker", "stop"]
                if fast:
                    stop_cmd.extend(["-t", "2"])
                stop_cmd.append(session.container_id)
                subprocess.run(
                    stop_cmd,
                    capture_output=True,
                    timeout=15,
                )
                if remove:
                    subprocess.run(
                        ["docker", "rm", "-f", session.container_id],
                        capture_output=True,
                        timeout=20,
                    )
                session.container_id = None
                session.debug_url = None
            session.status = "stopped"
            session.error = None
            session.mark_active()
            self._report_progress(session, "Machine stopped")
            logger.info("Container stopped: %s", str(session.container_id)[:12] if session.container_id else "-")
        except Exception as ex:
            logger.exception("Error stopping container: %s", ex)
            session.status = "error"
            session.error = f"Stop failed: {ex}"

    def restart_container(self, session: BrowserSession) -> BrowserSession:
        """
        Restart a stopped session, recreating the container if needed.

        An existing (stopped) container is started again, preserving the
        profile.  If the container was removed, a fresh container is created
        from the same session folder (the profile on disk is preserved).

        Args:
            session: BrowserSession to restart.

        Returns:
            Updated BrowserSession.

        Raises:
            RuntimeError: If restart fails.
        """
        if session.kind == "browser":
            profile_path = self._profile_path(session.id)
        elif session.kind == "linux":
            profile_path = self._desktop_profile_path(session.id)
        else:
            profile_path = ""
        if profile_path:
            # ``_prepare_downloads`` runs as root just before a restart: hand
            # the refreshed profile back to the container user.
            self._ensure_session_writable(session, profile_path)
        # A restart is a start, not a stop: stopping the container persists
        # ``stopped`` first, and leaving it there made the card say "stopped"
        # while the machine was already booting again.
        session.status = "starting"
        session.error = None
        if session.container_id and self._container_exists(session.container_id):
            if not self._container_has_label(session.container_id, DISCOVERY_LABEL):
                # Docker labels are immutable: a container created before the
                # routing label existed can never be published by Traefik, so a
                # plain ``docker start`` would leave the live-view URL answering
                # with the codx-junior SPA instead of the machine.
                logger.info(
                    "Container %s predates the Traefik discovery label; recreating",
                    str(session.container_id)[:12],
                )
                self.stop_container(session, remove=True)
                session.container_id = None
                session.debug_url = None
                session.status = "starting"
                session.error = None
                self._report_progress(
                    session, "Recreating the machine so its URL becomes routable…"
                )
                return self.start_container(session)
            try:
                logger.info("Restarting container: %s", str(session.container_id)[:12])
                self._report_progress(session, "Restarting the container…")
                result = subprocess.run(
                    ["docker", "start", session.container_id],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if result.returncode != 0:
                    raise RuntimeError(result.stderr.strip() or "docker start failed")
                container_name = session.container_name or session.container_id
                self._report_progress(session, "Waiting for the machine to answer…")
                self._wait_until_ready(session, container_name)
                self._resolve_session_endpoints(session, container_name)
                session.status = "running"
                session.error = None
                session.mark_active()
                self._report_progress(session, "Machine ready")
                return session
            except Exception as ex:
                logger.exception("Failed to restart existing container")
                session.error = self.describe_error(ex)
                if isinstance(ex, TimeoutError):
                    # Still booting: the container is running and only this
                    # call's readiness budget expired.  Keeping the container
                    # is what makes the next retry succeed.
                    session.status = "starting"
                    self._report_progress(session, self._preparing_message(session))
                    raise
                session.status = "error"
                raise

        logger.info("Container missing for session %s; recreating", session.id[:8])
        session.container_id = None
        session.debug_url = None
        return self.start_container(session)

    def remove_container(self, session: BrowserSession) -> None:
        """Stop and remove the container (alias of ``stop_container(remove=True)``)."""
        self.stop_container(session, remove=True)

    def get_container_logs(self, session: BrowserSession, tail: int = 50) -> str:
        """Return the last ``tail`` lines of the session container logs."""
        if not session or not session.container_id:
            return ""
        try:
            result = subprocess.run(
                ["docker", "logs", "--tail", str(max(1, int(tail))), session.container_id],
                capture_output=True,
                text=True,
                timeout=15,
            )
            return ((result.stdout or "") + (result.stderr or "")).strip()
        except Exception as ex:
            logger.warning("Could not read container logs: %s", ex)
            return ""

    # -------------------------------------------------------------------------
    # Utilities
    # -------------------------------------------------------------------------

    def _apply_image_profile(self, session: BrowserSession) -> None:
        """
        Resolve the desktop image transport into the session record.

        Older sessions (or sessions created directly through the manager) may
        not carry ``image_provider``/``live_view``; infer them from the image
        reference so a Kasmweb image is proxied as HTTPS+strip-prefix even when
        it was selected before the catalog existed.
        """
        if session.kind not in ("linux",) and not session.image:
            return
        try:
            from codx.junior.computer.images import resolve_image

            spec = resolve_image(
                session.image or os.environ.get("CODX_COMPUTER_LINUX_IMAGE"),
                provider=session.image_provider,
                kind=session.kind,
            )
            if session.kind != "linux":
                return
            session.image = spec.image
            session.image_provider = spec.provider
            session.live_view = spec.live_view
            session.live_port = spec.live_port
            session.live_scheme = spec.live_scheme
            session.strip_prefix = spec.strip_prefix
            session.viewer_user = spec.viewer_user
            if spec.live_view == "web":
                # code-server/VSCodium Web: the app is the live view.  The AI
                # keeps the project and a shell, but not a screen to click.
                session.control = "none"
                session.capabilities = ["files", "shell"]
            if spec.provider == "kasmweb":
                session.viewer_password = session.viewer_password or secrets.token_urlsafe(9)
                session.viewer_view_password = (
                    session.viewer_view_password or secrets.token_urlsafe(9)
                )
            if spec.provider == "kasmweb" and session.downloads_path:
                # Kasmweb runs as uid 1000; the API/project group is added to
                # the container, so group-write keeps the shared folder usable.
                try:
                    os.chmod(session.downloads_path, 0o775)
                except OSError:
                    pass
        except Exception as ex:
            logger.warning("Could not resolve image profile for %s: %s", str(session.id)[:8], ex)

    def _profile_path(self, session_id: str) -> str:
        """Return the persistent Chromium profile folder for a session."""
        return os.path.join(self._get_session_folder(session_id), "chromium_profile")

    def _desktop_profile_path(self, session_id: str) -> str:
        """Return the persistent Linux desktop home folder (mounted at /config)."""
        return os.path.join(self._get_session_folder(session_id), "desktop_profile")

    def _vm_storage_path(self, session_id: str) -> str:
        """Return the disk image folder of a Windows/macOS VM (mounted at /storage)."""
        return os.path.join(self._get_session_folder(session_id), "vm_storage")

    def _path_prefix(self, session_id: str, kind: str = "browser") -> str:
        """Return the public Traefik path prefix (with trailing slash)."""
        # Browsers keep the historic /browser/ path; desktops live under
        # /computer/ so bookmarks and proxy rules remain unambiguous.
        root = "/browser" if kind == "browser" else "/computer"
        return f"{root}/{session_id}/"

    def _build_vnc_url(self, session_id: str, path_prefix: Optional[str] = None) -> str:
        """Build the public live-view URL for the session."""
        base = _public_base_url()
        prefix = path_prefix or self._path_prefix(session_id)
        if base:
            return f"{base}{prefix}"
        return f"{_normalize_domain(self.traefik_domain)}{prefix}"

    def _published_vnc_port(self, container_id: str) -> Optional[int]:
        """Return the host port published for a VM's raw VNC endpoint."""
        if not self.publish_vnc or not container_id:
            return None
        try:
            result = subprocess.run(
                ["docker", "port", container_id, f"{self.vm_vnc_port}/tcp"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode != 0:
                return None
            line = (result.stdout or "").strip().splitlines()[-1]
            return int(line.rsplit(":", 1)[-1])
        except Exception as ex:
            logger.debug("Could not resolve published VNC port: %s", ex)
            return None

    # -------------------------------------------------------------------------
    # Advanced settings: image, CPU/RAM/disk/shm and extra environment
    # -------------------------------------------------------------------------

    def _extra_env_args(self, session: BrowserSession, reserved: set) -> List[str]:
        """
        Build ``-e KEY=VALUE`` arguments for the image's extra environment.

        Variables owned by codx-junior (routing, control channel, VM disk/OS)
        are skipped: letting them be overridden from the dialog would break the
        live view or point the AI at the wrong machine.
        """
        env = getattr(session, "extra_env", None) or {}
        if not env:
            return []
        reserved = {key.upper() for key in reserved}
        args: List[str] = []
        for key in sorted(env):
            if key.upper() in reserved:
                logger.warning(
                    "Ignoring advanced env '%s' for session %s: it is managed by codx-junior",
                    key,
                    str(session.id or "")[:8],
                )
                continue
            args.extend(["-e", f"{key}={env[key]}"])
        return args

    @staticmethod
    def _session_cpus(
        session: BrowserSession,
        env_name: str,
        default: int,
    ) -> int:
        """Return the configured vCPUs, falling back to the environment."""
        if session.cpu_cores:
            return int(session.cpu_cores)
        try:
            return int((os.environ.get(env_name) or "").strip() or default)
        except ValueError:
            logger.warning("Invalid %s value; using %s", env_name, default)
            return default

    @staticmethod
    def _session_size(
        session: BrowserSession,
        field: str,
        env_name: Any,
        default: str,
    ) -> str:
        """
        Return the configured size, falling back to env/default.

        ``env_name`` may be one name or a tuple of names checked in order, so a
        kind-specific variable (``CODX_COMPUTER_MACOS_DISK``) can win over the
        generic ``CODX_COMPUTER_VM_DISK``.
        """
        value = getattr(session, field, None)
        if value:
            return value
        names: Tuple[str, ...] = (env_name,) if isinstance(env_name, str) else tuple(env_name)
        fallback = default
        for name in names:
            candidate = (os.environ.get(name) or "").strip()
            if candidate:
                fallback = candidate
                break
        try:
            return normalize_size(fallback, field) or default
        except ValueError:
            logger.warning("Invalid %s value %r; using %s", "/".join(names), fallback, default)
            return default

    def _container_resource_args(
        self,
        session: BrowserSession,
        shm_default: str = "2gb",
    ) -> List[str]:
        """
        Docker host limits for browser/Linux containers.

        VMs are different: their RAM/CPU are guest settings handed to the image
        (``RAM_SIZE``/``CPU_CORES``), not Docker limits, because QEMU needs
        memory for its own overhead.
        """
        args: List[str] = []
        if session.cpu_cores:
            args.extend(["--cpus", str(int(session.cpu_cores))])
        if session.ram_size:
            args.extend(["--memory", session.ram_size])
        args.extend(["--shm-size", session.shm_size or shm_default])
        return args

    def _build_run_command(
        self,
        session: BrowserSession,
        container_name: str,
        profile_path: str,
        path_prefix: str,
        router_name: str,
    ) -> List[str]:
        """Build the ``docker run`` command for the session's kind."""
        if session.kind == "browser":
            return self._build_browser_run_command(
                session=session,
                container_name=container_name,
                profile_path=profile_path,
                path_prefix=path_prefix,
                router_name=router_name,
            )
        if session.kind == "linux":
            return self._build_linux_run_command(
                session=session,
                container_name=container_name,
                profile_path=profile_path,
                path_prefix=path_prefix,
                router_name=router_name,
            )
        if session.kind in ("windows", "macos"):
            return self._build_vm_run_command(
                session=session,
                container_name=container_name,
                profile_path=profile_path,
            )
        raise ValueError(f"Session kind '{session.kind}' does not run a container")

    def _build_browser_run_command(
        self,
        session: BrowserSession,
        container_name: str,
        profile_path: str,
        path_prefix: str,
        router_name: str,
    ) -> List[str]:
        """Build the ``docker run`` command for the selected browser image."""
        proxy_script = self._prepare_cdp_proxy(session.id)
        url = (session.current_url or os.environ.get("CODX_BROWSER_START_URL") or "about:blank").strip()
        width = int(session.desktop_width or 1920)
        height = int(session.desktop_height or 1080)
        profile = browser_image_profile(self.image_for(session))
        supports_cdp = profile.supports_cdp if profile else True
        cli_env = (profile.cli_env if profile else None) or "CHROME_CLI"

        if supports_cdp:
            # Chromium family: debug port + a shared page, driven by Playwright
            # and browser-use over CDP.
            browser_args = " ".join(
                arg for arg in [
                    "--remote-debugging-port=9222",
                    "--remote-allow-origins=*",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-session-crashed-bubble",
                    "--disable-restore-session-state",
                    # Keep the 100+ MB persistent profile for identity only: the
                    # HTTP/media caches are rewritten constantly and belong in
                    # the container's ephemeral /tmp.
                    "--disk-cache-dir=/tmp/codx-chromium-cache",
                    "--media-cache-dir=/tmp/codx-chromium-media",
                    "--disable-background-networking",
                    "--start-maximized",
                    f"--window-size={width},{height}",
                    url,
                ] if arg
            )
        else:
            # Firefox family: no CDP (live-view only). The CLI still receives
            # the start URL; no debug flags are passed.
            browser_args = url or ""

        cmd = [
            "docker",
            "run",
            "-d",
            "--name", container_name,
            "--network", self.network,
            "--label", f"{CONTAINER_LABEL}=true",
            "--label", f"{CONTAINER_PROJECT_LABEL}={self.project_id or ''}",
            "--label", f"{CONTAINER_SESSION_LABEL}={session.id}",
            *self._user_env_args(session),
            "-e", "TZ=Etc/UTC",
            "-e", f"SUBFOLDER={path_prefix}",
            "-e", f"TITLE={self._container_title(session)}",
            *(["-e", f"{cli_env}={browser_args}"] if cli_env and browser_args else []),
            *self._extra_env_args(session, RESERVED_BROWSER_ENV),
            "-v", f"{profile_path}:/config",
            "-v", f"{proxy_script}:/cdp_proxy.py:ro",
            *self._container_resource_args(session),
            "--security-opt", "seccomp=unconfined",
            "--entrypoint", "/bin/bash",
        ]

        # Project folders + downloads folder: files flow both ways (see
        # configure_share). They are separate binds so read-only shares still
        # allow downloads.
        for mount in self._build_share_mounts(session):
            cmd.extend(["-v", mount])

        for label in self._build_traefik_labels(
            router_name=router_name,
            session_id=session.id,
            path_prefix=path_prefix,
        ):
            cmd.extend(["-l", label])

        cmd.extend([
            self.image_for(session),
            "-c",
            "python3 /cdp_proxy.py >/tmp/cdp-proxy.log 2>&1 & exec /init",
        ])
        return cmd

    def _build_linux_run_command(
        self,
        session: BrowserSession,
        container_name: str,
        profile_path: str,
        path_prefix: str,
        router_name: str,
    ) -> List[str]:
        """Dispatch the Linux desktop command by image provider."""
        if session.live_view == "web":
            return self._build_web_app_run_command(
                session=session,
                container_name=container_name,
                profile_path=profile_path,
                path_prefix=path_prefix,
                router_name=router_name,
            )
        provider = (session.image_provider or "linuxserver").lower()
        if provider == "kasmweb":
            return self._build_kasm_run_command(
                session=session,
                container_name=container_name,
                profile_path=profile_path,
                path_prefix=path_prefix,
                router_name=router_name,
            )
        if provider == "custom":
            return self._build_generic_linux_run_command(
                session=session,
                container_name=container_name,
                profile_path=profile_path,
                path_prefix=path_prefix,
                router_name=router_name,
            )
        return self._build_webtop_run_command(
            session=session,
            container_name=container_name,
            profile_path=profile_path,
            path_prefix=path_prefix,
            router_name=router_name,
        )

    def _build_web_app_run_command(
        self,
        session: BrowserSession,
        container_name: str,
        profile_path: str,
        path_prefix: str,
        router_name: str,
    ) -> List[str]:
        """
        Build the container command for a web IDE (code-server, VSCodium Web).

        These images do not run Xvfb/Selkies: they serve their own HTTP UI.  The
        route stays ``/computer/<id>/`` so one Traefik rule pattern covers every
        desktop; the application is told that prefix (code-server through its
        config file, VSCodium through ``--server-base-path``) so its assets and
        websocket work without a second hostname.

        The AI agent is still mounted for ``run_command``; the session has no
        shared screen, so its capabilities are ``files`` and ``shell`` only.
        """
        agent_script = self._prepare_computer_agent(session.id)
        profile = web_app_image_profile(self.image_for(session))
        app = profile.app if profile else ""
        # The public prefix without the trailing slash (both apps build URLs
        # from it, and the route keeps the trailing slash for the iframe).
        base_path = path_prefix.rstrip("/") or "/"
        # A known web IDE declares its own prefix handling (code-server serves
        # relative URLs, VSCodium builds its assets from the prefix).  An image
        # the catalog does not know -- for example a static site or a Node app
        # built from a project folder -- serves at "/", so the session decides
        # and the default is to strip the public prefix.
        strip_prefix = (
            bool(profile.strip_prefix) if profile else bool(session.strip_prefix)
        )

        env_args = [
            *self._user_env_args(session),
            "-e", "TZ=Etc/UTC",
            "-e", f"TITLE={self._container_title(session)}",
        ]
        if app == "code-server":
            # LinuxServer's code-server entrypoint opens this folder by default.
            # Its HTML uses relative URLs, so Traefik strips the public prefix
            # and the app keeps serving at "/".  With no project share, keep
            # the persistent /config workspace instead of an unmounted path.
            workspace_path = (
                session.shared_folders[0].mount_path
                if session.shared_folders
                else "/config"
            )
            env_args.extend(["-e", f"DEFAULT_WORKSPACE={workspace_path}"])
        elif app == "vscodium-web" and profile and profile.base_path_flag:
            # The image appends CODE_ARGS to `codium-server`; it needs the
            # public prefix to build its workbench and websocket URLs.
            env_args.extend([
                "-e", f"CODE_ARGS={profile.base_path_flag}={base_path}",
            ])

        cmd = [
            "docker",
            "run",
            "-d",
            "--name", container_name,
            "--network", self.network,
            "--label", f"{CONTAINER_DESKTOP_LABEL}=true",
            "--label", f"{CONTAINER_PROJECT_LABEL}={self.project_id or ''}",
            "--label", f"{CONTAINER_SESSION_LABEL}={session.id}",
            *env_args,
            *self._extra_env_args(session, RESERVED_WEB_ENV),
            "-v", f"{profile_path}:/config",
            "-v", f"{agent_script}:/codx/computer_agent.py:ro",
            *self._container_resource_args(session),
            "--security-opt", "seccomp=unconfined",
        ]
        for mount in self._build_share_mounts(session):
            cmd.extend(["-v", mount])
        for label in self._build_traefik_labels(
            router_name=router_name,
            session_id=session.id,
            path_prefix=path_prefix,
            port=session.live_port or self.vnc_port,
            scheme=session.live_scheme or "http",
            strip_prefix=strip_prefix,
            drop_forwarded_port=True,
        ):
            cmd.extend(["-l", label])
        cmd.append(self.image_for(session))
        return cmd

    def _build_webtop_run_command(
        self,
        session: BrowserSession,
        container_name: str,
        profile_path: str,
        path_prefix: str,
        router_name: str,
    ) -> List[str]:
        """
        Build the container command for a LinuxServer webtop desktop.

        The image already runs Xvfb, the window manager and Selkies; the AI
        agent script is mounted read-only and executed through ``docker exec``
        (no port, no extra daemon).  The human uses the same Selkies view as the
        browser sessions.
        """
        agent_script = self._prepare_computer_agent(session.id)
        manual_size = not bool(session.desktop_auto_resize)
        # Selkies definition (docs.selkies.io/ settings): `enable_resize` makes
        # the display follow the browser; `manual_resolution` + width/height pin
        # it.  Setting only width/height also forces manual mode, which is why
        # the auto default must not send them at all.
        resolution_env = []
        if manual_size:
            resolution_env = [
                "-e", "SELKIES_MANUAL_RESOLUTION=true",
                "-e", f"SELKIES_MANUAL_WIDTH={session.desktop_width or 1920}",
                "-e", f"SELKIES_MANUAL_HEIGHT={session.desktop_height or 1080}",
            ]
        else:
            resolution_env = [
                "-e", "SELKIES_MANUAL_RESOLUTION=false",
                "-e", "SELKIES_ENABLE_RESIZE=true",
            ]
        cmd = [
            "docker",
            "run",
            "-d",
            "--name", container_name,
            "--network", self.network,
            "--label", f"{CONTAINER_DESKTOP_LABEL}=true",
            "--label", f"{CONTAINER_PROJECT_LABEL}={self.project_id or ''}",
            "--label", f"{CONTAINER_SESSION_LABEL}={session.id}",
            *self._user_env_args(session),
            "-e", "TZ=Etc/UTC",
            "-e", f"SUBFOLDER={path_prefix}",
            "-e", f"TITLE={self._container_title(session)}",
            "-e", f"DISPLAY={self.display}",
            "-e", "START_DOCKER=false",
            *resolution_env,
            *self._extra_env_args(session, RESERVED_LINUX_ENV),
            "-v", f"{profile_path}:/config",
            "-v", f"{agent_script}:/codx/computer_agent.py:ro",
            *self._container_resource_args(session),
            "--security-opt", "seccomp=unconfined",
        ]
        for mount in self._build_share_mounts(session):
            cmd.extend(["-v", mount])
        for label in self._build_traefik_labels(
            router_name=router_name,
            session_id=session.id,
            path_prefix=path_prefix,
        ):
            cmd.extend(["-l", label])
        cmd.append(self.image_for(session))
        return cmd

    def _build_kasm_run_command(
        self,
        session: BrowserSession,
        container_name: str,
        profile_path: str,
        path_prefix: str,
        router_name: str,
    ) -> List[str]:
        """
        Build the container command for a Kasmweb workspace image.

        Kasmweb images run KasmVNC (HTTPS on 6901) and contain a regular X11
        desktop (XFCE) but no xdotool.  The human watches the KasmVNC page; the
        AI is driven by the same mounted X11 agent through ``docker exec``
        (the agent falls back to libX11/libXtst + xwd).  The host gid is added
        so the container user can write to project folders owned by the API
        user's group.
        """
        agent_script = self._prepare_computer_agent(session.id)
        viewer_password = session.viewer_password or secrets.token_urlsafe(9)
        session.viewer_password = viewer_password
        # Observers get a separate password so KasmVNC itself refuses their
        # keyboard/mouse, not only the UI overlay.  The full password stays on
        # the session record and is handed out only to the control owner.
        view_password = session.viewer_view_password or secrets.token_urlsafe(9)
        session.viewer_view_password = view_password
        width = int(session.desktop_width or 1920)
        height = int(session.desktop_height or 1080)
        auto_resize = bool(session.desktop_auto_resize)
        uid, gid = self._container_user(session)
        cmd = [
            "docker",
            "run",
            "-d",
            "--name", container_name,
            "--network", self.network,
            "--label", f"{CONTAINER_DESKTOP_LABEL}=true",
            "--label", f"{CONTAINER_PROJECT_LABEL}={self.project_id or ''}",
            "--label", f"{CONTAINER_SESSION_LABEL}={session.id}",
            # Kasmweb images run as uid 1000.  Keep that uid (the image home
            # and X11 config are owned by it) but use the API/project group as
            # the primary group, so shared project folders are writable.
            "--user", f"{uid}:{gid}",
            "-e", "TZ=Etc/UTC",
            "-e", f"VNC_PW={viewer_password}",
            "-e", f"VNC_VIEW_ONLY_PW={view_password}",
            "-e", f"VNC_RESOLUTION={width}x{height}",
            # KasmVNC resizes the framebuffer to the client viewport by default;
            # `desktop.allow_resize=false` pins the configured size instead.
            # The env override only works when the server allows env settings,
            # so both variables are set.
            "-e", f"KVNC_DESKTOP_ALLOW_RESIZE={'true' if auto_resize else 'false'}",
            "-e", "KVNC_SERVER_ALLOW_ENVIRONMENT_VARIABLES_TO_OVERRIDE_CONFIG_SETTINGS=true",
            "-e", f"DISPLAY={self.display}",
            *self._extra_env_args(session, RESERVED_KASM_ENV),
            "-v", f"{agent_script}:/codx/computer_agent.py:ro",
            *self._container_resource_args(session, shm_default="512m"),
            "--security-opt", "seccomp=unconfined",
        ]
        for mount in self._build_share_mounts(session):
            cmd.extend(["-v", mount])
        for label in self._build_traefik_labels(
            router_name=router_name,
            session_id=session.id,
            path_prefix=path_prefix,
            port=6901,
            scheme="https",
            strip_prefix=True,
            insecure_skip_verify=True,
            basic_auth=f"kasm_user:{viewer_password}",
        ):
            cmd.extend(["-l", label])
        cmd.append(self.image_for(session))
        return cmd

    def _build_generic_linux_run_command(
        self,
        session: BrowserSession,
        container_name: str,
        profile_path: str,
        path_prefix: str,
        router_name: str,
    ) -> List[str]:
        """
        Start an arbitrary desktop image with the agent mounted.

        The catalog does not know its live-view transport, so the session uses
        screenshot polling in the UI; the AI still gets the X11 agent.  The
        image must provide an X11 display and python3 (or a shell).
        """
        agent_script = self._prepare_computer_agent(session.id)
        cmd = [
            "docker",
            "run",
            "-d",
            "--name", container_name,
            "--network", self.network,
            "--label", f"{CONTAINER_DESKTOP_LABEL}=true",
            "--label", f"{CONTAINER_PROJECT_LABEL}={self.project_id or ''}",
            "--label", f"{CONTAINER_SESSION_LABEL}={session.id}",
            "-e", f"DISPLAY={self.display}",
            "-e", "TZ=Etc/UTC",
            *self._extra_env_args(session, RESERVED_LINUX_ENV),
            "-v", f"{agent_script}:/codx/computer_agent.py:ro",
            *self._container_resource_args(session),
            "--security-opt", "seccomp=unconfined",
        ]
        for mount in self._build_share_mounts(session):
            cmd.extend(["-v", mount])
        cmd.append(self.image_for(session))
        return cmd

    def _build_vm_run_command(
        self,
        session: BrowserSession,
        container_name: str,
        profile_path: str,
    ) -> List[str]:
        """
        Build the command for a Windows/macOS QEMU VM (dockurr images).

        Requirements: KVM, ``/dev/net/tun`` and ``NET_ADMIN``.  The VM exposes
        raw VNC on 5900 (AI + optional external client) and noVNC on 8006
        (human, proxied by the API WebSocket bridge).  ``/shared`` is the single
        host folder the guest sees.
        """
        is_windows = session.kind == "windows"
        version = (session.os_version or ("11" if is_windows else "15")).strip()
        # macOS needs more room than Windows for the same workload (the
        # installer plus Xcode/Simulator); the generic VM variable still wins
        # when explicitly set.
        disk_env = (
            "CODX_COMPUTER_WINDOWS_DISK" if is_windows else "CODX_COMPUTER_MACOS_DISK",
            "CODX_COMPUTER_VM_DISK",
        )
        disk_default = "64G" if is_windows else "128G"
        cmd = [
            "docker",
            "run",
            "-d",
            "--name", container_name,
            "--network", self.network,
            "--label", f"{CONTAINER_DESKTOP_LABEL}=true",
            "--label", f"{CONTAINER_PROJECT_LABEL}={self.project_id or ''}",
            "--label", f"{CONTAINER_SESSION_LABEL}={session.id}",
            "--device", "/dev/kvm",
            "--device", "/dev/net/tun",
            "--cap-add", "NET_ADMIN",
            "--stop-timeout", "120",
            "-e", f"VERSION={version}",
            # Advanced settings from the session (dialog) win over the host
            # defaults.  RAM/CPU/DISK are guest settings consumed by dockurr;
            # they are not Docker limits, so QEMU keeps its own overhead.
            "-e", f"RAM_SIZE={self._session_size(session, 'ram_size', 'CODX_COMPUTER_VM_RAM', '8G')}",
            "-e", f"CPU_CORES={self._session_cpus(session, 'CODX_COMPUTER_VM_CPUS', 4)}",
            "-e", f"DISK_SIZE={self._session_size(session, 'disk_size', disk_env, disk_default)}",
            "-v", f"{profile_path}:/storage",
        ]
        if is_windows:
            cmd.extend([
                "-e", f"USERNAME={os.environ.get('CODX_COMPUTER_VM_USER', 'Docker')}",
                "-e", f"PASSWORD={os.environ.get('CODX_COMPUTER_VM_PASSWORD', 'admin')}",
            ])
        cmd.extend(self._extra_env_args(session, RESERVED_VM_ENV))
        for mount in self._build_share_mounts(session):
            cmd.extend(["-v", mount])
        if self.publish_vnc:
            cmd.extend([
                "-p", f"127.0.0.1::{self.vm_vnc_port}",
                "-p", f"127.0.0.1::{self.vm_web_port}",
            ])
        cmd.append(self.image_for(session))
        return cmd

    @staticmethod
    def _container_title(session: BrowserSession) -> str:
        """Sanitize the session name for the container's page title."""
        name = (session.name or f"Browser {session.id[:8]}").strip()
        return f"codx-junior · {name}"[:120]

    def _prepare_cdp_proxy(self, session_id: str) -> str:
        """
        Copy the bundled CDP proxy into the session folder and return its path.

        The session folder is already bind-mounted into the browser container,
        so placing the script there avoids assuming anything about where the
        API source tree lives on the Docker host.
        """
        source = Path(__file__).with_name("cdp_proxy.py")
        target = Path(self._get_session_folder(session_id)) / "cdp_proxy.py"
        static_source = Path(__file__).parents[4] / "browser" / "cdp_proxy.py"
        if not source.exists() and static_source.exists():
            source = static_source
        if not source.exists():
            raise RuntimeError(
                f"CDP proxy script not found (looked for {source}); "
                "the browser container cannot be started"
            )
        self._ensure_session_folder(session_id)
        self._heal_bind_source(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return str(target)
    def _prepare_computer_agent(self, session_id: str) -> str:
        """
        Copy the X11 desktop agent into the session folder and return its path.

        The agent is mounted read-only at ``/codx/computer_agent.py`` and run
        through ``docker exec`` for every AI action; nothing extra listens on
        the network inside the desktop container.
        """
        target = Path(self._get_session_folder(session_id)) / "computer_agent.py"
        candidates = [
            Path(__file__).resolve().parents[1] / "computer" / "agent" / "computer_agent.py",
            Path(__file__).resolve().parents[4] / "computer" / "agent" / "computer_agent.py",
            Path(__file__).resolve().parents[3] / "computer" / "agent" / "computer_agent.py",
        ]
        source = next((path for path in candidates if path.exists()), None)
        if source is None:
            raise RuntimeError(
                "Computer agent script not found (looked in: "
                + ", ".join(str(path) for path in candidates)
                + ")"
            )
        self._ensure_session_folder(session_id)
        self._heal_bind_source(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return str(target)

    def _timeout_detail(self, ex: "subprocess.TimeoutExpired") -> str:
        """Human readable detail for a docker client that exceeded its budget."""
        command = list(ex.cmd or [])
        verb = command[1] if len(command) > 1 else "docker"
        seconds = float(ex.timeout or 0)
        return (
            f"'docker {verb}' did not return within {seconds:.0f}s."
            f" The container was created but the daemon did not report it as"
            f" running. Retry the action, raise CODX_COMPUTER_RUN_TIMEOUT"
            f" (currently {self.run_timeout}s) on this host, or check"
            f" 'docker ps -a' for a container left behind by an earlier attempt."
        )

    def _run_container(
        self,
        cmd: List[str],
        session: BrowserSession,
        container_name: str,
    ) -> subprocess.CompletedProcess:
        """
        Run ``docker run -d`` and survive a host slower than the timeout.

        ``docker run`` is not atomic: the daemon creates the container and only
        then starts it. When the client is killed at the timeout the container
        stays in ``created`` state and the session never learns its id, so the
        start fails with no way back (the reported coworking error). A timed
        out run is therefore looked up by name and finished in place instead of
        being reported as a failure.

        Args:
            cmd: Full ``docker run`` command line.
            session: Session being started (used for the recovery bookkeeping).
            container_name: Name the command assigns to the container.

        Returns:
            A ``CompletedProcess`` whose stdout carries the container id, so the
            caller keeps a single success path.

        Raises:
            RuntimeError: When the created container can neither be started nor
                removed within the start budget.
        """
        try:
            return subprocess.run(
                cmd, capture_output=True, text=True, timeout=self.run_timeout
            )
        except subprocess.TimeoutExpired as ex:
            logger.warning(
                "'docker run' for %s exceeded %ss: recovering the container",
                container_name,
                self.run_timeout,
            )
            return self._recover_timed_out_run(ex, session, container_name)

    def _recover_timed_out_run(
        self,
        ex: "subprocess.TimeoutExpired",
        session: BrowserSession,
        container_name: str,
    ) -> subprocess.CompletedProcess:
        """Adopt (and start) the container a timed out ``docker run`` created."""
        container_id, state = self._container_state(container_name)
        if not container_id:
            raise RuntimeError(
                f"'docker run' did not return within {self.run_timeout}s and no"
                f" container '{container_name}' was created. The Docker daemon"
                f" is probably busy: retry the action or raise"
                f" CODX_COMPUTER_RUN_TIMEOUT (currently {self.run_timeout}s)."
            ) from ex

        if state != "running":
            logger.info(
                "Container %s is '%s' after the timeout: starting it",
                container_name,
                state or "unknown",
            )
            try:
                started = subprocess.run(
                    ["docker", "start", container_id],
                    capture_output=True,
                    text=True,
                    timeout=self.start_timeout,
                )
            except subprocess.TimeoutExpired as start_ex:
                self._remove_container(container_id)
                raise RuntimeError(
                    f"Container '{container_name}' was created but did not start"
                    f" within {self.start_timeout}s, so it has been removed."
                    f" Retry the action, or raise CODX_COMPUTER_RUN_TIMEOUT /"
                    f" CODX_COMPUTER_START_TIMEOUT on this host."
                ) from start_ex
            if started.returncode != 0:
                detail = (started.stderr or started.stdout or "").strip()
                self._remove_container(container_id)
                raise RuntimeError(
                    f"Container '{container_name}' was created but could not be"
                    f" started: {detail or 'unknown docker error'}"
                )

        logger.info(
            "Recovered timed out start of %s (container %s)",
            container_name,
            container_id[:12],
        )
        session.container_id = container_id
        return subprocess.CompletedProcess(
            list(ex.cmd or []), 0, container_id + "\n", ""
        )

    def _container_state(self, container_name: str):
        """Return ``(id, state)`` of that container, ``(None, "")`` when absent."""
        try:
            result = subprocess.run(
                [
                    "docker",
                    "ps",
                    "-a",
                    "--filter",
                    f"name=^/{container_name}$",
                    "--format",
                    "{{.ID}}|{{.State}}",
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            lines = [line for line in (result.stdout or "").splitlines() if line.strip()]
            if lines:
                container_id, _, state = lines[0].partition("|")
                return container_id.strip() or None, state.strip().lower()
        except Exception as ex:
            logger.debug("Could not inspect container %s: %s", container_name, ex)
        return None, ""

    @staticmethod
    def _remove_container(container_id: str) -> None:
        """Remove a container left behind by a failed start (best effort)."""
        try:
            subprocess.run(
                ["docker", "rm", "-f", container_id],
                capture_output=True,
                timeout=30,
            )
        except Exception as ex:
            logger.debug("Could not remove container %s: %s", container_id, ex)

    def _ensure_image(self, image: Optional[str] = None) -> None:
        """Pull the requested image when it is missing (best effort configurable)."""
        image = (image or self.image).strip()
        now = time.time()
        if self._image_ready.get(image) and now - self._image_checked_at.get(image, 0.0) < 300:
            return
        try:
            inspect = subprocess.run(
                ["docker", "image", "inspect", image],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if inspect.returncode == 0:
                self._image_ready[image] = True
                self._image_checked_at[image] = now
                return
        except Exception as ex:
            logger.debug("Could not inspect image %s: %s", image, ex)

        is_vm = image in (self.windows_image, self.macos_image)
        auto_pull = self.vm_auto_pull if is_vm else self.auto_pull
        if not auto_pull:
            raise RuntimeError(
                f"Docker image '{image}' is not available. Pull it with "
                f"'docker pull {image}' or enable image pulling "
                f"(CODX_BROWSER_AUTO_PULL / CODX_COMPUTER_VM_AUTO_PULL)."
            )

        logger.info("Pulling image '%s' (first use may take a while)", image)
        try:
            result = subprocess.run(
                ["docker", "pull", image],
                capture_output=True,
                text=True,
                timeout=1800,
            )
            if result.returncode != 0:
                raise RuntimeError(result.stderr.strip() or result.stdout.strip())
            self._image_ready[image] = True
            self._image_checked_at[image] = now
        except Exception as ex:
            raise RuntimeError(
                f"Could not pull Docker image '{image}': {ex}. "
                f"Pull it manually with 'docker pull {image}'."
            ) from ex

    def _remove_same_named_container(self, container_name: str) -> None:
        """Remove a stale container with the same name (e.g. after a crash)."""
        try:
            result = subprocess.run(
                ["docker", "ps", "-aq", "--filter", f"name=^/{container_name}$"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            ids = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
            for cid in ids:
                subprocess.run(["docker", "rm", "-f", cid], capture_output=True, timeout=20)
        except Exception as ex:
            logger.debug("Could not remove stale container %s: %s", container_name, ex)

    def _container_exists(self, container_id: str) -> bool:
        """Return True when the given container (id or name) still exists."""
        try:
            result = subprocess.run(
                ["docker", "inspect", "--format", "{{.Id}}", container_id],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.returncode == 0 and bool(result.stdout.strip())
        except Exception:
            return False

    def _container_has_label(self, container_id: str, label: str) -> bool:
        """Return True when the container carries ``key=value`` ``label``.

        Docker labels are immutable after creation, so a container started
        before a routing label existed can only be fixed by recreating it.  When
        the container or its labels cannot be read the answer is ``True``: a
        plain ``docker start`` stays the cheapest option unless the gap is
        proven.
        """
        key, _, expected = label.partition("=")
        try:
            result = subprocess.run(
                ["docker", "inspect", "--format", "{{json .Config.Labels}}", container_id],
                capture_output=True,
                text=True,
                timeout=10,
            )
            raw = (result.stdout or "").strip()
            if result.returncode != 0 or not raw:
                # Nothing readable: do not destroy a healthy container.
                return True
            labels = json.loads(raw)
        except Exception:
            return True
        if not isinstance(labels, dict):
            return True
        if key not in labels:
            return False
        return not expected or str(labels.get(key)) == expected

    def _get_session_folder(self, session_id: str) -> str:
        """Get the folder path for a session."""
        return os.path.join(self.browser_sessions_path, session_id)
    def _heal_bind_source(self, target: Path) -> None:
        """
        Turn a daemon-created placeholder back into a writable file path.

        When the daemon does not see a bind source it creates it **as a
        directory, owned by root**: ``docker run -v <file>:/x`` then mounts an
        empty directory over the file, the agent/proxy is unreachable and the
        session folder becomes unwritable for this process. The placeholder is
        removed (it is empty by construction) so the caller can write the file.

        Args:
            target: Host path of the bind source this process is about to write.

        Raises:
            RuntimeError: When the placeholder cannot be removed.
        """
        if not target.is_dir():
            return
        try:
            target.rmdir()
            logger.warning("Removed the directory placeholder at %s", target)
        except OSError as ex:
            raise RuntimeError(
                f"{target} is a directory (created by the Docker daemon as a "
                f"missing bind source) and cannot be removed: {ex}. Delete the "
                "machine and create it again."
            )

    def _ensure_session_folder(self, session_id: str) -> str:
        """
        Return the folder of *session*, writable by this process.

        A root-owned folder cannot hold the session record, which is what makes
        a machine visible in CoWorking. When the daemon (or another user) owns
        it, the folder is moved to ``.trash`` and recreated here: it only holds
        bind sources and the profile, and nothing is lost (the old tree stays in
        the trash for an operator to inspect).

        Args:
            session_id: Session whose folder is prepared.

        Returns:
            The session folder, owned and writable by this process.
        """
        folder = self._get_session_folder(session_id)
        os.makedirs(folder, exist_ok=True)
        if os.access(folder, os.W_OK | os.X_OK):
            return folder
        trash = os.path.join(self.browser_sessions_path, ".trash")
        os.makedirs(trash, exist_ok=True)
        aside = os.path.join(trash, f"{session_id}-{int(time.time())}")
        try:
            shutil.move(folder, aside)
        except OSError as ex:
            raise RuntimeError(
                f"The session folder {folder} is not writable by this process "
                f"and cannot be recreated: {ex}. Fix its ownership "
                f"(chown -R $(id -u):$(id -g) {folder}) and retry."
            )
        os.makedirs(folder, exist_ok=True)
        logger.warning(
            "Session folder %s was not writable: moved to %s and recreated",
            os.path.basename(folder), aside,
        )
        return folder


    def _build_traefik_labels(
        self,
        router_name: str,
        session_id: str,
        path_prefix: str,
        port: Optional[int] = None,
        scheme: str = "http",
        strip_prefix: bool = False,
        insecure_skip_verify: bool = False,
        basic_auth: Optional[str] = None,
        drop_forwarded_port: bool = False,
    ) -> List[str]:
        """
        Build Traefik Docker labels for the live-view route.

        LinuxServer/Selkies is started with ``SUBFOLDER=<path_prefix>``, so the
        path is **not** stripped.  KasmVNC serves its assets and websocket from
        the root, so its route strips ``/computer/<id>`` and talks HTTPS to the
        container (self-signed certificate, therefore skip verification).
        """
        host = urlparse(_normalize_domain(self.traefik_domain)).netloc or self.traefik_domain
        port = int(port or self.vnc_port)
        middlewares: List[str] = []
        if self.auth_middleware:
            middlewares.append(self.auth_middleware)
        labels = [
            # Without the discovery label the bundled Traefik (whose Docker
            # provider is constrained to Label(`codx.local`,`true`)) never
            # reads these labels, so the router does not exist and the app URL
            # falls through to codx-junior's own Host() router.
            *discovery_labels(),
            f"traefik.http.routers.{router_name}.rule=Host(`{host}`) && PathPrefix(`{path_prefix}`)",
            f"traefik.http.routers.{router_name}.service={router_name}-service",
            f"traefik.http.services.{router_name}-service.loadbalancer.server.port={port}",
            f"traefik.http.services.{router_name}-service.loadbalancer.server.scheme={scheme}",
            f"traefik.docker.network={self.network}",
            f"traefik.http.routers.{router_name}.priority=200",
        ]
        if strip_prefix:
            middleware_name = f"{router_name}-strip"
            labels.append(
                f"traefik.http.middlewares.{middleware_name}.stripprefix.prefixes="
                f"{path_prefix.rstrip('/')}"
            )
            middlewares.append(f"{middleware_name}@docker")
        if drop_forwarded_port:
            # Traefik appends its own listening port (80 on the `web` entry
            # point) to X-Forwarded-Port.  Web IDEs build their websocket URL
            # from X-Forwarded-Host + X-Forwarded-Port, so behind a TLS edge
            # that forwards plain HTTP they would dial wss://host:80 and fail
            # with code 1006.  Removing the header leaves the host untouched;
            # the browser then uses its real scheme/port (443 for HTTPS).
            middleware_name = f"{router_name}-forwarded"
            labels.append(
                f"traefik.http.middlewares.{middleware_name}.headers."
                "customrequestheaders.X-Forwarded-Port="
            )
            middlewares.append(f"{middleware_name}@docker")
        if basic_auth:
            # KasmVNC protects the page/websocket with HTTP Basic auth.  The
            # iframe is same-origin and cannot receive credentials from the
            # parent, so inject them upstream after the app forward-auth.
            middleware_name = f"{router_name}-viewer-auth"
            token = base64.b64encode(basic_auth.encode("utf-8")).decode("ascii")
            labels.append(
                f"traefik.http.middlewares.{middleware_name}.headers."
                f"customrequestheaders.Authorization=Basic {token}"
            )
            middlewares.append(f"{middleware_name}@docker")
        if middlewares:
            labels.append(
                f"traefik.http.routers.{router_name}.middlewares={','.join(middlewares)}"
            )
        if scheme == "https" and insecure_skip_verify:
            # The transport is defined by the Traefik HTTP provider (see
            # traefik/manager.py) because Docker labels cannot create a
            # ServersTransport in Traefik v3.
            labels.append(
                f"traefik.http.services.{router_name}-service.loadbalancer.serversTransport="
                "codx-insecure@http"
            )
        return labels

    def _wait_until_ready(self, session: BrowserSession, container_name: str) -> None:
        """Wait for the endpoint the AI needs, according to the session kind."""
        if session.kind == "browser":
            self._wait_for_container_ready(container_name, timeout=DOCKER_READY_TIMEOUT)
        elif session.kind == "linux":
            if session.live_view == "web":
                self._wait_for_web_ready(
                    session, container_name, timeout=self.web_ready_timeout
                )
            else:
                self._wait_for_linux_ready(session, container_name, timeout=DOCKER_READY_TIMEOUT)
        elif session.kind in ("windows", "macos"):
            self._wait_for_vnc_ready(container_name, timeout=DOCKER_VM_READY_TIMEOUT)

    def _wait_for_container_ready(self, container_name: str, timeout: int = DOCKER_READY_TIMEOUT) -> None:
        """
        Wait until the CDP proxy responds (browser sessions).

        Args:
            container_name: Docker container name (also its DNS name on the
                shared network).
            timeout: Maximum wait time in seconds.

        Raises:
            TimeoutError: If the endpoint is not reachable in time.
        """
        deadline = time.time() + timeout
        last_error = "not started"
        while time.time() < deadline:
            if not self._container_exists(container_name):
                raise RuntimeError(f"Browser container {container_name} exited before becoming ready")
            try:
                # CDP is the only endpoint the AI needs to start working.  The
                # Selkies live view can finish loading in the iframe afterwards
                # (the UI shows its own spinner), so waiting for it here added
                # seconds to every create with no benefit.
                self._http_json(f"http://{container_name}:{self.cdp_proxy_port}/json/version")
                logger.debug("Container %s is ready (CDP)", container_name)
                return
            except Exception as ex:
                last_error = str(ex)
                time.sleep(0.25)

        raise TimeoutError(
            f"Browser container {container_name} failed to become ready in {timeout}s "
            f"(last error: {last_error})"
        )

    def _wait_for_linux_ready(
        self,
        session: BrowserSession,
        container_name: str,
        timeout: int = DOCKER_READY_TIMEOUT,
    ) -> None:
        """Wait until the X11 display and the computer agent answer."""
        deadline = time.time() + timeout
        last_error = "not started"
        while time.time() < deadline:
            if not self._container_exists(container_name):
                raise RuntimeError(
                    f"Desktop container {container_name} exited before becoming ready"
                )
            try:
                result = subprocess.run(
                    [
                        "docker", "exec", "-i",
                        "-e", f"DISPLAY={session.display or ':1'}",
                        container_name,
                        "python3", "/codx/computer_agent.py",
                    ],
                    input=json.dumps({"action": "screen_size"}),
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                if result.returncode == 0 and (result.stdout or "").strip():
                    data = json.loads(result.stdout)
                    if data.get("ok"):
                        try:
                            session.desktop_width = int(data.get("width") or 0) or session.desktop_width
                            session.desktop_height = int(data.get("height") or 0) or session.desktop_height
                        except (TypeError, ValueError):
                            pass
                        logger.debug("Desktop %s is ready (agent)", container_name)
                        return
                    last_error = str(data.get("error") or "agent failed")
                else:
                    last_error = (result.stderr or result.stdout or "agent failed").strip()
            except Exception as ex:
                last_error = str(ex)
            # Backwards compatibility for a container started without the
            # agent mount: fall back to xdotool.
            try:
                fallback = subprocess.run(
                    [
                        "docker", "exec", container_name, "/bin/bash", "-lc",
                        f"DISPLAY={session.display or ':1'} xdotool getdisplaygeometry",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if fallback.returncode == 0 and (fallback.stdout or "").strip():
                    width, _, height = (fallback.stdout or "").strip().partition(" ")
                    session.desktop_width = int(width)
                    session.desktop_height = int(height)
                    logger.debug("Desktop %s is ready (xdotool)", container_name)
                    return
            except Exception:
                pass
            time.sleep(0.5)

        raise TimeoutError(
            f"Desktop container {container_name} did not expose X11 in {timeout}s "
            f"(last error: {last_error})"
        )

    def _wait_for_web_ready(
        self,
        session: BrowserSession,
        container_name: str,
        timeout: int = DOCKER_READY_TIMEOUT,
    ) -> None:
        """
        Wait until a web IDE answers on its own HTTP port.

        Web-app sessions have no X11 display: readiness is the application's
        public base path replying on the container network.  A 2xx/3xx or an
        auth error means the server is up; 404 means the base path was not
        applied yet (or is wrong), so keep waiting.
        """
        scheme = (session.live_scheme or "http").strip().lower()
        port = int(session.live_port or self.vnc_port)
        if session.strip_prefix:
            # The app serves at "/" and Traefik removes the public prefix
            # before forwarding (code-server's relative URLs).
            path = "/"
        else:
            path = session.traefik_path_prefix or session.vnc_path or "/"
        if not path.startswith("/"):
            path = "/" + path
        if not path.endswith("/"):
            path += "/"
        url = f"{scheme}://{container_name}:{port}{path}"
        context = ssl._create_unverified_context() if scheme == "https" else None
        started_at = time.time()
        deadline = started_at + timeout
        # Until the application answers, the public /computer/<id>/ route has no
        # backend: Traefik replies 502 and the browser shows a proxy error page
        # instead of the IDE.  ``live_ready`` is what keeps the live view out of
        # the iframe during that window (and after a readiness timeout).
        session.live_ready = False
        next_progress = started_at + READY_PROGRESS_INTERVAL
        last_error = "not started"
        while time.time() < deadline:
            if not self._container_exists(container_name):
                raise RuntimeError(
                    f"Web-app container {container_name} exited before becoming ready"
                )
            now = time.time()
            if now >= next_progress:
                # The first boot of a web IDE prepares its own files (a chown of
                # the bundled application): report the phase so the card
                # explains the wait instead of showing a mute spinner.
                self._report_progress(
                    session,
                    f"The IDE is still preparing its files"
                    f" ({int(now - started_at)}s of {int(timeout)}s)…",
                )
                next_progress = now + READY_PROGRESS_INTERVAL
            try:
                request = urllib.request.Request(
                    url,
                    headers={"User-Agent": "codx-junior-web-app-probe"},
                )
                with urllib.request.urlopen(request, timeout=5, context=context) as response:
                    if response.status < 500:
                        logger.debug("Web app %s is ready at %s", container_name, url)
                        session.live_ready = True
                        return
                    last_error = f"HTTP {response.status}"
            except urllib.error.HTTPError as ex:
                if ex.code < 500 and ex.code != 404:
                    # Auth/redirect: the server is up and serving the prefix.
                    logger.debug("Web app %s is ready (HTTP %s)", container_name, ex.code)
                    session.live_ready = True
                    return
                last_error = f"HTTP {ex.code} from {url}"
            except Exception as ex:
                last_error = str(ex)
            time.sleep(0.5)

        raise TimeoutError(
            f"Web app {container_name} did not answer at {url} in {timeout}s "
            f"(last error: {last_error})"
        )

    def _web_app_serving(self, session: BrowserSession) -> bool:
        """
        True when the web IDE of *session* accepts connections on its port.

        A plain TCP connect is enough and costs nothing: while the image is
        still preparing its files (LinuxServer's ``lsiown -R /app/<app>``) the
        port is closed and the public route answers 502.
        """
        if not session.container_name:
            return False
        port = int(session.live_port or self.vnc_port)
        try:
            with socket.create_connection((session.container_name, port), timeout=1.5):
                return True
        except OSError:
            return False

    def refresh_web_app_readiness(self, session: BrowserSession) -> bool:
        """
        Promote a web IDE that finished preparing itself to ``running``.

        The readiness wait gives up after ``web_ready_timeout`` seconds (the
        image chowns its bundled application on the first boot, which is
        minutes on a slow disk).  The container is kept on purpose and the card
        says so (``WEB_IDE_PREPARING_MESSAGE``); this method is what makes that
        message true: the first read after the application answers promotes the
        session and serves the IDE, without any retry by the human.

        Returns ``True`` when the session was updated.
        """
        if session.kind != "linux" or session.live_view != "web":
            return False
        if session.live_ready and session.status == "running" and not session.status_message:
            return False
        serving = self._web_app_serving(session)
        changed = session.live_ready is not serving
        session.live_ready = serving
        if serving and (session.status != "running" or session.status_message):
            session.status = "running"
            session.status_message = None
            session.error = None
            changed = True
        if not changed:
            return False
        try:
            self.save_session(session)
        except Exception as ex:  # pragma: no cover - persistence is best effort
            logger.warning("Could not persist readiness of %s: %s", session.id, ex)
        return True

    def _wait_for_vnc_ready(
        self,
        container_name: str,
        timeout: int = DOCKER_VM_READY_TIMEOUT,
    ) -> None:
        """Wait until QEMU's VNC port accepts TCP connections."""
        deadline = time.time() + timeout
        last_error = "not started"
        while time.time() < deadline:
            if not self._container_exists(container_name):
                raise RuntimeError(f"VM container {container_name} exited before becoming ready")
            try:
                with socket.create_connection(
                    (container_name, self.vm_vnc_port), timeout=3
                ):
                    logger.debug("VM %s is ready (VNC)", container_name)
                    return
            except Exception as ex:
                last_error = str(ex)
            time.sleep(1.0)
        raise TimeoutError(
            f"VM container {container_name} did not expose VNC on "
            f"{self.vm_vnc_port} in {timeout}s (last error: {last_error})"
        )

    def _resolve_session_endpoints(
        self,
        session: BrowserSession,
        container_name: str,
    ) -> None:
        """Fill the connection fields used by the AI backend."""
        if session.kind == "browser":
            session.debug_url = self._resolve_debug_url(container_name)
            return
        if session.kind == "linux":
            session.debug_url = None
            session.display = self.display
            if session.live_view == "web":
                # No X11/VNC endpoint: the human uses the application's HTTP
                # UI (already embedded through /computer/<id>/).
                session.control = "none"
                session.vnc_host = None
                return
            session.control = "docker" if session.control != "vnc" else "vnc"
            session.vnc_host = container_name
            # Keep the default port even for the docker-exec backend: the
            # session record must stay reloadable and a Linux image may be
            # switched to VNC later.
            session.vnc_port = self.vm_vnc_port
            return
        if session.kind in ("windows", "macos"):
            session.debug_url = None
            session.control = "vnc"
            session.vnc_host = container_name
            session.vnc_port = self.vm_vnc_port

    def _resolve_debug_url(self, container_name: str) -> str:
        """
        Resolve the CDP WebSocket URL through the in-container proxy.

        Chromium reports ``ws://127.0.0.1:9222/...``; rewrite the host to the
        container DNS name and the proxy port so the API container can reach it.
        """
        info = self._http_json(f"http://{container_name}:{self.cdp_proxy_port}/json/version")
        ws_url = (info or {}).get("webSocketDebuggerUrl")
        if not ws_url:
            raise RuntimeError("Chromium did not expose a webSocketDebuggerUrl")
        parsed = urlparse(ws_url)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        return f"ws://{container_name}:{self.cdp_proxy_port}{path}"

    @staticmethod
    def _http_get(url: str) -> bytes:
        """Fetch *url* with a short timeout (used as a readiness probe)."""
        request = urllib.request.Request(url, headers={"User-Agent": "codx-junior-browser-probe"})
        with urllib.request.urlopen(request, timeout=5) as response:
            if response.status >= 500:
                raise RuntimeError(f"HTTP {response.status} from {url}")
            return response.read(4096)

    @staticmethod
    def _http_json(url: str) -> dict:
        """Fetch and decode a JSON document (used for DevTools discovery)."""
        request = urllib.request.Request(url, headers={"User-Agent": "codx-junior-browser-probe"})
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    @staticmethod
    def _ensure_owned(path: str) -> None:
        """Best-effort make the profile writable by the container user."""
        try:
            # The browser container runs with the API process' uid/gid.
            os.chmod(path, 0o775)
        except OSError:
            pass

    def _project_owner(self) -> Optional[Tuple[int, int]]:
        """Return the ``(uid, gid)`` owning the project (``None`` when unknown)."""
        for candidate in (self.project_root_path, self.browser_sessions_path):
            if not candidate:
                continue
            try:
                stat = os.stat(candidate)
            except OSError:
                continue
            if stat.st_uid != 0:
                return stat.st_uid, stat.st_gid
        return None

    def _runtime_user(self) -> Tuple[int, int]:
        """
        Return the ``(uid, gid)`` the session containers must run as.

        One identity for every layer: the container (``PUID``/``PGID`` or
        ``--user``), the files the API creates for it, and the warmed image
        that bakes the ownership into its layers.  The resolution order lives
        in :mod:`codx.junior.computer.identity` (``CODX_COMPUTER_UID``/``GID``,
        then the owner of the project folders, then ``1000:1000``); a container
        is never started as UID 0 implicitly and the root group is never
        propagated.
        """
        return identity.resolve_user(self._identity_paths())

    def _identity_paths(self) -> List[str]:
        """Folders whose owner identifies the human behind the bind mounts."""
        return [path for path in (self.project_root_path, self.browser_sessions_path) if path]

    def _container_user(self, session: Optional[BrowserSession] = None) -> Tuple[int, int]:
        """
        Return the ``(uid, gid)`` the container of *session* runs as.

        LinuxServer images accept any identity through ``PUID``/``PGID``;
        Kasmweb images are built around uid 1000 and ignore ``PUID``, so they
        keep that uid (``CODX_COMPUTER_KASM_UID``) and share the project group
        so the bind mounted folders stay writable.
        """
        provider = session.image_provider if session is not None else None
        return identity.container_user(provider, self._runtime_user())

    def _user_env_args(self, session: BrowserSession) -> List[str]:
        """Return the ``PUID``/``PGID`` env args of the container of *session*."""
        uid, gid = self._container_user(session)
        return ["-e", f"PUID={uid}", "-e", f"PGID={gid}"]

    def _chown_tree(self, path: str, uid: int, gid: int) -> None:
        """
        Best-effort hand a session-owned tree to the container user.

        Files created by the API (root) are not writable by the container user:
        Chromium then cannot create its profile/crash database and exits with
        ``chrome_crashpad_handler: --database is required`` — the machine starts
        but "does not work".  Symlinks are not followed (the downloads link
        points into the project, which keeps its own owner).
        """
        if not path or not os.path.exists(path):
            return
        try:
            os.chown(path, uid, gid, follow_symlinks=False)
        except (OSError, NotImplementedError):
            pass
        try:
            for root, directories, files in os.walk(path, followlinks=False):
                for name in directories + files:
                    try:
                        os.chown(
                            os.path.join(root, name),
                            uid,
                            gid,
                            follow_symlinks=False,
                        )
                    except (OSError, NotImplementedError):
                        continue
        except OSError:
            pass

    def _ensure_session_writable(
        self, session: BrowserSession, profile_path: str
    ) -> Tuple[int, int]:
        """
        Make the profile (and the dedicated downloads folder) writable.

        Args:
            session: Session being started; its downloads folder is handed over
                when it is not inside a shared project folder.
            profile_path: Host folder mounted at ``/config``.

        Returns:
            The ``(uid, gid)`` the container will run as.
        """
        uid, gid = self._container_user(session)
        self._chown_tree(profile_path, uid, gid)
        downloads_path = getattr(session, "downloads_path", None)
        if downloads_path:
            # The browser writes new files here: the folder must be writable,
            # but existing project files keep their owner.
            try:
                if os.path.isdir(downloads_path):
                    os.chown(downloads_path, uid, gid)
            except OSError:
                pass
        return uid, gid

    def cleanup_all_containers(self) -> None:
        """
        Stop all browser/computer containers belonging to this project.

        Cleanup on shutdown must never touch another project's containers, so
        the filter uses the project label set at creation time.  Browser and
        desktop containers use different kind labels, so both are queried.
        """
        try:
            ids = set()
            for kind_label in (CONTAINER_LABEL, CONTAINER_DESKTOP_LABEL):
                filters = ["--filter", f"label={kind_label}=true"]
                if self.project_id:
                    filters.extend(["--filter", f"label={CONTAINER_PROJECT_LABEL}={self.project_id}"])
                result = subprocess.run(
                    ["docker", "ps", "-aq", *filters],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                if result.returncode != 0:
                    logger.warning("Could not list containers: %s", result.stderr.strip())
                    continue
                ids.update(line.strip() for line in (result.stdout or "").splitlines() if line.strip())
            for cid in ids:
                try:
                    subprocess.run(["docker", "rm", "-f", cid], capture_output=True, timeout=20)
                    logger.info("Cleaned up container: %s", cid[:12])
                except Exception as ex:
                    logger.warning("Failed to cleanup container %s: %s", cid[:12], ex)
        except Exception as ex:
            logger.warning("Error during cleanup_all_containers: %s", ex)


#: Backwards-compatible aliases.  Older code (and persisted documentation) used
#: the Firefox-specific name; the implementation now uses Chromium because
#: Playwright's CDP support requires it.  ``DockerComputerManager`` is the new
#: name used by the computer-session code.
DockerFirefoxManager = DockerBrowserManager
DockerComputerManager = DockerBrowserManager


# Made with ❤️ by codx-junior