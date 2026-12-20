"""Natural-language Goal Understanding, timeframe parsing, and structured DAG planner."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass(slots=True)
class PlannedTaskSpec:
    task_uid: str
    milestone_index: int
    title: str
    description: str
    priority: str
    weight: float
    estimated_minutes: int
    scheduled_date: date
    deadline: date
    dependencies: list[str]
    required_resources: list[str]
    expected_result: str
    action_type: str = "manual"
    action_payload: dict[str, str] = field(default_factory=dict)
    requires_internet: bool = False
    requires_user_action: bool = True


@dataclass(slots=True)
class PlannedMilestoneSpec:
    milestone_uid: str
    title: str
    description: str
    order_index: int
    target_date: date
    success_criteria: str


@dataclass(slots=True)
class StructuredGoalPlan:
    raw_input: str
    title: str
    description: str
    domain: str
    expected_final_output: str
    start_date: date
    target_date: date
    priority: str
    achievable: bool
    achievability_notes: str
    assumptions: list[str]
    clarifications: list[str]
    required_resources: list[str]
    completion_criteria: list[str]
    potential_blockers: list[str]
    milestones: list[PlannedMilestoneSpec]
    tasks: list[PlannedTaskSpec]


def detect_goal_domain(text: str) -> str:
    low = text.lower()
    if any(
        k in low for k in ("python", "app", "full-stack", "code", "project", "api", "software", "build", "bug")
    ):
        return "coding"
    if any(
        k in low
        for k in ("learn", "sql", "exam", "physics", "study", "course", "syllabus", "practice", "assignment")
    ):
        return "learning"
    if any(k in low for k in ("research", "paper", "literature", "survey", "report", "analyze", "analysis")):
        return "research"
    if any(k in low for k in ("teach", "lesson", "worksheet", "curriculum", "lecture", "class")):
        return "teaching"
    if any(k in low for k in ("productivity", "habit", "routine", "focus", "schedule", "organize")):
        return "productivity"
    return "general"


def parse_timeframe_days(text: str, today: date) -> tuple[int, bool]:
    """Extract duration in days from natural language; returns (days, was_explicit)."""
    low = text.lower()
    m_days = re.search(r"(\d+)\s*days?", low)
    if m_days:
        return max(1, min(365, int(m_days.group(1)))), True
    m_weeks = re.search(r"(\d+)\s*weeks?", low)
    if m_weeks:
        return max(1, min(365, int(m_weeks.group(1)) * 7)), True
    m_months = re.search(r"(\d+)\s*months?", low)
    if m_months:
        return max(7, min(365, int(m_months.group(1)) * 30)), True
    if "tomorrow" in low:
        return 1, True
    if "today" in low:
        return 1, True
    m_iso = re.search(r"(\d{4}-\d{2}-\d{2})", low)
    if m_iso:
        try:
            target = date.fromisoformat(m_iso.group(1))
            delta = (target - today).days
            return max(1, delta), True
        except ValueError:
            pass
    return 7, False


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug[:36] or "vortex_goal"


class GoalPlanner:
    """Converts natural-language goals into verifiable milestones and weighted task DAGs."""

    def build_plan(
        self,
        raw_goal: str,
        *,
        goal_uid: str,
        priority: str | None = None,
        start: date | None = None,
    ) -> StructuredGoalPlan:
        clean_goal = raw_goal.strip()
        if not clean_goal:
            raise ValueError("Goal description cannot be empty")

        today = start or date.today()
        days, explicit_tf = parse_timeframe_days(clean_goal, today)
        target_date = today + timedelta(days=days)
        domain = detect_goal_domain(clean_goal)
        inferred_prio = priority or ("HIGH" if days <= 3 or "exam" in clean_goal.lower() else "MEDIUM")
        title = clean_goal[0].upper() + clean_goal[1:]
        if len(title) > 120:
            title = title[:117] + "..."

        assumptions: list[str] = []
        clarifications: list[str] = []
        if not explicit_tf:
            assumptions.append(
                f"No explicit deadline specified; defaulted to a {days}-day schedule ending {target_date.isoformat()}."
            )
            clarifications.append("What is your exact target completion date or daily available hours?")

        slug = _slugify(clean_goal)

        if domain == "coding":
            expected_output = (
                f"Working codebase inside workspace/projects/{slug}, verified automated tests, and README.md"
            )
            resources = ["Python 3.11 / VS Code", f"workspace/projects/{slug}", "Local pytest runner"]
            criteria = [
                "Project workspace & source files created cleanly",
                "Core functionality runs without runtime errors",
                "Automated checks/tests pass with recorded evidence",
                "README.md documents usage & results",
            ]
            blockers = ["Missing third-party packages if offline", "Unclear feature scope or edge cases"]
            clarifications.append("Which language, framework, or key features are required for the final build?")
            templates = [
                (
                    "Scope & Architecture Spec",
                    "Define requirements, modules, and test cases.",
                    1.5,
                    30,
                    "write_plan_doc",
                    {"slug": slug},
                    False,
                    False,
                ),
                (
                    "Initialize Workspace & Starter Code",
                    "Create isolated project directory and core entry point.",
                    2.0,
                    45,
                    "scaffold_workspace",
                    {"slug": slug},
                    False,
                    False,
                ),
                (
                    "Implement Core Features",
                    "Build primary application logic iteratively.",
                    3.5,
                    90,
                    "manual",
                    {},
                    False,
                    True,
                ),
                (
                    "Verify Execution & Automated Tests",
                    "Run project test suite and record actual test output.",
                    2.0,
                    45,
                    "verify_project",
                    {"slug": slug},
                    False,
                    True,
                ),
                (
                    "Finalize Documentation & Summary",
                    "Complete README.md and package final deliverables.",
                    1.0,
                    30,
                    "write_readme",
                    {"slug": slug},
                    False,
                    False,
                ),
            ]
        elif domain == "learning":
            expected_output = f"Completed syllabus notes in workspace/outputs/{slug}_notes.md and verified self-assessment results"
            resources = [
                "Study syllabus / textbook",
                "Local practice exercises",
                f"workspace/outputs/{slug}_notes.md",
            ]
            criteria = [
                "Core syllabus topics mapped into daily study blocks",
                "Hands-on practice exercises completed with notes",
                "Practice assessment / mock quiz verified with score evidence",
            ]
            blockers = ["Missed daily practice window", "Difficult topics needing extra review"]
            clarifications.append("What is your current baseline knowledge level and daily study capacity?")
            templates = [
                (
                    "Audit Syllabus & Identify Weak Topics",
                    "List all topics and prioritize high-weight concepts.",
                    1.5,
                    30,
                    "write_plan_doc",
                    {"slug": slug},
                    False,
                    False,
                ),
                (
                    "Core Concept Study Session 1",
                    "Study foundational concepts and summarize key formulas/patterns.",
                    2.5,
                    60,
                    "manual",
                    {},
                    False,
                    True,
                ),
                (
                    "Hands-On Practice & Problem Drills",
                    "Solve daily exercises and log errors/insights.",
                    3.0,
                    60,
                    "manual",
                    {},
                    False,
                    True,
                ),
                (
                    "Mock Assessment & Verification",
                    "Complete timed practice test and record actual score evidence.",
                    2.0,
                    45,
                    "manual",
                    {},
                    False,
                    True,
                ),
                (
                    "Revision & Summary Notes",
                    "Consolidate final revision sheet.",
                    1.0,
                    30,
                    "manual",
                    {},
                    False,
                    True,
                ),
            ]
        elif domain == "research":
            expected_output = (
                f"Structured research report with cited references saved to workspace/outputs/{slug}_report.md"
            )
            resources = ["Reference literature / local notes", f"workspace/outputs/{slug}_report.md"]
            criteria = [
                "Research questions & hypotheses defined",
                "Evidence and references compiled accurately",
                "Final structured report reviewed and exported",
            ]
            blockers = ["Offline mode limits external web lookup if papers aren't cached locally"]
            templates = [
                (
                    "Define Research Questions & Outline",
                    "Frame scope, key questions, and bibliography criteria.",
                    1.5,
                    30,
                    "write_plan_doc",
                    {"slug": slug},
                    False,
                    False,
                ),
                (
                    "Gather Sources & Notes",
                    "Collect verified references and extract structured findings.",
                    3.5,
                    75,
                    "manual",
                    {},
                    True,
                    True,
                ),
                (
                    "Synthesize Analysis & Citations",
                    "Draft findings separating verified facts from open hypotheses.",
                    3.0,
                    60,
                    "manual",
                    {},
                    False,
                    True,
                ),
                (
                    "Review & Finalize Report",
                    "Verify citations and export final research summary.",
                    2.0,
                    40,
                    "manual",
                    {},
                    False,
                    True,
                ),
            ]
        elif domain == "teaching":
            expected_output = (
                f"Lesson plan, practice worksheets, and assessment rubric saved under workspace/outputs/{slug}"
            )
            resources = ["Topic curriculum outline", f"workspace/outputs/{slug}"]
            criteria = [
                "Learning objectives & lesson sequence structured",
                "Practice worksheets & answer key created",
                "Assessment rubric verified",
            ]
            blockers = ["Unspecified student grade/level"]
            clarifications.append("What student level and session duration is this lesson for?")
            templates = [
                (
                    "Define Learning Objectives & Outline",
                    "Align lesson outcomes and timing.",
                    2.0,
                    35,
                    "write_plan_doc",
                    {"slug": slug},
                    False,
                    False,
                ),
                (
                    "Draft Lesson Plan & Examples",
                    "Write clear step-by-step teaching guide.",
                    3.0,
                    55,
                    "manual",
                    {},
                    False,
                    True,
                ),
                (
                    "Create Practice Worksheets & Assessment",
                    "Author exercises and grading rubric.",
                    3.0,
                    50,
                    "manual",
                    {},
                    False,
                    True,
                ),
                ("Final Review & Packaging", "Verify materials completeness.", 2.0, 30, "manual", {}, False, True),
            ]
        else:
            expected_output = f"Verified goal completion deliverables and report in reports/goals/{goal_uid}"
            resources = ["Local VORTEX workspace", "Personal Memory & Activity logs"]
            criteria = [
                "All milestone tasks completed with verifiable evidence",
                "Final deliverables reviewed by user",
            ]
            blockers = ["Unforeseen schedule interruptions"]
            templates = [
                (
                    "Clarify Scope & Success Criteria",
                    "Confirm concrete target outcome and constraints.",
                    1.5,
                    25,
                    "write_plan_doc",
                    {"slug": slug},
                    False,
                    False,
                ),
                (
                    "Execute Core Milestone Work",
                    "Complete primary planned steps sequentially.",
                    4.0,
                    60,
                    "manual",
                    {},
                    False,
                    True,
                ),
                (
                    "Review Output & Verify Evidence",
                    "Check actual results against expected criteria.",
                    2.5,
                    35,
                    "manual",
                    {},
                    False,
                    True,
                ),
                (
                    "Generate Final Deliverable Report",
                    "Compile outcomes, lessons, and next recommendations.",
                    2.0,
                    25,
                    "manual",
                    {},
                    False,
                    True,
                ),
            ]

        total_est_minutes = sum(t[3] for t in templates)
        achievable = True
        achievability_notes = (
            f"Achievable within {days} day(s) (~{total_est_minutes / max(1, days):.0f} min/day estimated)."
        )
        if days == 1 and ("full-stack" in clean_goal.lower() or total_est_minutes > 240):
            achievable = False
            achievability_notes = f"Aggressive timeline: ~{total_est_minutes} min estimated in 1 day. Consider extending target date or narrowing scope."

        # Group into 3 clean milestones spanning [today .. target_date]
        milestones = [
            PlannedMilestoneSpec(
                milestone_uid=f"{goal_uid}_m1",
                title="Foundation & Scoping",
                description="Clarify outcomes, initialize resources, and lock baseline plan.",
                order_index=0,
                target_date=today + timedelta(days=max(0, days // 3)),
                success_criteria="Initial setup and scope artifacts verified",
            ),
            PlannedMilestoneSpec(
                milestone_uid=f"{goal_uid}_m2",
                title="Core Execution",
                description="Complete primary domain work and iterative checks.",
                order_index=1,
                target_date=today + timedelta(days=max(0, (2 * days) // 3)),
                success_criteria="Primary deliverables built/practiced with concrete evidence",
            ),
            PlannedMilestoneSpec(
                milestone_uid=f"{goal_uid}_m3",
                title="Verification & Final Deliverable",
                description="Verify completion criteria and generate final goal report.",
                order_index=2,
                target_date=target_date,
                success_criteria="All completion criteria verified",
            ),
        ]

        tasks: list[PlannedTaskSpec] = []
        n_tasks = len(templates)
        for idx, (t_title, t_desc, weight, mins, act_type, payload, req_net, req_user) in enumerate(templates):
            t_uid = f"{goal_uid}_t{idx + 1:02d}"
            m_idx = 0 if idx == 0 else (2 if idx == n_tasks - 1 else 1)
            day_offset = int((idx / max(1, n_tasks - 1)) * max(0, days))
            sched = min(target_date, today + timedelta(days=day_offset))
            deps = [tasks[-1].task_uid] if tasks else []
            tasks.append(
                PlannedTaskSpec(
                    task_uid=t_uid,
                    milestone_index=m_idx,
                    title=t_title,
                    description=t_desc,
                    priority=inferred_prio,
                    weight=weight,
                    estimated_minutes=mins,
                    scheduled_date=sched,
                    deadline=min(target_date, sched + timedelta(days=1)),
                    dependencies=deps,
                    required_resources=list(resources[:2]),
                    expected_result=f"{t_title} verified with tangible output",
                    action_type=act_type,
                    action_payload=dict(payload),
                    requires_internet=req_net,
                    requires_user_action=req_user,
                )
            )

        return StructuredGoalPlan(
            raw_input=clean_goal,
            title=title,
            description=f"Structured execution plan for: {clean_goal}",
            domain=domain,
            expected_final_output=expected_output,
            start_date=today,
            target_date=target_date,
            priority=inferred_prio,
            achievable=achievable,
            achievability_notes=achievability_notes,
            assumptions=assumptions,
            clarifications=clarifications,
            required_resources=resources,
            completion_criteria=criteria,
            potential_blockers=blockers,
            milestones=milestones,
            tasks=tasks,
        )
