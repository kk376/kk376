import unittest

from profile_card.readme_sync import update_readme_upstream_counts


SAMPLE_README = """<a href="https://github.com/kk376">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&lines=Line+One;31+Merged+Upstream+PRs+Across+19+External+Repositories;Line+Three" alt="Typing SVG Subtitle" />
</a>

### Upstream Open Source Contributions

<!-- UPSTREAM_SUMMARY:START -->31 merged PRs across 19 external repositories<!-- UPSTREAM_SUMMARY:END -->:
"""


class TestReadmeSync(unittest.TestCase):
    def test_updates_typing_svg_and_summary_headline(self) -> None:
        updated = update_readme_upstream_counts(SAMPLE_README, upstream_prs=42, upstream_repos=23)
        self.assertIn("42+Merged+Upstream+PRs+Across+23+External+Repositories", updated)
        self.assertIn(
            "<!-- UPSTREAM_SUMMARY:START -->42 merged PRs across 23 external repositories<!-- UPSTREAM_SUMMARY:END -->",
            updated,
        )
        self.assertIn("Line+One", updated)
        self.assertIn("Line+Three", updated)

    def test_skips_update_when_counts_are_non_positive(self) -> None:
        self.assertEqual(update_readme_upstream_counts(SAMPLE_README, 0, 0), SAMPLE_README)


if __name__ == "__main__":
    unittest.main()
