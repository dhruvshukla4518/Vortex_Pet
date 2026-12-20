"""Complete SQLAlchemy ORM schema for VORTEX 1.0 and Goal Execution Engine."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.models.base import Base, TimestampMixin, utc_now


class UserSetting(Base, TimestampMixin):
    __tablename__ = "user_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="general", nullable=False, index=True)


class HardwareSnapshot(Base):
    __tablename__ = "hardware_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    cpu_percent: Mapped[float] = mapped_column(Float, nullable=False)
    ram_percent: Mapped[float] = mapped_column(Float, nullable=False)
    ram_used_gb: Mapped[float] = mapped_column(Float, nullable=False)
    ram_total_gb: Mapped[float] = mapped_column(Float, nullable=False)
    gpu_util_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpu_vram_used_mib: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gpu_vram_total_mib: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gpu_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    disk_free_gb: Mapped[float] = mapped_column(Float, nullable=False)
    battery_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operating_mode: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    workspace_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True)
    progress_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    milestones: Mapped[list[ProjectMilestone]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectMilestone(Base, TimestampMixin):
    __tablename__ = "project_milestones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="milestones")


class ActivitySession(Base, TimestampMixin):
    __tablename__ = "activity_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    idle_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    process_name: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    window_title: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="Other", nullable=False, index=True)
    user_corrected_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    is_excluded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evidence_source: Mapped[str] = mapped_column(String(64), default="foreground_window", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)


class AppUsageDaily(Base, TimestampMixin):
    __tablename__ = "app_usage_daily"
    __table_args__ = (UniqueConstraint("usage_date", "process_name", "category", name="uq_app_usage_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    process_name: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    active_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    idle_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    switch_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MemoryEntry(Base, TimestampMixin):
    __tablename__ = "memories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    memory_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(128), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    embedding_blob: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MemoryLink(Base, TimestampMixin):
    __tablename__ = "memory_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_memory_id: Mapped[int] = mapped_column(ForeignKey("memories.id", ondelete="CASCADE"), index=True)
    target_memory_id: Mapped[int] = mapped_column(ForeignKey("memories.id", ondelete="CASCADE"), index=True)
    link_type: Mapped[str] = mapped_column(String(64), nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)


class Goal(Base, TimestampMixin):
    """Goal-Based Execution Engine root goal entity."""

    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    goal_uid: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    raw_input: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    domain: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    expected_final_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    completion_criteria_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    required_resources_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    assumptions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    clarifications_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    potential_blockers_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    achievable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    achievability_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(24), default="GUIDED", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(16), default="MEDIUM", nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    progress_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_time_spent_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    plan_change_log_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)

    milestones: Mapped[list[GoalMilestone]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="GoalMilestone.order_index"
    )
    tasks: Mapped[list[GoalTask]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="GoalTask.order_index"
    )


class GoalMilestone(Base, TimestampMixin):
    __tablename__ = "goal_milestones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    milestone_uid: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="Pending", nullable=False)
    success_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    goal: Mapped[Goal] = relationship(back_populates="milestones")


class GoalTask(Base, TimestampMixin):
    __tablename__ = "goal_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    milestone_id: Mapped[int | None] = mapped_column(
        ForeignKey("goal_milestones.id", ondelete="SET NULL"), nullable=True, index=True
    )
    task_uid: Mapped[str] = mapped_column(String(48), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Pending", nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(16), default="MEDIUM", nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    actual_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    dependencies_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    required_resources_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    action_type: Mapped[str] = mapped_column(String(48), default="manual", nullable=False)
    action_payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    expected_result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    actual_result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    blocker_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    requires_internet: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_user_action: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    goal: Mapped[Goal] = relationship(back_populates="tasks")


class GoalCheckpoint(Base, TimestampMixin):
    __tablename__ = "goal_checkpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    task_uid: Mapped[str | None] = mapped_column(String(48), nullable=True)
    checkpoint_type: Mapped[str] = mapped_column(String(48), nullable=False)
    state_json: Mapped[str] = mapped_column(Text, nullable=False)
    recovered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DailyInsight(Base, TimestampMixin):
    __tablename__ = "daily_insights"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    insight_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    formulas_json: Mapped[str] = mapped_column(Text, nullable=False)
    went_well: Mapped[str] = mapped_column(Text, default="", nullable=False)
    completed_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    incomplete_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    improvements: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priorities_tomorrow: Mapped[str] = mapped_column(Text, default="", nullable=False)
    user_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ReportRecord(Base, TimestampMixin):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(32), default="daily", nullable=False)
    goal_uid: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    html_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    pdf_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    json_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    markdown_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="GENERATED", nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class EmailDeliveryQueue(Base, TimestampMixin):
    __tablename__ = "email_delivery_queue"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_email_idempotency"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"), nullable=True, index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(190), nullable=False)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    attachment_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="QUEUED", nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    gmail_message_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)


class AutomationAction(Base, TimestampMixin):
    __tablename__ = "automation_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action_uid: Mapped[str] = mapped_column(String(48), nullable=False, unique=True, index=True)
    session_id: Mapped[str] = mapped_column(String(48), nullable=False)
    task_uid: Mapped[str | None] = mapped_column(String(48), nullable=True)
    tool_name: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    arguments_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    permission_level: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    confirmed_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    result_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class RollbackRecord(Base, TimestampMixin):
    __tablename__ = "rollback_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action_uid: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    rollback_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    executed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CleanupLog(Base):
    __tablename__ = "cleanup_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cycle_id: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    files_scanned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    files_deleted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bytes_reclaimed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    verification_ref: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED", nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class Conversation(Base, TimestampMixin):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_uid: Mapped[str] = mapped_column(String(48), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200), default="VORTEX Session", nullable=False)
    model_used: Mapped[str] = mapped_column(String(128), default="", nullable=False)

    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.id"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    cited_memory_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


Index("ix_memories_type_confirmed", MemoryEntry.memory_type, MemoryEntry.confirmed)
Index("ix_goal_tasks_goal_status", GoalTask.goal_id, GoalTask.status)
Index("ix_email_queue_status_retry", EmailDeliveryQueue.status, EmailDeliveryQueue.next_retry_at)
