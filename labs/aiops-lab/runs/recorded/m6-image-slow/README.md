# Recorded run: m6-image-slow

A recording of the read-only agent on the export `image-slow` with a written three-rule `Cite or decline` section (a service and a mechanism, decline otherwise, every reference opens): verdict `not_enough_evidence`, no `root_cause`, a `handover` that says what would settle it, and the November 2025 CDN postmortem listed as not applying. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"`.

- `prompt.txt`, `answer.json`, `tool-calls.jsonl`: as in the other recordings.
- `evidence/`: the ranker table (`frontend-proxy` first and alone, 4 points, no recorded change) and the saved query results the claims cite, two of them ad hoc queries the agent wrote.

Source: a live run on 2026-12-18 (run `m6-20261218-174323`), on a live export of the lab's own steps: `make wait-recovered` (product-catalog and frontend-proxy back to normal for three minutes), `bin/fault imageSlowLoad 5sec` with `bin/flag-wait` until the flag served 5000 ms and `make load` sending the delay header the way the shop's page does, then `make export-window MINUTES=5 NAME=image-slow LATENCY=1` two minutes later. frontend-proxy's p95 went from about 508 ms to 4589 ms. Measured: 17 tool calls, 265091 input tokens and 5901 output tokens, 57 seconds, $0.2739. On the same export, two runs with the one-line section both answered and named frontend-proxy (mechanism `unknown`), and the run with the written section declined. Your numbers will differ.
