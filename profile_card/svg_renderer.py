"""Deterministic Catppuccin SVG card renderer with exact dot-leader alignment."""

from __future__ import annotations

import datetime
import re
from xml.sax.saxutils import escape

from profile_card.ascii_portrait import PortraitArt
from profile_card.config import GitHubStats, ProfileInfo, ThemePalette, compute_uptime

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad\u2060\u202a-\u202e]")

CARD_WIDTH = 1076
CARD_HEIGHT = 568
RIGHT_COL_X = 404
PORTRAIT_X = 22
TARGET_COLS = 76


def _clean_text(value: str) -> str:
    return escape(_ZERO_WIDTH_RE.sub("", value))


def format_dotted_row(key: str, value: str, target_cols: int = TARGET_COLS) -> tuple[str, str, str]:
    """Return (prefix, dots, value) padded cleanly to target_cols."""
    prefix = f". {key}: "
    pad = target_cols - len(prefix) - len(value)
    if pad <= 1:
        dots = " "
    elif pad == 2:
        dots = ". "
    else:
        dots = " " + ("." * (pad - 2)) + " "
    return prefix, dots, value


def _dots_for_width(used_chars: int, total_width: int) -> str:
    pad = total_width - used_chars
    if pad <= 1:
        return " "
    if pad == 2:
        return ". "
    return " " + ("." * (pad - 2)) + " "


def _render_section_header(y: int, title: str, is_root: bool = False) -> str:
    label = title if is_root else f"- {title}"
    rule_len = max(4, TARGET_COLS - len(label) - 1)
    rule = "—" * rule_len
    cls_attr = ' class="header"' if is_root else ' class="section"'
    return (
        f'<tspan x="{RIGHT_COL_X}" y="{y}">'
        f'<tspan{cls_attr}>{_clean_text(label)}</tspan>'
        f' <tspan class="dots">{rule}</tspan>'
        f"</tspan>"
    )


def _render_dotted_tspan(y: int, key: str, value: str) -> str:
    _, dots, val = format_dotted_row(key, value, TARGET_COLS)
    safe_key = _clean_text(key)
    safe_val = _clean_text(val)
    return (
        f'<tspan x="{RIGHT_COL_X}" y="{y}">'
        f'<tspan class="dots">. </tspan>'
        f'<tspan class="key">{safe_key}</tspan>'
        f'<tspan class="dots">:{dots}</tspan>'
        f'<tspan class="value">{safe_val}</tspan>'
        f"</tspan>"
    )


def _render_split_stat_row(
    y: int,
    left_key: str,
    left_value_markup: str,
    left_visible_len: int,
    right_key: str,
    right_value: str,
) -> str:
    left_col_width = 44
    right_col_width = TARGET_COLS - left_col_width - 3  # ' | ' separator

    left_prefix_len = 2 + len(left_key) + 1  # '. <key>:'
    left_dots = _dots_for_width(left_prefix_len + left_visible_len, left_col_width)

    right_prefix_len = len(right_key) + 1  # '<key>:'
    right_dots = _dots_for_width(right_prefix_len + len(right_value), right_col_width)

    return (
        f'<tspan x="{RIGHT_COL_X}" y="{y}">'
        f'<tspan class="dots">. </tspan>'
        f'<tspan class="key">{_clean_text(left_key)}</tspan>'
        f'<tspan class="dots">:{left_dots}</tspan>'
        f"{left_value_markup}"
        f'<tspan class="dots"> | </tspan>'
        f'<tspan class="key">{_clean_text(right_key)}</tspan>'
        f'<tspan class="dots">:{right_dots}</tspan>'
        f'<tspan class="value">{_clean_text(right_value)}</tspan>'
        f"</tspan>"
    )


def _render_portrait_lines(portrait: PortraitArt, theme: ThemePalette) -> list[str]:
    rows = portrait.dark_rows if theme.is_dark else portrait.light_rows
    lines: list[str] = []
    start_y = 32
    step_y = 18
    for idx, row in enumerate(rows):
        y = start_y + idx * step_y
        parts: list[str] = []
        for span in row.spans:
            safe_txt = _clean_text(span.text)
            if span.css_class:
                parts.append(f'<tspan class="{_clean_text(span.css_class)}">{safe_txt}</tspan>')
            else:
                parts.append(safe_txt)
        lines.append(f'<tspan x="{PORTRAIT_X}" y="{y}">{"".join(parts)}</tspan>')
    return lines


def render_profile_svg(
    profile: ProfileInfo,
    stats: GitHubStats,
    portrait: PortraitArt,
    theme: ThemePalette,
    today: datetime.date | None = None,
) -> str:
    """Render a complete, valid Catppuccin SVG card for the requested theme."""
    uptime = compute_uptime(profile.birthday, today)
    projects_str = ", ".join(profile.projects)

    repos_num = f"{stats.owned_repos:,}"
    contrib_num = f"{stats.contributed_repos:,}"
    stars_num = f"{stats.stars:,}"
    commits_num = f"{stats.commits:,}"
    followers_num = f"{stats.followers:,}"
    loc_net = f"{stats.loc_net:,}"
    loc_add = f"{stats.loc_added:,}++"
    loc_del = f"{stats.loc_deleted:,}--"

    repos_markup = (
        f'<tspan class="value">{repos_num}</tspan>'
        f'<tspan class="dots"> {{</tspan>'
        f'<tspan class="key">Contributed</tspan>'
        f'<tspan class="dots">: </tspan>'
        f'<tspan class="value">{contrib_num}</tspan>'
        f'<tspan class="dots">}}</tspan>'
    )
    repos_visible_len = len(f"{repos_num} {{Contributed: {contrib_num}}}")

    loc_markup = (
        f'<tspan class="value">{loc_net}</tspan>'
        f'<tspan class="dots"> ( </tspan>'
        f'<tspan class="add">{loc_add}</tspan>'
        f'<tspan class="dots">, </tspan>'
        f'<tspan class="del">{loc_del}</tspan>'
        f'<tspan class="dots"> )</tspan>'
    )
    loc_visible_len = len(f"{loc_net} ( {loc_add}, {loc_del} )")
    loc_dots = _dots_for_width(len(". Lines of Code:") + loc_visible_len, TARGET_COLS)

    # Vertical layout balanced cleanly against the 29-row portrait column.
    rows_svg: list[str] = [
        _render_section_header(38, profile.handle, is_root=True),
        _render_dotted_tspan(59, "Status", profile.status),
        _render_dotted_tspan(79, "Location", profile.location),
        _render_dotted_tspan(99, "Uptime", uptime),
        _render_dotted_tspan(119, "OS", profile.operating_systems),
        _render_dotted_tspan(139, "Terminal", profile.terminals),
        _render_section_header(170, "Tech Stack"),
        _render_dotted_tspan(191, "Data & Viz", profile.data_viz),
        _render_dotted_tspan(211, "Analytics & DB", profile.analytics_db),
        _render_dotted_tspan(231, "Backend & API", profile.backend_api),
        _render_dotted_tspan(251, "DevOps & Tools", profile.devops_tools),
        _render_dotted_tspan(271, "Languages", profile.spoken_languages),
        _render_section_header(302, "Projects & Hobbies"),
        _render_dotted_tspan(323, "Projects", projects_str),
        _render_dotted_tspan(343, "Hobbies", profile.hobbies),
        _render_section_header(374, "Contact"),
        _render_dotted_tspan(395, "Email", profile.email),
        _render_dotted_tspan(415, "LinkedIn", profile.linkedin),
        _render_dotted_tspan(435, "X", profile.x_handle),
        _render_section_header(466, "GitHub Stats"),
        _render_split_stat_row(487, "Repos", repos_markup, repos_visible_len, "Stars", stars_num),
        _render_split_stat_row(
            507,
            "Contributions",
            f'<tspan class="value">{commits_num}</tspan>',
            len(commits_num),
            "Followers",
            followers_num,
        ),
        (
            f'<tspan x="{RIGHT_COL_X}" y="527">'
            f'<tspan class="dots">. </tspan>'
            f'<tspan class="key">Lines of Code</tspan>'
            f'<tspan class="dots">:{loc_dots}</tspan>'
            f"{loc_markup}"
            f"</tspan>"
        ),
    ]

    portrait_lines = "\n".join(_render_portrait_lines(portrait, theme))
    info_lines = "\n".join(rows_svg)

    return f"""<?xml version='1.0' encoding='UTF-8'?>
<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_WIDTH}px" height="{CARD_HEIGHT}px" viewBox="0 0 {CARD_WIDTH} {CARD_HEIGHT}" font-family="MonoFallback,'JetBrains Mono','Cascadia Code','Fira Code',Consolas,'DejaVu Sans Mono','Liberation Mono',monospace" font-size="14px">
<style>
@font-face {{
  font-family: 'MonoFallback';
  src: local('JetBrains Mono'), local('Cascadia Code'), local('Fira Code'), local('Consolas'), local('DejaVu Sans Mono');
  font-display: swap;
}}
.header {{ fill: {theme.mauve}; font-weight: 700; }}
.section {{ fill: {theme.mauve}; font-weight: 700; }}
.key {{ fill: {theme.key}; font-weight: 600; }}
.value {{ fill: {theme.value}; }}
.dots {{ fill: {theme.dots}; }}
.add {{ fill: {theme.add}; font-weight: 600; }}
.del {{ fill: {theme.delete}; font-weight: 600; }}
.p-hair {{ fill: {theme.p_hair}; }}
.p-skin {{ fill: {theme.p_skin}; }}
.p-suit {{ fill: {theme.p_suit}; }}
.p-accent {{ fill: {theme.p_accent}; }}
text, tspan {{ white-space: pre; }}
</style>
<rect x="0.5" y="0.5" width="{CARD_WIDTH - 1}" height="{CARD_HEIGHT - 1}" rx="14" fill="{theme.base}" stroke="{theme.surface0}" stroke-width="1"/>
<rect x="12" y="12" width="374" height="{CARD_HEIGHT - 24}" rx="10" fill="{theme.mantle}"/>
<text x="{PORTRAIT_X}" y="32" fill="{theme.text}" class="ascii">
{portrait_lines}
</text>
<text x="{RIGHT_COL_X}" y="38" fill="{theme.text}">
{info_lines}
</text>
</svg>
"""
