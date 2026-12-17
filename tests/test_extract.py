import unittest

from temnora.extract import validate

TODAY = "2026-05-03"


def extract(text, value="#ops", kind="decision"):
    return validate("x", TODAY, text, {"kind": kind, "value": value})


class ExtractTest(unittest.TestCase):
    def test_preserves_evidence(self):
        m = extract("Move to #ops on 2026-01-01.")
        self.assertEqual((m.value, m.effective, m.received), ("#ops", "2026-01-01", TODAY))
        self.assertEqual(extract("Use #ops").effective, TODAY)

    def test_abstention(self):
        self.assertIsNone(extract("Switch to #ops?").value)
        self.assertIsNone(extract("Consider #ops", "", "other").value)

    def test_tentative_messages_despite_a_decisive_prediction(self):
        for text in ["Perhaps route refunds to #ops.", "I propose #ops for refund alerts.",
                     "We might try #ops next week.", "What if we used #ops instead.",
                     "Suggestion: send returns to #ops.", "Consider moving returns to #ops.",
                     "We're considering #ops for inventory updates."]:
            with self.subTest(text=text):
                self.assertIsNone(extract(text).value)
        self.assertEqual(extract("Use #maybe for refunds.", "#maybe").value, "#maybe")
        self.assertEqual(extract("Send returns to #ops today.").value, "#ops")

    def test_untrusted_values(self):
        for source in ["Use #else", "Use #ops-team", "From 2026-04-01 to 2026-04-02 use #ops"]:
            with self.assertRaises(ValueError):
                extract(source)
        for bad in [None, [], {}, {"kind": "decision", "value": 1},
                    {"kind": "decision", "value": "#ops", "received": "1999-01-01"},
                    {"kind": "other", "value": "", "revoked_on": TODAY},
                    {"kind": "decision", "value": "#ops", "confirms": "P1"}]:
            with self.assertRaises(ValueError):
                validate("x", TODAY, "Use #ops", bad)
