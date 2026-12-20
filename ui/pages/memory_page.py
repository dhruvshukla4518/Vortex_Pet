"""Personal Memory management page with Candidate->Confirmed promotion and search."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.memory.service import MEMORY_CATEGORIES
from ui.pages.base_page import BasePage

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class PersonalMemoryPage(BasePage):
    """Browse, search, add, confirm/promote, edit, and delete persistent memories."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Personal Memory",
            "Long-term structured and semantic memory. Uncertain AI inferences remain unconfirmed candidates until validated.",
            parent,
            eyebrow="PERMANENT KNOWLEDGE VAULT",
        )
        self._container = container

        # Search & filter bar
        filter_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Semantic search memories...")
        self.search_input.returnPressed.connect(self.refresh_memories)

        self.cat_filter = QComboBox()
        self.cat_filter.addItem("ALL")
        self.cat_filter.addItems(MEMORY_CATEGORIES)
        self.cat_filter.currentTextChanged.connect(lambda _t: self.refresh_memories())

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All", "Confirmed Only", "Pending Candidate Review"])
        self.status_filter.currentTextChanged.connect(lambda _t: self.refresh_memories())

        search_btn = QPushButton("Search")
        search_btn.setObjectName("primaryBtn")
        search_btn.clicked.connect(self.refresh_memories)

        filter_row.addWidget(self.search_input, 1)
        filter_row.addWidget(self.cat_filter)
        filter_row.addWidget(self.status_filter)
        filter_row.addWidget(search_btn)
        self.body_layout.addLayout(filter_row)

        # Add memory card
        add_card = QFrame()
        add_card.setObjectName("card")
        add_layout = QVBoxLayout(add_card)
        add_layout.setContentsMargins(14, 12, 14, 12)
        add_hdr = QLabel("ADD VERIFIED PERSONAL MEMORY")
        add_hdr.setObjectName("sectionHeader")
        add_layout.addWidget(add_hdr)

        add_row = QHBoxLayout()
        self.add_cat_combo = QComboBox()
        self.add_cat_combo.addItems(MEMORY_CATEGORIES)
        self.add_content_edit = QLineEdit()
        self.add_content_edit.setPlaceholderText("Enter goal, learning milestone, project note, or preference...")
        add_btn = QPushButton("Save Confirmed Memory")
        add_btn.setObjectName("primaryBtn")
        add_btn.clicked.connect(self._add_memory)
        add_row.addWidget(self.add_cat_combo)
        add_row.addWidget(self.add_content_edit, 1)
        add_row.addWidget(add_btn)
        add_layout.addLayout(add_row)
        self.body_layout.addWidget(add_card)

        # Action row
        act_row = QHBoxLayout()
        confirm_btn = QPushButton("Confirm / Promote Selected")
        confirm_btn.setObjectName("violetBtn")
        edit_btn = QPushButton("Edit Selected")
        delete_btn = QPushButton("Delete Selected")
        delete_btn.setObjectName("dangerBtn")
        confirm_btn.clicked.connect(self._confirm_selected)
        edit_btn.clicked.connect(self._edit_selected)
        delete_btn.clicked.connect(self._delete_selected)

        act_row.addWidget(confirm_btn)
        act_row.addWidget(edit_btn)
        act_row.addWidget(delete_btn)
        act_row.addStretch(1)
        self.body_layout.addLayout(act_row)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ID", "Category", "Status", "Confidence", "Source", "Content"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(300)
        self.body_layout.addWidget(self.table)

        self.finalize()
        self.refresh_memories()

    def refresh_memories(self) -> None:
        query = self.search_input.text().strip()
        cat = self.cat_filter.currentText()
        st_mode = self.status_filter.currentText()
        confirmed_only: bool | None = None
        if st_mode == "Confirmed Only":
            confirmed_only = True
        elif st_mode == "Pending Candidate Review":
            confirmed_only = False

        if query:
            hits = self._container.memory.search(query, top_k=50, confirmed_only=(confirmed_only is True))
            rows = [m for m, _score in hits if (cat == "ALL" or m.category == cat)]
            if confirmed_only is False:
                rows = [m for m in rows if not m.confirmed]
        else:
            rows = self._container.memory.list_memories(category=cat, confirmed_only=confirmed_only, limit=150)

        self.table.setRowCount(len(rows))
        for idx, m in enumerate(rows):
            vals = [
                str(m.id),
                m.category,
                "Confirmed" if m.confirmed else "Candidate",
                f"{m.confidence:.2f}",
                m.source,
                m.content,
            ]
            for col, text in enumerate(vals):
                self.table.setItem(idx, col, QTableWidgetItem(text))

    def _selected_id(self) -> int | None:
        r = self.table.currentRow()
        if r < 0:
            return None
        item = self.table.item(r, 0)
        return int(item.text()) if item else None

    def _add_memory(self) -> None:
        text = self.add_content_edit.text().strip()
        if not text:
            return
        res = self._container.memory.create_memory(
            category=self.add_cat_combo.currentText(),
            content=text,
            source="user_explicit",
            confidence=1.0,
            confirmed=True,
        )
        self.add_content_edit.clear()
        self.refresh_memories()
        if res.duplicate_detected:
            QMessageBox.information(self, "Duplicate Merged", "Matching memory already existed and was refreshed.")

    def _confirm_selected(self) -> None:
        mid = self._selected_id()
        if mid is None:
            return
        self._container.memory.confirm_memory(mid)
        self.refresh_memories()

    def _edit_selected(self) -> None:
        mid = self._selected_id()
        if mid is None:
            return
        r = self.table.currentRow()
        old_text = self.table.item(r, 5).text() if self.table.item(r, 5) else ""
        new_text, ok = QInputDialog.getText(self, "Edit Memory", "Update memory content:", text=old_text)
        if ok and new_text.strip():
            self._container.memory.update_memory(mid, content=new_text.strip())
            self.refresh_memories()

    def _delete_selected(self) -> None:
        mid = self._selected_id()
        if mid is None:
            return
        if (
            QMessageBox.question(self, "Delete Memory", "Remove selected memory from persistent store?")
            == QMessageBox.StandardButton.Yes
        ):
            self._container.memory.delete_memory(mid)
            self.refresh_memories()
