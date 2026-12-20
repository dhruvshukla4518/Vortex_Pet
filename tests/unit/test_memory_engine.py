"""Unit tests for Permanent AI Memory: Candidate->Confirmed gate, deduplication, and vector search."""

from __future__ import annotations

from app.bootstrap import VortexContainer


def test_memory_promotion_dedup_and_semantic_search(vortex_container: VortexContainer) -> None:
    mem = vortex_container.memory

    # AI-inferred memories MUST stay unconfirmed even if caller tries confirmed=True
    res_ai = mem.create_memory(
        category="user_preference",
        content="User prefers concise Python examples with type hints",
        source="ai_inferred",
        confidence=0.72,
        confirmed=True,
    )
    assert res_ai.created is True
    assert res_ai.memory.confirmed is False

    # Confirmed-only search excludes unconfirmed candidates
    assert mem.search("Python type hints", confirmed_only=True) == []
    assert len(mem.search("Python type hints", confirmed_only=False)) == 1

    # Explicit confirmation promotes to permanent confirmed semantic memory
    promoted = mem.confirm_memory(res_ai.memory.id)
    assert promoted is not None and promoted.confirmed is True
    hits = mem.search("Python type hints", confirmed_only=True)
    assert len(hits) == 1
    assert hits[0][0].id == res_ai.memory.id

    # Duplicate insertion merges instead of duplicating
    dup = mem.create_memory(
        category="user_preference",
        content="  user prefers concise python examples with type hints ",
        source="user_explicit",
        confidence=0.95,
        confirmed=True,
    )
    assert dup.created is False
    assert dup.duplicate_detected is True

    # Edit and soft-delete
    mem.update_memory(res_ai.memory.id, content="User prefers strict Python 3.11 type hints")
    assert "3.11" in mem.list_memories(confirmed_only=True)[0].content
    assert mem.delete_memory(res_ai.memory.id) is True
    assert mem.list_memories() == []
