"""Run from a checkout with python -m temnora examples/build.json."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from . import Memory, Message, recall
from .extract import predict, validate


def main():
    p = argparse.ArgumentParser(description="Replay a memory log with two date cutoffs.")
    p.add_argument("file", type=Path, help="JSON conversation with project, key and messages")
    p.add_argument("--on", help="effective date, YYYY-MM-DD")
    p.add_argument("--known", help="last receipt date, YYYY-MM-DD")
    p.add_argument("--db", default=":memory:", help="optional local SQLite file")
    p.add_argument("--trace", action="store_true", help="include every visible message")
    p.add_argument("--model", help="extract from raw messages using a local llama.cpp model")
    p.add_argument("--port", type=int, default=8080, help="local model port")
    args = p.parse_args()
    if (args.on is None) != (args.known is None):
        p.error("provide --on and --known together")
    try:
        data = json.loads(args.file.read_text(encoding="utf-8"))
        queries = [vars(args)] if args.on is not None else data["queries"]
        scope = data["project"], data["key"]
        if args.model:
            messages = []
            for m in data["messages"]:
                output = predict(data["field"], m["text"], model=args.model, port=args.port)
                messages.append(validate(m["id"], m["received"], m["text"], output))
        else:
            messages = [Message(**m) for m in data["messages"]]
        with Memory(args.db) as db:
            db.add(*scope, *messages)
            for query in queries:
                dates = {k: query[k] for k in ("on", "known")}
                result = asdict(recall(db, *scope, **dates))
                if not args.trace:
                    del result["trace"]
                print(json.dumps({**dates, **result}, ensure_ascii=True))
    except (ValueError, KeyError, OSError, TypeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
