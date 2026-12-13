import json
import unittest

from evals.run import ROOT, score


class ReplayTest(unittest.TestCase):
    def test_labeled_cases_and_data_boundaries(self):
        cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
        outputs = json.loads((ROOT / "qwen.json").read_text(encoding="utf-8"))
        self.assertEqual(set(outputs), {c["name"] + "/" + m["id"]
                                        for c in cases for m in c["messages"]})
        for source in (None, outputs):
            rows, _, _ = score(cases, source)
            self.assertEqual(len(rows), 3 * sum(len(c["checks"]) for c in cases))
            self.assertFalse(any(r["leak"] for r in rows))
            if source is None:
                for r in rows:
                    if r["method"] == "temporal":
                        self.assertTrue(r["exact"], r)
