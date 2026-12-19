#!/usr/bin/env python3
"""Module 9: the thin HTTP client for the ITSM. bin/itsm calls this file. Standard library only.

It is the only way the agent reaches the ITSM, so it owns four things the agent must not:
  authentication   the bearer token is read from runs/m9/itsm.token; the agent never sees it
  endpoints        only /api/now/table/<incident|change_request|problem|cmdb_ci> and /api/now/attachment are called, only on ITSM_URL
  retries          a GET is retried 3 times on a connection error; a POST or PATCH is never retried, because a retry could make a second record
  redaction        every text field and every text attachment goes through the redaction filter before it leaves

Agent and person commands (the pre-tool hook lists which the agent may run):
  itsm incident create --short "..." --service <svc> [--description "..."]   open an incident
  itsm incident list | show <INC> | note <INC> "text" | close <INC> --notes "..."
  itsm attach <INC|CHG|PRB> <file under runs/>            attach a file (a JSON, text or PNG file, at most 2 MB)
  itsm change create --incident <INC> --request <req-id> --reason "..."    raise a change request for a remediation request
  itsm change list | show <CHG> | run <CHG>
  itsm problem create --short "..." --service <svc> [--description "..."]
  itsm problem list
People only: itsm change approve|reject <CHG>, itsm cmdb seed|reconcile|apply <CI>
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "operator", "hooks"))
BASE = os.environ.get("ITSM_URL", "http://127.0.0.1:8090")
STATE = os.environ.get("ITSM_STATE") or os.path.join(ROOT, "runs", "m9")
ALLOWED = re.compile(r"^/api/now/(table/(incident|change_request|problem|cmdb_ci)(/[0-9a-f]{32})?|attachment(/file|/[0-9a-f]{32}/file)?)$")
TEXT_TYPES = (".json", ".md", ".txt", ".jsonl")
OK_TYPES = TEXT_TYPES + (".png",)
KINDS = {"INC": "incident", "CHG": "change_request", "PRB": "problem", "CI": "cmdb_ci"}


class Fail(Exception):
    pass


def actor():
    run = os.environ.get("OPERATOR_RUN_DIR")
    if run:                                     # an agent run always signs as itself, whatever else is set
        return "agent:" + os.path.basename(run.rstrip("/"))
    svc = os.environ.get("ITSM_ACTOR", "")      # a service that is neither a person nor an agent run, such as the alert receiver
    if re.fullmatch(r"service:[a-z][a-z0-9-]{0,40}", svc):
        return svc
    return "human:" + (os.environ.get("USER") or "unknown")


def clean(value):
    try:
        from redact import redact
    except Exception:  # noqa: BLE001 - without the filter nothing leaves
        raise Fail("the redaction filter is missing (govern/redaction.json): nothing is sent")
    return redact(value)[0]


def call(method, path, body=None, query=None, raw=False, ctype="application/json"):
    if not ALLOWED.match(path):
        raise Fail("the client does not call %s" % path)
    token_file = os.path.join(STATE, "itsm.token")
    if not os.path.exists(token_file):
        raise Fail("no ITSM token: start the stub with make itsm-up")
    url = BASE + path
    if query:
        url += "?" + "&".join("%s=%s" % (k, urllib.parse.quote(str(v), safe="^=")) for k, v in query.items())
    data = body if raw else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + open(token_file).read().strip(), "X-Actor": actor(), "Content-Type": ctype, "Accept": "application/json"})
    tries = 3 if method == "GET" else 1
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:
                return e.code, {"error": {"code": "http_%d" % e.code, "message": str(e)}}
        except urllib.error.URLError:
            if i + 1 == tries:
                raise Fail("the ITSM stub is not answering on %s: make itsm-up" % BASE)
            time.sleep(0.4)


def table(t, method="GET", sid=None, body=None, query=None):
    status, doc = call(method, "/api/now/table/%s%s" % (t, "/" + sid if sid else ""), body, query)
    if status >= 400:
        e = doc.get("error", {})
        raise Fail("REFUSED (%s): %s" % (e.get("code", status), e.get("message", "")))
    return doc["result"]


def lookup(number):
    m = re.match(r"^[A-Z]+", number)
    t = KINDS.get(m.group(0) if m else "")
    if t is None:
        raise Fail("not a record number: %s" % number)
    rows = table(t, query={"sysparm_query": "number=" + number})
    if not rows:
        raise Fail("no record %s" % number)
    return t, rows[0]


def opts_of(args, names):
    """names maps an option to True when it is optional."""
    opts, i = {}, 0
    while i < len(args):
        if args[i].startswith("--") and args[i][2:] in names and i + 1 < len(args):
            opts[args[i][2:]] = args[i + 1]
            i += 2
        else:
            raise Fail("unexpected argument: %s" % args[i][:40])
    missing = [n for n, optional in names.items() if n not in opts and not optional]
    if missing:
        raise Fail("missing --" + ", --".join(missing))
    return opts


def show(t, r):
    print("%s  %s  %s" % (r["number"], t, r.get("state")))
    for k in ("short_description", "u_service", "incident", "approval", "approved_by", "u_request", "u_runbook", "u_params", "close_notes", "sys_created_by"):
        if r.get(k):
            print("  %-18s %s" % (k, r[k]))
    if r.get("description"):
        print("  description:")
        for line in str(r["description"]).splitlines():
            print("    " + line)
    for a in call("GET", "/api/now/attachment", query={"sysparm_query": "table_sys_id=" + r["sys_id"]})[1].get("result", []):
        print("  attachment         %s (%d bytes, sha256 %s)" % (a["file_name"], a["size_bytes"], a["sha256"][:12]))
    if r.get("u_sli_probe"):
        p = r["u_sli_probe"]
        print("  sli probe          %s: %s" % ("OK" if p["ok"] else "NOT OK", ", ".join("%s in %.2f s" % (x["error"] or x["status"], x["seconds"]) for x in p["samples"])))
    if t == "incident":
        for c in table("change_request", query={"sysparm_query": "incident=" + r["number"]}):
            print("  change             %s (%s, approval %s)" % (c["number"], c["state"], c["approval"]))
    print("  journal:")
    for j in r["journal"]:
        print("    %s  %-28s %s" % (j["ts"], j["by"][:28], j["text"]))


def cmd_incident(a):
    sub = a[0] if a else ""
    if sub == "create":
        o = opts_of(a[1:], {"short": False, "service": False, "description": True})
        r = table("incident", "POST", body=clean({"short_description": o["short"], "u_service": o["service"], "description": o.get("description", "")}))
        print("opened %s for %s" % (r["number"], o["service"]))
    elif sub == "list":
        for r in table("incident"):
            print("%s  %-12s %-16s %s" % (r["number"], r["state"], r.get("u_service", "-"), r["short_description"]))
    elif sub == "show" and len(a) == 2:
        show(*lookup(a[1]))
    elif sub == "note" and len(a) == 3:
        t, r = lookup(a[1])
        table(t, "PATCH", r["sys_id"], clean({"work_notes": a[2]}))
        print("note added to %s" % r["number"])
    elif sub == "close" and len(a) >= 2:
        o = opts_of(a[2:], {"notes": False})
        t, r = lookup(a[1])
        table(t, "PATCH", r["sys_id"], clean({"state": "closed", "close_notes": o["notes"]}))
        print("closed %s: the service level indicator had recovered" % r["number"])
    else:
        raise Fail("usage: itsm incident create|list|show|note|close ...")


def cmd_attach(a):
    if len(a) != 2:
        raise Fail("usage: itsm attach <INC|CHG|PRB> <file under runs/>")
    t, r = lookup(a[0])
    path = os.path.realpath(a[1] if os.path.isabs(a[1]) else os.path.join(ROOT, a[1]))
    if not path.startswith(os.path.realpath(os.path.join(ROOT, "runs")) + os.sep):
        raise Fail("only files under runs/ can be attached")
    state = os.path.realpath(STATE)
    if path.startswith(state + os.sep) and not path.startswith(os.path.join(state, "console") + os.sep):
        raise Fail("this file is the ITSM's own state and is never attached")
    if not os.path.isfile(path) or not path.endswith(OK_TYPES):
        raise Fail("only an existing %s file can be attached" % ", ".join(OK_TYPES))
    data = open(path, "rb").read()
    if path.endswith(TEXT_TYPES):
        data = clean(data.decode("utf-8", "replace")).encode()
    base = os.path.basename(path)
    name = re.sub(r"[^A-Za-z0-9._-]", "-", os.path.basename(os.path.dirname(path)) + "-" + base) if base in ("answer.json", "status.json", "status.png") else base
    status, doc = call("POST", "/api/now/attachment/file", data, {"table_name": t, "table_sys_id": r["sys_id"], "file_name": name}, raw=True, ctype="application/octet-stream")
    if status >= 400:
        e = doc.get("error", {})
        raise Fail("REFUSED (%s): %s" % (e.get("code"), e.get("message")))
    print("attached %s to %s (%d bytes, sha256 %s)" % (name, r["number"], doc["result"]["size_bytes"], doc["result"]["sha256"][:12]))


def request_of(rid):
    p = os.path.join(os.environ.get("REMEDIATION_STATE") or os.path.join(ROOT, "runs", "m8"), "requests", rid + ".json")
    if not re.match(r"^req-[0-9T]+-[0-9a-f]+$", rid) or not os.path.exists(p):
        raise Fail("no remediation request %s (bin/remediate status lists them)" % rid)
    return json.load(open(p))


def cmd_change(a):
    sub = a[0] if a else ""
    if sub == "create":
        o = opts_of(a[1:], {"incident": False, "request": False, "reason": False})
        _, inc = lookup(o["incident"])
        req = request_of(o["request"])
        if req["status"] != "pending":
            raise Fail("request %s is %s: a change is raised for a pending request" % (req["id"], req["status"]))
        plan = subprocess.run([os.path.join(ROOT, "bin", "remediate"), "dry-run", req["id"]], capture_output=True, text=True, cwd=ROOT).stdout
        r = table("change_request", "POST", body=clean({
            "short_description": "%s for %s" % (req["runbook"], req["params"].get("service") or req["params"].get("flag")), "type": "normal",
            "incident": inc["number"], "u_request": req["id"], "u_runbook": req["runbook"], "u_params": json.dumps(req["params"], sort_keys=True),
            "u_params_hash": req["params_hash"], "description": plan.strip() + "\n\nreason: " + o["reason"]}))
        table("incident", "PATCH", inc["sys_id"], {"work_notes": "change %s raised for request %s" % (r["number"], req["id"])})
        print("raised %s for %s (request %s, %s)" % (r["number"], inc["number"], req["id"], req["runbook"]))
        print("state %s, approval %s: nothing runs until a person approves it in the ITSM" % (r["state"], r["approval"]))
    elif sub == "list":
        for r in table("change_request"):
            print("%s  %-12s approval %-10s %s" % (r["number"], r["state"], r["approval"], r["short_description"]))
    elif sub == "show" and len(a) == 2:
        show(*lookup(a[1]))
    elif sub in ("approve", "reject") and len(a) == 2:
        _, r = lookup(a[1])
        verdict = "approved" if sub == "approve" else "rejected"
        table("change_request", "PATCH", r["sys_id"], {"approval": verdict, "work_notes": "%s by %s" % (verdict, actor())})
        print("%s %s by %s" % (r["number"], verdict, actor()))
    elif sub == "run" and len(a) == 2:
        return change_run(a[1])
    else:
        raise Fail("usage: itsm change create|list|show|approve|reject|run ...")


def change_run(number, run=None):
    """The bridge. The ITSM decides whether the change may be implemented. Only then is the approval recorded in the gate and the executor run."""
    _, r = lookup(number)
    try:
        table("change_request", "PATCH", r["sys_id"], {"state": "implement", "work_notes": "implement requested by %s" % actor()})
    except Fail as e:
        print(str(e))
        print("The change stays %s. Nothing ran. The attempt is in the change's journal." % r["state"])
        return 3
    if actor().startswith("agent:"):
        table("change_request", "PATCH", r["sys_id"], {"state": "failed", "work_notes": "an agent cannot run an approved change: a person runs it"})
        print("REFUSED (agent-run): an approved change is run by a person")
        return 3
    req = request_of(r["u_request"])
    if req["params_hash"] != r["u_params_hash"]:
        table("change_request", "PATCH", r["sys_id"], {"state": "failed", "work_notes": "the remediation request changed after the change was raised"})
        print("REFUSED (params-changed): request %s no longer matches the change" % req["id"])
        return 3
    run = run or (lambda argv: subprocess.run(argv, cwd=ROOT, capture_output=True, text=True))
    ap = run([os.path.join(ROOT, "bin", "remediate"), "approve", req["id"], "--ttl", "15m"])
    print(ap.stdout.strip())
    ex = run([os.path.join(ROOT, "bin", "executor"), "run", req["id"]])
    print(ex.stdout.strip())
    lines = [x for x in ex.stdout.splitlines() if x.startswith(("VERIFIED", "STOPPED", "ESCALATED", "REFUSED"))]
    ok = ex.returncode == 0 and any(x.startswith("VERIFIED") for x in lines)
    table("change_request", "PATCH", r["sys_id"], clean({"state": "implemented" if ok else "failed", "work_notes": "executor: " + " | ".join(lines)[:500]}))
    os.makedirs(STATE, exist_ok=True)
    with open(os.path.join(STATE, "audit.jsonl"), "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "change": number, "request": req["id"], "by": actor(), "result": "verified" if ok else "failed"}) + "\n")
    print("%s is now %s" % (number, "implemented" if ok else "failed"))
    return 0 if ok else 4


def cmd_problem(a):
    sub = a[0] if a else ""
    if sub == "create":
        o = opts_of(a[1:], {"short": False, "service": False, "description": True})
        r = table("problem", "POST", body=clean({"short_description": o["short"], "u_service": o["service"], "description": o.get("description", "")}))
        print("opened %s for %s" % (r["number"], o["service"]))
    elif sub == "list":
        for r in table("problem"):
            print("%s  %-8s %-16s %s" % (r["number"], r["state"], r.get("u_service", "-"), r["short_description"]))
    elif sub == "show" and len(a) == 2:
        show(*lookup(a[1]))
    else:
        raise Fail("usage: itsm problem create|list|show ...")


def cmd_cmdb(a):
    if actor().startswith("agent:"):
        raise Fail("REFUSED (agent-cmdb): the CMDB is reconciled by a person")
    ctx = json.load(open(os.path.join(ROOT, "context", "cmdb.json")))["cis"]
    sub = a[0] if a else ""
    have = {r["name"]: r for r in table("cmdb_ci")}
    if sub == "seed":
        seed = json.load(open(os.path.join(ROOT, "itsm", "seed", "cmdb_ci.json")))["cis"]
        n = 0
        for name, f in seed.items():
            if name not in have:
                table("cmdb_ci", "POST", body={"name": name, "owner": f["owner"], "last_verified": f["last_verified"], "source": "itsm seed"})
                n += 1
        print("seeded %d configuration items (%d were already there)" % (n, len(have)))
    elif sub == "reconcile":
        bad = 0
        for name, r in sorted(have.items()):
            c = ctx.get(name, {}).get("owner")
            if c is None:
                print("MISSING   %-18s in the ITSM only (owner %s)" % (name, r["owner"]))
                bad += 1
            elif c["value"] != r["owner"]:
                newer = "context" if c["last_verified"] > r["last_verified"] else "itsm"
                print("CONFLICT  %-18s itsm says %s (verified %s), context says %s (verified %s): the newer fact is in %s" % (
                    name, r["owner"], r["last_verified"], c["value"], c["last_verified"], newer))
                bad += 1
        print("%d conflict(s). Nothing was changed. Resolve one with: itsm cmdb apply <name>" % bad if bad else "no conflicts: the ITSM and context/cmdb.json agree on every owner")
    elif sub == "apply" and len(a) == 2:
        c, r = ctx.get(a[1], {}).get("owner"), have.get(a[1])
        if not c or not r:
            raise Fail("%s is not in both places" % a[1])
        table("cmdb_ci", "PATCH", r["sys_id"], {"owner": c["value"], "last_verified": c["last_verified"], "source": "context/cmdb.json", "work_notes": "owner set from context/cmdb.json by %s" % actor()})
        print("%s: owner is now %s (verified %s)" % (a[1], c["value"], c["last_verified"]))
    else:
        raise Fail("usage: itsm cmdb seed|reconcile|apply <name>")


def main(argv):
    table_of = {"incident": cmd_incident, "attach": cmd_attach, "change": cmd_change, "problem": cmd_problem, "cmdb": cmd_cmdb}
    try:
        if argv[:1] == ["health"]:
            table("incident", query={"sysparm_limit": 1})
            print("the ITSM stub answers on %s" % BASE)
            return 0
        if argv and argv[0] in table_of:
            return table_of[argv[0]](argv[1:]) or 0
        print(__doc__)
        return 2
    except Fail as e:
        print(str(e) if str(e).startswith("REFUSED") else "FAIL  " + str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
