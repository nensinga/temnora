"""Run with python -m evals.run [--details] from the repository root."""

import argparse
import json
import sqlite3
import statistics
import time
from pathlib import Path

from temnora import Memory, Message, recall
from temnora.extract import validate

ROOT = Path(__file__).parent


def day(n):
    return f"2026-06-{n:02d}" if n else None


def load(case, outputs):
    rows, rejected = [], []
    for row in case["messages"]:
        args = row["id"], day(row["received"]), row["text"]
        if outputs is None:
            rows.append(Message(*args, row["value"], day(row["effective"])))
            continue
        ident = case["name"] + "/" + row["id"]
        try:
            rows.append(validate(*args, outputs[ident]))
        except ValueError:
            rows.append(Message(*args))
            rejected.append(ident)
    return rows, rejected


def pick(rows, key, method):
    """Baselines share the same cutoff and extractor. Each selects one claim."""
    claims = [m for m in rows if m.value]
    if not claims:
        return None, ""
    if method == "latest":
        best = claims[-1]
    else:
        # A fresh, tiny index per query keeps future messages out of IDF statistics.
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE VIRTUAL TABLE docs USING fts5(body)")
            db.executemany("INSERT INTO docs VALUES (?)", [(m.text,) for m in claims])
            idx = db.execute(
                "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY rank, rowid DESC LIMIT 1",
                (key,),
            ).fetchone()
            if not idx:
                return None, ""
            best = claims[idx[0] - 1]
        finally:
            db.close()
    return best.value, best.id


def score(cases, outputs=None, repeats=1):
    results, timings, rejected = [], [], []
    for case in cases:
        messages, failures = load(case, outputs)
        rejected.extend(failures)
        scope = case["name"], case["key"]
        with Memory() as db:
            db.add(*scope, *messages)
            for q in case["checks"]:
                on, known = day(q["on"]), day(q["known"])
                visible = db.visible(*scope, known=known)
                start = time.perf_counter_ns()
                for _ in range(repeats):
                    result = recall(db, *scope, on=on, known=known)
                timings.append((time.perf_counter_ns() - start) / repeats / 1000)
                predictions = {method: pick(visible, case["key"], method)
                               for method in ("latest", "fts5")}
                predictions["temporal"] = (result.value, "".join(result.sources))
                for method, (value, sources) in predictions.items():
                    available = {m.id for m in visible}
                    results.append(dict(
                        case=case["name"], on=on, known=known, method=method,
                        expected=q["value"], actual=value, expected_ids=q["sources"], ids=sources,
                        correct=value == q["value"], exact=(value, sources) == (q["value"], q["sources"]),
                        leak=bool(set(sources) - available),
                    ))
    return results, timings, rejected


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--details", action="store_true")
    p.add_argument("--predictions", type=Path, default=ROOT / "qwen.json")
    args = p.parse_args()
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    predictions = json.loads(args.predictions.read_text(encoding="utf-8"))
    for stage, outputs in (("labeled", None), ("recorded", predictions)):
        rows, timings, rejected = score(cases, outputs, repeats=100)
        if args.details:
            for row in rows:
                print(json.dumps({"stage": stage, **row}))
            continue
        print(stage, "rejected:", rejected, "median temporal query (us):",
              round(statistics.median(timings), 1))
        for method in ("latest", "fts5", "temporal"):
            sample = [r for r in rows if r["method"] == method]
            totals = {key: sum(r[key] for r in sample) for key in ("correct", "exact", "leak")}
            print(f"  {method:10} n={len(sample)} {totals}")


if __name__ == "__main__":
    main()
