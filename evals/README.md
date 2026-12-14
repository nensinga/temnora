# Replay study

Six fictional conversations, 18 messages and 24 date pairs. These tests deliberately stress out-of-order reports, scheduled changes, suggestions and ties. Each conversation concerns one channel. Four queries use the same messages, so the answers are correlated. This small diagnostic says little about general chat accuracy.

## Reproduce

From the root, run `python -m evals.run`. Add `--details` for one JSON record per method and question, with expected and actual evidence. SQLite must have FTS5 enabled.

| Input | Method | Correct value or abstention | Also exact citations | Cited a future message |
| --- | --- | ---: | ---: | ---: |
| Labeled | Latest received claim | 15/24 | 14/24 | 0 |
| Labeled | SQLite FTS5 | 11/24 | 9/24 | 0 |
| Labeled | Two dates | 24/24 | 24/24 | 0 |
| Local model + validation | Latest received claim | 15/24 | 14/24 | 0 |
| Local model + validation | SQLite FTS5 | 11/24 | 9/24 | 0 |
| Local model + validation | Two dates | 24/24 | 24/24 | 0 |

The labeled pass isolates the resolver. The second pass replays [saved model proposals](qwen.json) through the same validation as the example. All methods see only messages received by the cutoff. Latest takes the newest claim. FTS5 searches the topic using BM25 with recency as the tiebreaker. Each baseline retrieves a single document, so neither can cite both sides of a conflict. Only the two-date method uses the effective date and combines evidence. All three get the same topic, scope and extracted values.

A correct abstention means returning no value when no rule applies or the evidence conflicts. Exact credit also requires every expected source ID. The leakage check compares cited IDs to visible IDs. This measures citations only. Unit tests also check the explanation trace.

## What failed

The small model labeled every example as a decision. The original question guard caught two questions but let “Maybe we could direct review requests to #dev.” through in [reviews/A](cases.json). Two queries consequently returned #dev instead of abstaining. The two-date method scored 22/24 with exact citations.

After seeing this error we added a check for tentative wording. The table above uses the same saved predictions with the updated validator. It holds the suggestion as an observation. No reviewer supplied answers to these queries. The gain comes from a rule developed on this set, so it gives no estimate of performance on unseen conversations.

The separate [phrase tests](../tests/test_extract.py) and [approval replay](../tests/test_confirmation.py) use new fictional messages outside the 18 recorded inputs. They simulate overconfident predictions to exercise validation and explicit approvals offline. They do not measure new model inference.

The script reports the median per-query time across 24 batches of 100 warm in-memory lookups. This excludes extraction, loading and baseline indexing.

## Repeat the inference

Use [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) with the [Qwen2.5 0.5B Instruct Q4_K_M weights](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67). The recorded run used the Windows CPU build, four threads, one slot and temperature zero. Model SHA-256 was `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.

```sh
llama-server -m qwen2.5-0.5b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 8080 --threads 4 --ctx-size 2048 --parallel 1 --alias qwen2.5
```

In another terminal in the checkout, run

```sh
python -m evals.capture --model qwen2.5 --out new-proposals.json
python -m evals.run --predictions new-proposals.json
```

Only the field description and message text go into each model request. IDs, timestamps, expected answers and manually labeled fields stay in the runner. The validation step uses the receipt date as a default and recognizes at most one distinct YYYY-MM-DD date per message. The driver rejects invalid records, retaining the text as an observation for scoring. The CLI stops on invalid model output so a caller can review it.
