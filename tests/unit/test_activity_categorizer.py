"""Unit tests for conservative ActivityCategorizer and project matching."""

from __future__ import annotations

from modules.activity.categorizer import ActivityCategorizer


def test_categorizer_distinguishes_productive_vs_entertainment() -> None:
    cat = ActivityCategorizer()
    assert cat.categorize("Code.exe", "main.py - VORTEX").category == "Programming"
    assert cat.categorize("chrome.exe", "YouTube - Funny Cats").category == "Entertainment"
    assert cat.categorize("chrome.exe", "YouTube - Python Asyncio Tutorial").category == "Learning"
    assert cat.categorize("chrome.exe", "arXiv - Transformer Paper").category == "Research"
    assert cat.categorize("chrome.exe", "New Tab").category == "Other"
    assert cat.categorize("1Password.exe", "Vault", is_excluded=True).category == "Other"


def test_categorizer_links_active_projects_from_title() -> None:
    cat = ActivityCategorizer()
    projects = [(7, "VORTEX", r"D:\Projects\VORTEX")]
    res = cat.categorize("Code.exe", "tracker.py - VORTEX", projects=projects)
    assert res.category == "Programming"
    assert res.matched_project_id == 7
