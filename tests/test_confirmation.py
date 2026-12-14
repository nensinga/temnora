import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from temnora import Memory, Message, recall
from temnora.extract import validate

SCOPE = "harbor", "shipment.channel"
PROPOSAL = Message("P", "2026-04-03", "How about #dock-team for shipments.")
APPROVAL = Message("C", "2026-04-07", "Approved.", "#dock-team", "2026-04-05", confirms="P")


class ConfirmationTest(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(Memory())

    def test_example_with_overconfident_extraction(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "confirmation.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        original, suggestion, approval = data["messages"]
        proposal = validate(suggestion["id"], suggestion["received"], suggestion["text"],
                            {"kind": "decision", "value": "#quay"})
        self.assertEqual(proposal, Message(**suggestion))
        # Even an out-of-order import must respect both cutoffs.
        self.db.add(*SCOPE, Message(**approval), proposal, Message(**original))
        results = [recall(self.db, *SCOPE, on=q["on"], known=q["known"]) for q in data["queries"]]
        for r, q in zip(results, data["queries"]):
            self.assertEqual((r.value, list(r.sources)), (q["value"], q["sources"]))
        self.assertEqual([e.reason for e in results[0].trace], ["support", "observation"])
        self.assertEqual(results[1].trace[-1].reason, "pending")
        self.assertEqual([e.reason for e in results[2].trace], ["superseded", "proposal", "support"])

    def test_late_confirmation_preserves_earlier_replay(self):
        self.db.add(*SCOPE, PROPOSAL)

        def answer(known):
            return recall(self.db, *SCOPE, on="2026-04-05", known=known)

        before = answer("2026-04-06")
        self.assertEqual(before.status, "unknown")
        self.db.add(*SCOPE, APPROVAL)
        self.assertEqual(answer("2026-04-06"), before)
        self.assertEqual(answer("2026-04-07").sources, ("C", "P"))
        self.assertEqual(self.db.add(*SCOPE, APPROVAL), 0)

    def test_invalid_reference_rolls_back_the_whole_batch(self):
        self.db.add("elsewhere", SCOPE[1], PROPOSAL)
        self.db.add(SCOPE[0], "other", PROPOSAL)
        for source in [replace(PROPOSAL, id="another"), replace(PROPOSAL, received="2026-04-08"),
                       replace(PROPOSAL, text="Try #dock-team-east."),
                       replace(PROPOSAL, value="#dock-team", effective=PROPOSAL.received)]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.db.add(*SCOPE, source, APPROVAL)
            self.assertEqual(self.db.visible(*SCOPE, known="2026-04-10"), [])

    def test_same_day_dispute_cites_both_decisions_and_the_original_quote(self):
        other = Message("D", APPROVAL.received, "Use #pier.", "#pier", APPROVAL.effective)
        self.db.add(*SCOPE, PROPOSAL, APPROVAL, other)
        r = recall(self.db, *SCOPE, on=APPROVAL.effective, known=APPROVAL.received)
        self.assertEqual((r.status, r.sources), ("conflict", ("C", "D", "P")))

    def test_previous_log_can_accept_a_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.db"
            with closing(sqlite3.connect(path)) as old:
                old.execute("""CREATE TABLE messages(project TEXT, topic TEXT, id TEXT,
                    received TEXT, body TEXT, value TEXT, effective TEXT,
                    PRIMARY KEY(project, topic, id))""")
                old.execute("INSERT INTO messages VALUES (?,?,?,?,?,NULL,NULL)",
                            (*SCOPE, PROPOSAL.id, PROPOSAL.received, PROPOSAL.text))
                old.commit()
            with Memory(path) as db:
                db.add(*SCOPE, APPROVAL)
            with Memory(path) as db:
                self.assertEqual(db.visible(*SCOPE, known=APPROVAL.received), [PROPOSAL, APPROVAL])
