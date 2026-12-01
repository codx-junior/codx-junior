"""
API models of the cross-project task table.

The **Tasks** screen is no longer a board: it is one paged table over the most
recent tasks of every board of every project the user can see. Each row carries
the project, board and column needed to navigate back to the board, plus the
team that owns the board (its lead is the person responsible for it).

Keeping the response model here (instead of reusing the management dashboard
models) is intentional: the dashboard was removed as a product surface, while
the task table is a first-class screen that must stay stable.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class LatestMessage(BaseModel):
    """Newest visible message of a task (Follow-up preview)."""

    doc_id: Optional[str] = None
    role: str = Field(default="")
    user: str = Field(default="")
    content: str = Field(default="")
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    done: Optional[bool] = True
    error: Optional[str] = None
    read_by: List[str] = Field(default_factory=list)


class TaskBoardRef(BaseModel):
    """A board of one project, as referenced from the task table."""

    id: str = Field(description="Stable board identity '<project_id>::<board>'")
    project_id: str = Field(default="")
    project_name: str = Field(default="")
    title: str = Field(default="", description="Board title (the navigation id)")
    project_color: Optional[str] = None
    parent_id: str = Field(default="", description="Parent board id/title, if any")
    parent_title: str = Field(default="")
    team_id: str = Field(default="")
    team_name: str = Field(default="")
    lead_kind: str = Field(default="", description="'user' or 'profile'")
    lead_name: str = Field(default="", description="Team lead responsible for the board")
    responsible_kind: str = Field(default="", description="'user' or 'profile'")
    responsible_name: str = Field(default="", description="Effective responsible for the board")
    own_responsible_kind: str = Field(default="", description="Responsible declared on this board")
    own_responsible_name: str = Field(default="", description="Responsible declared on this board")
    responsible_source: str = Field(
        default="",
        description="board | parent | assignee | team | default",
    )
    flow: str = Field(default="agile", description="Board management flow")
    column_count: int = Field(default=0)
    task_count: int = Field(default=0)
    open_tasks: int = Field(default=0)
    overdue_tasks: int = Field(default=0)
    unassigned_tasks: int = Field(default=0)
    last_activity_at: Optional[str] = None


class GlobalTask(BaseModel):
    """One task row of the cross-project table."""

    id: str
    name: str = Field(default="")
    description: Optional[str] = None

    # ── Navigation ─────────────────────────────────────────────────────────
    project_id: str = Field(default="")
    owner_project_id: str = Field(
        default="",
        description="Project that stores the task; used to load the full chat",
    )
    project_name: str = Field(default="")
    project_color: Optional[str] = None
    board: str = Field(default="", description="Board title")
    board_id: str = Field(default="", description="'<project_id>::<board>'")
    column: str = Field(default="", description="Column the task lives in")

    # ── Card data ──────────────────────────────────────────────────────────
    status: str = Field(default="todo")
    priority: str = Field(default="low")
    due_date: Optional[str] = None
    wake_at: Optional[str] = Field(
        default=None,
        description="Instant when the autonomy worker must process the task",
    )
    progress: int = Field(default=0)
    assignees: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    mode: str = Field(default="")
    run_status: Optional[str] = None
    created_at: str = Field(default="")
    updated_at: str = Field(default="")
    latest_message: Optional[LatestMessage] = Field(
        default=None, description="Newest visible message of the task"
    )
    unread_count: int = Field(
        default=0, description="Unread assistant replies for the requesting user"
    )
    process_state: str = Field(
        default="idle", description="idle | running | stopped | error"
    )
    process_error: Optional[str] = Field(
        default=None, description="Why the task process stopped/failed"
    )
    last_activity_at: Optional[str] = Field(
        default=None, description="When the newest message was created"
    )
    age_days: int = Field(default=0, description="Days since the last activity")
    is_old: bool = Field(
        default=False, description="Task has been inactive for OLD_TASK_DAYS"
    )

    # ── Board ownership ────────────────────────────────────────────────────
    team_id: str = Field(default="")
    team_name: str = Field(default="")
    lead_kind: str = Field(default="")
    lead_name: str = Field(default="")
    responsible_kind: str = Field(default="")
    responsible_name: str = Field(default="")
    responsible_source: str = Field(default="")
    responsible: str = Field(
        default="",
        description="Display name of the effective board responsible",
    )
    flow: str = Field(default="agile", description="Board management flow")


class TaskMetrics(BaseModel):
    """Headline numbers of the filtered task table (Follow-up style cards)."""

    total: int = 0
    active: int = 0
    done: int = 0
    on_hold: int = 0
    overdue: int = 0
    due_today: int = 0
    unassigned: int = 0
    completion: int = 0


class TaskPlanAlarm(BaseModel):
    """One early alarm of the Planning view (a deadline that may be missed)."""

    id: str = Field(default="", description="Stable identity: '<kind>::<task id>'")
    kind: str = Field(
        default="at_risk",
        description="overdue | due_today | due_soon | at_risk | unassigned | stale",
    )
    severity: str = Field(default="medium", description="critical | high | medium | low")
    title: str = Field(default="", description="Headline: the task name")
    message: str = Field(default="", description="What is going wrong, in one sentence")
    task_id: str = Field(default="")
    task_name: str = Field(default="")
    project_id: str = Field(default="")
    project_name: str = Field(default="")
    board: str = Field(default="")
    column: str = Field(default="")
    priority: str = Field(default="low")
    status: str = Field(default="todo")
    due_date: Optional[str] = None
    days_left: Optional[int] = Field(
        default=None, description="Days until the deadline; negative when overdue"
    )
    responsible: str = Field(default="", description="Board responsible")


class TaskPlanBucket(BaseModel):
    """One period of the Planning roadmap."""

    key: str = Field(default="", description="overdue | today | this_week | next_week | later | no_due_date")
    label: str = Field(default="")
    from_date: Optional[str] = None
    to_date: Optional[str] = None
    total: int = 0
    open: int = 0
    done: int = 0
    overdue: int = 0
    at_risk: int = 0
    due_soon: int = 0
    completion: int = Field(default=0, description="Percentage of done tasks")


class TaskPlanPrediction(BaseModel):
    """What the current pace says about the upcoming deadlines."""

    horizon_days: int = 14
    velocity_window_days: int = 14
    completed_in_window: int = 0
    velocity_per_day: float = 0.0
    open_tasks: int = 0
    overdue_tasks: int = 0
    at_risk_tasks: int = 0
    due_soon_tasks: int = 0
    due_in_horizon: int = 0
    projected_days_to_clear: Optional[int] = None
    projected_clear_date: Optional[str] = None
    status: str = Field(default="on_track", description="on_track | at_risk | critical")
    headline: str = Field(default="")
    detail: str = Field(default="")


class TaskPlanColumn(BaseModel):
    """One column of a board in the Planning flow panel (work in progress)."""

    title: str = Field(default="")
    open: int = Field(default=0, description="Open tasks sitting in this column")
    done: int = Field(default=0, description="Closed tasks of this column")
    overdue: int = Field(default=0)
    blocked: int = Field(default=0)
    share: int = Field(default=0, description="Percentage of the board open work")


class TaskPlanPerson(BaseModel):
    """Who carries the work of a board: a human user or an AI profile."""

    name: str = Field(default="")
    kind: str = Field(default="user", description="user | profile")
    open: int = 0
    done: int = Field(default=0, description="Completed inside the velocity window")
    overdue: int = 0
    load: int = Field(default=0, description="Percentage of the board open work")


class TaskPlanBoard(BaseModel):
    """One board (or sprint) of the scope with its flow and its people.

    The Planning view is the manager cockpit of a hybrid team (humans + AI
    profiles), so every board is described twice: as a FLOW (where the work sits
    per column, what is blocked and how fast it closes) and as a TEAM (who is
    carrying it, with the AI/human split). ``id`` is ``<project_id>::<title>``,
    the identity the board canvas opens.
    """

    id: str = Field(default="")
    project_id: str = Field(default="")
    project_name: str = Field(default="")
    project_color: Optional[str] = None
    title: str = Field(default="")
    parent_title: str = Field(default="", description="Parent board, when used as a sprint")
    is_sprint: bool = Field(default=False, description="A board used as a sprint")
    flow: str = Field(default="agile", description="Board management flow")
    team_name: str = Field(default="")
    lead_name: str = Field(default="")
    responsible: str = Field(default="", description="Effective board responsible")
    responsible_kind: str = Field(default="")
    columns: List[TaskPlanColumn] = Field(default_factory=list)
    total: int = 0
    open: int = 0
    in_flight: int = Field(default=0, description="Open tasks in a doing column")
    blocked: int = Field(default=0, description="Open tasks on hold/blocked")
    done: int = 0
    done_in_window: int = Field(default=0, description="Completed inside the velocity window")
    overdue: int = 0
    at_risk: int = 0
    unassigned: int = 0
    stale: int = Field(default=0, description="Open tasks without activity for OLD_TASK_DAYS")
    throughput_per_day: float = 0.0
    oldest_open_days: int = 0
    ai_open: int = Field(default=0, description="Open tasks carried by AI profiles")
    human_open: int = Field(default=0, description="Open tasks carried by humans")
    ai_share: int = Field(default=0, description="Percentage of the open work done by AI")
    people: List[TaskPlanPerson] = Field(default_factory=list)
    health: str = Field(default="on_track", description="on_track | at_risk | critical")
    headline: str = Field(default="", description="One sentence a manager reads first")


class TaskPlan(BaseModel):
    """Real-time roadmap, prediction and early alarms of the Planning view."""

    generated_at: str = Field(default="")
    today: str = Field(default="")
    horizon_days: int = 14
    velocity_window_days: int = 14
    scope_project_ids: List[str] = Field(default_factory=list)
    projects: List[Dict[str, Any]] = Field(default_factory=list)
    prediction: TaskPlanPrediction = Field(default_factory=TaskPlanPrediction)
    buckets: List[TaskPlanBucket] = Field(default_factory=list)
    boards: List[TaskPlanBoard] = Field(
        default_factory=list,
        description="Boards and sprints of the scope with their flow and their people",
    )
    alarms: List[TaskPlanAlarm] = Field(default_factory=list)
    alarm_counts: Dict[str, int] = Field(default_factory=dict)
    total: int = Field(default=0, description="Tasks in the planning scope")


class TaskOverviewPoint(BaseModel):
    """One day of the Work overview series (created vs completed)."""

    day: str = Field(default="", description="ISO date")
    label: str = Field(default="", description="Short label of the day ('Mon 12')")
    created: int = Field(default=0, description="Tasks created that day")
    completed: int = Field(default=0, description="Tasks completed that day")
    activity: int = Field(default=0, description="Tasks touched that day")


class TaskOverviewStatus(BaseModel):
    """How the work of the period is distributed across the board statuses."""

    status: str = Field(default="todo")
    label: str = Field(default="", description="Display label ('In progress')")
    total: int = Field(default=0)
    share: int = Field(default=0, description="Percentage of the period tasks")
    closed: bool = Field(default=False, description="The status closes the task")


class TaskOverviewBoard(BaseModel):
    """One board that moved work inside the period."""

    id: str = Field(default="", description="'<project_id>::<title>'")
    title: str = Field(default="")
    project_id: str = Field(default="")
    project_name: str = Field(default="")
    is_sprint: bool = Field(default=False)
    created: int = Field(default=0, description="Tasks created inside the period")
    completed: int = Field(default=0, description="Tasks completed inside the period")
    open: int = Field(default=0, description="Open work of the board right now")
    overdue: int = Field(default=0)
    throughput_per_day: float = Field(default=0.0)


class TaskOverviewTotals(BaseModel):
    """Headline numbers of the period plus the current risk of the scope."""

    completed: int = Field(default=0, description="Completed inside the period")
    created: int = Field(default=0, description="Created inside the period")
    updated: int = Field(default=0, description="Touched inside the period")
    completed_previous: int = Field(
        default=0, description="Completed inside the previous period"
    )
    created_previous: int = Field(
        default=0, description="Created inside the previous period"
    )
    completed_late: int = Field(
        default=0, description="Completed after their own deadline"
    )
    ai_completed: int = Field(default=0, description="Completed by an AI profile")
    human_completed: int = Field(default=0, description="Completed by a human")
    open: int = Field(default=0, description="Open work of the scope right now")
    overdue: int = Field(default=0)
    blocked: int = Field(default=0)
    due_soon: int = Field(default=0)
    unassigned: int = Field(default=0)
    throughput_per_day: float = Field(default=0.0)


class TaskOverview(BaseModel):
    """Recap of the work done in the last X days (Work overview screen)."""

    generated_at: str = Field(default="")
    today: str = Field(default="")
    days: int = Field(default=3, description="Length of the period in days")
    since: str = Field(default="", description="First day of the period (ISO)")
    until: str = Field(default="", description="Last day of the period (ISO)")
    scope_project_ids: List[str] = Field(default_factory=list)
    projects: List[Dict[str, Any]] = Field(default_factory=list)
    headline: str = Field(default="", description="One sentence a manager reads first")
    totals: TaskOverviewTotals = Field(default_factory=TaskOverviewTotals)
    series: List[TaskOverviewPoint] = Field(default_factory=list)
    statuses: List[TaskOverviewStatus] = Field(default_factory=list)
    boards: List[TaskOverviewBoard] = Field(default_factory=list)
    tasks: List[GlobalTask] = Field(
        default_factory=list, description="Recap rows of the period, newest first"
    )
    recap_total: int = Field(default=0, description="Tasks touched inside the period")


class GlobalTaskPage(BaseModel):
    """One page of the task table plus the data its filters need."""

    tasks: List[GlobalTask] = Field(default_factory=list)
    metrics: TaskMetrics = Field(default_factory=TaskMetrics)
    total: int = 0
    page: int = 1
    page_size: int = 25
    total_pages: int = 1
    has_next: bool = False
    has_prev: bool = False
    projects: List[Dict[str, Any]] = Field(default_factory=list)
    boards: List[TaskBoardRef] = Field(default_factory=list)
    columns: List[str] = Field(default_factory=list)
    assignees: List[str] = Field(default_factory=list)
    statuses: List[str] = Field(default_factory=list)
    priorities: List[str] = Field(default_factory=list)
    sort: str = Field(default="updated_at")
    direction: str = Field(default="desc")


# Made with ❤️ by codx-junior
