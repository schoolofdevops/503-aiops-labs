"""PreToolUse hook: refuse anything that is not a read through the Grafana tools. Standard library only.
Claude Code passes the call as JSON on stdin and reads the decision from stdout."""
import json, os, re, shlex, sys, time

CTX_READ = {"calls", "depends", "owner", "changes"}
WORD = re.compile(r"^[A-Za-z0-9_.-]+$")
REF = re.compile(r"^[A-Za-z0-9_.:/-]+$")      # module 6: an evidence reference such as q:bad-deploy/anomaly-timeline
SKILLS = {"triage-incident", "investigate-root-cause", "find-similar-incidents", "write-postmortem", "capacity-review", "runbook-rollback-deployment", "runbook-restart-deployment", "runbook-flag-off", "itsm-ticket-lifecycle", "read-status-console"}   # the surface decides which of these a run may load
URL = re.compile(r"^http://localhost:3000/api/datasources/proxy/uid/[A-Za-z0-9_./-]+$")
HEADER = re.compile(r"^Accept: application/json$")
KV = re.compile(r"^[A-Za-z]+=[A-Za-z0-9_.-]+$")           # module 8: one request parameter such as service=product-catalog
REASON = re.compile(r"^[A-Za-z0-9 _.,:'/()=-]{1,300}$")    # module 8: the reason of a request is plain text, no shell characters
KUBECTL_READ = {"get", "describe", "logs", "top"}          # module 8: the read verbs; every other kubectl verb changes something or is not needed
TEXT = re.compile(r"^[A-Za-z0-9 _.,:'/()=%+-]{1,1200}$")   # module 9: the text of a ticket field is plain text, no shell characters
RECORD = re.compile(r"^(INC|CHG|PRB)[0-9]{7}$")
RUNFILE = re.compile(r"^runs/[A-Za-z0-9_./-]{1,200}$")      # module 9: a file to attach is under runs/
READER = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "work", "read_console.py"))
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


def itsm_reason(tokens):
    """Module 9: why an `itsm` command is refused, or None. Text fields are plain text; a record is INC/CHG/PRB plus seven digits."""
    def pairs(rest, names):
        if len(rest) % 2 or not rest:
            return None
        got = {}
        for k, v in zip(rest[::2], rest[1::2]):
            if not k.startswith("--") or k[2:] not in names or k[2:] in got or not TEXT.match(v):
                return None
            got[k[2:]] = v
        return got
    t = tokens[1:]
    if t[:2] == ["incident", "create"]:
        g = pairs(t[2:], {"short", "service", "description"})
        return None if g and "short" in g and "service" in g and WORD.match(g["service"]) else "itsm incident create: --short, --service and optionally --description, plain text"
    if t[:2] == ["incident", "list"] and len(t) == 2:
        return None
    if t[:2] in (["incident", "show"], ["change", "show"], ["change", "run"], ["problem", "show"]) and len(t) == 3 and RECORD.match(t[2]):
        return None
    if t[:2] == ["incident", "note"] and len(t) == 4 and RECORD.match(t[2]) and TEXT.match(t[3]):
        return None
    if t[:2] == ["incident", "close"] and len(t) == 5 and RECORD.match(t[2]) and t[3] == "--notes" and TEXT.match(t[4]):
        return None
    if t[:1] == ["attach"] and len(t) == 3 and RECORD.match(t[1]) and RUNFILE.match(t[2]) and ".." not in t[2]:
        return None
    if t[:2] == ["change", "create"]:
        g = pairs(t[2:], {"incident", "request", "reason"})
        return None if g and set(g) == {"incident", "request", "reason"} and RECORD.match(g["incident"]) and re.match(r"^req-[0-9T]+-[0-9a-f]+$", g["request"]) else "itsm change create: --incident INC..., --request req-..., --reason \"...\""
    if t[:2] == ["change", "list"] and len(t) == 2:
        return None
    if t[:2] == ["problem", "create"]:
        g = pairs(t[2:], {"short", "service", "description"})
        return None if g and "short" in g and "service" in g and WORD.match(g["service"]) else "itsm problem create: --short, --service and optionally --description"
    if t[:2] == ["problem", "list"] and len(t) == 2:
        return None
    return "itsm: the agent may open, show, note and close incidents, attach files from runs/, raise and run changes and open problems. Approving a change and the CMDB are for people"


def write_reason(tool_input):
    """Module 9: the one file the agent may write is operator/work/read_console.py (the reader script a person reviews before it runs)."""
    path = tool_input.get("file_path", "")
    if os.path.realpath(os.path.join(os.getcwd(), path)) != READER:
        return "Write is allowed for work/read_console.py only"
    if len(tool_input.get("content", "")) > 6000:
        return "the reader script is over 6000 characters: a reader is a few lines"
    return None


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
        if tokens[:1] == ["sql"]:      # module 11: an unquoted statement such as  sql select count(*) ...  also lands here; say what to fix
            return "shell operators are not allowed: put the whole SQL statement in double quotes, one statement, no pipe or redirect"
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
    if tokens[0] == "postmortems":    # module 6: past incidents, read only
        if (len(tokens) >= 3 and tokens[1] == "search" and len(tokens) <= 10 and all(WORD.match(t) for t in tokens[2:])) or (len(tokens) == 3 and tokens[1] == "show" and WORD.match(tokens[2])):
            return None
        return "postmortems: search <up to 8 plain words>, or show <id>"
    if tokens[0] == "capacity":       # module 7: the forecast file and the limit the cart store has now; render is for people
        return None if tokens[1:] in (["forecast"], ["limit"]) else "capacity: only 'capacity forecast' or 'capacity limit'"
    if tokens[0] == "remediate":      # module 8: the agent may look and may ask. It cannot approve, dry-run, kill or resume
        sub = tokens[1] if len(tokens) > 1 else ""
        if sub == "runbooks" and len(tokens) == 2:
            return None
        if sub == "observe" and len(tokens) == 3 and WORD.match(tokens[2]):
            return None
        if sub == "request" and len(tokens) >= 5 and WORD.match(tokens[2]) and tokens[-2] == "--reason" and REASON.match(tokens[-1]) \
                and 1 <= len(tokens[3:-2]) <= 3 and all(KV.match(t) for t in tokens[3:-2]):
            return None
        return "remediate: the agent may run observe <service>, runbooks, and request <runbook> key=value --reason \"...\". Approving and the rest are for people"
    if tokens[0] == "kubectl":         # module 8: reads only. A write verb is refused before it runs, whatever the identity could do
        verb = tokens[1] if len(tokens) > 1 else ""
        return None if verb in KUBECTL_READ else "kubectl %s changes the cluster or is not needed here: write commands are refused before they run" % verb[:20]
    if tokens[0] == "rank":           # module 6: the candidate ranker, no options
        return None if tokens[1:] == ["candidates"] else "rank: only 'rank candidates'"
    if tokens[0] == "evidence":       # module 6: open a reference; challenge and verify are for people
        return None if len(tokens) == 3 and tokens[1] == "open" and REF.match(tokens[2]) else "evidence: only 'evidence open <reference>'"
    if tokens[0] == "notebook":       # module 6: saved queries by name, or one read-only SELECT; the query runs in a locked DuckDB
        if tokens[1:] == ["list"] or (len(tokens) == 3 and tokens[1] == "run" and WORD.match(tokens[2])) or (len(tokens) == 3 and tokens[1] == "sql"):
            return None
        return "notebook: list, run <name>, or sql \"<one SELECT>\""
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
    if tokens[0] == "console-read":    # module 9: the agent may look at the page's structure; running a reader script is for people
        return None if tokens[1:] == ["--outline"] else "console-read: the agent may run only --outline"
    if tokens[0] == "itsm":            # module 9: tickets. Approving, the CMDB and everything else are for people
        return itsm_reason(tokens)
    return "only ctx (read commands), itsm (tickets), console-read --outline, incidents, postmortems, capacity, remediate (observe, runbooks, request), kubectl (get, describe, logs, top), rank, evidence open, notebook, recheck, sql and curl to the Grafana API are allowed through Bash"


call = json.load(sys.stdin)
name = call.get("tool_name", "")
run_dir = os.environ.get("OPERATOR_RUN_DIR", ".")
WRITE_WORDS = re.compile(r"(create|update|delete|remove|write|patch|apply|silence|acknowledge|resolve)", re.I)
reason = None
if name == "Bash":
    reason = bash_reason(call.get("tool_input", {}).get("command", ""))
    if reason is None:
        sys.exit(0)
elif name == "Skill":                  # modules 5 and 6: a skill the run was started for; the allowlist of the run names which
    if str(call.get("tool_input", {}).get("skill", "")).split(":")[-1] not in SKILLS:   # module 10: a plugin skill arrives as <plugin>:<skill>
        reason = "only the course skills (%s) may be loaded in this run" % ", ".join(sorted(SKILLS))
    else:
        sys.exit(0)
elif name == "Agent":                 # module 10: a subagent may start only in a run that was started with subagents (bin/operator sets OPERATOR_ALLOW_AGENT)
    if os.environ.get("OPERATOR_ALLOW_AGENT") == "1":
        sys.exit(0)
    reason = "subagents are not allowed in this run"
elif name == "StructuredOutput":      # how Claude Code hands back the answer in the required format; it is not a data tool
    sys.exit(0)
elif name == "Write":                 # module 9: the reader script, nothing else
    reason = write_reason(call.get("tool_input", {}))
    if reason is None:
        sys.exit(0)
elif not name.startswith("mcp__grafana__"):
    reason = "only the Grafana read tools are allowed in this run (%s)" % name
elif WRITE_WORDS.search(name):
    reason = "write tools are refused: %s" % name
elif len(json.dumps(call.get("tool_input", {}))) > 4000:
    reason = "request too large (over 4000 characters)"
if reason:
    with open(os.path.join(run_dir, "tool-calls.jsonl"), "a") as f:
        f.write(json.dumps({"tool": name, "denied": reason, "input": json.dumps(call.get("tool_input", {}))[:300], "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")   # module 11: the refused call is kept, so the audit trail can say what was tried
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": reason}}))
