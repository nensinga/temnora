import tempfile
import unittest
from pathlib import Path

from temnora import Memory, Message

DAY = "2026-02-01"
FIRST = Message("1", DAY, "Use red.", "red", DAY)


class StoreTest(unittest.TestCase):
    def test_disk_round_trip_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.db"
            with Memory(path) as db:
                self.assertEqual(db.add("a", "color", FIRST, FIRST), 1)
            with Memory(path) as db:
                self.assertEqual(db.visible("a", "color", known=DAY), [FIRST])
                self.assertEqual(db.add("a", "color", FIRST), 0)

    def test_batch_is_atomic(self):
        with Memory() as db:
            db.add("a", "color", FIRST)
            with self.assertRaises(ValueError):
                db.add("a", "color", Message("2", DAY, "Note"), Message("1", DAY, "Changed"))
            self.assertEqual(db.visible("a", "color", known=DAY), [FIRST])

    def test_scoping_and_cutoff(self):
        with Memory() as db:
            db.add("other", "color", FIRST)
            db.add("a", "other", FIRST)
            db.add("a", "color", Message("1", "2026-02-02", "Later"))
            self.assertEqual(db.visible("a", "color", known=DAY), [])
            self.assertEqual(db.visible("other", "color", known=DAY), [FIRST])

    def test_require_evidence_and_canonical_dates(self):
        for invalid in ["2026-02-29", "20260201", "2026-W01-1", "yesterday"]:
            with self.assertRaises(ValueError):
                Message("x", invalid, "some text")
        for value, effective in [("green", DAY), (None, DAY), ("red", None), ("", DAY)]:
            with self.assertRaises(ValueError):
                Message("x", DAY, "red", value, effective)
