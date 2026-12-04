"""Ticket notifications: the requester is told that the ticket closed.

A ticket is a request one project places on another. This module covers the two
gaps that made a ticket a dead end for the requester:

* ``ticket_create`` must say the ticket is **created but not accepted yet** and
  where the status can be read;
* the requester must be able to declare, when it places the ticket, that a
  task waits for it (``notify_mode`` / ``notify_chat``): when the target closes
  the ticket (``done`` delivered, ``declined`` refused, ``abandoned`` withdrawn)
  the requester consumes the outcome **inside its own project** and the task
  continues.

Isolation is the other half of the contract: the requester may only ASK. Its
profiles are recorded as a suggestion and never become the target's execution
configuration, and the files it names must live inside the target project.
"""

import json

import pytest

from codx.junior.chat_manager import ChatManager
from codx.junior.db import Chat
from codx.junior.settings import CODXJuniorSettings
from codx.junior.ticketing.model import (
    TICKET_NOTIFY_COMMENT,
    TICKET_NOTIFY_NONE,
    TICKET_NOTIFY_RESUME,
    TICKET_STATUS_DECLINED,
    TICKET_STATUS_DONE,
)
from codx.junior.ticketing.service import TicketError, TicketService
from codx.junior.tools.ticket_tools import (
    ticket_create,
    ticket_notifications,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _project(root, name, project_id):
    """Build the settings of a project rooted at *root*."""
    (root / ".codx").mkdir(parents=True, exist_ok=True)
    (root / ".codx" / "project.json").write_text(
        json.dumps({"project_id": project_id, "project_name": name}),
        encoding="utf-8",
    )
    return CODXJuniorSettings(
        project_id=project_id,
        project_name=name,
        abs_project_path=str(root),
        codx_path=str(root / ".codx"),
    )


def _child_project(parent_root, name="junior", project_id="junior-id"):
    """Create a child project nested inside *parent_root*."""
    child_root = parent_root / "plugins" / name
    (child_root / ".codx").mkdir(parents=True, exist_ok=True)
    (child_root / ".codx" / "project.json").write_text(
        json.dumps({"project_id": project_id, "project_name": name}),
        encoding="utf-8",
    )
    return child_root, CODXJuniorSettings.from_project_file(
        str(child_root / ".codx" / "project.json")
    )


@pytest.fixture
def cloud_and_child(tmp_path):
    """A SaaS platform project (``cloud``) and the child project it drives."""
    cloud_root = tmp_path / "cloud"
    cloud = _project(cloud_root, "cloud", "cloud-id")
    child_root, child = _child_project(cloud_root)
    return cloud, cloud_root, child, child_root


def _waiting_task(settings, task_id="task-1"):
    """Store a task in the requester project that waits for a ticket."""
    manager = ChatManager(settings=settings)
    manager.save_chat(
        chat=Chat(
            id=task_id,
            name="Ship the export fix",
            description="Depends on the platform ticket.",
            status="onhold",
            board="kanban",
            column="tasks",
            project_id=settings.project_id,
            owner_project_id=settings.project_id,
        )
    )
    return manager


# ---------------------------------------------------------------------------
# The create tool informs the requester
# ---------------------------------------------------------------------------


def test_ticket_create_reports_created_but_not_accepted_and_where_to_look(
    cloud_and_child,
):
    cloud, _cloud_root, _child, _child_root = cloud_and_child
    response = ticket_create(
        target_project="junior", name="Fix login", description="timeout", settings=cloud
    )

    text = response.user_response
    assert "created" in text.lower()
    assert "not accepted yet" in text.lower()
    assert "inbox" in text.lower()
    # The three ways to read the status.
    assert "ticket_query" in text
    assert "GET /api/tickets" in text
    assert "tickets` board" in text
    payload = json.loads(response.llm_response)
    assert payload["status"] == "created"
    assert payload["ticket"]["status"] == "open"


def test_a_ticket_carries_the_notification_contract_it_was_created_with(
    cloud_and_child,
):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)

    source = TicketService(settings=cloud, chat_manager=manager)
    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_RESUME,
        notify_chat="task-1",
        notify_note="unblock the export",
    )

    chat = TicketService(settings=child).own_manager().find_by_id(record.ticket_id)
    notify = chat.ticket.notify
    assert notify is not None
    assert notify.mode == TICKET_NOTIFY_RESUME
    assert notify.chat_id == "task-1"
    assert notify.note == "unblock the export"
    # Default watched statuses: the ticket is told how it ENDED.
    assert notify.statuses == [TICKET_STATUS_DONE, TICKET_STATUS_DECLINED]
    assert notify.delivered_at is None


def test_without_a_chat_a_contract_degrades_to_no_notification(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    source = TicketService(settings=cloud)
    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_COMMENT,
    )
    chat = TicketService(settings=child).own_manager().find_by_id(record.ticket_id)
    assert chat.ticket.notify is None


# ---------------------------------------------------------------------------
# The target closes the ticket -> the requester continues its task
# ---------------------------------------------------------------------------


def test_the_target_closing_the_ticket_notifies_the_requester(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)
    source = TicketService(settings=cloud, chat_manager=manager)
    target = TicketService(settings=child)

    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_RESUME,
        notify_chat="task-1",
        notify_wake_at="+0",
    )
    # Nothing fires while the ticket is open.
    assert source.notifications() == []
    with pytest.raises(TicketError, match="nothing to notify yet"):
        source.acknowledge(ticket_id=record.ticket_id)

    target.update(ticket_id=record.ticket_id, status=TICKET_STATUS_DONE, note="shipped")

    waiting = TicketService(settings=cloud, chat_manager=manager).notifications()
    assert [item["ticket_id"] for item in waiting] == [record.ticket_id]
    assert waiting[0]["delivered_status"] == TICKET_STATUS_DONE
    assert waiting[0]["notify_mode"] == TICKET_NOTIFY_RESUME
    assert waiting[0]["pending"] is True
    # The delivery is recorded on the ticket itself, so both sides see it.
    chat = target.own_manager().find_by_id(record.ticket_id)
    assert chat.ticket.notify.delivered_at is not None
    assert chat.ticket.notify.delivered_status == TICKET_STATUS_DONE


def test_acknowledge_continues_the_waiting_task_and_is_idempotent(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)
    source = TicketService(settings=cloud, chat_manager=manager)
    target = TicketService(settings=child)

    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_RESUME,
        notify_chat="task-1",
        notify_wake_at="+0",
    )
    target.update(ticket_id=record.ticket_id, status=TICKET_STATUS_DONE)

    applied = source.acknowledge(ticket_id=record.ticket_id, by="cloud-agent")
    assert applied["already_acknowledged"] is False
    assert any("outcome posted" in line for line in applied["applied"])
    assert any("moved back to todo" in line for line in applied["applied"])
    assert any("scheduled at" in line for line in applied["applied"])

    task = ChatManager(settings=cloud).find_by_id("task-1")
    assert task.status == "todo"
    assert task.wake_at
    assert any("delivered" in (message.content or "") for message in task.messages)

    # The notification is consumed: no longer listed, and repeating is a no-op.
    assert source.notifications() == []
    again = source.acknowledge(ticket_id=record.ticket_id)
    assert again["already_acknowledged"] is True
    assert again["applied"] == []
    listed = source.notifications(include_acknowledged=True)
    assert [item["ticket_id"] for item in listed] == [record.ticket_id]
    assert listed[0]["acknowledged_by"] == "cloud-agent"


def test_a_declined_ticket_fires_the_notification_in_comment_mode(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)
    source = TicketService(settings=cloud, chat_manager=manager)
    target = TicketService(settings=child)

    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_COMMENT,
        notify_chat="task-1",
    )
    target.update(ticket_id=record.ticket_id, status=TICKET_STATUS_DECLINED, note="wontfix")

    waiting = source.notifications()
    assert waiting and waiting[0]["delivered_status"] == TICKET_STATUS_DECLINED

    applied = source.acknowledge(ticket_id=record.ticket_id)
    # comment mode posts the outcome but does NOT touch the task workflow.
    assert not any("moved back to todo" in line for line in applied["applied"])
    task = ChatManager(settings=cloud).find_by_id("task-1")
    assert task.status == "onhold"
    assert task.wake_at is None
    assert any("declined" in (message.content or "").lower() for message in task.messages)


def test_only_the_requester_can_acknowledge(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)
    source = TicketService(settings=cloud, chat_manager=manager)
    target = TicketService(settings=child)

    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_COMMENT,
        notify_chat="task-1",
    )
    target.update(ticket_id=record.ticket_id, status=TICKET_STATUS_DONE)

    with pytest.raises(TicketError, match="only the requesting project"):
        target.acknowledge(ticket_id=record.ticket_id)


def test_a_ticket_without_a_contract_has_no_notifications(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    source = TicketService(settings=cloud)
    target = TicketService(settings=child)
    record = source.create(target="junior", name="Fix login", description="timeout")
    target.update(ticket_id=record.ticket_id, status=TICKET_STATUS_DONE)

    assert source.notifications() == []
    with pytest.raises(TicketError, match="no notification contract"):
        source.acknowledge(ticket_id=record.ticket_id)


# ---------------------------------------------------------------------------
# The tool surface
# ---------------------------------------------------------------------------


def test_the_notifications_tool_lists_and_acknowledges(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)
    created = ticket_create(
        target_project="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_RESUME,
        notify_chat="task-1",
        settings=cloud,
        session=None,
    )
    ticket_id = json.loads(created.llm_response)["ticket_id"]
    assert "Notification contract" in created.user_response

    from codx.junior.ticketing.service import TicketService as _Service

    _Service(settings=child).update(ticket_id=ticket_id, status=TICKET_STATUS_DONE)

    listing = ticket_notifications(settings=cloud, session=None)
    assert ticket_id in listing.user_response
    assert json.loads(listing.llm_response)["count"] == 1

    consumed = ticket_notifications(
        action="acknowledge", ticket_id=ticket_id, settings=cloud, session=None
    )
    assert "notification consumed" in consumed.user_response.lower()
    assert json.loads(consumed.llm_response)["status"] == "acknowledged"
    assert TicketService(settings=cloud, chat_manager=manager).notifications() == []


# ---------------------------------------------------------------------------
# Isolation between the two projects
# ---------------------------------------------------------------------------


def test_the_requester_cannot_configure_the_target_profiles(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    source = TicketService(settings=cloud)
    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        profiles=["devops", "software_developer"],
    )

    chat = TicketService(settings=child).own_manager().find_by_id(record.ticket_id)
    # The target's execution configuration is NOT set by another project...
    assert chat.profiles == []
    # ...the suggestion is recorded, so the target can adopt it deliberately.
    assert chat.ticket.requested_profiles == ["devops", "software_developer"]


def test_a_ticket_cannot_point_at_files_outside_the_target(cloud_and_child):
    cloud, _cloud_root, _child, _child_root = cloud_and_child
    source = TicketService(settings=cloud)

    with pytest.raises(TicketError, match="escapes"):
        source.create(
            target="junior",
            name="Fix login",
            description="timeout",
            files=["../../etc/passwd"],
        )
    with pytest.raises(TicketError, match="absolute path"):
        source.create(
            target="junior",
            name="Fix login",
            description="timeout",
            files=["/etc/passwd"],
        )


def test_a_ticket_may_name_files_inside_the_target(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    source = TicketService(settings=cloud)
    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        files=["codx/junior/app.py"],
    )

    chat = TicketService(settings=child).own_manager().find_by_id(record.ticket_id)
    assert chat.file_list == ["codx/junior/app.py"]


# ---------------------------------------------------------------------------
# The background sweep: the waiting task continues without an agent asking
# ---------------------------------------------------------------------------


def test_the_sweep_acknowledges_a_resume_contract_on_its_own(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)
    source = TicketService(settings=cloud, chat_manager=manager)
    target = TicketService(settings=child)

    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_RESUME,
        notify_chat="task-1",
        notify_wake_at="+0",
    )
    target.update(ticket_id=record.ticket_id, status=TICKET_STATUS_DONE)

    applied = source.sweep_notifications(by="ticket-worker")
    assert [item["ticket_id"] for item in applied] == [record.ticket_id]
    assert any("moved back to todo" in line for line in applied[0]["applied"])

    task = ChatManager(settings=cloud).find_by_id("task-1")
    assert task.status == "todo"
    assert task.wake_at
    # Idempotent: the queue is empty on the next tick.
    assert source.sweep_notifications(by="ticket-worker") == []


def test_the_sweep_leaves_a_comment_contract_for_a_human(cloud_and_child):
    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)
    source = TicketService(settings=cloud, chat_manager=manager)

    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_COMMENT,
        notify_chat="task-1",
    )
    TicketService(settings=child).update(
        ticket_id=record.ticket_id, status=TICKET_STATUS_DONE
    )

    # A comment contract is meant to be read: the sweep never consumes it.
    assert source.sweep_notifications(by="ticket-worker") == []
    assert [item["ticket_id"] for item in source.notifications()] == [record.ticket_id]


def test_the_worker_tick_runs_the_sweep_of_the_project(cloud_and_child):
    from codx.junior.ticketing.worker import TicketAutonomyWorker

    cloud, _cloud_root, child, _child_root = cloud_and_child
    manager = _waiting_task(cloud)
    source = TicketService(settings=cloud, chat_manager=manager)
    record = source.create(
        target="junior",
        name="Fix login",
        description="timeout",
        notify_mode=TICKET_NOTIFY_RESUME,
        notify_chat="task-1",
    )
    TicketService(settings=child).update(
        ticket_id=record.ticket_id, status=TICKET_STATUS_DONE
    )

    swept = TicketAutonomyWorker._sweep_notifications(cloud)
    assert [item["ticket_id"] for item in swept] == [record.ticket_id]
    assert ChatManager(settings=cloud).find_by_id("task-1").status == "todo"


def test_the_sweep_can_be_disabled_by_environment(cloud_and_child, monkeypatch):
    from codx.junior.ticketing import worker as worker_module

    cloud, _cloud_root, _child, _child_root = cloud_and_child
    monkeypatch.setenv("CODX_JUNIOR_TICKET_NOTIFY_SWEEP", "0")

    assert worker_module.notify_sweep_enabled() is False
    assert worker_module.TicketAutonomyWorker._sweep_notifications(cloud) == []
