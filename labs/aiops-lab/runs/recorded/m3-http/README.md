# Recorded run: m3-http

A recording of the same question through the Grafana HTTP API and `curl` only (SURFACE=http). It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `answer.json`: the answer in the course's answer format.
- `tool-calls.jsonl`: one line per tool call, after redaction. The last is `StructuredOutput`, which is how Claude Code hands back the answer in the required format.


Measured on the recording: 6 turns, 68487 input tokens (most of them read from the cache) and 2462 output tokens, 24 seconds, $0.1697, 4 data tool calls. The run was made with Claude Code and a model chosen in `operator/agent.env`, so your numbers will differ.
