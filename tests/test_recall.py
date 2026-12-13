import json
import unittest
from itertools import permutations
from pathlib import Path

from temnora import Memory, Message, recall


class RecallTest(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(Memory())

    def answer(self, on=6, known=9):
        return recall(self.db, "orbit", "build.channel",
                      on=f"2026-04-{on:02d}", known=f"2026-04-{known:02d}")

    def test_fixture(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "build.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.db.add(data["project"], data["key"], *(Message(**m) for m in data["messages"]))
        for q in data["queries"]:
            d = recall(self.db, data["project"], data["key"], on=q["on"], known=q["known"])
            self.assertEqual(d.value, q["value"])
            self.assertEqual(list(d.sources), q["sources"])
        self.assertEqual([e.message.id for e in self.answer(known=6).trace], ["M1"])
        self.assertEqual([e.reason for e in self.answer().trace],
                         ["superseded", "support", "observation"])

    def test_future_announcements(self):
        self.db.add("orbit", "build.channel",
                    Message("1", "2026-04-03", "To #a", "#a", "2026-04-08"))
        self.assertEqual(self.answer(7).status, "unknown")
        self.assertEqual(self.answer(7).trace[0].reason, "pending")
        self.assertEqual(self.answer(8, 3).value, "#a")
        self.assertEqual(self.answer(8, 2).trace, ())

    def test_conflicts_are_order_independent(self):
        messages = [
            Message("A", "2026-04-03", "Use #a", "#a", "2026-04-03"),
            Message("B", "2026-04-04", "Also #a", "#a", "2026-04-03"),
            Message("C", "2026-04-05", "Use #b", "#b", "2026-04-03"),
        ]
        for batch in permutations(messages):
            with Memory() as db:
                db.add("orbit", "build.channel", *batch)
                early = recall(db, "orbit", "build.channel", on="2026-04-06", known="2026-04-04")
                self.assertEqual((early.value, early.sources), ("#a", ("A", "B")))
                late = recall(db, "orbit", "build.channel", on="2026-04-06", known="2026-04-05")
                self.assertEqual((late.status, late.value, late.sources),
                                 ("conflict", None, ("A", "B", "C")))
                self.assertTrue(all(e.reason == "conflict" for e in late.trace))

    def test_late_old_fact_does_not_overwrite_newer_effective_date(self):
        self.db.add("orbit", "build.channel",
                    Message("1", "2026-04-04", "Use #a", "#a", "2026-04-04"),
                    Message("2", "2026-04-09", "Use #b", "#b", "2026-04-01"))
        self.assertEqual(self.answer().value, "#a")
        self.assertEqual(self.answer(3).value, "#b")
