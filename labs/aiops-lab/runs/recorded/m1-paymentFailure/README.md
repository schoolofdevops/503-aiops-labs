# Recorded run: m1-paymentFailure

A recording of the finished agent working the `paymentFailure` fault. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `answer.json`: the answer in the course's answer format (verdict, root cause, evidence, requested action, tokens, cost).
- `tool-calls.jsonl`: one line per tool call, in order. Each evidence item in the answer names its `tool_call`.

The helpers `tools/prom-query` and `tools/flag-state` are built in M3. Here you only read what they returned.
