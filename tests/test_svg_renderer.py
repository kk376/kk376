import datetime
import unittest
import xml.etree.ElementTree as ET

from profile_card.ascii_portrait import PortraitArt, PortraitRow, PortraitSpan
from profile_card.config import DEFAULT_PROFILE, GitHubStats, LATTE_THEME, MOCHA_THEME
from profile_card.svg_renderer import format_dotted_row, render_profile_svg


def _dummy_portrait(cols: int = 44, rows: int = 28) -> PortraitArt:
    dark = [PortraitRow(spans=[PortraitSpan(text=" " * 10 + "@" * 10 + " " * (cols - 20), css_class="p-skin")]) for _ in range(rows)]
    light = [PortraitRow(spans=[PortraitSpan(text=" " * 10 + "#" * 10 + " " * (cols - 20), css_class="p-suit")]) for _ in range(rows)]
    return PortraitArt(cols=cols, dark_rows=dark, light_rows=light)


class TestSvgRenderer(unittest.TestCase):
    def test_format_dotted_row_respects_target_width(self) -> None:
        prefix, dots, value = format_dotted_row("OS", "Fedora Linux 45 (GNOME 51.1), Windows 11", target_cols=68)
        rendered = f"{prefix}{dots}{value}"
        self.assertEqual(len(rendered), 68)
        self.assertIn("..", dots)

    def test_rendered_svgs_are_valid_xml_and_include_all_user_sections(self) -> None:
        stats = GitHubStats(
            owned_repos=18,
            contributed_repos=20,
            stars=65,
            commits=1922,
            followers=5,
            loc_added=54321,
            loc_deleted=12345,
        )
        portrait = _dummy_portrait()
        today = datetime.date(2026, 12, 10)

        dark_svg = render_profile_svg(DEFAULT_PROFILE, stats, portrait, MOCHA_THEME, today=today)
        light_svg = render_profile_svg(DEFAULT_PROFILE, stats, portrait, LATTE_THEME, today=today)

        # Well-formed XML check
        dark_root = ET.fromstring(dark_svg)
        light_root = ET.fromstring(light_svg)
        self.assertTrue(dark_root.tag.endswith("svg"))
        self.assertTrue(light_root.tag.endswith("svg"))

        # Theme colors
        self.assertIn("#1e1e2e", dark_svg)
        self.assertIn("#eff1f5", light_svg)

        # Required user content
        required_tokens = (
            "25 years, 9 months, 5 days",
            "Jaipur, Rajasthan, India",
            "Data Analytics · Python · Seeking Roles",
            "Fedora Linux 45",
            "GNOME 51.1",
            "Windows 11",
            "Ghostty",
            "zsh",
            "Windows Terminal",
            "pwsh",
            "Python",
            "PostgreSQL",
            "FastAPI",
            "Django",
            "Git",
            "GitHub",
            "Linux",
            "Docker",
            "CI/CD",
            "Deployment",
            "REST API",
            "Excel",
            "Power BI",
            "NumPy",
            "Pandas",
            "Matplotlib",
            "Seaborn",
            "Plotly",
            "Hindi",
            "English",
            "Punjabi",
            "Open Source",
            "AI Agents",
            "Mechanical Keyboards",
            "Gaming",
            "kkfetch",
            "kktypr",
            "kkpdf-zed",
            "fedora-post-install",
            "kkushagra86@gmail.com",
            "linkedin.com/in/kushagra-kumar376",
            "x.com/kushagra376264",
            "1,922",
            "41,976",
            "54,321++",
            "12,345--",
        )
        for token in required_tokens:
            self.assertIn(token, dark_svg, f"Missing {token!r} in dark SVG")
            self.assertIn(token, light_svg, f"Missing {token!r} in light SVG")

        # Typo guard & exclusion guard
        self.assertNotIn("Commmits", dark_svg)
        self.assertIn("Contributions", dark_svg)
        for forbidden in ("Ryzen", "RTX", "portfolio", "Website", "\u200b", "\ufeff"):
            self.assertNotIn(forbidden, dark_svg)

    def test_xml_escaping_prevents_markup_injection(self) -> None:
        evil_profile = DEFAULT_PROFILE.with_overrides(status="Seeking <Roles> & 'Growth'")
        stats = GitHubStats(1, 2, 3, 4, 5, 10, 2)
        svg = render_profile_svg(evil_profile, stats, _dummy_portrait(), MOCHA_THEME, today=datetime.date(2026, 12, 10))
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("Seeking &lt;Roles&gt; &amp;", svg)


if __name__ == "__main__":
    unittest.main()
