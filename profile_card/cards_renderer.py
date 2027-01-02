"""Self-rendered Catppuccin SVG telemetry cards (stats, languages, streak, repo pins)."""

from __future__ import annotations

import textwrap

from profile_card.config import (
    GitHubStats,
    MOCHA_THEME,
    PinnedRepo,
    StreakStats,
    ThemePalette,
    sanitize_hex_color,
    sanitize_svg_text as _clean,
)

_FONT_STACK = "'Segoe UI',Ubuntu,Cantarell,'Helvetica Neue',Arial,sans-serif"

_ICONS = {
    "star": (
        '<path fill-rule="evenodd" d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 '
        '.416 1.279l-3.046 2.97.719 4.192a.75.75 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 '
        '1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"/>'
    ),
    "commit": (
        '<path fill-rule="evenodd" d="M10.5 7.75a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Zm1.43.75a4.002 '
        '4.002 0 0 1-7.86 0H.75a.75.75 0 1 1 0-1.5h3.32a4.001 4.001 0 0 1 7.86 0h3.32a.75.75 0 1 1 '
        '0 1.5h-3.32Z"/>'
    ),
    "pr": (
        '<path fill-rule="evenodd" d="M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 '
        '0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 '
        '0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 '
        '3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 '
        '0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z"/>'
    ),
    "issue": (
        '<path d="M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z"/>'
        '<path d="M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z"/>'
    ),
    "repo": (
        '<path fill-rule="evenodd" d="M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 '
        '0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 '
        '2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8V1.5Z"/>'
    ),
    "fork": (
        '<path fill-rule="evenodd" d="M5 5.372v.878c0 .414.336.75.75.75h4.5a.75.75 0 0 0 '
        '.75-.75v-.878a2.25 2.25 0 1 1 1.5 0v.878a2.25 2.25 0 0 1-2.25 2.25h-1.5v2.128a2.251 2.251 0 '
        '1 1-1.5 0V8.5h-1.5A2.25 2.25 0 0 1 3.5 6.25v-.878a2.25 2.25 0 1 1 1.5 0ZM5 3.25a.75.75 0 '
        '1 0-1.5 0 .75.75 0 0 0 1.5 0Zm6.75.75a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5Zm-3 8.75a.75.75 '
        '0 1 0-1.5 0 .75.75 0 0 0 1.5 0Z"/>'
    ),
    "flame": (
        '<path d="M12.5 23.5c-3.9 0-6.5-2.6-6.5-6.2 0-2.7 1.3-5.1 3.5-7.4.5-.5 1.3-.1 1.2.6-.1 1.1.3 '
        '2.1 1.1 2.7.1-2.9 1.6-5.7 4-7.8.5-.4 1.3 0 1.2.7-.2 1.8.6 3.5 1.9 4.8 1.5 1.6 2.1 3.4 2.1 '
        '5.5 0 4-3.1 7.1-8.5 7.1Z"/>'
    ),
}


def _card_shell(
    width: int,
    height: int,
    title: str,
    body: str,
    theme: ThemePalette,
    extra_css: str = "",
) -> str:
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="card-title">\n'
        f"<title id=\"card-title\">{_clean(title)}</title>\n"
        "<style>\n"
        f".title {{ font: 700 17px {_FONT_STACK}; fill: {theme.mauve}; }}\n"
        f".label {{ font: 600 13.5px {_FONT_STACK}; fill: {theme.text}; }}\n"
        f".value {{ font: 700 13.5px {_FONT_STACK}; fill: {theme.text}; font-variant-numeric: tabular-nums; }}\n"
        f".muted {{ font: 500 12px {_FONT_STACK}; fill: {theme.subtext}; }}\n"
        f"{extra_css}"
        "</style>\n"
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" '
        f'fill="{theme.base}" stroke="{theme.surface0}" stroke-width="1"/>\n'
        f"{body}\n"
        "</svg>\n"
    )


def _wrap_lines(text: str, width: int, max_lines: int) -> list[str]:
    clean = " ".join(text.split())
    if not clean:
        return ["No description provided."]
    lines = textwrap.wrap(clean, width=width, break_long_words=True, break_on_hyphens=True)
    if len(lines) <= max_lines:
        return lines
    clipped = lines[:max_lines]
    last = clipped[-1]
    clipped[-1] = (last[: max(1, width - 3)].rstrip() + "...")
    return clipped


def render_stats_card(username: str, stats: GitHubStats, theme: ThemePalette = MOCHA_THEME) -> str:
    """Render the overall GitHub metrics card matching the profile SVG palette."""
    title = f"{username}'s GitHub Stats"
    rows = [
        ("star", "Total Stars Earned:", f"{stats.stars:,}"),
        ("commit", "Total Contributions:", f"{stats.commits:,}"),
        ("pr", "External PRs:", f"{stats.total_prs:,}"),
        ("issue", "Total Issues:", f"{stats.total_issues:,}"),
        ("repo", "Contributed to (repos):", f"{stats.contributed_repos:,}"),
    ]

    row_parts: list[str] = [f'<text x="24" y="34" class="title">{_clean(title)}</text>']
    start_y = 66
    step_y = 25
    for idx, (icon_key, label, value) in enumerate(rows):
        y = start_y + idx * step_y
        row_parts.append(
            f'<g transform="translate(24, {y - 12})" fill="{theme.value}">{_ICONS[icon_key]}</g>'
            f'<text x="48" y="{y}" class="label">{_clean(label)}</text>'
            f'<text x="310" y="{y}" class="value" text-anchor="end">{_clean(value)}</text>'
        )

    # Expressive activity ring summarizing merged upstream contributions cleanly.
    cx, cy, radius = 392, 108, 38
    badge_value = f"{stats.upstream_prs:,}"
    badge_caption = "Upstream PRs"
    row_parts.append(
        f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{theme.surface0}" stroke-width="6"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{theme.mauve}" stroke-width="6" '
        f'stroke-linecap="round" stroke-dasharray="188 240" transform="rotate(-90 {cx} {cy})"/>'
        f'<text x="{cx}" y="{cy + 7}" class="ring-num" text-anchor="middle">{_clean(badge_value)}</text>'
        f'<text x="{cx}" y="{cy + 56}" class="muted" text-anchor="middle">{badge_caption}</text>'
    )

    extra_css = f".ring-num {{ font: 700 22px {_FONT_STACK}; fill: {theme.key}; font-variant-numeric: tabular-nums; }}\n"
    return _card_shell(467, 195, title, "\n".join(row_parts), theme, extra_css=extra_css)


def render_top_langs_card(
    stats: GitHubStats,
    theme: ThemePalette = MOCHA_THEME,
    limit: int = 6,
) -> str:
    """Render top public repository language distribution card."""
    title = "Most Used Languages"
    top = [lang for lang in stats.languages if lang.size > 0][:limit]
    total_bytes = sum(lang.size for lang in top)

    extra_css = (
        f".lang-title {{ font: 700 16px {_FONT_STACK}; fill: {theme.mauve}; }}\n"
        f".lang-label {{ font: 500 11px {_FONT_STACK}; fill: {theme.text}; font-variant-numeric: tabular-nums; }}\n"
        f".lang-pct {{ font: 500 11px {_FONT_STACK}; fill: {theme.subtext}; }}\n"
    )
    parts: list[str] = [f'<text x="24" y="31" class="lang-title">{title}</text>']
    if total_bytes <= 0:
        parts.append(f'<text x="150" y="92" class="muted" text-anchor="middle">No language data available</text>')
        return _card_shell(300, 165, title, "\n".join(parts), theme, extra_css=extra_css)

    bar_x, bar_y, bar_w, bar_h = 24, 48, 252, 8
    segments: list[str] = []
    cursor_x = float(bar_x)
    for idx, lang in enumerate(top):
        color = sanitize_hex_color(lang.color, theme.value)
        if idx == len(top) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - cursor_x)
        else:
            seg_w = bar_w * (lang.size / total_bytes)
        segments.append(
            f'<rect x="{cursor_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" fill="{color}"/>'
        )
        cursor_x += seg_w

    parts.append(
        "<defs>"
        f'<clipPath id="lang-bar-clip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4"/></clipPath>'
        "</defs>"
        '<g clip-path="url(#lang-bar-clip)">\n' + "\n".join(segments) + "\n</g>"
    )

    for idx, lang in enumerate(top):
        col = idx % 2
        row = idx // 2
        x = 24 + col * 134
        y = 82 + row * 28
        pct = (lang.size / total_bytes) * 100.0
        color = sanitize_hex_color(lang.color, theme.value)
        name = lang.name if len(lang.name) <= 11 else f"{lang.name[:10]}..."
        parts.append(
            f'<circle cx="{x + 4}" cy="{y - 3.5}" r="4.5" fill="{color}"/>'
            f'<text x="{x + 14}" y="{y}" class="lang-label">{_clean(name)} <tspan class="lang-pct">{pct:.2f}%</tspan></text>'
        )

    return _card_shell(300, 165, title, "\n".join(parts), theme, extra_css=extra_css)


def render_streak_card(streak: StreakStats, theme: ThemePalette = MOCHA_THEME) -> str:
    """Render full-width 3-column GitHub contribution streak telemetry card."""
    title = "GitHub Contribution Streak"
    extra_css = (
        f".big-num {{ font: 700 28px {_FONT_STACK}; fill: {theme.text}; font-variant-numeric: tabular-nums; }}\n"
        f".cur-num {{ font: 700 28px {_FONT_STACK}; fill: {theme.text}; font-variant-numeric: tabular-nums; }}\n"
        f".cur-label {{ font: 700 13.5px {_FONT_STACK}; fill: {theme.key}; }}\n"
        f".col-label {{ font: 600 13.5px {_FONT_STACK}; fill: {theme.text}; }}\n"
        f".date-cap {{ font: 500 11px {_FONT_STACK}; fill: {theme.subtext}; }}\n"
    )

    parts = [
        f'<line x1="165" y1="28" x2="165" y2="167" stroke="{theme.surface0}" stroke-width="1"/>',
        f'<line x1="330" y1="28" x2="330" y2="167" stroke="{theme.surface0}" stroke-width="1"/>',
        # Column 1: Total Contributions
        f'<text x="82.5" y="84" class="big-num" text-anchor="middle">{streak.total_contributions:,}</text>',
        f'<text x="82.5" y="116" class="col-label" text-anchor="middle">Total Contributions</text>',
        f'<text x="82.5" y="142" class="date-cap" text-anchor="middle">{_clean(streak.total_range)}</text>',
        # Column 2: Current Streak with ring + flame accent
        f'<circle cx="247.5" cy="68" r="36" fill="none" stroke="{theme.mauve}" stroke-width="4.5"/>',
        f'<circle cx="247.5" cy="32" r="12" fill="{theme.base}"/>',
        f'<g transform="translate(233.5, 18)" fill="{theme.key}">{_ICONS["flame"]}</g>',
        f'<text x="247.5" y="78" class="cur-num" text-anchor="middle">{streak.current_streak:,}</text>',
        f'<text x="247.5" y="130" class="cur-label" text-anchor="middle">Current Streak</text>',
        f'<text x="247.5" y="153" class="date-cap" text-anchor="middle">{_clean(streak.current_range)}</text>',
        # Column 3: Longest Streak
        f'<text x="412.5" y="84" class="big-num" text-anchor="middle">{streak.longest_streak:,}</text>',
        f'<text x="412.5" y="116" class="col-label" text-anchor="middle">Longest Streak</text>',
        f'<text x="412.5" y="142" class="date-cap" text-anchor="middle">{_clean(streak.longest_range)}</text>',
    ]
    return _card_shell(495, 195, title, "\n".join(parts), theme, extra_css=extra_css)


def render_repo_pin_card(repo: PinnedRepo, theme: ThemePalette = MOCHA_THEME) -> str:
    """Render a compact pinned repository summary card matching github-readme-stats 400px geometry."""
    title = f"{repo.owner}/{repo.name}"
    desc_lines = _wrap_lines(repo.description, width=56, max_lines=3)
    extra_css = (
        f".repo-title {{ font: 700 15px {_FONT_STACK}; fill: {theme.mauve}; }}\n"
        f".pill-text {{ font: 600 10.5px {_FONT_STACK}; fill: {theme.subtext}; }}\n"
        f".desc {{ font: 400 12px {_FONT_STACK}; fill: {theme.subtext}; }}\n"
        f".meta {{ font: 500 12px {_FONT_STACK}; fill: {theme.text}; font-variant-numeric: tabular-nums; }}\n"
    )

    parts = [
        f'<g transform="translate(22, 22)" fill="{theme.value}">{_ICONS["repo"]}</g>',
        f'<text x="44" y="34" class="repo-title">{_clean(repo.name)}</text>',
        f'<rect x="330" y="19" width="48" height="20" rx="10" fill="none" stroke="{theme.surface0}" stroke-width="1"/>',
        f'<text x="354" y="33" class="pill-text" text-anchor="middle">Public</text>',
    ]

    for idx, line in enumerate(desc_lines):
        parts.append(f'<text x="22" y="{61 + idx * 19}" class="desc">{_clean(line)}</text>')

    meta_x = 22
    meta_y = 131
    if repo.language:
        lang_color = sanitize_hex_color(repo.language_color, theme.value)
        parts.append(
            f'<circle cx="{meta_x + 5}" cy="{meta_y - 4}" r="5" fill="{lang_color}"/>'
            f'<text x="{meta_x + 15}" y="{meta_y}" class="meta">{_clean(repo.language)}</text>'
        )
        meta_x += 22 + len(repo.language) * 7 + 14

    stars_txt = f"{repo.stars:,}"
    parts.append(
        f'<g transform="translate({meta_x}, {meta_y - 12})" fill="{theme.subtext}">{_ICONS["star"]}</g>'
        f'<text x="{meta_x + 20}" y="{meta_y}" class="meta">{_clean(stars_txt)}</text>'
    )
    meta_x += 26 + len(stars_txt) * 7 + 12

    if repo.forks > 0:
        forks_txt = f"{repo.forks:,}"
        parts.append(
            f'<g transform="translate({meta_x}, {meta_y - 12})" fill="{theme.subtext}">{_ICONS["fork"]}</g>'
            f'<text x="{meta_x + 20}" y="{meta_y}" class="meta">{_clean(forks_txt)}</text>'
        )

    return _card_shell(400, 150, title, "\n".join(parts), theme, extra_css=extra_css)
