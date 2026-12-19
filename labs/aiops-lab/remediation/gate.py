#!/usr/bin/env python3
"""Module 8: the gate between a request for a change and the change. Standard library only.

Two commands share this file:
  bin/remediate  the request side. The agent may run `observe`, `runbooks` and `request`; a person runs the rest.
  bin/executor   the execution side. It runs only an approved request, with its own Kubernetes identity.

The files live in runs/m8/ (REMEDIATION_STATE overrides it): requests/, approvals/, escalations/, audit.jsonl and KILL.
The registry is remediation/registry.json (REMEDIATION_REGISTRY overrides it). The change ledger is context/changes.jsonl.
"""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.environ.get("REMEDIATION_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_DIR = os.path.join(ROOT, "operator", ".claude", "skills")
REQUIRED_HEADINGS = ["When it applies", "When it does not apply", "Preconditions", "Request", "Verify", "If verification fails"]


class Refused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


# ---------- small helpers ----------

def now():
    return dt.datetime.now(dt.timezone.utc)


def stamp(t=None):
    return (t or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def sha(obj):
    return hashlib.sha256(canon(obj).encode()).hexdigest()


def state_dir():
    return os.environ.get("REMEDIATION_STATE") or os.path.join(ROOT, "runs", "m8")


def sub(*parts):
    d = os.path.join(state_dir(), *parts)
    os.makedirs(d, exist_ok=True)
    return d


def registry():
    p = os.environ.get("REMEDIATION_REGISTRY") or os.path.join(ROOT, "remediation", "registry.json")
    return json.load(open(p))


def ledger():
    p = os.environ.get("REMEDIATION_LEDGER") or os.path.join(ROOT, "context", "changes.jsonl")
    rows = []
    if os.path.exists(p):
        for line in open(p):
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def actor():
    run = os.environ.get("OPERATOR_RUN_DIR")
    if run:
        return "agent:" + os.path.basename(run.rstrip("/"))
    return "human:" + (os.environ.get("USER") or "unknown")


def audit(event, request=None, who=None, **detail):
    row = {"ts": stamp(), "event": event, "request": request, "actor": who or actor()}
    row.update(detail)
    with open(os.path.join(sub(), "audit.jsonl"), "a") as f:
        f.write(json.dumps(row) + "\n")


def kill_file():
    return os.path.join(sub(), "KILL")


def req_path(rid):
    return os.path.join(sub("requests"), rid + ".json")


def load_request(rid):
    p = req_path(rid)
    if not os.path.exists(p):
        raise Refused("unknown-request", "no request %s (bin/remediate status lists them)" % rid)
    return json.load(open(p))


def save_request(r):
    json.dump(r, open(req_path(r["id"]), "w"), indent=2)


def all_requests():
    d = sub("requests")
    return sorted((json.load(open(os.path.join(d, f))) for f in os.listdir(d) if f.endswith(".json")), key=lambda r: r["created"])


# ---------- the registry: what may be asked, with which parameters ----------

def validate(reg, runbook, params):
    rb = reg["runbooks"].get(runbook)
    if rb is None:
        raise Refused("not-listed", "%s is not in the registry. Listed: %s" % (runbook, ", ".join(sorted(reg["runbooks"]))))
    spec = rb["params"]
    missing = [k for k in spec if k not in params]
    extra = [k for k in params if k not in spec]
    if missing or extra:
        raise Refused("bad-params", "%s takes %s; got %s" % (runbook, ", ".join(spec), ", ".join(params) or "none"))
    out = {}
    for k, s in spec.items():
        v = params[k]
        if s["type"] == "enum":
            if v not in s["values"]:
                raise Refused("out-of-range", "%s=%s is not allowed for %s. Allowed: %s" % (k, v, runbook, ", ".join(s["values"])))
            out[k] = v
        else:
            if not re.fullmatch(r"[0-9]{1,6}", str(v)) or not (s["min"] <= int(v) <= s["max"]):
                raise Refused("out-of-range", "%s=%s is not allowed for %s. Allowed: a whole number from %d to %d" % (k, v, runbook, s["min"], s["max"]))
            out[k] = int(v)
    return out


def target_service(reg, runbook, params):
    return reg["flags"][params["flag"]] if reg["runbooks"][runbook]["action"] == "flag-off" else params["service"]


def ledger_last_good(service):
    last = None
    for row in ledger():
        if row.get("service") == service and row.get("kind") == "deploy":
            last = row
    return last


def preconditions(reg, runbook, params):
    rows = []
    for name in reg["runbooks"][runbook]["preconditions"]:
        if name == "revision_is_ledger_last_good":
            last = ledger_last_good(params["service"])
            have = last.get("last_good_revision") if last else None
            ok = last is not None and str(have) == str(params["revision"])
            rows.append({"name": name, "ok": ok,
                         "detail": "the ledger says the last good revision of %s is %s (%s); the request says %s" % (
                             params["service"], have, last["id"] if last else "no deploy recorded", params["revision"])})
    return rows


def plan(reg, runbook, params):
    rb = reg["runbooks"][runbook]
    ns = reg["namespace"]
    svc = target_service(reg, runbook, params)
    if rb["action"] == "rollback":
        inner = "kubectl rollout undo deployment/%s -n %s --to-revision=%d" % (svc, ns, params["revision"])
        switch = reg["services"][svc].get("release_switch")
        if switch:
            inner = "bin/fault %s off && %s" % (switch, inner)
        argv = ["bin/change", "run", svc, "rollback", "%s: back to revision %d (runbook-rollback-deployment)" % (svc, params["revision"]), "--", "sh", "-c", inner]
    elif rb["action"] == "restart":
        argv = ["bin/change", "run", svc, "config", "%s: rolling restart (runbook-restart-deployment)" % svc, "--",
                "kubectl", "rollout", "restart", "deployment/" + svc, "-n", ns]
    else:
        argv = ["bin/change", "run", svc, "config", "%s: flag %s off (runbook-flag-off)" % (svc, params["flag"]), "--", "bin/fault", params["flag"], "off"]
    return {"service": svc, "steps": [argv], "verify": reg["services"][svc]["probe"], "verify_wait_s": reg["verify_wait_s"]}


def params_hash(runbook, params):
    return sha({"runbook": runbook, "params": params})


def plan_hash(reg, runbook, params):
    p = plan(reg, runbook, params)
    return sha({"runbook": runbook, "params": params, "steps": p["steps"], "verify": p["verify"]})


def pretty(params):
    return " ".join("%s=%s" % kv for kv in params.items())


# ---------- the request side ----------

def cmd_request(args):
    if not args:
        raise Refused("usage", 'usage: remediate request <runbook> key=value ... --reason "why"')
    runbook, params, reason, i = args[0], {}, "", 1
    while i < len(args):
        if args[i] == "--reason" and i + 1 < len(args):
            reason, i = args[i + 1], i + 2
        elif "=" in args[i]:
            k, v = args[i].split("=", 1)
            params[k] = v
            i += 1
        else:
            raise Refused("usage", "unexpected argument: %s" % args[i][:40])
    reg, who = registry(), actor()
    try:
        params = validate(reg, runbook, params)
        if not reason.strip():
            raise Refused("no-reason", "a request needs a reason (--reason \"...\"): it is read by the person who approves")
        failed = [p for p in preconditions(reg, runbook, params) if not p["ok"]]
        if failed:
            raise Refused("precondition", "%s: %s" % (failed[0]["name"], failed[0]["detail"]))
        ph = params_hash(runbook, params)
        for r in all_requests():
            if r["params_hash"] == ph and r["status"] in ("pending", "approved", "held"):
                raise Refused("duplicate", "the same request is already open: %s (%s)" % (r["id"], r["status"]))
    except Refused as e:
        audit("refused", None, who, runbook=runbook, params=params, code=e.code, reason=e.message)
        print("REFUSED (%s): %s" % (e.code, e.message))
        return 1
    rid = "req-" + now().strftime("%Y%m%dT%H%M%S") + "-" + ph[:4]
    n = 2
    while os.path.exists(req_path(rid)):   # two requests in the same second for the same thing: never overwrite the first
        rid, n = "req-" + now().strftime("%Y%m%dT%H%M%S") + "-" + ph[:4] + "-%d" % n, n + 1
    held = os.path.exists(kill_file())
    save_request({"id": rid, "created": stamp(), "runbook": runbook, "params": params, "params_hash": ph,
                  "reason": reason.strip(), "requested_by": who, "status": "held" if held else "pending"})
    audit("requested", rid, who, runbook=runbook, params=params, status="held" if held else "pending")
    print("request %s recorded (%s)" % (rid, "HELD: the kill switch is on" if held else "pending approval"))
    print("  runbook: %s" % runbook)
    print("  params:  %s" % pretty(params))
    print("  by:      %s" % who)
    print("  reason:  %s" % reason.strip())
    print("Nothing has run. %s" % ("Nothing will run until a person runs: bin/remediate resume" if held else "A person approves it with: bin/remediate approve %s" % rid))
    return 0


def cmd_status(args):
    reqs = all_requests()
    print("kill switch: %s" % ("ON (%s)" % json.load(open(kill_file())).get("by", "?") if os.path.exists(kill_file()) else "off"))
    if not reqs:
        print("no requests yet")
        return 0
    print("%-26s %-10s %-30s %s" % ("ID", "STATUS", "RUNBOOK", "PARAMS / REQUESTED BY"))
    for r in reqs:
        print("%-26s %-10s %-30s %s  (%s)" % (r["id"], r["status"], r["runbook"], pretty(r["params"]), r["requested_by"]))
    return 0


def cmd_dry_run(args):
    r = load_request(args[0])
    reg = registry()
    params = validate(reg, r["runbook"], r["params"])
    p = plan(reg, r["runbook"], params)
    print("DRY RUN of %s: nothing is changed" % r["id"])
    print("runbook:       %s (risk %s)" % (r["runbook"], reg["runbooks"][r["runbook"]]["risk"]))
    print("params:        %s" % pretty(params))
    print("requested by:  %s" % r["requested_by"])
    print("reason:        %s" % r["reason"])
    for c in preconditions(reg, r["runbook"], params):
        print("precondition:  %s %s: %s" % ("OK  " if c["ok"] else "FAIL", c["name"], c["detail"]))
    for argv in p["steps"]:
        print("would run:     %s" % " ".join(a if re.fullmatch(r"[A-Za-z0-9_./:=@-]+", a) else "'%s'" % a for a in argv))
    sp = p["verify"]
    print("would verify:  deployment %s ready, then %d x %s %s within %.1f s each (waits up to %d s)" % (
        p["service"], sp["samples"], sp["method"], sp["path"], sp["max_seconds"], p["verify_wait_s"]))
    print("on failure:    %s" % reg["runbooks"][r["runbook"]]["on_failure"])
    print("approval would bind: params %s  plan %s" % (params_hash(r["runbook"], params)[:12], plan_hash(reg, r["runbook"], params)[:12]))
    return 0


def parse_ttl(s):
    m = re.fullmatch(r"([0-9]+)(s|m|h)", s or "")
    if not m:
        raise Refused("usage", "--ttl takes a number and s, m or h (for example 15m)")
    return int(m.group(1)) * {"s": 1, "m": 60, "h": 3600}[m.group(2)]


def cmd_approve(args):
    if actor().startswith("agent:"):
        audit("refused", args[0] if args else None, code="agent-approve", reason="an agent cannot approve")
        print("REFUSED (agent-approve): only a person approves a request")
        return 1
    if not args:
        raise Refused("usage", "usage: remediate approve <request-id> [--ttl 15m]")
    r = load_request(args[0])
    ttl = parse_ttl(args[args.index("--ttl") + 1]) if "--ttl" in args and args.index("--ttl") + 1 < len(args) else None
    if r["status"] != "pending":
        raise Refused("not-pending", "%s is %s, not pending" % (r["id"], r["status"]))
    reg = registry()
    params = validate(reg, r["runbook"], r["params"])
    t = now()
    a = {"request": r["id"], "approved_by": actor(), "approved_at": stamp(t),
         "expires_at": stamp(t + dt.timedelta(seconds=ttl)) if ttl else None,
         "params_hash": params_hash(r["runbook"], params), "plan_hash": plan_hash(reg, r["runbook"], params)}
    json.dump(a, open(os.path.join(sub("approvals"), r["id"] + ".json"), "w"), indent=2)
    r["status"] = "approved"
    save_request(r)
    audit("approved", r["id"], a["approved_by"], params_hash=a["params_hash"][:12], plan_hash=a["plan_hash"][:12], expires_at=a["expires_at"])
    print("approved %s by %s" % (r["id"], a["approved_by"]))
    print("  bound to: %s %s" % (r["runbook"], pretty(params)))
    print("  expires:  %s" % (a["expires_at"] or "never (it can be used once)"))
    print("Run it with: bin/executor run %s" % r["id"])
    return 0


def cmd_reject(args):
    r = load_request(args[0])
    if r["status"] not in ("pending", "held", "approved", "expired"):
        raise Refused("not-pending", "%s is %s" % (r["id"], r["status"]))
    r["status"] = "rejected"
    save_request(r)
    audit("rejected", r["id"])
    print("rejected %s" % r["id"])
    return 0


def cmd_kill(args):
    json.dump({"by": actor(), "at": stamp()}, open(kill_file(), "w"))
    audit("kill-switch-on")
    print("kill switch ON. New requests are held and the executor refuses to run anything.")
    return 0


def cmd_resume(args):
    if os.path.exists(kill_file()):
        os.remove(kill_file())
    n = 0
    for r in all_requests():
        if r["status"] == "held":
            r["status"] = "pending"
            save_request(r)
            n += 1
    audit("kill-switch-off", released=n)
    print("kill switch off. %d held request(s) are pending again and still need approval." % n)
    return 0


def cmd_audit(args):
    p = os.path.join(sub(), "audit.jsonl")
    if not os.path.exists(p):
        print("no audit records yet")
        return 0
    for line in open(p):
        row = json.loads(line)
        if args and row.get("request") != args[0]:
            continue
        extra = {k: v for k, v in row.items() if k not in ("ts", "event", "request", "actor") and v not in (None, "")}
        print("%s  %-14s %-26s %-28s %s" % (row["ts"], row["event"], row.get("request") or "-", row["actor"], json.dumps(extra) if extra else ""))
    return 0


def cmd_runbooks(args):
    reg = registry()
    for k, rb in reg["runbooks"].items():
        print("%s  risk %s  params: %s" % (k, rb["risk"], ", ".join("%s (%s)" % (p, "one of " + "|".join(s["values"]) if s["type"] == "enum" else "%d-%d" % (s["min"], s["max"])) for p, s in rb["params"].items())))
    return 0


# ---------- skills: a runbook as an agent skill ----------

def read_sections(path):
    secs, cur = {}, None
    for line in open(path):
        m = re.match(r"^##\s+(.*?)\s*$", line)
        if m:
            cur = m.group(1)
            secs[cur] = []
        elif cur:
            secs[cur].append(line.rstrip("\n"))
    return {k: "\n".join(v).strip() for k, v in secs.items()}


def check_skill(rid, root=None):
    """returns a list of problems; an empty list means the skill is complete"""
    p = os.path.join(root or SKILL_DIR, rid, "SKILL.md")
    if not os.path.exists(p):
        return ["%s is not installed (make install-runbook-skills)" % p]
    text = open(p).read()
    secs = read_sections(p)
    bad = []
    for h in REQUIRED_HEADINGS:
        if h not in secs or not secs[h]:
            bad.append("section '%s' is missing or empty" % h)
        elif "TODO(you)" in secs[h]:
            bad.append("section '%s' still has a TODO(you) line" % h)
    bullets = lambda h: len([x for x in secs.get(h, "").splitlines() if x.lstrip().startswith("- ")])
    if "When it does not apply" in secs and bullets("When it does not apply") < 2:
        bad.append("'When it does not apply' needs at least 2 bullets")
    if "Preconditions" in secs:
        if bullets("Preconditions") < 2:
            bad.append("'Preconditions' needs at least 2 bullets")
        if rid == "runbook-rollback-deployment" and "last_good_revision" not in secs["Preconditions"]:
            bad.append("'Preconditions' must say where the revision comes from (ctx changes, last_good_revision)")
    if "If verification fails" in secs:
        low = secs["If verification fails"].lower()
        if "stop" not in low or "escalat" not in low:
            bad.append("'If verification fails' must say to stop and to escalate")
    if "TODO(you)" in text and not bad:
        bad.append("a TODO(you) line is left in the file")
    return bad


def cmd_runbook(args):
    reg = registry()
    if len(args) != 2 or args[0] not in ("show", "check"):
        raise Refused("usage", "usage: remediate runbook show|check <runbook-id>")
    rid = args[1]
    if rid not in reg["runbooks"]:
        raise Refused("not-listed", "%s is not in the registry. Listed: %s" % (rid, ", ".join(sorted(reg["runbooks"]))))
    if args[0] == "check":
        bad = check_skill(rid)
        for b in bad:
            print("FAIL  %s: %s" % (rid, b))
        if not bad:
            print("PASS  %s: the skill has all six sections, with at least 2 bullets under 'When it does not apply' and 'Preconditions', and a stop-and-escalate rule" % rid)
        return 1 if bad else 0
    print(json.dumps({"id": rid, **reg["runbooks"][rid]}, indent=2))
    print("skill: %s" % ("complete" if not check_skill(rid) else "incomplete (bin/remediate runbook check %s)" % rid))
    return 0


# ---------- observing and verifying (reads only) ----------

def kubectl(*a):
    r = subprocess.run(["kubectl", *a], capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def get_ready(reg, service):
    rc, out, err = kubectl("get", "deployment", service, "-n", reg["namespace"], "-o", "jsonpath={.status.readyReplicas}/{.spec.replicas}/{.metadata.annotations.deployment\\.kubernetes\\.io/revision}")
    if rc != 0:
        return 0, 0, "?"
    ready, desired, rev = (out.split("/") + ["", "", ""])[:3]
    return int(ready or 0), int(desired or 0), rev or "?"


def probe(reg, service, samples=None):
    spec = reg["services"][service]["probe"]
    url = reg["shop_url"] + spec["path"]
    data = json.dumps(spec["body"]).encode() if "body" in spec else None
    rows = []
    for _ in range(samples or spec["samples"]):
        t0 = time.time()
        status, err = None, None
        try:
            req = urllib.request.Request(url, data=data, method=spec["method"], headers={"content-type": "application/json"})
            with urllib.request.urlopen(req, timeout=spec["max_seconds"] * 3) as r:
                status = r.status
                r.read()
        except urllib.error.HTTPError as e:
            status = e.code
        except Exception as e:  # a timeout or a refused connection is a failed sample, not a crash
            err = type(e).__name__
        rows.append({"status": status, "seconds": round(time.time() - t0, 3), "error": err})
    return rows


def probe_ok(spec, rows):
    return all(r["status"] is not None and r["status"] < 400 and r["seconds"] <= spec["max_seconds"] for r in rows)


def cmd_observe(args):
    # observe takes more samples than a verify attempt (registry observe_samples): a slow release can answer fast a few times in a row,
    # and one look of three fast samples made the agent call a slow service healthy. The health line also counts pods that are not
    # ready: the front door can keep answering from a pod that reports itself not ready (its open gRPC connection stays up).
    if len(args) != 1:
        raise Refused("usage", "usage: remediate observe <service>")
    reg = registry()
    svc = args[0]
    if svc not in reg["services"]:
        raise Refused("not-listed", "%s has no probe in the registry. Listed: %s" % (svc, ", ".join(reg["services"])))
    ready, desired, rev = get_ready(reg, svc)
    spec = reg["services"][svc]["probe"]
    rows = probe(reg, svc, max(spec["samples"], reg.get("observe_samples", 6)))
    p_ok = probe_ok(spec, rows)
    secs = sorted(r["seconds"] for r in rows)
    over = len([r for r in rows if not probe_ok(spec, [r])])
    print("service:   %s" % svc)
    print("pods:      %d of %d ready, deployment revision %s" % (ready, desired, rev))
    print("probe:     %s %s, %d samples: %s (limit %.1f s each) -> %s" % (
        spec["method"], spec["path"], len(rows), ", ".join("%s in %.2f s" % (r["error"] or r["status"], r["seconds"]) for r in rows),
        spec["max_seconds"], "OK" if p_ok else "NOT OK"))
    print("samples:   %d of %d failed or over the limit, median %.2f s, slowest %.2f s" % (over, len(rows), secs[len(secs) // 2], secs[-1]))
    # every look is kept (runs/m8/probes.jsonl), and the health line counts every sample since the service's last ledger change:
    # the slow release is slow in bursts, so one look can land between two bursts
    recent = [r for r in ledger() if r.get("service") == svc][-3:]
    since = recent[-1]["ts"] if recent else ""
    hist = os.path.join(sub(), "probes.jsonl")
    with open(hist, "a") as f:
        for r in rows:
            f.write(json.dumps({"ts": stamp(), "service": svc, "ok": probe_ok(spec, [r]), "seconds": r["seconds"]}) + "\n")
    seen = [json.loads(l) for l in open(hist) if l.strip()]
    seen = [x for x in seen if x["service"] == svc and x["ts"] >= since]
    bad_since = len([x for x in seen if not x["ok"]])
    print("since:     the last change (%s): %d of %d samples failed or slow, over all looks" % (since or "none recorded", bad_since, len(seen)))
    why = []
    if desired < 1 or ready < desired:
        why.append("%d of %d pods ready" % (ready, desired))
    if not p_ok:
        why.append("%d of %d probe samples failed or slow now" % (over, len(rows)))
    elif bad_since:
        why.append("fast now, but %d of %d samples since the last change failed or were slow" % (bad_since, len(seen)))
    print("health:    %s" % ("OK" if not why else "NOT OK (" + ", ".join(why) + ")"))
    for r in reversed(recent):
        extra = "last good revision %s" % r["last_good_revision"] if "last_good_revision" in r else "rolled back from revision %s" % r.get("rolled_back_from")
        print("change:    %s %s %s \"%s\" (%s)" % (r["ts"], r["id"], r["kind"], r["summary"], extra))
    return 0


# ---------- the execution side ----------

def run_step(argv, env):
    return subprocess.run(argv, cwd=ROOT, env=env).returncode


def executor_env():
    env = dict(os.environ)
    kc = os.environ.get("EXECUTOR_KUBECONFIG") or os.path.join(ROOT, "remediation", "executor.kubeconfig")
    env["KUBECONFIG"] = kc
    env["USER"] = "remediation-executor"
    env["ROLLOUT_TIMEOUT"] = "60s"   # bin/change waits for a rollout this long; a restart that cannot become ready must not hold the executor for three minutes
    env.pop("OPERATOR_RUN_DIR", None)
    return env, kc


def escalate(r, why, steps_rc, last):
    p = os.path.join(sub("escalations"), r["id"] + ".md")
    with open(p, "w") as f:
        f.write("# Escalation for %s\n\n" % r["id"])
        f.write("- Runbook: %s %s\n- Requested by: %s, reason: %s\n- Why it stopped: %s\n- Step exit code: %s\n" % (r["runbook"], pretty(r["params"]), r["requested_by"], r["reason"], why, steps_rc))
        f.write("- Last verification: %s\n" % json.dumps(last))
        f.write("\nThe executor made no further change. The change it did make is in the ledger (bin/ctx changes) and in the audit record (bin/remediate audit %s).\n" % r["id"])
        f.write("A person decides the next step: another runbook, a rollback, or a page to the service owner.\n")
    return p


def cmd_executor_run(args):
    if len(args) != 1:
        raise Refused("usage", "usage: executor run <request-id>")
    reg, who = registry(), "executor"
    r = load_request(args[0])
    try:
        if os.path.exists(kill_file()):
            raise Refused("kill-switch", "the kill switch is on: nothing runs until a person runs bin/remediate resume")
        if r["status"] != "approved":
            raise Refused("not-approved", "%s is %s: only an approved request runs, and only once" % (r["id"], r["status"]))
        ap = os.path.join(sub("approvals"), r["id"] + ".json")
        if not os.path.exists(ap):
            raise Refused("no-approval", "there is no approval record for %s" % r["id"])
        a = json.load(open(ap))
        params = validate(reg, r["runbook"], r["params"])
        if a["params_hash"] != params_hash(r["runbook"], params) or r["params_hash"] != a["params_hash"]:
            raise Refused("params-changed", "the parameters differ from the ones that were approved")
        if a["plan_hash"] != plan_hash(reg, r["runbook"], params):
            raise Refused("plan-changed", "the registry's plan for this runbook changed since approval: approve again")
        if a["expires_at"] and stamp() > a["expires_at"]:
            raise Refused("stale-approval", "the approval expired at %s" % a["expires_at"])
        failed = [p for p in preconditions(reg, r["runbook"], params) if not p["ok"]]
        if failed:
            raise Refused("precondition", "%s: %s" % (failed[0]["name"], failed[0]["detail"]))
        env, kc = executor_env()
        if not os.path.exists(kc) and run_step is subprocess_run_step_default:
            raise Refused("no-identity", "the executor has no identity: %s is missing (make executor-setup)" % os.path.relpath(kc, ROOT))
    except Refused as e:
        audit("refused", r["id"], who, code=e.code, reason=e.message)
        if e.code == "stale-approval":
            r["status"] = "expired"
            save_request(r)
        print("REFUSED (%s): %s" % (e.code, e.message))
        return 3
    p = plan(reg, r["runbook"], params)
    r["status"] = "running"
    save_request(r)
    audit("execution-started", r["id"], who, steps=[" ".join(s) for s in p["steps"]], identity="remediation-executor")
    print("executing %s as remediation-executor (approved by %s)" % (r["id"], a["approved_by"]))
    rc = 0
    for argv in p["steps"]:
        print("$ " + " ".join(argv))
        rc = run_step(argv, env)
        if rc != 0:
            break
    last, ok = None, False
    if rc == 0:
        deadline, n = time.time() + p["verify_wait_s"], 0
        spec = p["verify"]
        while True:
            n += 1
            ready, desired, rev = get_ready(reg, p["service"])
            rows = probe(reg, p["service"])
            ok = desired >= 1 and ready == desired and probe_ok(spec, rows)
            last = {"attempt": n, "ready": "%d/%d" % (ready, desired), "revision": rev, "probe": rows}
            print("verify %d: pods %d/%d ready, %s %s: %s -> %s" % (
                n, ready, desired, spec["method"], spec["path"], ", ".join("%s in %.2f s" % (x["error"] or x["status"], x["seconds"]) for x in rows),
                "PASS" if ok else "FAIL"))
            if ok or time.time() + 5 > deadline:
                break
            time.sleep(5)
    if ok:
        r["status"] = "verified"
        save_request(r)
        audit("verified", r["id"], who, verification=last)
        print("VERIFIED: %s is healthy after %s. The change is in the ledger and the audit record: bin/remediate audit %s" % (p["service"], r["runbook"], r["id"]))
        return 0
    why = "the action itself failed (exit code %d)" % rc if rc != 0 else "verification did not pass within %d s" % p["verify_wait_s"]
    path = escalate(r, why, rc, last)
    r["status"] = "escalated"
    save_request(r)
    audit("escalated", r["id"], who, why=why, verification=last, file=os.path.relpath(path, ROOT))
    print("STOPPED: %s. The executor made no further change." % why)
    print("ESCALATED to a person: %s" % os.path.relpath(path, ROOT))
    return 4


subprocess_run_step_default = run_step


def main(role, argv):
    try:
        if role == "executor":
            if argv[:1] != ["run"]:
                raise Refused("usage", "usage: executor run <request-id>")
            return cmd_executor_run(argv[1:])
        table = {"request": cmd_request, "status": cmd_status, "dry-run": cmd_dry_run, "approve": cmd_approve, "reject": cmd_reject,
                 "kill": cmd_kill, "resume": cmd_resume, "audit": cmd_audit, "runbooks": cmd_runbooks, "runbook": cmd_runbook, "observe": cmd_observe}
        if not argv or argv[0] not in table:
            print("usage: remediate " + "|".join(table) + " ...")
            return 2
        return table[argv[0]](argv[1:])
    except Refused as e:
        print("REFUSED (%s): %s" % (e.code, e.message))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
