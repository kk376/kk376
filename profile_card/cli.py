"""Command-line interface for portrait generation, GitHub sync, and offline SVG rendering."""

from __future__ import annotations

import argparse
import datetime
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from profile_card.ascii_portrait import generate_portrait_from_image, load_portrait, save_portrait
from profile_card.cards_renderer import (
    render_repo_pin_card,
    render_stats_card,
    render_streak_card,
    render_top_langs_card,
)
from profile_card.config import (
    DEFAULT_PROFILE,
    GitHubStats,
    LATTE_THEME,
    MOCHA_THEME,
    StreakStats,
)
from profile_card.github_client import GitHubStatsClient
from profile_card.readme_sync import sync_readme_file
from profile_card.svg_renderer import render_profile_svg

DEFAULT_PORTRAIT_PATH = Path("assets/portrait.json")
DEFAULT_CACHE_PATH = Path("cache/stats_cache.json")
DEFAULT_CARDS_DIR = Path("assets/cards")
DEFAULT_STATS_SNAPSHOT = GitHubStats(
    owned_repos=18,
    contributed_repos=37,
    stars=72,
    commits=1987,
    followers=5,
    loc_added=0,
    loc_deleted=0,
    streak=StreakStats(1987, "Apr 17, 2018 - Present", 0, "No active streak", 0, "—"),
)


def _write_svgs(root: Path, stats: GitHubStats, portrait_path: Path, username: str = DEFAULT_PROFILE.username) -> None:
    portrait = load_portrait(portrait_path)
    profile_today = datetime.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    dark_svg = render_profile_svg(DEFAULT_PROFILE, stats, portrait, MOCHA_THEME, today=profile_today)
    light_svg = render_profile_svg(DEFAULT_PROFILE, stats, portrait, LATTE_THEME, today=profile_today)
    (root / "dark_mode.svg").write_text(dark_svg, encoding="utf-8")
    (root / "light_mode.svg").write_text(light_svg, encoding="utf-8")

    cards_dir = root / DEFAULT_CARDS_DIR
    streak = stats.streak or StreakStats(stats.commits, "All Time", 0, "No active streak", 0, "—")
    for target_dir, theme in ((cards_dir, MOCHA_THEME), (cards_dir / "light", LATTE_THEME)):
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "stats.svg").write_text(render_stats_card(username, stats, theme), encoding="utf-8")
        (target_dir / "top-langs.svg").write_text(render_top_langs_card(stats, theme), encoding="utf-8")
        (target_dir / "streak.svg").write_text(render_streak_card(streak, theme), encoding="utf-8")
        for repo in stats.pinned_repos:
            (target_dir / f"pin-{repo.name}.svg").write_text(
                render_repo_pin_card(repo, theme),
                encoding="utf-8",
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and sync Catppuccin GitHub profile SVGs")
    sub = parser.add_subparsers(dest="command", required=True)

    p_portrait = sub.add_parser("portrait", help="Generate Catppuccin ASCII portrait JSON from local photo")
    p_portrait.add_argument("--photo", type=Path, required=True, help="Local photo path (must stay gitignored)")
    p_portrait.add_argument("--output", type=Path, default=DEFAULT_PORTRAIT_PATH)

    p_sync = sub.add_parser("sync", help="Fetch live GitHub stats and regenerate dark/light SVGs")
    p_sync.add_argument("--portrait", type=Path, default=DEFAULT_PORTRAIT_PATH)
    p_sync.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    p_sync.add_argument("--root", type=Path, default=Path("."))

    p_render = sub.add_parser("render", help="Render dark/light SVGs locally without network calls")
    p_render.add_argument("--portrait", type=Path, default=DEFAULT_PORTRAIT_PATH)
    p_render.add_argument("--root", type=Path, default=Path("."))

    args = parser.parse_args(argv)

    if args.command == "portrait":
        portrait = generate_portrait_from_image(args.photo)
        save_portrait(portrait, args.output)
        print(f"Saved ASCII portrait ({portrait.cols}x{len(portrait.dark_rows)}) to {args.output}")
        return 0

    if args.command == "sync":
        token = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
        username = os.environ.get("USER_NAME") or DEFAULT_PROFILE.username
        client = GitHubStatsClient(username=username, token=token, cache_path=args.cache)
        stats = client.fetch_stats()
        _write_svgs(args.root, stats, args.portrait, username=username)
        sync_readme_file(
            args.root / "README.md",
            stats.upstream_prs,
            stats.upstream_repos,
            external_merged_prs=stats.external_merged_prs,
            external_merged_repos=stats.external_merged_repos,
            dashcraft_prs=stats.dashcraft_prs,
            artcraft_prs=stats.artcraft_prs,
            artcraft_repos=stats.artcraft_repos,
        )
        print(
            f"Synced @{username}: repos={stats.owned_repos} ({stats.contributed_repos} contrib), "
            f"stars={stats.stars}, commits={stats.commits}, loc={stats.loc_net:+d}, "
            f"upstream={stats.upstream_prs}/{stats.upstream_repos}"
        )
        return 0

    if args.command == "render":
        _write_svgs(args.root, DEFAULT_STATS_SNAPSHOT, args.portrait)
        print("Rendered dark_mode.svg and light_mode.svg")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
