"""System Health workspace displaying dynamically detected hardware, thin sparklines & SQLite log."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from core.resource_manager import ResourceSnapshot
from ui.components.panels import GlassPanel, StatusRowWidget
from ui.components.telemetry_charts import ThinSparklineWidget
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class SystemHealthPage(BasePage):
    """Hardware telemetry console, thin real-time trend curves, and local snapshot log."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "System Health",
            "Detected host hardware profile, dynamic safety thresholds, and real-time telemetry trends.",
            parent,
            eyebrow="TELEMETRY & RESOURCES",
        )
        self._container = container
        prof = container.resources.profile
        project_drive = self._container.settings.root_dir.drive or "Project Drive"

        # 1. Detected Hardware Spec & Live Thin Sparklines Panel
        spec_panel = GlassPanel(
            "DETECTED HOST HARDWARE & LIVE TRENDS", f"{prof.os_caption} · Build {prof.os_build}"
        )
        self.spec_label = QLabel(
            f"CPU: {prof.cpu_name} ({prof.physical_cores}C / {prof.logical_cores}T)   ·   "
            f"Memory: {prof.ram_total_gb:.2f} GB Physical   ·   "
            f"GPU: {prof.gpu_name} ({prof.gpu_vram_total_mib} MiB VRAM, Driver {prof.gpu_driver_version})\n"
            f"Sensors: GPU NVML={'Available' if prof.gpu_thermal_available else 'Unavailable'}   ·   "
            f"CPU WMI={'Available' if prof.cpu_thermal_available else 'Restricted (unprivileged mode)'}"
        )
        self.spec_label.setObjectName("pageSubtitle")
        self.spec_label.setWordWrap(True)
        spec_panel.main_layout.addWidget(self.spec_label)

        spark_row = QHBoxLayout()
        spark_row.setSpacing(14)
        self.cpu_spark = ThinSparklineWidget(
            "CPU Utilization %", "%", PALETTE["accent_cyan"], max_samples=40, y_max=100.0
        )
        self.ram_spark = ThinSparklineWidget(
            "RAM Allocation %", "%", PALETTE["accent_violet"], max_samples=40, y_max=100.0
        )
        self.temp_spark = ThinSparklineWidget("GPU Temp °C", "°C", PALETTE["warning"], max_samples=40, y_max=100.0)
        spark_row.addWidget(self.cpu_spark, 1)
        spark_row.addWidget(self.ram_spark, 1)
        spark_row.addWidget(self.temp_spark, 1)
        spec_panel.main_layout.addLayout(spark_row)
        self.body_layout.addWidget(spec_panel)

        # 2. Split Current Readout Rows (zero hardcoded hardware names)
        metrics_split = QHBoxLayout()
        metrics_split.setSpacing(14)

        compute_panel = GlassPanel("COMPUTE & MEMORY")
        self.cpu_card = StatusRowWidget("CPU Utilization", "--", prof.cpu_name)
        self.ram_card = StatusRowWidget("Physical Memory Usage", "--", f"{prof.ram_total_gb:.2f} GB physical")
        gpu_cap = f"{prof.gpu_name} ({prof.gpu_vram_total_mib} MiB)" if prof.gpu_available else "NVML unavailable"
        self.gpu_card = StatusRowWidget("GPU & VRAM Load", "--", gpu_cap)
        for w in (self.cpu_card, self.ram_card, self.gpu_card):
            compute_panel.main_layout.addWidget(w)

        guard_panel = GlassPanel("THERMAL, STORAGE & OPERATING MODE")
        self.thermal_card = StatusRowWidget("Thermal & Battery", "--", "Safety thresholds active")
        self.disk_card = StatusRowWidget("Disk Free Space", "--", f"{project_drive} & OS partition")
        self.mode_card = StatusRowWidget("Operating Mode", "IDLE", "Adapts to battery, temperature & load")
        for w in (self.thermal_card, self.disk_card, self.mode_card):
            guard_panel.main_layout.addWidget(w)

        metrics_split.addWidget(compute_panel, 1)
        metrics_split.addWidget(guard_panel, 1)
        self.body_layout.addLayout(metrics_split)

        # 3. Telemetry Log Panel
        log_panel = GlassPanel("RECENT LOCAL HARDWARE SNAPSHOTS (SQLITE)")
        hdr_row = QHBoxLayout()
        refresh_btn = QPushButton("Refresh History")
        refresh_btn.clicked.connect(self.refresh_history)
        hdr_row.addStretch(1)
        hdr_row.addWidget(refresh_btn)
        log_panel.main_layout.addLayout(hdr_row)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Timestamp", "CPU %", "RAM %", "GPU %", "VRAM (MiB)", "GPU Temp", "Disk Free", "Mode"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(250)
        log_panel.main_layout.addWidget(self.table)
        self.body_layout.addWidget(log_panel)

        self.finalize()
        self.refresh_history()

    def update_snapshot(self, snap: ResourceSnapshot) -> None:
        prof = self._container.resources.profile
        self.cpu_card.set_value(
            f"{snap.cpu_percent:.1f}%",
            f"{prof.cpu_name}  ·  Heavy app: {snap.heavy_app_detected or 'None detected'}",
        )
        self.ram_card.set_value(
            f"{snap.ram_percent:.1f}%",
            f"{snap.ram_used_gb:.2f} / {snap.ram_total_gb:.2f} GB",
        )
        self.cpu_spark.push_sample(snap.cpu_percent)
        self.ram_spark.push_sample(snap.ram_percent)

        if snap.gpu_available:
            util = f"{snap.gpu_util_percent:.0f}%" if snap.gpu_util_percent is not None else "--"
            used = snap.gpu_vram_used_mib or 0
            tot = snap.gpu_vram_total_mib or 0
            self.gpu_card.set_value(f"{util} | {used}/{tot} MiB", snap.gpu_name)
            if snap.gpu_temp_c is not None:
                self.temp_spark.push_sample(snap.gpu_temp_c)
        else:
            self.gpu_card.set_value("Unavailable", "NVML not active", PALETTE["text_muted"])

        bat = (
            f"{snap.battery_percent}% ({'AC' if snap.power_plugged else 'Battery'})"
            if snap.battery_percent is not None
            else "AC / Unknown"
        )
        self.thermal_card.set_value(snap.thermal_status, f"Power: {bat}")
        drv = self._container.settings.root_dir.drive or "Project"
        sys_drv = self._container.settings.resolved_data_dir.drive or "System"
        self.disk_card.set_value(
            f"{drv} {snap.disk_project_free_gb:.1f} GB free",
            f"{sys_drv} {snap.disk_system_free_gb:.1f} GB free",
        )
        mode_color = (
            PALETTE["danger"]
            if snap.operating_mode == "HIGH_TEMP"
            else PALETTE["warning"]
            if snap.operating_mode == "BATTERY"
            else PALETTE["accent_cyan"]
        )
        self.mode_card.set_value(
            snap.operating_mode,
            f"Limits: GPU >= {self._container.settings.gpu_temp_high_c:.0f}°C | Battery <= {self._container.settings.battery_low_percent}%",
            mode_color,
        )

    def refresh_history(self) -> None:
        rows = self._container.hardware_repo.recent_snapshots(limit=30)
        if rows:
            ordered = list(reversed(rows))
            if self.cpu_spark.sample_count() == 0:
                self.cpu_spark.set_series([r.cpu_percent for r in ordered])
                self.ram_spark.set_series([r.ram_percent for r in ordered])
                temps = [float(r.gpu_temp_c) for r in ordered if r.gpu_temp_c is not None]
                if temps:
                    self.temp_spark.set_series(temps)

        self.table.setRowCount(len(rows))
        for idx, row in enumerate(rows):
            vram = (
                f"{row.gpu_vram_used_mib or 0}/{row.gpu_vram_total_mib or '--'}"
                if row.gpu_vram_total_mib
                else "--"
            )
            gpu_pct = f"{row.gpu_util_percent:.0f}%" if row.gpu_util_percent is not None else "--"
            temp = f"{row.gpu_temp_c:.0f}°C" if row.gpu_temp_c is not None else "--"
            values = [
                row.timestamp,
                f"{row.cpu_percent:.1f}%",
                f"{row.ram_percent:.1f}%",
                gpu_pct,
                vram,
                temp,
                f"{row.disk_free_gb:.1f} GB",
                row.operating_mode,
            ]
            for col, text in enumerate(values):
                self.table.setItem(idx, col, QTableWidgetItem(text))
