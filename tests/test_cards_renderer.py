import datetime
import unittest
import xml.etree.ElementTree as ET

from profile_card.cards_renderer import (
    render_repo_pin_card,
    render_stats_card,
    render_streak_card,
    render_top_langs_card,
)
from profile_card.config import (
    GitHubStats,
    LATTE_THEME,
    LanguageStat,
    MOCHA_THEME,
    PinnedRepo,
    StreakStats,
    compute_streak_stats,
)


class TestCardsRenderer(unittest.TestCase):
    def test_render_stats_card_outputs_valid_svg_with_metrics(self) -> None:
        stats = GitHubStats(
            owned_repos=18,
            contributed_repos=37,
            stars=72,
            commits=1987,
            followers=5,
            loc_added=523330,
            loc_deleted=307010,
            upstream_prs=34,
            upstream_repos=21,
            total_prs=91,
            total_issues=3,
        )
        svg = render_stats_card("kk376", stats, MOCHA_THEME)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertEqual((root.attrib["width"], root.attrib["height"]), ("467", "195"))
        for token in ("72", "1,987", "91", "3", "37", "External PRs:", "#1e1e2e", "#cba6f7"):
            self.assertIn(token, svg)
        self.assertNotIn("Total PRs:", svg)

    def test_render_top_langs_card_renders_top_six_and_empty_state(self) -> None:
        langs = (
            LanguageStat("Rust", "#dea584", 600),
            LanguageStat("Python", "#3572A5", 200),
            LanguageStat("Shell", "#89e051", 100),
            LanguageStat("CSS", "#663399", 50),
            LanguageStat("Lua", "#000080", 30),
            LanguageStat("HTML", "#e34c26", 20),
            LanguageStat("Makefile", "#427819", 10),
        )
        stats = GitHubStats(1, 1, 1, 1, 1, 1, 1, languages=langs)
        svg = render_top_langs_card(stats, MOCHA_THEME)
        root = ET.fromstring(svg)
        self.assertEqual((root.attrib["width"], root.attrib["height"]), ("300", "165"))
        for token in ("Rust", "60.00%", "Python", "20.00%", "HTML"):
            self.assertIn(token, svg)
        self.assertNotIn("Makefile", svg)

        empty_svg = render_top_langs_card(GitHubStats(0, 0, 0, 0, 0, 0, 0), MOCHA_THEME)
        ET.fromstring(empty_svg)
        self.assertIn("No language data", empty_svg)

    def test_render_streak_card_and_streak_computation(self) -> None:
        dates = {datetime.date(2026, 12, d) for d in range(20, 27)}
        # 2026-12-27 has 0 commits yet -> yesterday active keeps 7-day streak alive
        streak = compute_streak_stats(
            active_dates=dates,
            total_contributions=500,
            created_at=datetime.date(2018, 4, 17),
            today=datetime.date(2026, 12, 27),
        )
        self.assertEqual(streak.current_streak, 7)
        self.assertEqual(streak.current_range, "Dec 20 - Dec 26")
        self.assertEqual(streak.longest_streak, 7)
        self.assertEqual(streak.total_range, "Apr 17, 2018 - Present")

        # Cross-year streak from Dec 30 -> Jan 2
        cross_year = {
            datetime.date(2026, 12, 30),
            datetime.date(2026, 12, 31),
            datetime.date(2027, 1, 1),
            datetime.date(2027, 1, 2),
        }
        streak_cross = compute_streak_stats(
            active_dates=cross_year,
            total_contributions=12,
            created_at=datetime.date(2018, 4, 17),
            today=datetime.date(2027, 1, 2),
        )
        self.assertEqual(streak_cross.current_streak, 4)
        self.assertEqual(streak_cross.current_range, "Dec 30, 2026 - Jan 2, 2027")

        svg = render_streak_card(streak, MOCHA_THEME)
        root = ET.fromstring(svg)
        self.assertEqual((root.attrib["width"], root.attrib["height"]), ("495", "195"))
        for token in ("500", "7", "Dec 20 - Dec 26", "Apr 17, 2018 - Present"):
            self.assertIn(token, svg)

        broken = StreakStats(10, "Apr 17, 2018 - Present", 0, "No active streak", 0, "—")
        broken_svg = render_streak_card(broken, MOCHA_THEME)
        ET.fromstring(broken_svg)
        self.assertIn("No active streak", broken_svg)

    def test_render_repo_pin_card_wraps_and_escapes_xml(self) -> None:
        repo = PinnedRepo(
            owner="kk376",
            name="kkfetch",
            description="Fast <CLI> & system monitor with a deliberately long description spanning multiple wrapped lines in card layout.",
            stars=5,
            forks=2,
            language="Rust",
            language_color="#dea584",
        )
        svg = render_repo_pin_card(repo, MOCHA_THEME)
        root = ET.fromstring(svg)
        self.assertEqual((root.attrib["width"], root.attrib["height"]), ("400", "150"))
        self.assertIn("Fast &lt;CLI&gt; &amp;", svg)
        self.assertIn("Rust", svg)
        self.assertIn("#dea584", svg)

    def test_cli_write_svgs_generates_mocha_and_latte_card_variants(self) -> None:
        import tempfile
        from pathlib import Path
        from profile_card.cli import _write_svgs

        stats = GitHubStats(
            owned_repos=18,
            contributed_repos=37,
            stars=73,
            commits=1995,
            followers=5,
            loc_added=100,
            loc_deleted=10,
            upstream_prs=33,
            upstream_repos=20,
            total_prs=92,
            total_issues=3,
            languages=(LanguageStat("Rust", "#dea584", 100),),
            streak=StreakStats(1995, "Apr 17, 2018 - Present", 153, "Jul 30 - Dec 29", 153, "Jul 30 - Dec 29"),
            pinned_repos=(PinnedRepo("kk376", "kkfetch", "Fast CLI", 5, 2, "Rust", "#dea584"),),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_svgs(root, stats, Path("assets/portrait.json"), username="kk376")
            dark_card = (root / "assets/cards/stats.svg").read_text(encoding="utf-8")
            light_card = (root / "assets/cards/light/stats.svg").read_text(encoding="utf-8")
            self.assertIn(MOCHA_THEME.base, dark_card)
            self.assertIn(LATTE_THEME.base, light_card)
            self.assertTrue((root / "assets/cards/light/streak.svg").exists())
            self.assertTrue((root / "assets/cards/light/top-langs.svg").exists())
            self.assertTrue((root / "assets/cards/light/pin-kkfetch.svg").exists())


if __name__ == "__main__":
    unittest.main()
