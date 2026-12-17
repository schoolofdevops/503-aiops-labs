# Recorded run: m4-normalDeploy

A recording of the read-only agent answering a finding raised by the live detector (product-catalog scaled to two replicas through the change ledger, join_change_ledger on). It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `prompt.txt`: the question, with the finding (checked against `schemas/finding.schema.json`) and the tool surface.
- `answer.json`: the answer in the course's answer format. The summary starts with the finding id.
- `tool-calls.jsonl`: one line per tool call, after redaction: `ctx changes` and one `recheck`. The last is `StructuredOutput`, which is how Claude Code hands back the answer in the required format.

Measured on the recording: 4 turns, 29123 input tokens (most of them read from the cache) and 1050 output tokens, 12 seconds, $0.0771, 2 data tool calls. The run was made with Claude Code and a model chosen in `operator/agent.env`, so your numbers will differ.
