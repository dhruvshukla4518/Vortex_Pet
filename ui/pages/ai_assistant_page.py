"""AI Assistant workspace powered by local-first Ollama + verified personal memory."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QWidget,
)

from modules.ai_engine.service import AIResponse
from ui.components.panels import GlassPanel
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class _AIChatWorker(QThread):
    token_received = Signal(str)
    finished_response = Signal(object)

    def __init__(self, container: VortexContainer, conv_id: int, prompt: str, model: str) -> None:
        super().__init__()
        self._container = container
        self._conv_id = conv_id
        self._prompt = prompt
        self._model = model

    def run(self) -> None:
        resp = self._container.ai_engine.send_message(
            self._conv_id,
            self._prompt,
            preferred_model=self._model,
            on_token=self.token_received.emit,
        )
        self.finished_response.emit(resp)


class AIAssistantPage(BasePage):
    """Streaming local Ollama assistant with dynamic VRAM sizing and memory grounding."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "AI Assistant",
            "Local-first conversational engine backed by Ollama and verified SQLite memory.",
            parent,
            eyebrow="CONVERSATIONAL CORE",
        )
        self._container = container
        self._worker: _AIChatWorker | None = None
        self._active_conv = self._container.ai_engine.get_or_create_conversation()

        # 1. Runtime & Model Bar Panel
        ctrl_panel = GlassPanel("LOCAL INFERENCE ENGINE", "No Silent Downloads")
        top_layout = QHBoxLayout()
        top_layout.setSpacing(10)

        self.ollama_status_lbl = QLabel("Ollama: Checking...")
        self.ollama_status_lbl.setStyleSheet(
            f"font-weight: 700; color: {PALETTE['warning']}; background: transparent;"
        )
        self.model_combo = QComboBox()
        self.model_combo.setMinimumWidth(220)
        refresh_btn = QPushButton("Refresh Models")
        new_chat_btn = QPushButton("New Chat")
        refresh_btn.clicked.connect(self.refresh_models)
        new_chat_btn.clicked.connect(self._new_chat)

        top_layout.addWidget(self.ollama_status_lbl)
        top_layout.addStretch(1)
        top_layout.addWidget(QLabel("Model:"))
        top_layout.addWidget(self.model_combo)
        top_layout.addWidget(refresh_btn)
        top_layout.addWidget(new_chat_btn)
        ctrl_panel.main_layout.addLayout(top_layout)

        self.rec_hint = QLabel("")
        self.rec_hint.setObjectName("cardCaption")
        self.rec_hint.setWordWrap(True)
        ctrl_panel.main_layout.addWidget(self.rec_hint)
        self.body_layout.addWidget(ctrl_panel)

        # 2. Conversation Panel
        chat_panel = GlassPanel("LOCAL CONVERSATION STREAM", "Prompt-Injection Isolated")
        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setMinimumHeight(370)
        chat_panel.main_layout.addWidget(self.transcript, 1)

        in_row = QHBoxLayout()
        in_row.setSpacing(8)
        self.prompt_input = QLineEdit()
        self.prompt_input.setPlaceholderText("Ask VORTEX anything locally (grounded by confirmed memories)...")
        self.prompt_input.returnPressed.connect(self._send_prompt)
        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("primaryBtn")
        self.send_btn.clicked.connect(self._send_prompt)
        in_row.addWidget(self.prompt_input, 1)
        in_row.addWidget(self.send_btn)
        chat_panel.main_layout.addLayout(in_row)
        self.body_layout.addWidget(chat_panel, 1)

        self.refresh_models()
        self._load_history()

    def refresh_models(self) -> None:
        online, models, msg = self._container.ai_engine.discover_models()
        vram_mib = self._container.resources.profile.gpu_vram_total_mib
        vram_gb = vram_mib / 1024.0 if vram_mib > 0 else 0.0
        self.model_combo.clear()
        if online and models:
            self.ollama_status_lbl.setText(f"Ollama: Online ({len(models)} models)")
            self.ollama_status_lbl.setStyleSheet(
                f"font-weight: 700; color: {PALETTE['success']}; background: transparent;"
            )
            for m in models:
                fit_note = "fits VRAM" if m.fits_vram else f"exceeds {vram_gb:.1f} GB VRAM"
                self.model_combo.addItem(f"{m.name} ({m.size_gb} GB, {fit_note})", userData=m.name)
        elif online:
            self.ollama_status_lbl.setText("Ollama: Online (0 models pulled)")
            self.ollama_status_lbl.setStyleSheet(
                f"font-weight: 700; color: {PALETTE['warning']}; background: transparent;"
            )
            self.model_combo.addItem("No models installed", userData="")
        else:
            self.ollama_status_lbl.setText("Ollama: Offline (Memory Fallback Ready)")
            self.ollama_status_lbl.setStyleSheet(
                f"font-weight: 700; color: {PALETTE['warning']}; background: transparent;"
            )
            self.model_combo.addItem("Offline Helper", userData="")

        recs = self._container.ai_engine._ollama.recommend_models_for_hardware(self._container.resources.profile)
        rec_str = " | ".join(f"{r.model_tag} (~{r.approx_size_gb} GB)" for r in recs[:3])
        self.rec_hint.setText(f"Hardware-sized suggestions ({vram_mib} MiB VRAM): {rec_str} — Status: {msg}")

    def _new_chat(self) -> None:
        self._active_conv = self._container.ai_engine.create_new_conversation()
        self.transcript.clear()

    def _load_history(self) -> None:
        self.transcript.clear()
        for msg in self._container.ai_engine.get_messages(self._active_conv.id):
            prefix = "You" if msg.role == "user" else f"VORTEX ({msg.model_name or 'local'})"
            self.transcript.append(f"<b>{prefix}:</b> {msg.content}<br>")

    def _send_prompt(self) -> None:
        text = self.prompt_input.text().strip()
        if not text or (self._worker is not None and self._worker.isRunning()):
            return
        self.prompt_input.clear()
        self.send_btn.setEnabled(False)
        self.transcript.append(f"<b>You:</b> {text}")
        self.transcript.append("<b>VORTEX:</b> ")

        chosen = str(self.model_combo.currentData() or "")
        self._worker = _AIChatWorker(self._container, self._active_conv.id, text, chosen)
        self._worker.token_received.connect(self._on_token)
        self._worker.finished_response.connect(self._on_finished)
        self._worker.start()

    def _on_token(self, token: str) -> None:
        cursor = self.transcript.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(token)
        self.transcript.setTextCursor(cursor)

    def _on_finished(self, resp: AIResponse) -> None:
        if resp.offline_fallback:
            cursor = self.transcript.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            cursor.insertText(resp.text)
            self.transcript.setTextCursor(cursor)
        self.transcript.append("")
        self.send_btn.setEnabled(True)

    def stop_worker(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(1500)
