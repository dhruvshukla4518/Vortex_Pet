"""Goal completion verification and final PDF/Markdown/JSON deliverable reporting."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from fpdf import FPDF

from app.config import VortexSettings
from database.engine import DatabaseManager
from database.models.entities import Goal, ReportRecord
from modules.goals.engine import GoalExecutionEngine


@dataclass(slots=True)
class GoalVerificationReport:
    verified: bool
    unmet_tasks: list[str]
    unverified_tasks: list[str]
    summary_message: str


@dataclass(slots=True)
class GeneratedGoalReport:
    goal_uid: str
    final_status: str
    markdown_path: Path | None
    json_path: Path | None
    pdf_path: Path | None
    sha256_checksum: str


class GoalReportGenerator:
    """Verifies goal completion criteria and exports final reports to PDF, Markdown, and JSON."""

    def __init__(
        self,
        settings: VortexSettings,
        db: DatabaseManager,
        engine: GoalExecutionEngine,
    ) -> None:
        self._settings = settings
        self._db = db
        self._engine = engine

    def verify_goal_completion(self, goal_uid: str) -> GoalVerificationReport:
        goal = self._engine.get_goal(goal_uid)
        if goal is None:
            raise ValueError(f"Goal not found: {goal_uid}")
        unmet = [f"{t.task_uid}: {t.title} ({t.status})" for t in goal.tasks if t.status != "Completed"]
        unverified = [f"{t.task_uid}: {t.title}" for t in goal.tasks if t.status == "Completed" and not t.verified]
        verified = len(unmet) == 0 and len(unverified) == 0
        msg = (
            "All tasks completed and independently verified."
            if verified
            else f"{len(unmet)} incomplete task(s), {len(unverified)} unverified task(s)."
        )
        return GoalVerificationReport(
            verified=verified, unmet_tasks=unmet, unverified_tasks=unverified, summary_message=msg
        )

    def generate_final_report(
        self,
        goal_uid: str,
        *,
        mark_completed_if_verified: bool = True,
        formats: tuple[str, ...] = ("pdf", "md", "json"),
    ) -> GeneratedGoalReport:
        goal = self._engine.get_goal(goal_uid)
        if goal is None:
            raise ValueError(f"Goal not found: {goal_uid}")

        ver = self.verify_goal_completion(goal_uid)
        progress = self._engine.compute_progress(goal_uid)

        final_status = "COMPLETED" if (ver.verified and mark_completed_if_verified) else goal.status
        if ver.verified and mark_completed_if_verified:
            with self._db.session() as session:
                db_goal = session.query(Goal).filter(Goal.goal_uid == goal_uid).first()
                if db_goal is not None:
                    db_goal.status = "COMPLETED"

        planned_ms = [m.title for m in goal.milestones]
        completed_ms = [m.title for m in goal.milestones if m.status == "Completed"]
        deliverables = [
            {"task": t.title, "actual_result": t.actual_result, "evidence": json.loads(t.evidence_json or "[]")}
            for t in goal.tasks
            if t.status == "Completed"
        ]
        pending_work = [f"{t.title} ({t.status})" for t in goal.tasks if t.status != "Completed"]
        challenges = json.loads(goal.potential_blockers_json or "[]") + progress.blockers
        next_goal = (
            f"Build an advanced follow-up project expanding '{goal.title}'"
            if ver.verified
            else f"Complete remaining {len(pending_work)} task(s) of '{goal.title}'"
        )

        report_data = {
            "original_goal": goal.raw_input,
            "title": goal.title,
            "goal_uid": goal.goal_uid,
            "domain": goal.domain,
            "planned_milestones": planned_ms,
            "completed_milestones": completed_ms,
            "actual_deliverables": deliverables,
            "success_criteria_verification": {
                "criteria": json.loads(goal.completion_criteria_json or "[]"),
                "verified": ver.verified,
                "message": ver.summary_message,
            },
            "pending_work": pending_work,
            "time_spent_minutes": progress.time_spent_minutes,
            "challenges_encountered": challenges,
            "final_status": final_status,
            "progress_percent": progress.overall_percent,
            "recommended_next_goal": next_goal,
        }

        out_dir = self._settings.resolved_reports_dir / "goals"
        out_dir.mkdir(parents=True, exist_ok=True)
        base_name = f"{goal.goal_uid}_final_report"

        md_path: Path | None = None
        json_path: Path | None = None
        pdf_path: Path | None = None

        md_text = self._render_markdown(report_data)
        if "md" in formats:
            md_path = out_dir / f"{base_name}.md"
            md_path.write_text(md_text, encoding="utf-8")

        if "json" in formats:
            json_path = out_dir / f"{base_name}.json"
            json_path.write_text(json.dumps(report_data, indent=2, ensure_ascii=False), encoding="utf-8")

        if "pdf" in formats:
            pdf_path = out_dir / f"{base_name}.pdf"
            self._write_pdf(pdf_path, report_data)

        primary_bytes = pdf_path.read_bytes() if pdf_path and pdf_path.exists() else md_text.encode("utf-8")
        checksum = hashlib.sha256(primary_bytes).hexdigest()

        with self._db.session() as session:
            session.add(
                ReportRecord(
                    report_date=date.today(),
                    report_type="goal_final",
                    goal_uid=goal.goal_uid,
                    title=f"Goal Report: {goal.title}",
                    markdown_path=str(md_path or ""),
                    json_path=str(json_path or ""),
                    pdf_path=str(pdf_path or ""),
                    sha256_checksum=checksum,
                    status=final_status,
                    summary_json=json.dumps({"progress": progress.overall_percent, "verified": ver.verified}),
                )
            )

        return GeneratedGoalReport(
            goal_uid=goal.goal_uid,
            final_status=final_status,
            markdown_path=md_path,
            json_path=json_path,
            pdf_path=pdf_path,
            sha256_checksum=checksum,
        )

    def _render_markdown(self, data: dict) -> str:
        lines = [
            f"# VORTEX Goal Final Report — {data['title']}",
            "",
            f"- **Original Goal:** {data['original_goal']}",
            f"- **Final Status:** {data['final_status']} ({data['progress_percent']}%)",
            f"- **Time Spent:** {data['time_spent_minutes']} min",
            "",
            "## Planned Milestones",
            *[f"- {m}" for m in data["planned_milestones"]],
            "",
            "## Completed Milestones",
            *([f"- {m}" for m in data["completed_milestones"]] or ["- None yet"]),
            "",
            "## Actual Deliverables",
            *(
                [
                    f"- **{d['task']}**: {d['actual_result']} (Evidence: {', '.join(d['evidence'])})"
                    for d in data["actual_deliverables"]
                ]
                or ["- None verified yet"]
            ),
            "",
            "## Success Criteria Verification",
            f"- **Verified:** {data['success_criteria_verification']['verified']} ({data['success_criteria_verification']['message']})",
            *[f"- {c}" for c in data["success_criteria_verification"]["criteria"]],
            "",
            "## Pending Work",
            *([f"- {p}" for p in data["pending_work"]] or ["- None"]),
            "",
            "## Challenges Encountered",
            *([f"- {c}" for c in data["challenges_encountered"]] or ["- None logged"]),
            "",
            "## Recommended Next Goal",
            f"- {data['recommended_next_goal']}",
            "",
        ]
        return "\n".join(lines)

    def _write_pdf(self, path: Path, data: dict) -> None:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 15)
        pdf.multi_cell(0, 9, _latin1_safe(f"VORTEX Goal Report: {data['title']}"))
        pdf.ln(3)

        pdf.set_font("Helvetica", "", 11)
        sections = [
            ("Original Goal", data["original_goal"]),
            (
                "Final Status",
                f"{data['final_status']} ({data['progress_percent']}%) | Time Spent: {data['time_spent_minutes']} min",
            ),
            ("Planned Milestones", ", ".join(data["planned_milestones"]) or "None"),
            ("Completed Milestones", ", ".join(data["completed_milestones"]) or "None"),
            (
                "Actual Deliverables",
                "\n".join(f"- {d['task']}: {d['actual_result']}" for d in data["actual_deliverables"]) or "None",
            ),
            ("Verification", data["success_criteria_verification"]["message"]),
            ("Pending Work", "\n".join(f"- {p}" for p in data["pending_work"]) or "None"),
            ("Challenges", "\n".join(f"- {c}" for c in data["challenges_encountered"]) or "None"),
            ("Recommended Next Goal", data["recommended_next_goal"]),
        ]
        for heading, body in sections:
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(0, 7, _latin1_safe(heading), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(0, 6, _latin1_safe(body))
            pdf.ln(2)
        pdf.output(str(path))


def _latin1_safe(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1")
