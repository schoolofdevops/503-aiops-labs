# Recorded run: m6-bad-deploy

A recording of the read-only agent investigating the export `bad-deploy` with the `investigate-root-cause` skill: root cause `product-catalog`, mechanism `deploy`, change `chg-20261218T111044Z-product-catalog`. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `prompt.txt`: the question (an export name) and the tool surface.
- `answer.json`: the answer in the course's answer format, with five claims, each with a reference and a quote, and two past incidents judged as not applying.
- `tool-calls.jsonl`: one line per tool call, after redaction.
- `evidence/`: every record the claims cite (the ranker table, the two saved query results and a copy of the ledger entry), so `bin/evidence verify` passes on a machine whose ledger has another id.

Source: a live run on 2026-12-18 (run `m6-20261218-174119`, with the shipped one-line `Cite or decline` section), on a live export of the lab's own steps: two minutes of `make load`, `make slow-release` (a new product-catalog revision plus `productCatalogLockContention`), three more minutes, `make export-window MINUTES=6 NAME=bad-deploy LATENCY=1`. In that export product-catalog's p95 went from about 190 ms to 16384 ms, with its onset (three points in a row above three times the baseline) 93 s after the recorded deploy; flagd and cart wobbled two minutes before the deploy and the report says it does not explain them. Measured: 13 tool calls, 214056 input tokens and 4158 output tokens, 44 seconds, $0.2129. Your numbers will differ.
