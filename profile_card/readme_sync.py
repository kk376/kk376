"""Synchronize dynamic upstream contribution counts inside README.md."""

from __future__ import annotations

import re
from pathlib import Path

_TYPING_UPSTREAM_RE = re.compile(
    r"\d+\+Merged\+Upstream\+PRs\+Across\+\d+\+External\+Repositories"
)
_SUMMARY_MARKER_RE = re.compile(
    r"<!-- UPSTREAM_SUMMARY:START -->.*?<!-- UPSTREAM_SUMMARY:END -->",
    flags=re.DOTALL,
)


def update_readme_upstream_counts(content: str, upstream_prs: int, upstream_repos: int) -> str:
    """Return README content with synchronized merged PR and external repo counts."""
    if upstream_prs <= 0 or upstream_repos <= 0:
        return content

    updated = _TYPING_UPSTREAM_RE.sub(
        f"{upstream_prs}+Merged+Upstream+PRs+Across+{upstream_repos}+External+Repositories",
        content,
    )
    updated = _SUMMARY_MARKER_RE.sub(
        f"<!-- UPSTREAM_SUMMARY:START -->{upstream_prs} merged PRs across {upstream_repos} external repositories<!-- UPSTREAM_SUMMARY:END -->",
        updated,
    )
    return updated


def sync_readme_file(readme_path: Path, upstream_prs: int, upstream_repos: int) -> bool:
    """Update README.md in place if upstream counts changed; returns True when modified."""
    if not readme_path.exists():
        return False
    original = readme_path.read_text(encoding="utf-8")
    updated = update_readme_upstream_counts(original, upstream_prs, upstream_repos)
    if updated == original:
        return False
    readme_path.write_text(updated, encoding="utf-8")
    return True
