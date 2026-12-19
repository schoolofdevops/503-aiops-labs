# Recorded run: m8-request

A recording of the read-only agent diagnosing a slow `product-catalog` after the bad release, loading `runbook-rollback-deployment` and asking for the rollback with the ledger's last good revision. It made one request and no call was refused. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"`.

- `prompt.txt`, `answer.json`, `tool-calls.jsonl`: as in the other recordings. `answer.json` carries the request id in its `request_id` field. The request itself is a file in `runs/m8/requests/` that a recording cannot restore, so `make check-m8` does not use this run: the line "an agent asked for a change" needs a live run.

Source: a live run on 2026-12-18 (run `m8-20261218-180716`) with `make diagnose SERVICE=product-catalog`. Measured: 4 tool calls, 0 refused, 38 seconds, $0.0523. Your numbers will differ.
