# Recorded run: m2-cartFailure

A recording of the read-only agent answering "which service has the highest error rate right now?" while the flag `cartFailure` was on at 100%. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `answer.json`: the answer in the course's answer format (verdict, service, value, evidence, tokens, cost).
- `tool-calls.jsonl`: one line per tool call, after redaction. The first call is the Prometheus query through the Grafana tool. The last is `StructuredOutput`, which is how Claude Code hands back the answer in the required format.

Measured on the recording: 3 turns, 2 logged tool calls, 46,112 input tokens (most of them read from the cache) and 626 output tokens, 10 seconds, $0.07. The run was made with Claude Code and a model chosen in `operator/agent.env`, so your numbers will differ.
