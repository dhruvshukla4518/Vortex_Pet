"""Local-first Daily Productivity Report Generator (HTML, PDF, JSON, SQLite)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from fpdf import FPDF
from jinja2 import Template

from app.config import VortexSettings
from cleanup.manager import CleanupManager
from database.engine import DatabaseManager
from database.models.entities import Goal, GoalTask, MemoryEntry, ReportRecord
from database.repositories.activity_repo import ActivityRepository
from modules.productivity.service import DailyAnalysisResult, ProductivityAnalyticsService

HTML_REPORT_TEMPLATE = Template(
    """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{{ title }}</title>
<style>
  body { background: #070b14; color: #eef4ff; font-family: Segoe UI, sans-serif; margin: 32px; line-height: 1.5; }
  h1 { color: #00e5ff; border-bottom: 1px solid #1e2d4c; padding-bottom: 8px; }
  h2 { color: #8b5cf6; margin-top: 24px; font-size: 16px; text-transform: uppercase; letter-spacing: 0.5px; }
  .card { background: #10192e; border: 1px solid #1e2d4c; border-radius: 10px; padding: 14px 18px; margin: 10px 0; }
  table { width: 100%; border-collapse: collapse; margin-top: 8px; }
  th, td { border: 1px solid #1e2d4c; padding: 8px 10px; text-align: left; }
  th { background: #162442; color: #00e5ff; }
  .muted { color: #9bb0d4; font-size: 12px; }
</style>
</head>
<body>
  <h1>{{ title }}</h1>
  <p class="muted">Generated locally by VORTEX at {{ generated_at }} | Checksum pending write</p>

  <div class="card"><h2>1. Daily Overview</h2><p>{{ overview }}</p></div>
  <div class="card"><h2>2. Activity Timeline</h2>
    {% if timeline %}<ul>{% for item in timeline %}<li>{{ item }}</li>{% endfor %}</ul>{% else %}<p>No foreground activity sessions logged today.</p>{% endif %}
  </div>
  <div class="card"><h2>3. Application Usage</h2>
    {% if app_usage %}<table><tr><th>Application</th><th>Active Minutes</th></tr>
    {% for app, mins in app_usage.items() %}<tr><td>{{ app }}</td><td>{{ mins }}</td></tr>{% endfor %}</table>
    {% else %}<p>No application usage recorded today.</p>{% endif %}
  </div>
  <div class="card"><h2>4. Learning Progress</h2>
    <p>Learning minutes: {{ metrics.learning_minutes }}m | Saved learning entries: {{ metrics.learning_notes_count }}</p>
    {% if learning_items %}<ul>{% for l in learning_items %}<li>{{ l }}</li>{% endfor %}</ul>{% endif %}
  </div>
  <div class="card"><h2>5. Project &amp; Goal Progress</h2>
    {% if goals %}<ul>{% for g in goals %}<li>{{ g }}</li>{% endfor %}</ul>{% else %}<p>No active goals.</p>{% endif %}
  </div>
  <div class="card"><h2>6. Completed Tasks</h2><p>{{ completed_tasks }}</p></div>
  <div class="card"><h2>7. Pending Tasks</h2><p>{{ pending_tasks }}</p></div>
  <div class="card"><h2>8. Productivity Insights &amp; Formulas</h2>
    <ul>
      <li>Focus Ratio: {{ metrics.focus_ratio_percent }}% — <code>{{ formulas.focus_ratio_percent }}</code></li>
      <li>Context Switches/hr: {{ metrics.switches_per_hour }} — <code>{{ formulas.switches_per_hour }}</code></li>
      <li>Task Completion Rate: {{ metrics.task_completion_rate_percent }}% — <code>{{ formulas.task_completion_rate_percent }}</code></li>
    </ul>
  </div>
  <div class="card"><h2>9. Improvement Recommendations</h2><p>{{ improvements }}</p></div>
  <div class="card"><h2>10. Tomorrow's Action Plan</h2><p>{{ tomorrow_plan }}</p></div>
</body>
</html>"""
)


@dataclass(slots=True)
class DailyReportBundle:
    report_id: int
    report_date: date
    title: str
    html_path: Path
    pdf_path: Path
    json_path: Path
    sha256_checksum: str
    summary_text: str


class DailyReportGenerator:
    """Builds and verifies local 10-section HTML, PDF, and JSON daily reports."""

    def __init__(
        self,
        settings: VortexSettings,
        db: DatabaseManager,
        activity_repo: ActivityRepository,
        analytics: ProductivityAnalyticsService,
        cleanup: CleanupManager | None = None,
    ) -> None:
        self._settings = settings
        self._db = db
        self._activity_repo = activity_repo
        self._analytics = analytics
        self._cleanup = cleanup

    def generate_daily_report(self, target_date: date | None = None) -> DailyReportBundle:
        day = target_date or datetime.now().astimezone().date()
        analysis: DailyAnalysisResult = self._analytics.analyze_day(day)
        act = self._activity_repo.get_summary_for_date(day)
        sessions = self._activity_repo.recent_sessions(limit=25)
        day_sessions = [s for s in sessions if s.started_at.astimezone().date() == day]

        timeline = [
            f"{s.started_at.astimezone().strftime('%H:%M')} — {s.process_name} ({s.user_corrected_category or s.category}, {s.duration_seconds // 60}m)"
            for s in reversed(day_sessions)
        ]
        app_usage = {
            app: round(secs / 60.0, 1)
            for app, secs in sorted(act.by_app.items(), key=lambda x: x[1], reverse=True)
        }

        with self._db.session() as session:
            goals = session.query(Goal).all()
            goal_lines = [f"{g.title} — {g.status} ({g.progress_percent:.1f}%)" for g in goals]
            learning_entries = (
                session.query(MemoryEntry)
                .filter(MemoryEntry.category == "learning_progress", MemoryEntry.deleted_at.is_(None))
                .limit(10)
                .all()
            )
            learning_lines = [m.content for m in learning_entries]
            pending_rows = session.query(GoalTask).filter(GoalTask.status != "Completed").limit(10).all()

        title = f"VORTEX Daily Productivity Report — {day.isoformat()}"
        payload = {
            "title": title,
            "report_date": day.isoformat(),
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "overview": analysis.went_well,
            "timeline": timeline,
            "app_usage": app_usage,
            "learning_items": learning_lines,
            "goals": goal_lines,
            "completed_tasks": analysis.completed_summary,
            "pending_tasks": analysis.incomplete_summary or "; ".join(t.title for t in pending_rows) or "None",
            "metrics": analysis.metrics,
            "formulas": analysis.formulas,
            "improvements": analysis.improvements,
            "tomorrow_plan": analysis.priorities_tomorrow,
        }

        out_dir = self._settings.resolved_reports_dir / day.isoformat()
        out_dir.mkdir(parents=True, exist_ok=True)
        html_path = out_dir / "daily_report.html"
        pdf_path = out_dir / "daily_report.pdf"
        json_path = out_dir / "daily_report.json"

        html_content = HTML_REPORT_TEMPLATE.render(**payload)
        html_path.write_text(html_content, encoding="utf-8")
        json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        self._write_pdf(pdf_path, payload)

        # Verify all 3 files exist and are non-empty locally before proceeding
        for p in (html_path, pdf_path, json_path):
            if not p.exists() or p.stat().st_size == 0:
                raise RuntimeError(f"Local report verification failed for {p}")

        checksum = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
        with self._db.session() as session:
            rec = ReportRecord(
                report_date=day,
                report_type="daily",
                title=title,
                html_path=str(html_path),
                pdf_path=str(pdf_path),
                json_path=str(json_path),
                sha256_checksum=checksum,
                status="VERIFIED_LOCAL",
                summary_json=json.dumps({"metrics": analysis.metrics, "overview": analysis.went_well}),
            )
            session.add(rec)
            session.flush()
            report_id = int(rec.id)

        # Trigger verified-cycle temp cleanup if temporary artifacts exist
        if self._cleanup is not None:
            self._cleanup.enforce_storage_cap()

        summary_text = (
            f"{title}\n\n"
            f"Overview: {analysis.went_well}\n"
            f"Completed: {analysis.completed_summary}\n"
            f"Pending: {analysis.incomplete_summary}\n"
            f"Focus Formula: {analysis.formulas['focus_ratio_percent']}\n"
            f"Improvements: {analysis.improvements}\n"
            f"Tomorrow: {analysis.priorities_tomorrow}\n"
        )
        return DailyReportBundle(
            report_id=report_id,
            report_date=day,
            title=title,
            html_path=html_path,
            pdf_path=pdf_path,
            json_path=json_path,
            sha256_checksum=checksum,
            summary_text=summary_text,
        )

    def list_reports(self, limit: int = 30) -> list[ReportRecord]:
        with self._db.session() as session:
            return session.query(ReportRecord).order_by(ReportRecord.id.desc()).limit(limit).all()

    def _write_pdf(self, path: Path, data: dict) -> None:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 15)
        pdf.multi_cell(0, 9, _safe_pdf_text(data["title"]))
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, _safe_pdf_text(f"Generated: {data['generated_at']}"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

        app_lines = "\n".join(f"- {k}: {v} min" for k, v in data["app_usage"].items()) or "None recorded"
        sections = [
            ("1. Daily Overview", data["overview"]),
            ("2. Activity Timeline", "\n".join(f"- {t}" for t in data["timeline"]) or "None recorded"),
            ("3. Application Usage", app_lines),
            (
                "4. Learning Progress",
                f"Learning: {data['metrics']['learning_minutes']} min | Entries: {data['metrics']['learning_notes_count']}",
            ),
            ("5. Project & Goal Progress", "\n".join(f"- {g}" for g in data["goals"]) or "None"),
            ("6. Completed Tasks", data["completed_tasks"]),
            ("7. Pending Tasks", data["pending_tasks"]),
            (
                "8. Productivity Insights & Formulas",
                f"Focus Ratio: {data['metrics']['focus_ratio_percent']}% ({data['formulas']['focus_ratio_percent']})\n"
                f"Switches/hr: {data['metrics']['switches_per_hour']} ({data['formulas']['switches_per_hour']})\n"
                f"Task Completion: {data['metrics']['task_completion_rate_percent']}% ({data['formulas']['task_completion_rate_percent']})",
            ),
            ("9. Improvement Recommendations", data["improvements"]),
            ("10. Tomorrow's Action Plan", data["tomorrow_plan"]),
        ]
        for head, body in sections:
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(0, 7, _safe_pdf_text(head), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(0, 6, _safe_pdf_text(str(body)))
            pdf.ln(2)
        pdf.output(str(path))


def _safe_pdf_text(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1")
