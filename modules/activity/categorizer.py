"""Transparent rule-based activity categorization and project evidence matching."""

from __future__ import annotations

from dataclasses import dataclass

ACTIVITY_CATEGORIES = [
    "Programming",
    "Learning",
    "Research",
    "Documentation",
    "Communication",
    "Entertainment",
    "Other",
]

PRODUCTIVE_CATEGORIES = {"Programming", "Learning", "Research", "Documentation"}

PROGRAMMING_PROCS = {
    "code.exe",
    "pycharm64.exe",
    "idea64.exe",
    "devenv.exe",
    "windowsterminal.exe",
    "powershell.exe",
    "pwsh.exe",
    "cmd.exe",
    "python.exe",
    "git-bash.exe",
    "cursor.exe",
    "antigravity.exe",
}

DOC_PROCS = {"winword.exe", "notion.exe", "obsidian.exe", "onenote.exe", "excel.exe", "powerpnt.exe"}
COMM_PROCS = {
    "slack.exe",
    "teams.exe",
    "ms-teams.exe",
    "discord.exe",
    "zoom.exe",
    "outlook.exe",
    "thunderbird.exe",
}
ENTERTAINMENT_PROCS = {"spotify.exe", "vlc.exe", "steam.exe", "epicgameslauncher.exe", "netflix.exe"}
BROWSER_PROCS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}


@dataclass(frozen=True, slots=True)
class CategorizationResult:
    category: str
    confidence: float
    matched_project_id: int | None = None
    reason: str = ""


class ActivityCategorizer:
    """Categorizes foreground windows conservatively without inflating productivity."""

    def categorize(
        self,
        process_name: str,
        window_title: str,
        *,
        is_excluded: bool = False,
        projects: list[tuple[int, str, str]] | None = None,
    ) -> CategorizationResult:
        if is_excluded:
            return CategorizationResult("Other", 1.0, None, "Excluded sensitive window")

        proc = (process_name or "").lower().strip()
        title = (window_title or "").lower()

        matched_proj_id = self._match_project(title, projects or [])

        if proc in PROGRAMMING_PROCS:
            return CategorizationResult("Programming", 0.92, matched_proj_id, f"Developer tool ({proc})")

        if proc in DOC_PROCS:
            return CategorizationResult("Documentation", 0.88, matched_proj_id, f"Document tool ({proc})")

        if proc in COMM_PROCS:
            return CategorizationResult("Communication", 0.85, matched_proj_id, f"Messaging/call app ({proc})")

        if proc in ENTERTAINMENT_PROCS:
            return CategorizationResult("Entertainment", 0.92, None, f"Media/gaming app ({proc})")

        if proc in BROWSER_PROCS:
            return self._categorize_browser_title(title, matched_proj_id)

        if any(kw in title for kw in ("documentation", "readme", "notes", ".md", ".pdf")):
            return CategorizationResult("Documentation", 0.7, matched_proj_id, "Document keyword in title")

        return CategorizationResult("Other", 0.6, matched_proj_id, "Unclassified application")

    def _categorize_browser_title(self, title: str, project_id: int | None) -> CategorizationResult:
        if any(kw in title for kw in ("youtube", "netflix", "twitch", "prime video", "instagram", "reddit")):
            if any(
                edu in title for edu in ("tutorial", "course", "lecture", "python", "coding", "sql", "physics")
            ):
                return CategorizationResult("Learning", 0.72, project_id, "Educational video keyword")
            return CategorizationResult("Entertainment", 0.85, None, "Media/social browser keyword")

        if any(kw in title for kw in ("github", "stackoverflow", "localhost", "127.0.0.1", "fastapi", "pyside")):
            return CategorizationResult("Programming", 0.82, project_id, "Engineering browser context")

        if any(kw in title for kw in ("coursera", "udemy", "edx", "khan academy", "tutorial", "lecture", "study")):
            return CategorizationResult("Learning", 0.82, project_id, "Learning platform keyword")

        if any(
            kw in title for kw in ("arxiv", "scholar", "wikipedia", "docs.", "documentation", "mdn", "research")
        ):
            return CategorizationResult("Research", 0.8, project_id, "Research/docs browser keyword")

        if any(kw in title for kw in ("gmail", "outlook", "slack", "discord", "whatsapp", "mail")):
            return CategorizationResult("Communication", 0.82, project_id, "Web communication keyword")

        # Do NOT assume generic browser tab is productive
        return CategorizationResult("Other", 0.55, project_id, "Generic browser session")

    def _match_project(self, title_lower: str, projects: list[tuple[int, str, str]]) -> int | None:
        if not title_lower:
            return None
        for proj_id, name, workspace_path in projects:
            if name and len(name) >= 3 and name.lower() in title_lower:
                return proj_id
            if workspace_path:
                folder = workspace_path.replace("\\", "/").rstrip("/").split("/")[-1].lower()
                if folder and len(folder) >= 3 and folder in title_lower:
                    return proj_id
        return None
