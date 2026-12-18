# Recorded run: m6-payment-replay

A recording of the read-only agent investigating incident `inc-1` (the payment incident the correlator builds from the 40-alert burst of module 5, with `min_shared_terms` at 1) with the supplied skills. It searched the past incidents, found `pm-2026-03-14-payment-address` and judged that it applies (same error text, same signals, same mechanism). It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"`.

- `prompt.txt`, `answer.json`, `tool-calls.jsonl`: as in the other recordings. One line in the tool calls is the answer tool refusing a summary of 632 characters (the limit is 600); the agent shortened it and answered.
- `evidence/`: the incident record and the postmortem the claims cite.

Measured: 14 data tool calls, 247853 input tokens (most read from the cache) and 5260 output tokens, 59 seconds, $0.2890. This run used a live incident from the replayed burst and the real context files; nothing in it is built from a fixture.
