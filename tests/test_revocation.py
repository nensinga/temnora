import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from temnora import Memory, Message, recall

SCOPE = "beacon", "status.channel"
DAY = "2026-04-05"


class RevocationTest(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(Memory())
        self.stop = Message("R", "2026-04-07", "Stop using #relay.", revoked_on=DAY)

    def answer(self, on=DAY, known="2026-04-10"):
        return recall(self.db, *SCOPE, on=on, known=known)

    def test_late_revocation_and_scheduled_replacement(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "revocation.json"
        sample = json.loads(path.read_text(encoding="utf-8"))
        self.db.add(*SCOPE, *(Message(**m) for m in reversed(sample["messages"])))
        for q in sample["queries"]:
            result = self.answer(q["on"], q["known"])
            self.assertEqual((result.status, result.value, list(result.sources)),
                             (q["status"], q["value"], q["sources"]), q)
        self.assertEqual([e.message.id for e in self.answer(known="2026-04-06").trace], ["A", "B"])
        self.assertEqual([e.reason for e in self.answer().trace],
                         ["superseded", "superseded", "revocation", "pending"])
        self.assertEqual(self.answer(on="2026-04-09").trace[2].reason, "superseded")

    def test_older_value_and_late_approval_cannot_restore_a_cleared_key(self):
        self.db.add(*SCOPE, self.stop)
        self.assertEqual(self.answer().status, "revoked")
        self.db.add(*SCOPE,
                    Message("A", "2026-04-08", "Previously #desk.", "#desk", "2026-04-01"),
                    Message("P", "2026-04-02", "Try #relay?"),
                    Message("B", "2026-04-09", "Approved.", "#relay", "2026-04-03", confirms="P"))
        result = self.answer()
        self.assertEqual((result.status, result.value, result.sources), ("revoked", None, ("R",)))
        self.assertEqual(self.answer(on="2026-04-04").sources, ("B", "P"))

    def test_future_revocation_and_ties(self):
        self.db.add(*SCOPE, self.stop, replace(self.stop, id="S"))
        early = self.answer(on="2026-04-04")
        self.assertEqual((early.status, early.sources), ("unknown", ()))
        self.assertEqual([e.reason for e in early.trace], ["pending", "pending"])
        self.assertEqual((self.answer().status, self.answer().sources), ("revoked", ("R", "S")))
        self.db.add(*SCOPE, Message("D", DAY, "Use #watch.", "#watch", DAY))
        result = self.answer()
        self.assertEqual((result.status, result.value, result.sources),
                         ("conflict", None, ("D", "R", "S")))
        self.assertTrue(all(e.reason == "conflict" for e in result.trace))

    def test_scheduled_revocation_only_clears_its_own_project_and_key(self):
        route = Message("A", "2026-04-01", "Use #relay.", "#relay", "2026-04-01")
        other_scopes = [("other", SCOPE[1]), (SCOPE[0], "other")]
        for scope in [SCOPE, *other_scopes]:
            self.db.add(*scope, route)
        self.db.add(*SCOPE, replace(self.stop, received="2026-04-03"))
        self.assertEqual(self.answer(on="2026-04-04", known="2026-04-03").value, "#relay")
        self.assertEqual(self.answer(known="2026-04-03").status, "revoked")
        for scope in other_scopes:
            result = recall(self.db, *scope, on=DAY, known=DAY)
            self.assertEqual((result.value, result.sources), ("#relay", ("A",)))
            self.assertEqual(len(result.trace), 1)

    def test_revocations_cannot_be_claims_or_proposals(self):
        for fields in ({"revoked_on": "2026-02-29"}, {"effective": DAY}, {"confirms": "P"},
                       {"value": "#relay", "effective": DAY}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                replace(self.stop, **fields)
        approval = Message("C", "2026-04-08", "Approved.", "#relay", DAY, confirms="R")
        with self.assertRaises(ValueError):
            self.db.add(*SCOPE, self.stop, approval)
        self.assertEqual(self.answer().trace, ())

    def test_upgrade_preserves_prior_claims_and_retries(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.db"
            with closing(sqlite3.connect(path)) as old:
                old.execute("""CREATE TABLE messages(project TEXT, topic TEXT, id TEXT,
                    received TEXT, body TEXT, value TEXT, effective TEXT, confirms TEXT,
                    PRIMARY KEY(project, topic, id),
                    CHECK ((value IS NULL) = (effective IS NULL)))""")
                old.execute("""INSERT INTO messages VALUES
                    (?, ?, 'A', '2026-04-01', 'Use #desk.', '#desk', '2026-04-01', NULL)""", SCOPE)
                old.commit()
            with Memory(path) as db:
                self.assertEqual(db.add(*SCOPE, self.stop), 1)
            with Memory(path) as db:
                self.assertEqual(db.add(*SCOPE, self.stop), 0)
                with self.assertRaises(ValueError):
                    db.add(*SCOPE, replace(self.stop, revoked_on=None))
                self.assertEqual(recall(db, *SCOPE, on=DAY, known=DAY).value, "#desk")
                self.assertEqual(recall(db, *SCOPE, on=DAY, known=self.stop.received).status, "revoked")
