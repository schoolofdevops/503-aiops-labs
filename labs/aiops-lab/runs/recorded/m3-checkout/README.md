# Recorded run: m3-checkout

A recording of the read-only agent answering "What does checkout call, who owns checkout, and what changed in the last hour?" with `Bash(ctx *)` on the allowlist (the end state of Part E). It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `answer.json`: the answer in the course's answer format.
- `tool-calls.jsonl`: one line per tool call, after redaction. The last is `StructuredOutput`, which is how Claude Code hands back the answer in the required format.


Measured on the recording: 6 turns, 76841 input tokens (most of them read from the cache) and 1495 output tokens, 19 seconds, $0.0899, 4 data tool calls. The run was made with Claude Code and a model chosen in `operator/agent.env`, so your numbers will differ.
