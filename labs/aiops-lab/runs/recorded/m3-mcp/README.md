# Recorded run: m3-mcp

A recording of the same question through the `mcp-grafana` tools only (SURFACE=mcp). It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"` and are left out of your own scores.

- `answer.json`: the answer in the course's answer format.
- `tool-calls.jsonl`: one line per tool call, after redaction. The last is `StructuredOutput`, which is how Claude Code hands back the answer in the required format.
- `mcp.json`: the MCP server configuration of the run (`bin/surface-compare` counts its lines as the setup of this surface).

Measured on the recording: 6 turns, 108262 input tokens (most of them read from the cache) and 2026 output tokens, 22 seconds, $0.2201, 4 data tool calls. The run was made with Claude Code and a model chosen in `operator/agent.env`, so your numbers will differ.
