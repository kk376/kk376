import datetime
import unittest

from profile_card.config import (
    DEFAULT_PROFILE,
    LATTE_THEME,
    MOCHA_THEME,
    compute_uptime,
)


class TestConfigAndUptime(unittest.TestCase):
    def test_compute_uptime_exact_non_birthday(self) -> None:
        birth = datetime.date(2001, 3, 5)
        today = datetime.date(2026, 12, 10)
        self.assertEqual(compute_uptime(birth, today), "25 years, 9 months, 5 days")

    def test_compute_uptime_birthday_marker_and_singular_units(self) -> None:
        birth = datetime.date(2025, 3, 5)
        self.assertEqual(
            compute_uptime(birth, datetime.date(2026, 3, 5)),
            "1 year, 0 months, 0 days 🎂",
        )
        self.assertEqual(
            compute_uptime(datetime.date(2025, 2, 4), datetime.date(2026, 3, 5)),
            "1 year, 1 month, 1 day",
        )

    def test_compute_uptime_month_borrow_across_leap_february(self) -> None:
        # 2024 is a leap year (Feb has 29 days). From Jan 31 to Mar 2:
        # 1 month takes us to Feb 29, remaining 2 days -> Mar 2.
        birth = datetime.date(2024, 1, 31)
        today = datetime.date(2024, 3, 2)
        self.assertEqual(compute_uptime(birth, today), "0 years, 1 month, 2 days")

    def test_catppuccin_palettes_use_expected_hex_tokens(self) -> None:
        self.assertEqual(MOCHA_THEME.base, "#1e1e2e")
        self.assertEqual(MOCHA_THEME.text, "#cdd6f4")
        self.assertEqual(MOCHA_THEME.mauve, "#cba6f7")
        self.assertEqual(LATTE_THEME.base, "#eff1f5")
        self.assertEqual(LATTE_THEME.text, "#4c4f69")
        self.assertEqual(LATTE_THEME.mauve, "#8839ef")

    def test_profile_excludes_hardware_and_portfolio_claims(self) -> None:
        serialized = repr(DEFAULT_PROFILE).lower()
        for forbidden in ("ryzen", "rtx", "msi", "16gb", "portfolio", "website"):
            self.assertNotIn(forbidden, serialized)
        self.assertEqual(DEFAULT_PROFILE.birthday, datetime.date(2001, 3, 5))
        self.assertEqual(DEFAULT_PROFILE.username, "kk376")


if __name__ == "__main__":
    unittest.main()
