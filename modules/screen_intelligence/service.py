"""Privacy-first, user-controlled local screen context extraction & OCR service."""

from __future__ import annotations

import hashlib
import logging
import shutil
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageChops

from app.logging_setup import redact_sensitive_text
from cleanup.manager import CleanupManager
from core.event_bus import EventBus
from core.lifecycle import LifecycleManager, OperatingMode
from database.engine import DatabaseManager
from database.models.entities import MemoryEntry
from database.repositories.settings_repo import SettingsRepository
from modules.activity.win32_tracker import ForegroundWindowInfo, get_foreground_window_info
from security.privacy_filter import PrivacyFilter

logger = logging.getLogger("vortex.screen_intelligence")

TESSERACT_CANDIDATES = [
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
]


def locate_tesseract_binary() -> Path | None:
    """Locate tesseract.exe cleanly without raising if uninstalled."""
    found = shutil.which("tesseract")
    if found:
        return Path(found)
    for candidate in TESSERACT_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


def _qpixmap_to_pil_rgb() -> Image.Image:
    from PySide6.QtGui import QGuiApplication, QImage

    app = QGuiApplication.instance()
    if app is None:
        raise RuntimeError("No QGuiApplication available for Qt screen fallback")
    screen = app.primaryScreen()
    if screen is None:
        raise RuntimeError("No primary screen detected by Qt")
    pm = screen.grabWindow(0)
    if pm.isNull():
        raise RuntimeError("Qt grabWindow returned null pixmap")
    qimg = pm.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    raw_bytes = bytes(qimg.constBits())
    return Image.frombytes("RGBA", (qimg.width(), qimg.height()), raw_bytes).convert("RGB")


def _default_screen_grab() -> Image.Image:
    try:
        import mss

        with mss.MSS() as sct:
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            raw = sct.grab(monitor)
            return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    except Exception as mss_exc:
        try:
            from PySide6.QtCore import QEvent, QObject, Qt, QThread
            from PySide6.QtGui import QGuiApplication

            app = QGuiApplication.instance()
            if app is None:
                raise mss_exc
            if QThread.currentThread() == app.thread():
                return _qpixmap_to_pil_rgb()

            result_box: dict[str, object] = {}

            class _MainThreadGrabber(QObject):
                def event(self, ev: QEvent) -> bool:
                    try:
                        result_box["img"] = _qpixmap_to_pil_rgb()
                    except Exception as inner_exc:
                        result_box["err"] = inner_exc
                    finally:
                        done.set()
                    return True

            done = threading.Event()
            grabber = _MainThreadGrabber()
            grabber.moveToThread(app.thread())
            QGuiApplication.postEvent(grabber, QEvent(QEvent.Type.User), Qt.EventPriority.HighEventPriority)
            if done.wait(timeout=4.0) and isinstance(result_box.get("img"), Image.Image):
                return result_box["img"]  # type: ignore[return-value]
            err = result_box.get("err")
            raise err if isinstance(err, BaseException) else mss_exc
        except Exception:
            raise mss_exc from None


def _preprocess_for_ocr(image: Image.Image) -> Image.Image:
    """Enhance local contrast for OCR using OpenCV when available without writing temp files."""
    try:
        import cv2
        import numpy as np

        arr = np.array(image)
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        enhanced = cv2.convertScaleAbs(gray, alpha=1.15, beta=5)
        return Image.fromarray(enhanced)
    except Exception:
        return image.convert("L")


def _default_ocr_extract(image: Image.Image) -> tuple[str, str]:
    tess_bin = locate_tesseract_binary()
    if tess_bin is None:
        return "", "Tesseract binary not installed"
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = str(tess_bin)
    prepared = _preprocess_for_ocr(image)
    text = pytesseract.image_to_string(prepared)
    return text.strip(), "tesseract"


@dataclass(slots=True)
class ScreenAnalysisResult:
    cycle_id: str
    status: str
    process_name: str
    window_title: str
    ocr_engine: str
    extracted_summary: str
    screenshot_deleted: bool
    reason: str = ""


class ScreenIntelligenceService:
    """Extracts sanitized local OCR context with strict exclusion and automatic cleanup."""

    def __init__(
        self,
        event_bus: EventBus,
        lifecycle: LifecycleManager,
        db: DatabaseManager,
        settings_repo: SettingsRepository,
        privacy_filter: PrivacyFilter,
        cleanup_manager: CleanupManager,
        *,
        window_probe: Callable[[], ForegroundWindowInfo] = get_foreground_window_info,
        screen_grabber: Callable[[], Image.Image] = _default_screen_grab,
        ocr_extractor: Callable[[Image.Image], tuple[str, str]] = _default_ocr_extract,
    ) -> None:
        self._bus = event_bus
        self._lifecycle = lifecycle
        self._db = db
        self._settings_repo = settings_repo
        self._privacy = privacy_filter
        self._cleanup = cleanup_manager
        self._window_probe = window_probe
        self._grabber = screen_grabber
        self._ocr = ocr_extractor

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_thumb: Image.Image | None = None
        self._recent_results: list[ScreenAnalysisResult] = []
        self.skipped_sensitive_count = 0

    def is_enabled(self) -> bool:
        return bool(self._settings_repo.get("screen_monitoring_enabled", False))

    def set_enabled(self, enabled: bool) -> None:
        self._settings_repo.set("screen_monitoring_enabled", bool(enabled), "privacy")

    def tesseract_available(self) -> bool:
        return locate_tesseract_binary() is not None

    def recent_results(self) -> list[ScreenAnalysisResult]:
        with self._lock:
            return list(self._recent_results)

    def capture_and_process_once(self, *, force: bool = False) -> ScreenAnalysisResult:
        """Run one privacy-filtered capture -> local OCR -> DB summary -> verified temp purge cycle."""
        cycle_id = f"scr_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

        if not force and not self.is_enabled():
            return ScreenAnalysisResult(
                cycle_id, "DISABLED", "", "", "none", "", True, "Screen Intelligence disabled by user"
            )
        if not force and not self._lifecycle.is_monitoring:
            return ScreenAnalysisResult(
                cycle_id, "PAUSED", "", "", "none", "", True, "Monitoring is paused/stopped"
            )
        if not force and self._lifecycle.operating_mode in (OperatingMode.HIGH_TEMP, OperatingMode.BATTERY):
            return ScreenAnalysisResult(
                cycle_id,
                "THROTTLED",
                "",
                "",
                "none",
                "",
                True,
                f"Skipped in {self._lifecycle.operating_mode.value} mode",
            )

        win = self._window_probe()
        sensitive, rule = self._privacy.is_sensitive(win.process_name, win.window_title)
        if sensitive:
            self.skipped_sensitive_count += 1
            res = ScreenAnalysisResult(
                cycle_id,
                "SKIPPED_SENSITIVE",
                win.process_name,
                f"[EXCLUDED: {rule}]",
                "none",
                "",
                True,
                f"Excluded by privacy rule '{rule}'",
            )
            self._record_result(res)
            return res

        screenshots_dir = self._cleanup.temp_dir / "screenshots"
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        temp_img_path = screenshots_dir / f"{cycle_id}.png"
        self._cleanup.register_artifact(cycle_id, temp_img_path)

        try:
            img = self._grabber()
            max_w = int(self._settings_repo.get("screen_max_width", 1280))
            max_h = int(self._settings_repo.get("screen_max_height", 720))
            img.thumbnail((max_w, max_h), Image.Resampling.BILINEAR)

            thumb = img.convert("L").resize((64, 36))
            if not force and self._is_unchanged(thumb):
                self._cleanup.mark_cycle_verified(cycle_id, verified=True, verification_ref="unchanged_skip")
                purge = self._cleanup.purge_verified_cycle(cycle_id)
                res = ScreenAnalysisResult(
                    cycle_id,
                    "SKIPPED_UNCHANGED",
                    win.process_name,
                    win.window_title,
                    "none",
                    "",
                    purge["files_deleted"] >= 0,
                    "Frame identical to previous capture",
                )
                self._record_result(res)
                return res
            self._last_thumb = thumb

            img.save(temp_img_path, "PNG")
            raw_text, ocr_engine = self._ocr(img)
            cleaned_text = redact_sensitive_text(raw_text)[:1500]
            summary = self._summarize_text(win.process_name, win.window_title, cleaned_text)

            if summary:
                self._store_ephemeral_candidate_summary(win.process_name, summary)

            self._cleanup.mark_cycle_verified(cycle_id, verified=True, verification_ref="ocr_and_summary_saved")
            purge = self._cleanup.purge_verified_cycle(cycle_id)
            deleted_ok = not temp_img_path.exists() and purge["status"] == "COMPLETED"
            res = ScreenAnalysisResult(
                cycle_id,
                "PROCESSED",
                win.process_name,
                win.window_title,
                ocr_engine,
                summary,
                deleted_ok,
                "Processed locally & temporary screenshot purged",
            )
            self._record_result(res)
            self._bus.publish(
                "screen.processed",
                {"cycle_id": cycle_id, "status": res.status, "process_name": win.process_name},
                source="screen_intelligence",
            )
            return res
        except Exception as exc:
            logger.exception("Screen Intelligence cycle %s failed: %s", cycle_id, exc)
            # Mark failed -> CleanupManager preserves evidence for retry!
            self._cleanup.mark_cycle_verified(cycle_id, verified=False, verification_ref=f"error:{exc}")
            self._cleanup.purge_verified_cycle(cycle_id)
            res = ScreenAnalysisResult(
                cycle_id,
                "FAILED",
                win.process_name,
                win.window_title,
                "error",
                "",
                not temp_img_path.exists(),
                str(exc),
            )
            self._record_result(res)
            return res

    def _is_unchanged(self, thumb: Image.Image) -> bool:
        if self._last_thumb is None:
            return False
        diff = ImageChops.difference(thumb, self._last_thumb)
        hist = diff.histogram()
        mean_diff = sum(i * cnt for i, cnt in enumerate(hist)) / max(1, (64 * 36))
        return mean_diff < 1.8

    def _summarize_text(self, proc: str, title: str, text: str) -> str:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        snippet = " | ".join(lines[:6])[:400]
        if snippet:
            return f"[{proc}] {title}: {snippet}"
        return f"[{proc}] {title}" if title else ""

    def _store_ephemeral_candidate_summary(self, proc: str, summary: str) -> None:
        digest = hashlib.sha256(summary.encode("utf-8")).hexdigest()
        with self._db.session() as session:
            existing = session.query(MemoryEntry).filter(MemoryEntry.content_hash == digest).first()
            if existing is None:
                session.add(
                    MemoryEntry(
                        memory_type="screen_context",
                        category="screen_observation",
                        content=summary,
                        content_hash=digest,
                        source=f"screen_ocr:{proc}",
                        confidence=0.6,
                        confirmed=False,  # Never auto-promoted to semantic truth
                    )
                )

    def _record_result(self, res: ScreenAnalysisResult) -> None:
        with self._lock:
            self._recent_results.insert(0, res)
            self._recent_results = self._recent_results[:25]

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="VortexScreenIntel", daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            interval = max(10, int(self._settings_repo.get("screen_capture_interval_sec", 30)))
            try:
                if self.is_enabled() and self._lifecycle.is_monitoring:
                    self.capture_and_process_once()
            except Exception as exc:
                logger.exception("Screen Intelligence loop error: %s", exc)
            self._stop_event.wait(interval)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
