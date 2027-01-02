"""Synchronize dynamic upstream contribution counts inside README.md."""

from __future__ import annotations

import re
from pathlib import Path

_TYPING_UPSTREAM_RE = re.compile(
    r"\d+\+Merged\+Upstream\+PRs\+Across\+\d+\+External\+Repositories"
)


def _marker_re(name: str) -> re.Pattern[str]:
    return re.compile(rf"<!-- {name}:START -->.*?<!-- {name}:END -->", flags=re.DOTALL)


def _replace_marker(content: str, name: str, value: str) -> str:
    return _marker_re(name).sub(f"<!-- {name}:START -->{value}<!-- {name}:END -->", content)


def update_readme_upstream_counts(
    content: str,
    upstream_prs: int,
    upstream_repos: int,
    *,
    external_merged_prs: int = 0,
    external_merged_repos: int = 0,
    dashcraft_prs: int = 0,
    artcraft_prs: int = 0,
    artcraft_repos: int = 0,
) -> str:
    """Return README content with synchronized external PR and repo counts."""
    if upstream_prs <= 0 or upstream_repos <= 0:
        return content

    updated = _TYPING_UPSTREAM_RE.sub(
        f"{upstream_prs}+Merged+Upstream+PRs+Across+{upstream_repos}+External+Repositories",
        content,
    )
    updated = _replace_marker(
        updated,
        "UPSTREAM_SUMMARY",
        f"{upstream_prs} merged PRs across {upstream_repos} external repositories",
    )
    if dashcraft_prs > 0:
        updated = _replace_marker(updated, "DASHCRAFT_PRS", f"{dashcraft_prs} PRs")
    if artcraft_prs > 0 and artcraft_repos > 0:
        updated = _replace_marker(updated, "ARTCRAFT_PRS", f"{artcraft_prs} PRs across {artcraft_repos} repos")
    if external_merged_prs > 0 and external_merged_repos > 0:
        updated = _replace_marker(
            updated,
            "EXTERNAL_TOTAL",
            f"{external_merged_prs} merged external GitHub PRs total across {external_merged_repos} external repositories",
        )
    return updated


def sync_readme_file(
    readme_path: Path,
    upstream_prs: int,
    upstream_repos: int,
    *,
    external_merged_prs: int = 0,
    external_merged_repos: int = 0,
    dashcraft_prs: int = 0,
    artcraft_prs: int = 0,
    artcraft_repos: int = 0,
) -> bool:
    """Update README.md in place if upstream counts changed; returns True when modified."""
    if not readme_path.exists():
        return False
    original = readme_path.read_text(encoding="utf-8")
    updated = update_readme_upstream_counts(
        original,
        upstream_prs,
        upstream_repos,
        external_merged_prs=external_merged_prs,
        external_merged_repos=external_merged_repos,
        dashcraft_prs=dashcraft_prs,
        artcraft_prs=artcraft_prs,
        artcraft_repos=artcraft_repos,
    )
    if updated == original:
        return False
    readme_path.write_text(updated, encoding="utf-8")
    return True
