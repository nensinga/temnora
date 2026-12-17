"""Precompute each demo position with the Python resolver."""

import json
from pathlib import Path

from evals.run import load
from temnora import Memory, Message, recall

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "snapshots.js"


def scenario(messages, question, hint, on, before, after):
    prefix = messages[0].received[:8]
    states, grid = [], []
    with Memory() as db:
        db.add("demo", "channel", *messages)
        for k in range(1, 11):
            row = []
            for d in range(1, 11):
                r = recall(db, "demo", "channel", on=f"{prefix}{d:02d}", known=f"{prefix}{k:02d}")
                trace = [(messages.index(e.message), e.reason) for e in r.trace]
                state = [r.status, r.value, r.sources, trace]
                if state not in states:
                    states.append(state)
                row.append(states.index(state))
            grid.append(row)

    def short(m):
        return {"id": m.id, "text": m.text, "received": int(m.received[-2:]),
                "effective": int(m.starts_on[-2:]) if m.starts_on else None}

    return dict(month={"04": "April", "06": "June"}[prefix[5:7]],
                question=question, hint=hint, on=on, before=before, after=after,
                states=states, grid=grid, messages=list(map(short, messages)))


def export():
    def example(name):
        sample = json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))
        return [Message(**m) for m in sample["messages"]]

    cases = json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))
    rows = {c["name"]: load(c, None)[0] for c in cases}
    demos = {
        "build": scenario(
            example("build.json"),
            "Where should build alerts go?",
            "Compare the April 6 decision before and after a correction arrived on April 8.",
            6, 6, 9,
        ),
        "outage": scenario(
            rows["outage"], "Where should outage reports go?",
            "Two teams named different channels for June 5. See when the conflict became visible.",
            5, 5, 6,
        ),
        "support": scenario(
            rows["support"], "Where should support alerts go?",
            "The June 8 change was announced on June 3. Move the decision date to June 7 to see the old rule.",
            8, 2, 3,
        ),
        "approval": scenario(
            example("confirmation.json"),
            "Where should shipment alerts go?",
            "The team proposed #quay on April 3 and approved it on April 5 for an April 6 start.",
            6, 4, 5,
        ),
        "revocation": scenario(
            example("revocation.json"),
            "Where should status updates go?",
            "On April 7 the team reported that updates stopped on April 5. Set both dates to April 9 to see them resume.",
            5, 6, 7,
        ),
    }
    return "window.examples = " + json.dumps(demos, separators=(",", ":")) + ";\n"


if __name__ == "__main__":
    OUT.write_text(export(), encoding="utf-8", newline="\n")
