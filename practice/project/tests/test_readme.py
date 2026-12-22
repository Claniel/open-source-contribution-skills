import os
import unittest

import friendly_time

README = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")


class Readme(unittest.TestCase):
    def test_names_the_current_version(self):
        with open(README, encoding="utf-8") as fh:
            self.assertIn(f"Version {friendly_time.__version__}", fh.read())


if __name__ == "__main__":
    unittest.main()
