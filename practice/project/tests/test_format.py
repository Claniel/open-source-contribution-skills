import unittest

from friendly_time import format_duration


class FormatDuration(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(format_duration(0), "0s")

    def test_seconds(self):
        self.assertEqual(format_duration(45), "45s")

    def test_two_units(self):
        self.assertEqual(format_duration(90), "1m 30s")
        self.assertEqual(format_duration(5400), "1h 30m")

    def test_only_the_largest_units(self):
        self.assertEqual(format_duration(100000), "1d 3h")
        self.assertEqual(format_duration(100000, parts=1), "1d")

    def test_negative(self):
        with self.assertRaises(ValueError):
            format_duration(-1)


if __name__ == "__main__":
    unittest.main()
