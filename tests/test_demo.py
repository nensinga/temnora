import unittest

from demo.export import OUT, export


class DemoTest(unittest.TestCase):
    def test_demo_matches_engine(self):
        self.assertEqual(OUT.read_text(encoding="utf-8"), export(),
                         "Refresh snapshots with python -m demo.export")
