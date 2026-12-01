"""QA REST API — the backend of the QA feature.

The QA engine (:mod:`codx.junior.quality.qa`) has been reachable through the
agent tools (``qa_plan``, ``qa_run_tests``, ``qa_review_changes``...). This
router exposes the same deterministic machinery to a **person** in front of the
screen: see where the project stands, look at every test, run them (single,
group, suite or all), read the history/KPIs, change the policy and open a
conversation with the ``qa`` profile to polish the rules.

Endpoints:

    GET  /qa/status                 policy, suites, tests, KPIs, coverage, profiles
    GET  /qa/tests                  every test file, grouped by folder and suite
    GET  /qa/suites                 the suites that can be executed
    POST /qa/run                    run single / group / suite / all (and store it)
    GET  /qa/runs                   run history (summaries)
    GET  /qa/runs/{run_id}          one full run (counters, failures, report)
    DELETE /qa/runs                 clear the history (the policy is kept)
    GET  /qa/policy                 effective policy, stored overrides, docs
    PUT  /qa/policy                 merge updates into the policy
    POST /qa/policy/reset           drop the project overrides
    GET  /qa/profiles               qa profile + file profiles and their rules
    POST /qa/chat                   open a chat with the qa profile

Every endpoint is project scoped (``?codx_path=`` / ``x-codx-path``, as the rest
of the API) and mutations require a project admin, a project knowledge admin or
a codx-junior admin — the same permission the profile rules need, because
changing the policy or a rule changes the gate for everybody.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from codx.junior.model.model import CodxUser
from codx.junior.quality.qa import service
from codx.junior.quality.qa.store import MAX_RUNS, RunStore
from codx.junior.security.user_management import (
    UserSecurityManager,
    get_authenticated_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/qa", tags=["qa"])

#: Background turns started by ``POST /qa/chat``. Keeping a reference prevents
#: the asyncio task from being garbage-collected before the turn finishes.
_QA_CHAT_TASKS: set = set()


# -----------------------------------------------------------------------------
# Request bodies
# -----------------------------------------------------------------------------
class QaRunRequest(BaseModel):
    """Body of ``POST /qa/run``."""

    scope: str = Field(
        default="all",
        description="all | suite | group | paths | single",
    )
    suite: str = Field(
        default="",
        description="Suite name, kind or 'auto' (the project default)",
    )
    paths: Optional[List[str]] = Field(
        default=None,
        description="Test files or folders to run (required for the path scopes)",
    )
    extra_args: Optional[List[str]] = Field(
        default=None,
        description="Extra runner arguments (validated; shell metacharacters are refused)",
    )
    timeout: Optional[int] = Field(
        default=None,
        description="Seconds before the run is killed (policy default when omitted)",
    )


class QaPolicyRequest(BaseModel):
    """Body of ``PUT /qa/policy``: a partial policy."""

    updates: Dict[str, Any] = Field(default_factory=dict)


class QaChatRequest(BaseModel):
    """Body of ``POST /qa/chat``."""

    question: str = Field(default="", description="What to change or understand")
    profile: str = Field(
        default="",
        description="File profile being polished (empty = the qa profile)",
    )
    rules: Optional[List[str]] = Field(
        default=None,
        description="Rule titles of that profile under revision",
    )
    auto_analyze: bool = Field(
        default=True,
        description="Start the first turn immediately",
    )


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def _session(request: Request):
    """Return the project session attached to the request."""
    session = getattr(request.state, "codx_junior_session", None)
    if session is None or getattr(session, "settings", None) is None:
        raise HTTPException(status_code=400, detail="No active project session")
    return session


def _user_name(user: Optional[CodxUser]) -> str:
    """Return the username behind the authenticated user (or ``""``)."""
    return str(getattr(user, "username", "") or "")


def _require_admin(session: Any, user: CodxUser) -> None:
    """Raise 403 unless *user* may change the policy or a profile rule.

    Same permission as the profile knowledge API: the QA policy decides what
    blocks a change for the whole project, so it is not a personal setting.
    """
    if not user or not getattr(user, "username", ""):
        raise HTTPException(status_code=401, detail="Authentication required")
    if not UserSecurityManager().can_manage_profile_knowledge(
        user=user, settings=session.settings
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "Only a project admin, a project knowledge admin or a codx-junior "
                "admin can change the QA policy or the QA profile rules."
            ),
        )


def _run_limit(limit: int) -> int:
    """Clamp a history limit to the store bounds."""
    try:
        return max(1, min(int(limit), MAX_RUNS))
    except (TypeError, ValueError):
        return 20


# -----------------------------------------------------------------------------
# Status / tests
# -----------------------------------------------------------------------------
@router.get("/status", summary="Everything the QA feature needs on open")
def api_qa_status(
    request: Request,
    runs: int = Query(20, ge=1, le=MAX_RUNS, description="How many runs to include"),
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """
    Return the QA state of the project.

    The payload answers the questions the feature asks: is QA on, which suites
    exist, how many tests are there, what happened in the last runs (KPIs), is
    the coverage above the threshold, which profiles carry the rules and how the
    ladder works.

    Args:
        runs: How many run summaries to include in the history block.
    """
    session = _session(request)
    try:
        return service.status(session.settings, runs_limit=_run_limit(runs))
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("QA status failed: %s", ex)
        raise HTTPException(status_code=500, detail=f"Could not load the QA state: {ex}")


@router.get("/tests", summary="Every test of the project, grouped")
def api_qa_tests(
    request: Request,
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """Return the test inventory: files, folders (groups), suites and counts."""
    session = _session(request)
    try:
        return service.test_inventory(session.settings)
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("QA inventory failed: %s", ex)
        raise HTTPException(status_code=500, detail=f"Could not list the tests: {ex}")


@router.get("/suites", summary="Suites that can be executed")
def api_qa_suites(
    request: Request,
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """Return the detected suites (name, kind, command, availability)."""
    session = _session(request)
    inventory = service.test_inventory(session.settings)
    return {"suites": inventory["suites"], "totals": inventory["totals"]}


# -----------------------------------------------------------------------------
# Runs
# -----------------------------------------------------------------------------
@router.post("/run", summary="Run tests: single, group, suite or all")
def api_qa_run(
    payload: QaRunRequest,
    request: Request,
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """
    Execute the selection and return the stored run.

    The execution is synchronous on purpose: the caller asked for evidence and
    gets the counters, the failures and the report of exactly what ran. The
    suite argv, the timeout and the CISO command gate are the ones the agent
    tools use, so the screen and the agent cannot disagree.
    """
    session = _session(request)
    try:
        return service.run_tests(
            session.settings,
            scope=payload.scope,
            suite=payload.suite,
            paths=payload.paths,
            extra_args=payload.extra_args,
            timeout=payload.timeout,
            user=_user_name(user),
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except PermissionError as ex:
        raise HTTPException(status_code=403, detail=str(ex))
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("QA run failed: %s", ex)
        raise HTTPException(status_code=500, detail=f"The test run failed: {ex}")


@router.get("/runs", summary="Run history (newest first)")
def api_qa_runs(
    request: Request,
    limit: int = Query(20, ge=1, le=MAX_RUNS),
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """Return the run summaries, the KPIs derived from them and the latest run."""
    session = _session(request)
    return service.history(session.settings, limit=_run_limit(limit))


@router.get("/runs/{run_id}", summary="One full run")
def api_qa_run_detail(
    run_id: str,
    request: Request,
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """Return one complete run record (counters, failures, output tail, report)."""
    session = _session(request)
    record = RunStore(session.settings).read_run(run_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"QA run not found: {run_id}")
    return record


@router.delete("/runs", summary="Clear the run history")
def api_qa_clear_runs(
    request: Request,
    user: CodxUser = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """Delete the stored runs of the project. The policy is not touched."""
    session = _session(request)
    _require_admin(session, user)
    return service.clear_runs(session.settings)


# -----------------------------------------------------------------------------
# Policy
# -----------------------------------------------------------------------------
@router.get("/policy", summary="Effective QA policy")
def api_qa_policy(
    request: Request,
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """Return the effective policy, the stored overrides and the Markdown docs."""
    session = _session(request)
    return service.policy_state(session.settings)


@router.put("/policy", summary="Update the QA policy")
def api_qa_update_policy(
    payload: QaPolicyRequest,
    request: Request,
    user: CodxUser = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """Merge ``updates`` into the project QA policy and return the new state."""
    session = _session(request)
    _require_admin(session, user)
    try:
        return service.update_policy(session.settings, payload.updates)
    except (ValueError, OSError) as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post("/policy/reset", summary="Reset the QA policy overrides")
def api_qa_reset_policy(
    request: Request,
    user: CodxUser = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """Drop the project overrides so the policy goes back to its defaults."""
    session = _session(request)
    _require_admin(session, user)
    try:
        return service.reset_policy(session.settings)
    except (ValueError, OSError) as ex:
        raise HTTPException(status_code=400, detail=str(ex))


# -----------------------------------------------------------------------------
# Profiles (the rules of the QA behaviour)
# -----------------------------------------------------------------------------
@router.get("/profiles", summary="qa profile and the file profiles with their rules")
def api_qa_profiles(
    request: Request,
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """
    Return the profiles that define the QA behaviour.

    The ``qa`` profile owns the gate; every profile with a ``file_match`` owns
    the rules of the files it is attached to. Their rules are what the user
    polishes here, and they are edited through the profile knowledge API
    (``PUT /api/profiles/{name}/knowledge/rules``), which keeps the permissions,
    the limits and the inheritance in one place.
    """
    session = _session(request)
    try:
        profiles = service._file_profiles(session.settings)  # noqa: SLF001 - same package
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("QA profiles failed: %s", ex)
        raise HTTPException(status_code=500, detail=f"Could not list the profiles: {ex}")
    return {
        "profile": service.QA_PROFILE,
        "profiles": profiles,
        "rules_endpoint": "/api/profiles/{name}/knowledge/rules",
    }


# -----------------------------------------------------------------------------
# Conversation
# -----------------------------------------------------------------------------
async def _run_qa_turn(session: Any, chat: Any) -> None:
    """Run the first QA turn in the background (best effort)."""
    try:
        await session.chat_with_project(chat=chat)
    except Exception as ex:  # pragma: no cover - background safety
        logger.exception("QA chat turn failed: %s", ex)
    finally:
        try:
            await session.save_chat(chat)
        except Exception:  # pragma: no cover
            logger.debug("QA chat: could not persist the final chat", exc_info=True)


@router.post("/chat", status_code=201, summary="Open a chat with the qa profile")
async def api_qa_chat(
    request: Request,
    payload: QaChatRequest,
    user: Optional[CodxUser] = Depends(get_authenticated_user),
) -> Dict[str, Any]:
    """
    Open a conversation with the QA profile about the policy and the rules.

    The chat is a real project chat with ``profiles=['qa']``: it appears in the
    chat list and the profile keeps its QA tools, so the conversation can run the
    tests, read the policy and propose the exact rule text. The current state of
    QA is embedded in the first message, so the agent starts from evidence.
    """
    from codx.junior.db import Chat, Message

    session = _session(request)
    settings = session.settings
    target = (payload.profile or "").strip() or service.QA_PROFILE
    context = service.chat_context(
        settings,
        question=payload.question,
        profile=payload.profile,
        profile_rules=payload.rules,
    )
    name = f"QA · {target}" if payload.profile else "QA policy review"
    if payload.question:
        name = f"{name} · {payload.question[:60]}"
    # Assign the doc_id BEFORE the first save: ChatManager merges message lists
    # by doc_id, so a seeded message without a stable id would be stored twice
    # when the background turn persists the chat.
    seed_message = Message(role="user", content=context)
    seed_message.doc_id = seed_message.doc_id or str(uuid.uuid4())
    chat = Chat(
        name=name[:160],
        mode="chat",
        board="QA",
        column="Review",
        profiles=[service.QA_PROFILE],
        tags=["qa", "quality", "tests", "review"],
        description="Conversation with the QA profile about the QA policy and the rule quality.",
        owner_project_id=settings.project_id,
        project_id=settings.project_id,
        users=[_user_name(user)] if _user_name(user) else [],
        messages=[seed_message],
    )
    chat = session.get_chat_manager().save_chat(chat)
    if payload.auto_analyze:
        task = asyncio.create_task(_run_qa_turn(session, chat))
        _QA_CHAT_TASKS.add(task)
        task.add_done_callback(_QA_CHAT_TASKS.discard)
    try:
        chat_payload = chat.model_dump(mode="json")
    except TypeError:  # pragma: no cover - pydantic v1 compatibility
        chat_payload = chat.dict()
    return {"chat": chat_payload, "profile": service.QA_PROFILE}


# Made with ❤️ by codx-junior
