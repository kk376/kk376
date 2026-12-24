"""Immutable Catppuccin palettes, profile facts, and calendar uptime logic."""

from __future__ import annotations

import calendar
import datetime
from dataclasses import dataclass, replace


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
class GitHubStats:
    """Aggregated GitHub metrics shown in the card footer."""

    owned_repos: int
    contributed_repos: int
    stars: int
    commits: int
    followers: int
    loc_added: int
    loc_deleted: int
    upstream_prs: int = 0
    upstream_repos: int = 0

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
