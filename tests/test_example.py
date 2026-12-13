import json
import unittest
from datetime import date
from pathlib import Path

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "build.json"


class ExampleTest(unittest.TestCase):
    def test_citations_were_available(self):
        sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
        messages = {m["id"]: m for m in sample["messages"]}
        self.assertEqual(len(messages), len(sample["messages"]))
        for q in sample["queries"]:
            for ident in q["sources"]:
                m = messages[ident]
                self.assertIn(q["value"], m["text"])
                self.assertLessEqual(date.fromisoformat(m["received"]), date.fromisoformat(q["known"]))
                self.assertLessEqual(date.fromisoformat(m["effective"]), date.fromisoformat(q["on"]))
