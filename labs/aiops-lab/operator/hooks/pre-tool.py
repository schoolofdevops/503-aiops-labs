"""PreToolUse hook: refuse anything that is not a read through the Grafana tools. Standard library only.
Claude Code passes the call as JSON on stdin and reads the decision from stdout."""
import json, os, re, shlex, sys, time

CTX_READ = {"calls", "depends", "owner", "changes"}
WORD = re.compile(r"^[A-Za-z0-9_.-]+$")
URL = re.compile(r"^http://localhost:3000/api/datasources/proxy/uid/[A-Za-z0-9_./-]+$")
HEADER = re.compile(r"^Accept: application/json$")
CURL_FLAGS = {"-s", "-S", "-sS", "-G", "--get", "-f", "--fail"}
CURL_VALUE_FLAGS = {"-H", "--header", "--data-urlencode", "-m", "--max-time"}


def rechecks_used():
    """how many `recheck` calls this run has already made (module 4 allows one)"""
    log = os.path.join(os.environ.get("OPERATOR_RUN_DIR", "."), "tool-calls.jsonl")
    n = 0
    if os.path.exists(log):
        for line in open(log):
            try:
                row = json.loads(line)
                if "seq" in row and str(json.loads(row["input"]).get("command", "")).split()[:1] == ["recheck"]:
                    n += 1
            except (ValueError, KeyError, AttributeError):
                continue
    return n


def bash_reason(cmd):
    """Why a Bash command is refused, or None. Only `ctx <read command>` and a GET to the Grafana datasource proxy pass."""
    if "\n" in cmd or "\r" in cmd:
        return "one command per call"
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return "the command could not be parsed"
    if any(re.fullmatch(r"[;&|()<>]+", t) for t in tokens):
        return "shell operators are not allowed"
    if not tokens:
        return "empty command"
    if tokens[0] == "ctx":
        if len(tokens) < 2 or tokens[1] not in CTX_READ:
            return "ctx: only calls, depends, owner and changes are allowed"
        if len(tokens) > 4 or not all(WORD.match(t) for t in tokens[2:]):
            return "ctx: arguments must be at most two plain words"
        return None
    if tokens[0] == "incidents":     # module 5: the incidents the correlator made, read only
        if tokens[1:] == ["list"] or (len(tokens) == 3 and tokens[1] == "show" and WORD.match(tokens[2])):
            return None
        return "incidents: only list, or show <id>"
    if tokens[0] == "recheck":
        if len(tokens) != 2 or not WORD.match(tokens[1]):
            return "recheck: one service name"
        if rechecks_used() >= 1:
            return "recheck: one re-check per run is allowed, and it has been used"
        return None
    if tokens[0] == "sql":
        # bin/sql accepts one SELECT or WITH statement and runs it in a locked, read-only DuckDB; the hook only checks the shape
        return None if len(tokens) == 2 else "sql: exactly one quoted statement"
    if tokens[0] == "curl":
        i, urls = 1, 0
        while i < len(tokens):
            t = tokens[i]
            if t in CURL_FLAGS:
                i += 1
            elif t in CURL_VALUE_FLAGS and i + 1 < len(tokens):
                v = tokens[i + 1]
                if t in ("-H", "--header"):
                    if not HEADER.match(v):
                        return "curl: only the Accept header is allowed (the login is already set for curl)"
                elif t in ("-m", "--max-time"):
                    if not v.isdigit():
                        return "curl: max time must be a number"
                elif "$" in v or "`" in v:
                    return "curl: no shell expansion in a query"
                i += 2
            elif URL.match(t):
                urls += 1
                i += 1
            else:
                return "curl: only GET requests to the Grafana data source proxy on localhost:3000 are allowed (%s)" % t[:40]
        return None if urls == 1 else "curl: exactly one URL is needed"
    return "only ctx (read commands), incidents, recheck, sql and curl to the Grafana API are allowed through Bash"


call = json.load(sys.stdin)
name = call.get("tool_name", "")
run_dir = os.environ.get("OPERATOR_RUN_DIR", ".")
WRITE_WORDS = re.compile(r"(create|update|delete|remove|write|patch|apply|silence|acknowledge|resolve)", re.I)
reason = None
if name == "Bash":
    reason = bash_reason(call.get("tool_input", {}).get("command", ""))
    if reason is None:
        sys.exit(0)
elif name == "Skill":                  # module 5: one skill, the one the run was started for
    if call.get("tool_input", {}).get("skill") != "triage-incident":
        reason = "only the triage-incident skill may be loaded in this run"
    else:
        sys.exit(0)
elif name == "StructuredOutput":      # how Claude Code hands back the answer in the required format; it is not a data tool
    sys.exit(0)
elif not name.startswith("mcp__grafana__"):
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
