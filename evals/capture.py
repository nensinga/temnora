"""Collect raw proposals on synthetic data. The model only sees the field and text."""

import argparse
import json
from pathlib import Path

from temnora.extract import predict

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    output = {}
    for case in cases:
        field = f"Destination channel for {case['key']}, such as #blue"
        for m in case["messages"]:
            output[case["name"] + "/" + m["id"]] = predict(
                field, m["text"], model=args.model, port=args.port
            )
    args.out.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
