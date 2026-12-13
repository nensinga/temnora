# Recall As Of

**Replay an AI agent’s decision with the evidence it had at the time.** A Python library and CLI for single-valued facts that can change before anyone tells the agent.

[Try the interactive timeline](https://nensinga.github.io/recall-as-of/) · [Read the evaluation](evals/) · [Inspect the resolver](recall/resolve.py)

A bot sends a build alert to `#ops` on April 6. Two days later the team says alerts moved to `#builds` on April 5. Was the bot wrong? There are two useful questions.

| Decision date | Messages available through | Answer | Source |
| --- | --- | --- | --- |
| April 6 | April 6 | `#ops` | M1, the original instruction |
| April 6 | April 9 | `#builds` | M2, the late correction |

[![Timeline showing the April 6 decision after the team reports the correction](demo/replay.png)](https://nensinga.github.io/recall-as-of/)

## Run it

Use Python 3.11 or newer. The demo uses the standard library and runs offline. The benchmark also needs SQLite with FTS5.

```sh
git clone https://github.com/nensinga/recall-as-of.git
cd recall-as-of
python -m recall examples/build.json --on 2026-04-06 --known 2026-04-06 --trace
python -m recall examples/build.json --on 2026-04-06 --known 2026-04-09 --trace
python -m unittest discover -s tests
python -m evals.run
```

To try the visual demo offline, open [docs/index.html](docs/index.html) in a browser. Each slider position replays a result computed in Python on labeled examples. Run `python -m demo.export` after changing the examples or resolver.

## Use it in an agent

```python
from recall import Memory, Message, recall

with Memory() as db:
    db.add("orbit", "build.channel",
           Message("M1", "2026-04-01", "Send alerts to #ops.", "#ops", "2026-04-01"),
           Message("M2", "2026-04-08", "Moved to #builds on 2026-04-05.", "#builds", "2026-04-05"))
    result = recall(db, "orbit", "build.channel", on="2026-04-06", known="2026-04-09")
    print(result.value, result.sources)  # #builds ('M2',)
    for item in result.trace:
        print(item.reason, item.message.text)
```

Pass a path to `Memory("history.db")` for persistence. The application supplies a project, a key and a trustworthy receipt date. An identical import is safe to retry. Reusing an ID with changed content rolls back the batch.

### How the two dates work

1. SQLite selects only this project's key and messages received by `known`. The explanation uses that same set.
2. The resolver ignores observations and facts that take effect after `on`.
3. The most recent applicable effective date wins. Agreeing sources are all cited. Different values tied on that date return `conflict` with both sources. An empty result returns `unknown`.

This is a day-level form of bitemporal memory. Both cutoffs are inclusive. New claims remain in force until another effective date replaces them. The log trusts caller-supplied dates, so a replay depends on accurate ingestion. Project keys partition queries, while access control belongs to the calling application.

## Extract from plain text

The [raw example](examples/raw.json) has no answer labels. Start a [local llama.cpp server](evals/README.md#repeat-the-inference) and run

```sh
python -m recall examples/raw.json --model qwen2.5 --port 8080 --trace
```

The model proposes a decision and its value. Python checks for a matching span, ignores questions ending in a question mark and uses an explicit ISO date or the receipt date. Model requests go to the local loopback interface. Give the extractor one topic per input and one unambiguous date per message. Review outputs before acting on them. The model can misread suggestions, negations or relative dates.

## Where it fails

On [24 synthetic queries](evals/README.md), the resolver returned the expected value and citations 24 times with labeled claims and 22 times with validated Qwen2.5 0.5B proposals. The two errors came from a single suggestion that the model treated as a confirmed change. The recorded outputs and baseline comparisons are in [evals](evals/). These are narrow regression cases for routing decisions.

The next experiment is to test whether an explicit confirmation step improves recall on ambiguous messages while keeping genuine commands actionable.

[MIT license](LICENSE)
