import unittest

from profile_card.readme_sync import update_readme_upstream_counts


SAMPLE_README = """<a href="https://github.com/kk376">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&lines=Line+One;31+Merged+Upstream+PRs+Across+19+External+Repositories;Line+Three" alt="Typing SVG Subtitle" />
</a>

### Upstream Open Source Contributions

<!-- UPSTREAM_SUMMARY:START -->31 merged PRs across 19 external repositories<!-- UPSTREAM_SUMMARY:END -->:

| **[Jxck-S/dashcraft](...)** | <!-- DASHCRAFT_PRS:START -->10 PRs<!-- DASHCRAFT_PRS:END --> |
| **[ArtCraft / Craft Ecosystem](...)** | <!-- ARTCRAFT_PRS:START -->15 PRs across 13 repos<!-- ARTCRAFT_PRS:END --> |

- <!-- EXTERNAL_TOTAL:START -->35 merged external GitHub PRs total across 22 external repositories<!-- EXTERNAL_TOTAL:END -->
"""


class TestReadmeSync(unittest.TestCase):
    def test_updates_typing_svg_and_summary_headline(self) -> None:
        updated = update_readme_upstream_counts(
            SAMPLE_README,
            upstream_prs=42,
            upstream_repos=23,
            external_merged_prs=47,
            external_merged_repos=26,
            dashcraft_prs=12,
            artcraft_prs=18,
            artcraft_repos=16,
        )
        self.assertIn("42+Merged+Upstream+PRs+Across+23+External+Repositories", updated)
        self.assertIn(
            "<!-- UPSTREAM_SUMMARY:START -->42 merged PRs across 23 external repositories<!-- UPSTREAM_SUMMARY:END -->",
            updated,
        )
        self.assertIn("<!-- DASHCRAFT_PRS:START -->12 PRs<!-- DASHCRAFT_PRS:END -->", updated)
        self.assertIn("<!-- ARTCRAFT_PRS:START -->18 PRs across 16 repos<!-- ARTCRAFT_PRS:END -->", updated)
        self.assertIn(
            "<!-- EXTERNAL_TOTAL:START -->47 merged external GitHub PRs total across 26 external repositories<!-- EXTERNAL_TOTAL:END -->",
            updated,
        )
        self.assertIn("Line+One", updated)
        self.assertIn("Line+Three", updated)

    def test_skips_update_when_counts_are_non_positive(self) -> None:
        self.assertEqual(update_readme_upstream_counts(SAMPLE_README, 0, 0), SAMPLE_README)


if __name__ == "__main__":
    unittest.main()
