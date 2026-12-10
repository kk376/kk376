import tempfile
import unittest
from pathlib import Path

from profile_card.ascii_portrait import (
    PortraitArt,
    PortraitRow,
    PortraitSpan,
    build_portrait_from_rgb,
    coalesce_spans,
    load_portrait,
    save_portrait,
)


def _synthetic_portrait_rgb(width: int = 24, height: int = 24) -> bytes:
    """Create a bright studio wall with a centered dark-hair/warm-skin/dark-suit figure."""
    buf = bytearray()
    for y in range(height):
        for x in range(width):
            # Studio wall border & background
            r, g, b = 220, 208, 185
            if 7 <= x <= 16 and 3 <= y <= 6:
                # Dark hair
                r, g, b = 30, 25, 22
            elif 7 <= x <= 16 and 7 <= y <= 13:
                # Face skin tone
                r, g, b = 195, 145, 120
                if (x in (9, 14) and y == 9) or (8 <= x <= 15 and y == 9 and x in (8, 11, 12, 15)):
                    # Glasses frame / eyes
                    r, g, b = 35, 35, 45
            elif 5 <= x <= 18 and 14 <= y <= 23:
                # Dark blazer
                r, g, b = 26, 26, 30
                if 13 <= x <= 15 and 18 <= y <= 20:
                    # Subtle accent pocket square
                    r, g, b = 110, 75, 95
            buf.extend((r, g, b))
    return bytes(buf)


class TestAsciiPortrait(unittest.TestCase):
    def test_coalesce_spans_groups_adjacent_classes_and_preserves_text(self) -> None:
        cells = [
            (" ", "bg"),
            (" ", "bg"),
            ("@", "p-hair"),
            ("#", "p-hair"),
            (":", "p-skin"),
            (" ", "bg"),
        ]
        spans = coalesce_spans(cells)
        self.assertEqual(
            spans,
            [
                PortraitSpan(text="  ", css_class=""),
                PortraitSpan(text="@#", css_class="p-hair"),
                PortraitSpan(text=":", css_class="p-skin"),
                PortraitSpan(text=" ", css_class=""),
            ],
        )
        self.assertEqual("".join(s.text for s in spans), "  @#: ")

    def test_build_portrait_masks_uniform_wall_and_uses_catppuccin_classes(self) -> None:
        rgb = _synthetic_portrait_rgb(24, 24)
        portrait = build_portrait_from_rgb(rgb, width=24, height=24, cols=18, rows=12)
        self.assertEqual(len(portrait.dark_rows), 12)
        self.assertEqual(len(portrait.light_rows), 12)

        for row in portrait.dark_rows:
            self.assertEqual(len(row.plain_text), 18)
            # Outer wall margins (col 0 and col 17) must stay clear background spaces
            self.assertEqual(row.plain_text[0], " ")
            self.assertEqual(row.plain_text[-1], " ")

        dark_classes = {span.css_class for r in portrait.dark_rows for span in r.spans if span.css_class}
        self.assertIn("p-skin", dark_classes)
        self.assertTrue(any(cls in dark_classes for cls in ("p-hair", "p-suit", "p-accent")))

        # Dark and light modes should map tonal density differently on the same subject
        dark_text = "\n".join(r.plain_text for r in portrait.dark_rows)
        light_text = "\n".join(r.plain_text for r in portrait.light_rows)
        self.assertNotEqual(dark_text, light_text)

    def test_portrait_json_round_trip(self) -> None:
        sample = PortraitArt(
            cols=4,
            dark_rows=[PortraitRow(spans=[PortraitSpan(text="  @#", css_class="p-hair")])],
            light_rows=[PortraitRow(spans=[PortraitSpan(text="  MW", css_class="p-suit")])],
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "portrait.json"
            save_portrait(sample, path)
            loaded = load_portrait(path)
        self.assertEqual(loaded, sample)


if __name__ == "__main__":
    unittest.main()
