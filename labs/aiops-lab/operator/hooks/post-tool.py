"""PostToolUse hook, two jobs in one script so the log shows what the model saw:
1. remove secrets from the tool result (govern/redaction.json) and give the clean result to the model;
2. append one line to $OPERATOR_RUN_DIR/tool-calls.jsonl: number, tool, input, the clean result, how many values were removed.
Standard library only."""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from redact import redact

call = json.load(sys.stdin)
run_dir = os.environ.get("OPERATOR_RUN_DIR", ".")
log = os.path.join(run_dir, "tool-calls.jsonl")
response = call.get("tool_response", call.get("error", ""))
clean, removed = redact(response)
n = 1
if os.path.exists(log):
    n = sum(1 for line in open(log) if '"seq"' in line) + 1
text = clean if isinstance(clean, str) else json.dumps(clean)
line = {"seq": n, "tool": call.get("tool_name"), "input": json.dumps(call.get("tool_input", {}))[:600],
        "failed": call.get("hook_event_name") == "PostToolUseFailure", "result": text[:1500], "result_chars": len(text), "redacted": removed, "ms": call.get("duration_ms"),
        "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
with open(log, "a") as f:
    f.write(json.dumps(line) + "\n")
if removed and call.get("hook_event_name") == "PostToolUse":
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": clean}}))
