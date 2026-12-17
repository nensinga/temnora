# Temnora

**Replay an AI agent’s decision with the evidence it had at the time.** A Python library and CLI for single-valued facts that can change before anyone tells the agent.

[Try the interactive timeline](https://nensinga.github.io/temnora/) · [Read the evaluation](evals/) · [Inspect the resolver](temnora/resolve.py)

A bot sends a build alert to `#ops` on April 6. Two days later the team says alerts moved to `#builds` on April 5. Was the bot wrong? There are two useful questions.

| Decision date | Messages available through | Answer | Source |
| --- | --- | --- | --- |
| April 6 | April 6 | `#ops` | M1, the original instruction |
| April 6 | April 9 | `#builds` | M2, the late correction |

[![Timeline showing the April 6 decision after the team reports the correction](demo/replay.png)](https://nensinga.github.io/temnora/)

## Run it

Use Python 3.11 or newer. The demo uses the standard library and runs offline. The benchmark also needs SQLite with FTS5.

```sh
git clone https://github.com/nensinga/temnora.git
cd temnora
python -m temnora examples/build.json --on 2026-04-06 --known 2026-04-06 --trace
python -m temnora examples/build.json --on 2026-04-06 --known 2026-04-09 --trace
python -m unittest discover -s tests
python -m evals.run
```

To try the visual demo offline, open [docs/index.html](docs/index.html) in a browser. Each slider position replays a result computed in Python on labeled examples. Run `python -m demo.export` after changing the examples or resolver.

## Use it in an agent

```python
from temnora import Memory, Message, recall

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
3. The latest applicable effective date wins. Agreeing sources are all cited. A withdrawal returns `revoked`. Disagreement on the winning date returns `conflict`. An empty result returns `unknown`.

This is a day-level form of bitemporal memory. Both cutoffs are inclusive. New claims remain in force until another effective date replaces them. The log trusts caller-supplied dates, so a replay depends on accurate ingestion. Project keys partition queries, while access control belongs to the calling application.

## Extract from plain text

The [raw example](examples/raw.json) has no answer labels. Start a [local llama.cpp server](evals/README.md#repeat-the-inference) and run

```sh
python -m temnora examples/raw.json --model qwen2.5 --port 8080 --trace
```

The model proposes a decision and its value. Python checks for a matching span and uses an explicit ISO date or the receipt date. Messages containing a question mark or [tentative English phrases](temnora/extract.py) like “we could” and “I suggest” stay in the log as observations even if the model predicts a decision. Model requests go to the local loopback interface. Give the extractor one topic per input and one unambiguous date per message.

## Confirm a suggestion

Run `python -m temnora examples/confirmation.json --trace` or choose **Proposal and approval** in the [timeline](https://nensinga.github.io/temnora/). On April 3 someone suggests switching to `#quay`. The team approves it on April 5 for an April 6 start. Until both dates are reached the old route stays in place.

```python
from temnora import Memory, Message, recall

with Memory() as db:
    db.add("harbor", "shipment.channel",
           Message("P1", "2026-04-03", "We could try #quay for shipment alerts."))
    # After a reviewer approves this specific proposal
    db.add("harbor", "shipment.channel",
           Message("C1", "2026-04-05", "Approved.", "#quay", "2026-04-06", confirms="P1"))
    result = recall(db, "harbor", "shipment.channel", on="2026-04-06", known="2026-04-05")
    print(result.value, result.sources)  # #quay ('C1', 'P1')
```

The application supplies the approval, its own ID, the selected value and both dates. Temnora checks that the value appears as a complete span in an observation already received for that project and key. An invalid link rolls back the batch. The original observation stays unchanged. Citations list winning decisions first, followed by their source observations.

For CLI imports, supply trusted approvals as labeled messages without `--model`. Use the same `--db` file if the observation was imported earlier. The model cannot set `confirms`. A free-text “yes” creates no link on its own.

## Revoke a decision

Run `python -m temnora examples/revocation.json --trace` or select **Revoked route** in the [timeline](https://nensinga.github.io/temnora/). Status updates moved from `#desk` to `#relay`. The team stopped sending them on April 5 and reported the change two days later.

| Decision date | Known through | Status | Destination | Source |
| --- | --- | --- | --- | --- |
| April 5 | April 6 | answered | `#relay` | B |
| April 5 | April 7 | revoked | none | R |
| April 9 | April 8 | answered | `#watch` | C |

Append a message with `revoked_on` as its effective date. This clears the entire key in the selected project. The application supplies this field through the Python API or a labeled CLI import without `--model`. The extractor cannot issue a revocation.

```python
from temnora import Memory, Message, recall

with Memory() as db:
    db.add("beacon", "status.channel",
           Message("B", "2026-04-03", "Use #relay.", "#relay", "2026-04-03"),
           Message("R", "2026-04-07", "We stopped updates on April 5.", revoked_on="2026-04-05"))
    result = recall(db, "beacon", "status.channel", on="2026-04-05", known="2026-04-07")
    print(result.status, result.value, result.sources)  # revoked None ('R',)
```

Older values stay superseded even if reported later. A new decision with a later effective date can set the key again. A decision and a withdrawal tied on the latest effective date return `conflict` with both sources. An agent should act only on `answered` results.

Opening an older SQLite log adds any missing `confirms` and `revoked_on` columns. Existing decisions keep their original labels. Upgrade all readers before recording revocations. Older readers can interpret a withdrawal as an observation and return a stale value.

## Where it fails

Before the tentative-language check, one suggestion caused two errors on [24 synthetic routing queries](evals/README.md). Replaying the same recorded Qwen2.5 0.5B outputs now gives the expected answer and citations on all 24. The rule was developed after seeing that failure. This result measures a regression fix.

The phrase list can miss indirect suggestions or hold back real policies such as “All alerts should go to #ops.” Negation and relative dates can also mislead the model. For workflows requiring review of every change, import raw text as observations and add only trusted confirmations.

[MIT license](LICENSE)
