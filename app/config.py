"""Application configuration for VORTEX 1.0."""

from __future__ import annotations

import re
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
TIME_REGEX = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parent.parent


class AIMode(StrEnum):
    """Supported inference routing architectures."""

    LOCAL_ONLY = "LOCAL_ONLY"
    LOCAL_FIRST = "LOCAL_FIRST"
    HYBRID = "HYBRID"


class VortexSettings(BaseSettings):
    """Strongly typed VORTEX runtime configuration loaded from environment and .env."""

    model_config = SettingsConfigDict(
        env_prefix="VORTEX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "VORTEX"
    app_version: str = "1.0.0-alpha"

    root_dir: Path = Field(default=DEFAULT_PROJECT_ROOT)
    data_dir: Path | None = None
    reports_dir: Path | None = None
    logs_dir: Path | None = None
    secrets_dir: Path | None = None
    workspace_dir: Path | None = None

    # Architecture & privacy defaults
    ai_mode: AIMode = AIMode.LOCAL_FIRST
    cloud_fallback: bool = False
    startup_mode: Literal["MANUAL"] = "MANUAL"
    screen_monitoring_enabled: bool = False
    reduced_motion: bool = False

    # Local AI (Ollama)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_default_model: str = ""
    ollama_vision_model: str = ""
    ollama_embedding_model: str = ""

    # Reporting & Gmail OAuth (never stores password)
    default_report_recipient: str = "dhruvdatascience18@gmail.com"
    daily_report_time: str = "21:30"
    daily_report_email_enabled: bool = True
    gmail_oauth_client_path: str = ""

    # Hardware safety thresholds
    polling_interval_ms: int = Field(default=5000, ge=1000, le=60000)
    cpu_high_percent: float = Field(default=85.0, ge=50.0, le=99.0)
    ram_high_percent: float = Field(default=85.0, ge=50.0, le=99.0)
    gpu_temp_high_c: float = Field(default=82.0, ge=60.0, le=95.0)
    gpu_temp_resume_c: float = Field(default=74.0, ge=50.0, le=88.0)
    battery_low_percent: int = Field(default=25, ge=5, le=80)
    temp_storage_cap_mb: int = Field(default=512, ge=64, le=4096)

    # AI Boy Companion settings
    companion_enabled: bool = True
    companion_animations_enabled: bool = True
    companion_size: int = Field(default=160, ge=96, le=320)
    companion_always_on_top: bool = True
    companion_inactivity_sleep_seconds: int = Field(default=180, ge=30, le=3600)

    # Goal Execution Engine defaults
    goal_execution_mode: Literal["GUIDED", "ASSISTED", "AUTOMATION"] = "GUIDED"
    max_task_retries: int = Field(default=3, ge=0, le=10)
    max_tool_calls: int = Field(default=20, ge=1, le=100)
    task_timeout_seconds: int = Field(default=300, ge=10, le=3600)

    @field_validator("default_report_recipient")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned and not EMAIL_REGEX.match(cleaned):
            raise ValueError(f"Invalid email address: {value}")
        return cleaned

    @field_validator("daily_report_time")
    @classmethod
    def validate_schedule_time(cls, value: str) -> str:
        cleaned = value.strip()
        if not TIME_REGEX.match(cleaned):
            raise ValueError(f"Invalid HH:MM schedule time: {value}")
        return cleaned

    @property
    def resolved_data_dir(self) -> Path:
        return self.data_dir or (self.root_dir / "data")

    @property
    def resolved_reports_dir(self) -> Path:
        return self.reports_dir or (self.root_dir / "reports")

    @property
    def resolved_logs_dir(self) -> Path:
        return self.logs_dir or (self.root_dir / "logs")

    @property
    def resolved_secrets_dir(self) -> Path:
        return self.secrets_dir or (self.root_dir / "secrets")

    @property
    def resolved_workspace_dir(self) -> Path:
        return self.workspace_dir or (self.root_dir / "workspace")

    @property
    def workspace_projects_dir(self) -> Path:
        return self.resolved_workspace_dir / "projects"

    @property
    def workspace_temp_dir(self) -> Path:
        return self.resolved_workspace_dir / "temp"

    @property
    def workspace_outputs_dir(self) -> Path:
        return self.resolved_workspace_dir / "outputs"

    @property
    def workspace_sandbox_dir(self) -> Path:
        return self.resolved_workspace_dir / "sandbox"

    @property
    def db_path(self) -> Path:
        return self.resolved_data_dir / "vortex.db"

    @property
    def backups_dir(self) -> Path:
        return self.resolved_data_dir / "backups"

    @property
    def assets_dir(self) -> Path:
        return self.root_dir / "ui" / "assets"

    def ensure_directories(self) -> None:
        """Create required runtime directories safely."""
        for path in (
            self.resolved_data_dir,
            self.backups_dir,
            self.resolved_reports_dir,
            self.resolved_logs_dir,
            self.resolved_secrets_dir,
            self.resolved_workspace_dir,
            self.workspace_projects_dir,
            self.workspace_temp_dir,
            self.workspace_outputs_dir,
            self.workspace_sandbox_dir,
            self.assets_dir / "companion",
        ):
            path.mkdir(parents=True, exist_ok=True)
