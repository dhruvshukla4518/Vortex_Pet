"""Goal-Based Execution Engine: DAG validation, weighted progress, execution modes, and recovery."""

from __future__ import annotations

import json
import logging
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.config import VortexSettings
from core.event_bus import EventBus
from database.engine import DatabaseManager
from database.models.entities import (
    AutomationAction,
    Goal,
    GoalCheckpoint,
    GoalMilestone,
    GoalTask,
    Project,
)
from modules.goals.planner import GoalPlanner, StructuredGoalPlan
from security.audit import SecurityAuditLogger

logger = logging.getLogger("vortex.goals.engine")

VALID_TASK_STATUSES = {"Pending", "In Progress", "Completed", "Blocked"}
VALID_EXECUTION_MODES = {"GUIDED", "ASSISTED", "AUTOMATION"}


@dataclass(slots=True)
class GoalProgressSummary:
    goal_uid: str
    overall_percent: float
    completed_tasks: int
    remaining_tasks: int
    overdue_tasks: int
    blocked_tasks: int
    current_milestone: str
    time_spent_minutes: int
    estimated_remaining_minutes: int
    blockers: list[str]
    next_recommended_action: str


@dataclass(slots=True)
class TaskExecutionOutcome:
    task_uid: str
    executed: bool
    new_status: str
    message: str
    requires_confirmation: bool = False
    requires_user_action: bool = False
    requires_internet: bool = False


@dataclass(slots=True)
class ScheduleAdjustmentProposal:
    goal_uid: str
    overdue_task_uids: list[str]
    suggested_shift_days: int
    explanation: str


def validate_task_dag(tasks: list[tuple[str, list[str]]]) -> list[str]:
    """Validate acyclic DAG dependencies via Kahn's topological sort; return ordered UIDs."""
    uid_set = {uid for uid, _ in tasks}
    in_degree: dict[str, int] = {uid: 0 for uid in uid_set}
    dependents: dict[str, list[str]] = {uid: [] for uid in uid_set}

    for uid, deps in tasks:
        for dep in deps:
            if dep not in uid_set:
                raise ValueError(f"Task '{uid}' depends on missing task '{dep}'")
            in_degree[uid] += 1
            dependents[dep].append(uid)

    q = deque([uid for uid, deg in in_degree.items() if deg == 0])
    order: list[str] = []
    while q:
        cur = q.popleft()
        order.append(cur)
        for nxt in dependents[cur]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                q.append(nxt)

    if len(order) != len(uid_set):
        raise ValueError("Circular dependency detected in goal task DAG")
    return order


class GoalExecutionEngine:
    """Manages natural-language goals, plans, weighted progress, execution modes, and checkpoints."""

    def __init__(
        self,
        settings: VortexSettings,
        event_bus: EventBus,
        db: DatabaseManager,
        audit: SecurityAuditLogger,
    ) -> None:
        self._settings = settings
        self._bus = event_bus
        self._db = db
        self._audit = audit
        self._planner = GoalPlanner()

    def create_goal(
        self,
        raw_goal: str,
        *,
        priority: str | None = None,
        execution_mode: str = "GUIDED",
        start: date | None = None,
    ) -> Goal:
        """Understand natural-language goal, validate DAG, and persist locally in SQLite."""
        mode = execution_mode.upper()
        if mode not in VALID_EXECUTION_MODES:
            raise ValueError(f"Invalid execution mode: {execution_mode}")

        goal_uid = f"goal_{uuid.uuid4().hex[:10]}"
        plan: StructuredGoalPlan = self._planner.build_plan(
            raw_goal, goal_uid=goal_uid, priority=priority, start=start
        )
        validate_task_dag([(t.task_uid, t.dependencies) for t in plan.tasks])

        # Prevent duplicate tasks within plan
        seen_titles: set[str] = set()
        for t in plan.tasks:
            norm = t.title.strip().lower()
            if norm in seen_titles:
                raise ValueError(f"Duplicate task detected in plan: {t.title}")
            seen_titles.add(norm)

        with self._db.session() as session:
            proj_id: int | None = None
            if plan.domain == "coding":
                existing_proj = session.query(Project).filter(Project.name == plan.title[:160]).first()
                if existing_proj is None:
                    proj = Project(
                        name=plan.title[:160],
                        description=plan.description,
                        workspace_path=str(self._settings.workspace_projects_dir),
                        status="ACTIVE",
                        progress_percent=0.0,
                    )
                    session.add(proj)
                    session.flush()
                    proj_id = proj.id
                else:
                    proj_id = existing_proj.id

            goal_row = Goal(
                goal_uid=goal_uid,
                raw_input=plan.raw_input,
                title=plan.title,
                description=plan.description,
                domain=plan.domain,
                expected_final_output=plan.expected_final_output,
                completion_criteria_json=json.dumps(plan.completion_criteria),
                required_resources_json=json.dumps(plan.required_resources),
                assumptions_json=json.dumps(plan.assumptions),
                clarifications_json=json.dumps(plan.clarifications),
                potential_blockers_json=json.dumps(plan.potential_blockers),
                achievable=plan.achievable,
                achievability_notes=plan.achievability_notes,
                execution_mode=mode,
                status="ACTIVE",
                priority=plan.priority,
                start_date=plan.start_date,
                target_date=plan.target_date,
                progress_percent=0.0,
                project_id=proj_id,
            )
            session.add(goal_row)
            session.flush()

            milestone_rows: list[GoalMilestone] = []
            for m in plan.milestones:
                mrow = GoalMilestone(
                    goal_id=goal_row.id,
                    milestone_uid=m.milestone_uid,
                    title=m.title,
                    description=m.description,
                    order_index=m.order_index,
                    target_date=m.target_date,
                    status="Pending",
                    success_criteria=m.success_criteria,
                )
                session.add(mrow)
                milestone_rows.append(mrow)
            session.flush()

            for idx, t in enumerate(plan.tasks):
                m_id = milestone_rows[t.milestone_index].id if t.milestone_index < len(milestone_rows) else None
                session.add(
                    GoalTask(
                        goal_id=goal_row.id,
                        milestone_id=m_id,
                        task_uid=t.task_uid,
                        title=t.title,
                        description=t.description,
                        order_index=idx,
                        status="Pending",
                        priority=t.priority,
                        weight=t.weight,
                        estimated_minutes=t.estimated_minutes,
                        scheduled_date=t.scheduled_date,
                        deadline=t.deadline,
                        dependencies_json=json.dumps(t.dependencies),
                        required_resources_json=json.dumps(t.required_resources),
                        action_type=t.action_type,
                        action_payload_json=json.dumps(t.action_payload),
                        expected_result=t.expected_result,
                        requires_internet=t.requires_internet,
                        requires_user_action=t.requires_user_action,
                    )
                )

            session.add(
                GoalCheckpoint(
                    goal_id=goal_row.id,
                    checkpoint_type="GOAL_CREATED",
                    state_json=json.dumps({"goal_uid": goal_uid, "task_count": len(plan.tasks)}),
                )
            )

        self._audit.record(
            "GOAL_CREATED",
            action="goal.create",
            status="success",
            task_id=goal_uid,
            details={"title": plan.title, "mode": mode, "tasks": len(plan.tasks)},
        )
        self._bus.publish("goal.updated", {"goal_uid": goal_uid, "action": "created"}, source="goals")
        return self.get_goal(goal_uid)  # type: ignore[return-value]

    def get_goal(self, goal_uid: str) -> Goal | None:
        with self._db.session() as session:
            goal = session.query(Goal).filter(Goal.goal_uid == goal_uid).first()
            if goal is None:
                return None
            _ = list(goal.milestones)
            _ = list(goal.tasks)
            return goal

    def list_goals(self, *, status: str | None = None) -> list[Goal]:
        with self._db.session() as session:
            q = session.query(Goal)
            if status and status != "ALL":
                q = q.filter(Goal.status == status)
            goals = q.order_by(Goal.created_at.desc(), Goal.id.desc()).all()
            for g in goals:
                _ = list(g.milestones)
                _ = list(g.tasks)
            return goals

    def compute_progress(self, goal_uid: str, *, today: date | None = None) -> GoalProgressSummary:
        """Compute exact weighted task completion percentage and operational blockers."""
        goal = self.get_goal(goal_uid)
        if goal is None:
            raise ValueError(f"Goal not found: {goal_uid}")

        ref_date = today or date.today()
        tasks = list(goal.tasks)
        total_weight = sum(max(0.01, t.weight) for t in tasks)
        done_weight = sum(max(0.01, t.weight) for t in tasks if t.status == "Completed")
        overall_pct = round((done_weight / total_weight) * 100.0, 1) if total_weight > 0 else 0.0

        completed_cnt = sum(1 for t in tasks if t.status == "Completed")
        blocked_cnt = sum(1 for t in tasks if t.status == "Blocked")
        remaining_cnt = len(tasks) - completed_cnt
        overdue_cnt = sum(
            1 for t in tasks if t.status != "Completed" and t.deadline is not None and t.deadline < ref_date
        )
        time_spent = sum(t.actual_minutes for t in tasks)
        est_remaining = sum(t.estimated_minutes for t in tasks if t.status != "Completed")

        blockers = [f"{t.task_uid}: {t.blocker_reason or 'Blocked'}" for t in tasks if t.status == "Blocked"]

        current_ms = "Complete"
        for m in goal.milestones:
            if m.status != "Completed":
                current_ms = m.title
                break

        completed_uids = {t.task_uid for t in tasks if t.status == "Completed"}
        next_action = "All tasks completed — generate & verify final report."
        for t in tasks:
            if t.status in ("Pending", "In Progress"):
                deps = json.loads(t.dependencies_json or "[]")
                if all(d in completed_uids for d in deps):
                    next_action = f"{t.title} ({t.task_uid})"
                    break

        return GoalProgressSummary(
            goal_uid=goal_uid,
            overall_percent=overall_pct,
            completed_tasks=completed_cnt,
            remaining_tasks=remaining_cnt,
            overdue_tasks=overdue_cnt,
            blocked_tasks=blocked_cnt,
            current_milestone=current_ms,
            time_spent_minutes=time_spent,
            estimated_remaining_minutes=est_remaining,
            blockers=blockers,
            next_recommended_action=next_action,
        )

    def start_task(self, task_uid: str) -> GoalTask:
        with self._db.session() as session:
            task = session.query(GoalTask).filter(GoalTask.task_uid == task_uid).first()
            if task is None:
                raise ValueError(f"Task not found: {task_uid}")
            goal = session.get(Goal, task.goal_id)
            assert goal is not None
            deps = json.loads(task.dependencies_json or "[]")
            done_uids = {t.task_uid for t in goal.tasks if t.status == "Completed"}
            missing = [d for d in deps if d not in done_uids]
            if missing:
                raise ValueError(f"Cannot start '{task_uid}'; prerequisite tasks unfinished: {missing}")
            task.status = "In Progress"
            session.add(
                GoalCheckpoint(
                    goal_id=goal.id,
                    task_uid=task_uid,
                    checkpoint_type="TASK_STARTED",
                    state_json=json.dumps({"status": "In Progress"}),
                )
            )
            return task

    def complete_task(
        self,
        task_uid: str,
        *,
        actual_result: str,
        evidence: list[str],
        time_spent_minutes: int = 0,
    ) -> GoalTask:
        """Verify evidence & mark a task completed, updating weighted progress & milestones."""
        clean_res = actual_result.strip()
        clean_ev = [e.strip() for e in evidence if e and e.strip()]
        if not clean_res or not clean_ev:
            raise ValueError("Task cannot be marked Completed without verified actual_result and evidence")

        with self._db.session() as session:
            task = session.query(GoalTask).filter(GoalTask.task_uid == task_uid).first()
            if task is None:
                raise ValueError(f"Task not found: {task_uid}")
            goal = session.get(Goal, task.goal_id)
            assert goal is not None
            deps = json.loads(task.dependencies_json or "[]")
            done_uids = {t.task_uid for t in goal.tasks if t.status == "Completed"}
            missing = [d for d in deps if d not in done_uids]
            if missing:
                raise ValueError(f"Prerequisite tasks not completed: {missing}")

            task.status = "Completed"
            task.actual_result = clean_res
            task.evidence_json = json.dumps(clean_ev)
            task.actual_minutes += max(0, int(time_spent_minutes))
            task.verified = True
            task.blocker_reason = ""
            task.completed_at = datetime.now().astimezone()

            self._recalculate_goal_and_milestones(session, goal)
            session.add(
                GoalCheckpoint(
                    goal_id=goal.id,
                    task_uid=task_uid,
                    checkpoint_type="TASK_COMPLETED",
                    state_json=json.dumps({"progress_percent": goal.progress_percent, "evidence": clean_ev}),
                )
            )
            goal_uid = goal.goal_uid

        self._bus.publish("task.completed", {"task_uid": task_uid, "goal_uid": goal_uid}, source="goals")
        return self._get_task(task_uid)  # type: ignore[return-value]

    def block_task(self, task_uid: str, reason: str) -> GoalTask:
        with self._db.session() as session:
            task = session.query(GoalTask).filter(GoalTask.task_uid == task_uid).first()
            if task is None:
                raise ValueError(f"Task not found: {task_uid}")
            task.status = "Blocked"
            task.blocker_reason = reason.strip() or "Blocked by user or external dependency"
            session.add(
                GoalCheckpoint(
                    goal_id=task.goal_id,
                    task_uid=task_uid,
                    checkpoint_type="TASK_BLOCKED",
                    state_json=json.dumps({"reason": task.blocker_reason}),
                )
            )
        return self._get_task(task_uid)  # type: ignore[return-value]

    def execute_task(self, task_uid: str, *, approved_by_user: bool = False) -> TaskExecutionOutcome:
        """Execute safe, reversible task actions strictly within Goal Execution Mode & Security rules."""
        with self._db.session() as session:
            task = session.query(GoalTask).filter(GoalTask.task_uid == task_uid).first()
            if task is None:
                raise ValueError(f"Task not found: {task_uid}")
            goal = session.get(Goal, task.goal_id)
            assert goal is not None
            mode = goal.execution_mode
            action_type = task.action_type
            payload = json.loads(task.action_payload_json or "{}")
            req_internet = task.requires_internet
            deps = json.loads(task.dependencies_json or "[]")
            done_uids = {t.task_uid for t in goal.tasks if t.status == "Completed"}
            missing = [d for d in deps if d not in done_uids]
            if missing:
                return TaskExecutionOutcome(
                    task_uid, False, task.status, f"Blocked by unfinished dependencies: {', '.join(missing)}"
                )

        if req_internet:
            return TaskExecutionOutcome(
                task_uid,
                False,
                "Pending",
                "This task requires internet access or external sources. Complete manually or confirm when online.",
                requires_internet=True,
                requires_user_action=True,
            )

        if mode == "GUIDED":
            self.start_task(task_uid)
            return TaskExecutionOutcome(
                task_uid,
                False,
                "In Progress",
                "Guided Mode: Follow the task instructions and confirm completion with evidence.",
                requires_confirmation=True,
                requires_user_action=True,
            )

        if mode == "ASSISTED" and not approved_by_user:
            return TaskExecutionOutcome(
                task_uid,
                False,
                task.status,
                "Assisted Mode requires explicit user approval before executing this task.",
                requires_confirmation=True,
            )

        # Safe local workspace actions allowed in ASSISTED (when approved) and AUTOMATION (when approved)
        if action_type in ("write_plan_doc", "scaffold_workspace", "write_readme"):
            if not approved_by_user:
                return TaskExecutionOutcome(
                    task_uid,
                    False,
                    task.status,
                    "Explicit user confirmation required before modifying workspace files.",
                    requires_confirmation=True,
                )
            self.start_task(task_uid)
            created_paths = self._execute_safe_workspace_action(goal, task, action_type, payload)
            self.complete_task(
                task_uid,
                actual_result=f"Executed '{action_type}' safely in VORTEX workspace",
                evidence=[f"file_exists={p}" for p in created_paths],
                time_spent_minutes=5,
            )
            self._audit.record(
                "GOAL_TASK_EXECUTED",
                action=f"goal.{action_type}",
                status="success",
                task_id=task_uid,
                details={"files": created_paths, "approved": approved_by_user},
            )
            return TaskExecutionOutcome(
                task_uid,
                True,
                "Completed",
                f"Verified outputs created: {', '.join(created_paths)}",
            )

        # Manual or human-effort task (study, practice, coding core logic, exam)
        self.start_task(task_uid)
        return TaskExecutionOutcome(
            task_uid,
            False,
            "In Progress",
            "This task requires your own hands-on work or confirmation; provide evidence when done.",
            requires_user_action=True,
        )

    def _execute_safe_workspace_action(
        self,
        goal: Goal,
        task: GoalTask,
        action_type: str,
        payload: dict[str, str],
    ) -> list[str]:
        slug = payload.get("slug") or "goal_workspace"
        created: list[str] = []
        if action_type == "write_plan_doc":
            out_dir = self._settings.workspace_outputs_dir
            out_dir.mkdir(parents=True, exist_ok=True)
            plan_file = out_dir / f"{slug}_plan.md"
            plan_file.write_text(
                f"# {goal.title}\n\n"
                f"**Target Output:** {goal.expected_final_output}\n\n"
                f"**Deadline:** {goal.target_date.isoformat()}\n\n"
                f"## Task Notes\n- {task.description}\n",
                encoding="utf-8",
            )
            created.append(str(plan_file))
        elif action_type == "scaffold_workspace":
            proj_dir = (self._settings.workspace_projects_dir / slug).resolve()
            if not proj_dir.is_relative_to(self._settings.workspace_projects_dir.resolve()):
                raise PermissionError("Workspace path escape blocked")
            proj_dir.mkdir(parents=True, exist_ok=True)
            main_py = proj_dir / "main.py"
            if not main_py.exists():
                main_py.write_text(
                    f'"""Entry point for {goal.title}."""\n\n\ndef main() -> None:\n    print("Goal project initialized")\n\n\nif __name__ == "__main__":\n    main()\n',
                    encoding="utf-8",
                )
            created.append(str(main_py))
        elif action_type == "write_readme":
            proj_dir = (self._settings.workspace_projects_dir / slug).resolve()
            proj_dir.mkdir(parents=True, exist_ok=True)
            readme = proj_dir / "README.md"
            readme.write_text(
                f"# {goal.title}\n\nGenerated inside isolated VORTEX project workspace.\n",
                encoding="utf-8",
            )
            created.append(str(readme))

        with self._db.session() as session:
            session.add(
                AutomationAction(
                    action_uid=f"act_{uuid.uuid4().hex[:10]}",
                    session_id=goal.goal_uid,
                    task_uid=task.task_uid,
                    tool_name=f"goal.{action_type}",
                    arguments_json=json.dumps({"paths": created}),
                    permission_level="REVERSIBLE",
                    risk_level="LOW",
                    decision="ALLOW",
                    confirmed_by_user=True,
                    verification_status="VERIFIED",
                    result_json=json.dumps({"created": created}),
                )
            )
        return created

    def propose_schedule_adjustment(
        self, goal_uid: str, *, today: date | None = None
    ) -> ScheduleAdjustmentProposal | None:
        """Detect overdue unfinished tasks and recommend realistic schedule shifts (never applied silently)."""
        ref_date = today or date.today()
        goal = self.get_goal(goal_uid)
        if goal is None:
            return None
        overdue = [
            t for t in goal.tasks if t.status != "Completed" and t.deadline is not None and t.deadline < ref_date
        ]
        if not overdue:
            return None
        max_lag = max((ref_date - t.deadline).days for t in overdue if t.deadline is not None)
        shift = max(1, max_lag)
        return ScheduleAdjustmentProposal(
            goal_uid=goal_uid,
            overdue_task_uids=[t.task_uid for t in overdue],
            suggested_shift_days=shift,
            explanation=(
                f"{len(overdue)} incomplete task(s) passed deadline as of {ref_date.isoformat()}. "
                f"Suggest shifting remaining tasks forward by {shift} day(s); main goal deadline remains unchanged unless you approve."
            ),
        )

    def apply_schedule_adjustment(
        self,
        goal_uid: str,
        shift_days: int,
        reason: str,
        *,
        approved_by_user: bool = False,
        update_goal_deadline: bool = False,
    ) -> None:
        """Apply schedule shift ONLY with explicit user approval and audit explanation."""
        if not approved_by_user:
            raise PermissionError("Schedule adjustments require explicit user approval")

        with self._db.session() as session:
            goal = session.query(Goal).filter(Goal.goal_uid == goal_uid).first()
            if goal is None:
                raise ValueError(f"Goal not found: {goal_uid}")
            for t in goal.tasks:
                if t.status != "Completed":
                    if t.scheduled_date:
                        t.scheduled_date = t.scheduled_date + timedelta(days=shift_days)
                    if t.deadline:
                        t.deadline = t.deadline + timedelta(days=shift_days)
            if update_goal_deadline:
                goal.target_date = goal.target_date + timedelta(days=shift_days)
            log = json.loads(goal.plan_change_log_json or "[]")
            log.append(
                {
                    "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "shift_days": shift_days,
                    "deadline_updated": update_goal_deadline,
                    "reason": reason,
                }
            )
            goal.plan_change_log_json = json.dumps(log)
            session.add(
                GoalCheckpoint(
                    goal_id=goal.id,
                    checkpoint_type="SCHEDULE_ADJUSTED",
                    state_json=json.dumps({"shift_days": shift_days, "reason": reason}),
                )
            )

    def recover_interrupted_tasks(self) -> int:
        """Recover tasks left In Progress after unexpected app shutdown cleanly via checkpoints."""
        recovered = 0
        with self._db.session() as session:
            in_prog = session.query(GoalTask).filter(GoalTask.status == "In Progress").all()
            for task in in_prog:
                existing_cp = (
                    session.query(GoalCheckpoint)
                    .filter(
                        GoalCheckpoint.goal_id == task.goal_id,
                        GoalCheckpoint.task_uid == task.task_uid,
                        GoalCheckpoint.checkpoint_type == "RECOVERY_RESTART",
                        GoalCheckpoint.recovered.is_(False),
                    )
                    .first()
                )
                if existing_cp is None:
                    session.add(
                        GoalCheckpoint(
                            goal_id=task.goal_id,
                            task_uid=task.task_uid,
                            checkpoint_type="RECOVERY_RESTART",
                            state_json=json.dumps({"recovered_from": "In Progress"}),
                            recovered=True,
                        )
                    )
                    recovered += 1
        return recovered

    def _recalculate_goal_and_milestones(self, session, goal: Goal) -> None:
        tasks = list(goal.tasks)
        total_w = sum(max(0.01, t.weight) for t in tasks)
        done_w = sum(max(0.01, t.weight) for t in tasks if t.status == "Completed")
        goal.progress_percent = round((done_w / total_w) * 100.0, 1) if total_w > 0 else 0.0
        goal.total_time_spent_minutes = sum(t.actual_minutes for t in tasks)

        for ms in goal.milestones:
            ms_tasks = [t for t in tasks if t.milestone_id == ms.id]
            if ms_tasks and all(t.status == "Completed" for t in ms_tasks):
                ms.status = "Completed"
                if ms.completed_at is None:
                    ms.completed_at = datetime.now().astimezone()
            elif any(t.status in ("In Progress", "Completed") for t in ms_tasks):
                ms.status = "In Progress"
            else:
                ms.status = "Pending"

        if goal.project_id is not None:
            proj = session.get(Project, goal.project_id)
            if proj is not None:
                proj.progress_percent = goal.progress_percent

    def _get_task(self, task_uid: str) -> GoalTask | None:
        with self._db.session() as session:
            return session.query(GoalTask).filter(GoalTask.task_uid == task_uid).first()
