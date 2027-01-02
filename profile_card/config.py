"""Immutable Catppuccin palettes, profile facts, and calendar uptime logic."""

from __future__ import annotations

import calendar
import datetime
import re
from dataclasses import dataclass, replace
from xml.sax.saxutils import escape

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad\u2060\u202a-\u202e]")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def sanitize_svg_text(value: str) -> str:
    """Strip invisible bidi/zero-width artifacts and escape XML characters."""
    return escape(_ZERO_WIDTH_RE.sub("", value))


def sanitize_hex_color(value: str | None, fallback: str) -> str:
    """Return a validated #RRGGBB hex color or the safe fallback."""
    if value and _HEX_COLOR_RE.match(value):
        return value
    return fallback


@dataclass(frozen=True)
class ThemePalette:
    """Color tokens for a Catppuccin SVG card theme."""

    name: str
    is_dark: bool
    base: str
    mantle: str
    surface0: str
    dots: str
    text: str
    subtext: str
    mauve: str
    key: str
    value: str
    add: str
    delete: str
    p_hair: str
    p_skin: str
    p_suit: str
    p_accent: str


MOCHA_THEME = ThemePalette(
    name="mocha",
    is_dark=True,
    base="#1e1e2e",
    mantle="#181825",
    surface0="#313244",
    dots="#585b70",
    text="#cdd6f4",
    subtext="#a6adc8",
    mauve="#cba6f7",
    key="#fab387",
    value="#89b4fa",
    add="#a6e3a1",
    delete="#f38ba8",
    p_hair="#b4befe",
    p_skin="#f5e0dc",
    p_suit="#9399b2",
    p_accent="#cba6f7",
)

LATTE_THEME = ThemePalette(
    name="latte",
    is_dark=False,
    base="#eff1f5",
    mantle="#e6e9ef",
    surface0="#ccd0da",
    dots="#9ca0b0",
    text="#4c4f69",
    subtext="#6c6f85",
    mauve="#8839ef",
    key="#d20f39",
    value="#1e66f5",
    add="#40a02b",
    delete="#d20f39",
    p_hair="#4c4f69",
    p_skin="#6c6f85",
    p_suit="#5c5f77",
    p_accent="#8839ef",
)


@dataclass(frozen=True)
class ProfileInfo:
    """Authoritative user profile fields rendered into the SVG card."""

    username: str
    handle: str
    birthday: datetime.date
    status: str
    location: str
    operating_systems: str
    terminals: str
    data_viz: str
    analytics_db: str
    backend_api: str
    devops_tools: str
    spoken_languages: str
    projects: tuple[str, ...]
    hobbies: str
    email: str
    linkedin: str
    x_handle: str

    def with_overrides(self, **changes: object) -> ProfileInfo:
        """Return a modified copy with selected fields replaced."""
        return replace(self, **changes)


DEFAULT_PROFILE = ProfileInfo(
    username="kk376",
    handle="kushagra@kk376",
    birthday=datetime.date(2001, 3, 5),
    status="Data Analytics · Python · Seeking Roles",
    location="Jaipur, Rajasthan, India",
    operating_systems="Fedora Linux 45 (GNOME 51.1), Windows 11",
    terminals="Ghostty (zsh), Windows Terminal (pwsh)",
    data_viz="NumPy, Pandas, Matplotlib, Seaborn, Plotly",
    analytics_db="Excel, Power BI, PostgreSQL",
    backend_api="Python, FastAPI, Django, REST API",
    devops_tools="Linux, Git, GitHub, Docker, CI/CD, Deployment",
    spoken_languages="Hindi, English, Punjabi",
    projects=("kkfetch", "kktypr", "kkpdf-zed", "fedora-post-install"),
    hobbies="Linux, Open Source, AI Agents, Mechanical Keyboards, Gaming",
    email="kkushagra86@gmail.com",
    linkedin="linkedin.com/in/kushagra-kumar376",
    x_handle="x.com/kushagra376264",
)


@dataclass(frozen=True)
class LanguageStat:
    """Aggregated language byte share from public non-fork repositories."""

    name: str
    color: str
    size: int


@dataclass(frozen=True)
class StreakStats:
    """GitHub contribution streak metrics formatted for card rendering."""

    total_contributions: int
    total_range: str
    current_streak: int
    current_range: str
    longest_streak: int
    longest_range: str


@dataclass(frozen=True)
class PinnedRepo:
    """Repository metadata shown in self-rendered pin cards."""

    owner: str
    name: str
    description: str
    stars: int
    forks: int
    language: str | None = None
    language_color: str | None = None


@dataclass(frozen=True)
class GitHubStats:
    """Aggregated GitHub metrics shown in the card footer and telemetry cards."""

    owned_repos: int
    contributed_repos: int
    stars: int
    commits: int
    followers: int
    loc_added: int
    loc_deleted: int
    upstream_prs: int = 0
    upstream_repos: int = 0
    external_merged_prs: int = 0
    external_merged_repos: int = 0
    dashcraft_prs: int = 0
    artcraft_prs: int = 0
    artcraft_repos: int = 0
    total_prs: int = 0
    total_issues: int = 0
    languages: tuple[LanguageStat, ...] = ()
    streak: StreakStats | None = None
    pinned_repos: tuple[PinnedRepo, ...] = ()

    @property
    def loc_net(self) -> int:
        return self.loc_added - self.loc_deleted


def _add_months(anchor: datetime.date, months: int) -> datetime.date:
    total_months = (anchor.year * 12 + (anchor.month - 1)) + months
    year, zero_month = divmod(total_months, 12)
    month = zero_month + 1
    day = min(anchor.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)


def _plural(count: int, unit: str) -> str:
    return f"{count} {unit}" if count == 1 else f"{count} {unit}s"


def compute_uptime(birth_date: datetime.date, today: datetime.date | None = None) -> str:
    """Compute human-readable calendar uptime since birth_date."""
    current = today or datetime.date.today()
    if current < birth_date:
        raise ValueError("today must not precede birth_date")

    total_months = (current.year - birth_date.year) * 12 + (current.month - birth_date.month)
    if _add_months(birth_date, total_months) > current:
        total_months -= 1

    years, months = divmod(total_months, 12)
    month_anchor = _add_months(birth_date, total_months)
    days = (current - month_anchor).days

    parts = f"{_plural(years, 'year')}, {_plural(months, 'month')}, {_plural(days, 'day')}"
    if months == 0 and days == 0:
        return f"{parts} 🎂"
    return parts


def _format_card_date(value: datetime.date, include_year: bool) -> str:
    if include_year:
        return f"{value:%b} {value.day}, {value.year}"
    return f"{value:%b} {value.day}"


def _format_date_span(start: datetime.date, end: datetime.date, today: datetime.date) -> str:
    if start == end:
        return _format_card_date(start, include_year=(start.year != today.year))
    include_year = start.year != end.year or end.year != today.year
    return f"{_format_card_date(start, include_year)} - {_format_card_date(end, include_year)}"


def compute_streak_stats(
    active_dates: set[datetime.date],
    total_contributions: int,
    created_at: datetime.date,
    today: datetime.date | None = None,
) -> StreakStats:
    """Compute current and longest daily contribution streaks across year boundaries."""
    current = today or datetime.date.today()
    total_range = f"{_format_card_date(created_at, include_year=True)} - Present"

    yesterday = current - datetime.timedelta(days=1)
    anchor = current if current in active_dates else (yesterday if yesterday in active_dates else None)
    current_streak = 0
    current_range = "No active streak"
    if anchor is not None:
        start = anchor
        while (start - datetime.timedelta(days=1)) in active_dates:
            start -= datetime.timedelta(days=1)
        current_streak = (anchor - start).days + 1
        current_range = _format_date_span(start, anchor, current)

    longest_streak = 0
    longest_start: datetime.date | None = None
    longest_end: datetime.date | None = None
    run_start: datetime.date | None = None
    prev_day: datetime.date | None = None
    for day in sorted(active_dates):
        if prev_day is not None and (day - prev_day).days == 1:
            run_prev = day
        else:
            run_start = day
            run_prev = day
        prev_day = run_prev
        assert run_start is not None
        run_len = (run_prev - run_start).days + 1
        if run_len >= longest_streak:
            longest_streak = run_len
            longest_start = run_start
            longest_end = run_prev

    longest_range = (
        _format_date_span(longest_start, longest_end, current)
        if longest_start is not None and longest_end is not None
        else "—"
    )

    return StreakStats(
        total_contributions=total_contributions,
        total_range=total_range,
        current_streak=current_streak,
        current_range=current_range,
        longest_streak=longest_streak,
        longest_range=longest_range,
    )
