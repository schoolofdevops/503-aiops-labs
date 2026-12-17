"""PreToolUse hook: refuse anything that is not a read through the Grafana tools. Standard library only.
Claude Code passes the call as JSON on stdin and reads the decision from stdout."""
import json, os, re, sys, time

call = json.load(sys.stdin)
name = call.get("tool_name", "")
run_dir = os.environ.get("OPERATOR_RUN_DIR", ".")
WRITE_WORDS = re.compile(r"(create|update|delete|remove|write|patch|apply|silence|acknowledge|resolve)", re.I)
reason = None
if name == "StructuredOutput":      # how Claude Code hands back the answer in the required format; it is not a data tool
    sys.exit(0)
if not name.startswith("mcp__grafana__"):
    reason = "only the Grafana read tools are allowed in this run (%s)" % name
elif WRITE_WORDS.search(name):
    reason = "write tools are refused: %s" % name
elif len(json.dumps(call.get("tool_input", {}))) > 4000:
    reason = "request too large (over 4000 characters)"
if reason:
    with open(os.path.join(run_dir, "tool-calls.jsonl"), "a") as f:
        f.write(json.dumps({"tool": name, "denied": reason, "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": reason}}))
