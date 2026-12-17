# Recorded run: m3-cli

A recording of the read-only agent answering the question "What calls payment, and what changed in the last hour?" through the `ctx` helper only (SURFACE=cli). It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `answer.json`: the answer in the course's answer format.
- `tool-calls.jsonl`: one line per tool call, after redaction. The last is `StructuredOutput`, which is how Claude Code hands back the answer in the required format.


Measured on the recording: 6 turns, 38955 input tokens (most of them read from the cache) and 1148 output tokens, 14 seconds, $0.0722, 3 data tool calls. The run was made with Claude Code and a model chosen in `operator/agent.env`, so your numbers will differ.
