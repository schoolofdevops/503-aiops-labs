# Recorded run: m5-triage

A recording of the read-only agent triaging incident `inc-1` (the payment incident the correlator builds from the 40-alert burst, with `min_shared_terms` at 1) using the `triage-incident` skill. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `prompt.txt`: the question (an incident id, not a pile of alerts) and the tool surface.
- `SKILL.md`: the skill the run used, with its two written sections (evidence required, hand over when).
- `answer.json`: the answer in the course's answer format, with `failing_call` checkout to payment and `injected_in` checkout.
- `tool-calls.jsonl`: one line per tool call, after redaction: the `Skill` load, `incidents show inc-1`, two `ctx changes 60` calls and `ctx owner checkout`. One line is a call the hook refused (a command with a shell operator). The last is `StructuredOutput`, which is how Claude Code hands back the answer in the required format.

Measured on the recording: 9 turns, 93768 input tokens (most of them read from the cache) and 2079 output tokens, 25 seconds, $0.1576, 4 data tool calls and one skill load. The run was made with Claude Code, so your numbers will differ.
