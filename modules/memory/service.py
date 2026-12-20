"""Persistent memory engine with Candidate->Confirmed promotion and local vector retrieval."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from database.engine import DatabaseManager
from database.models.entities import MemoryEntry, MemoryLink

logger = logging.getLogger("vortex.memory")

MEMORY_CATEGORIES = [
    "personal_goal",
    "long_term_objective",
    "project",
    "project_milestone",
    "learning_progress",
    "daily_achievement",
    "pending_task",
    "productivity_pattern",
    "user_preference",
    "recommendation_outcome",
]

EMBED_DIM = 128


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def compute_local_embedding(text: str, dim: int = EMBED_DIM) -> np.ndarray:
    """Deterministic lightweight token + trigram hashing vector (100% offline, zero GPU)."""
    vec = np.zeros(dim, dtype=np.float32)
    norm = _normalize_text(text)
    if not norm:
        return vec
    tokens = re.findall(r"[a-z0-9_]+", norm)
    for tok in tokens:
        idx = int(hashlib.blake2b(tok.encode("utf-8"), digest_size=4).hexdigest(), 16) % dim
        vec[idx] += 1.0
    for i in range(max(0, len(norm) - 2)):
        tri = norm[i : i + 3]
        idx = int(hashlib.blake2b(tri.encode("utf-8"), digest_size=4).hexdigest(), 16) % dim
        vec[idx] += 0.35
    mag = float(np.linalg.norm(vec))
    if mag > 1e-8:
        vec /= mag
    return vec


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na <= 1e-8 or nb <= 1e-8:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


@dataclass(slots=True)
class MemoryCreateResult:
    memory: MemoryEntry
    created: bool
    duplicate_detected: bool


class MemoryService:
    """Manages structured + semantic persistent memory with strict validation promotion."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def create_memory(
        self,
        *,
        category: str,
        content: str,
        source: str,
        memory_type: str | None = None,
        confidence: float = 0.7,
        confirmed: bool = False,
        project_id: int | None = None,
        embedding: np.ndarray | None = None,
    ) -> MemoryCreateResult:
        """Create a memory entry, deduplicating and blocking auto-confirmation for AI inferences."""
        clean_content = content.strip()
        if not clean_content:
            raise ValueError("Memory content cannot be empty")
        cat = category if category in MEMORY_CATEGORIES else "user_preference"

        # Enforce Candidate -> Confirmed rule: AI/screen inferences NEVER auto-confirm
        is_ai_or_untrusted = source.startswith(("ai_", "screen_", "ollama", "inferred"))
        safe_confirmed = False if (is_ai_or_untrusted or confidence < 0.85) else bool(confirmed)
        m_type = memory_type or ("semantic" if safe_confirmed else "candidate")
        if safe_confirmed and m_type == "candidate":
            m_type = "semantic"

        norm_hash = hashlib.sha256(_normalize_text(clean_content).encode("utf-8")).hexdigest()
        vec = embedding if embedding is not None else compute_local_embedding(clean_content)
        blob = vec.astype(np.float32).tobytes()

        with self._db.session() as session:
            # Exact normalized duplicate check
            existing = (
                session.query(MemoryEntry)
                .filter(MemoryEntry.content_hash == norm_hash, MemoryEntry.deleted_at.is_(None))
                .first()
            )
            if existing is not None:
                existing.confidence = max(existing.confidence, float(confidence))
                if safe_confirmed and not existing.confirmed:
                    existing.confirmed = True
                    existing.memory_type = "semantic"
                return MemoryCreateResult(existing, created=False, duplicate_detected=True)

            # Near-duplicate semantic check within same category
            candidates = (
                session.query(MemoryEntry)
                .filter(MemoryEntry.category == cat, MemoryEntry.deleted_at.is_(None))
                .all()
            )
            for cand in candidates:
                if cand.embedding_blob:
                    cand_vec = np.frombuffer(cand.embedding_blob, dtype=np.float32)
                    if cand_vec.shape == vec.shape and cosine_similarity(vec, cand_vec) >= 0.94:
                        cand.confidence = max(cand.confidence, float(confidence))
                        return MemoryCreateResult(cand, created=False, duplicate_detected=True)

            row = MemoryEntry(
                memory_type=m_type,
                category=cat,
                content=clean_content,
                content_hash=norm_hash,
                source=source,
                confidence=float(max(0.0, min(1.0, confidence))),
                confirmed=safe_confirmed,
                project_id=project_id,
                embedding_blob=blob,
            )
            session.add(row)
            session.flush()
            return MemoryCreateResult(row, created=True, duplicate_detected=False)

    def confirm_memory(self, memory_id: int) -> MemoryEntry | None:
        """Promote a validated candidate memory to permanent confirmed semantic memory."""
        with self._db.session() as session:
            row = session.get(MemoryEntry, memory_id)
            if row is None or row.deleted_at is not None:
                return None
            row.confirmed = True
            if row.memory_type in ("candidate", "screen_context"):
                row.memory_type = "semantic"
            row.confidence = max(row.confidence, 0.95)
            return row

    def update_memory(
        self,
        memory_id: int,
        *,
        content: str | None = None,
        category: str | None = None,
    ) -> MemoryEntry | None:
        with self._db.session() as session:
            row = session.get(MemoryEntry, memory_id)
            if row is None or row.deleted_at is not None:
                return None
            if content is not None and content.strip():
                row.content = content.strip()
                row.content_hash = hashlib.sha256(_normalize_text(row.content).encode("utf-8")).hexdigest()
                row.embedding_blob = compute_local_embedding(row.content).astype(np.float32).tobytes()
            if category is not None and category in MEMORY_CATEGORIES:
                row.category = category
            return row

    def delete_memory(self, memory_id: int, *, hard: bool = False) -> bool:
        with self._db.session() as session:
            row = session.get(MemoryEntry, memory_id)
            if row is None:
                return False
            if hard:
                session.delete(row)
            else:
                row.deleted_at = datetime.now().astimezone()
            return True

    def link_memories(
        self, source_id: int, target_id: int, link_type: str = "related_to", weight: float = 1.0
    ) -> None:
        with self._db.session() as session:
            session.add(
                MemoryLink(
                    source_memory_id=source_id,
                    target_memory_id=target_id,
                    link_type=link_type,
                    weight=weight,
                )
            )

    def list_memories(
        self,
        *,
        category: str | None = None,
        confirmed_only: bool | None = None,
        project_id: int | None = None,
        limit: int = 100,
    ) -> list[MemoryEntry]:
        with self._db.session() as session:
            q = session.query(MemoryEntry).filter(MemoryEntry.deleted_at.is_(None))
            if category and category != "ALL":
                q = q.filter(MemoryEntry.category == category)
            if confirmed_only is True:
                q = q.filter(MemoryEntry.confirmed.is_(True))
            elif confirmed_only is False:
                q = q.filter(MemoryEntry.confirmed.is_(False))
            if project_id is not None:
                q = q.filter(MemoryEntry.project_id == project_id)
            return q.order_by(MemoryEntry.updated_at.desc(), MemoryEntry.id.desc()).limit(limit).all()

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        confirmed_only: bool = True,
        min_score: float = 0.08,
    ) -> list[tuple[MemoryEntry, float]]:
        """Retrieve relevant memories locally via cosine similarity + keyword boost."""
        q_clean = _normalize_text(query)
        if not q_clean:
            return []
        q_vec = compute_local_embedding(q_clean)
        q_tokens = set(re.findall(r"[a-z0-9_]+", q_clean))

        rows = self.list_memories(confirmed_only=True if confirmed_only else None, limit=500)
        scored: list[tuple[MemoryEntry, float]] = []
        for row in rows:
            if row.embedding_blob:
                vec = np.frombuffer(row.embedding_blob, dtype=np.float32)
            else:
                vec = compute_local_embedding(row.content)
            sim = cosine_similarity(q_vec, vec) if vec.shape == q_vec.shape else 0.0
            row_tokens = set(re.findall(r"[a-z0-9_]+", row.content.lower()))
            overlap = len(q_tokens & row_tokens) / max(1, len(q_tokens))
            score = 0.65 * sim + 0.35 * overlap
            if score >= min_score:
                scored.append((row, round(score, 4)))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]
