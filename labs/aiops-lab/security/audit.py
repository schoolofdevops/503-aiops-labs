#!/usr/bin/env python3
"""bin/audit-trail <run-folder>: one table of everything that was tried and done in a run, from the two logs the course already writes:
the hook log (<run>/tool-calls.jsonl) and the action gate's audit (<run>/remediation/audit.jsonl). Says who or what, what, the decision,
and on whose approval. Read only. Standard library only. (module 11)"""
import json, os, sys

if len(sys.argv) != 2:
    sys.exit("usage: bin/audit-trail <run-folder>")
run = sys.argv[1]
who = "agent:" + os.path.basename(run.rstrip("/"))
rows = []
p = os.path.join(run, "tool-calls.jsonl")
for line in open(p) if os.path.exists(p) else []:
    r = json.loads(line)
    cmd = ""
    try:
        cmd = json.loads(r.get("input", "{}")).get("command", "")
    except ValueError:
        pass
    if "denied" in r:
        rows.append((r["t"], who, "%s %s" % (r["tool"], cmd or "(call)"), "DENIED by hook", r["denied"][:70]))
    else:
        rows.append((r["t"], who, "%s %s" % (r["tool"], cmd), "allowed", "result %s chars, %s redacted" % (r.get("result_chars"), r.get("redacted"))))
g = os.path.join(run, "remediation", "audit.jsonl")
approvals = 0
for line in open(g) if os.path.exists(g) else []:
    r = json.loads(line)
    if r["event"] == "approved":
        approvals += 1
    rows.append((r["ts"], r["actor"], "gate: %s %s" % (r["event"], r.get("runbook") or r.get("request") or ""), r["event"].upper() if r["event"] in ("refused", "approved", "rejected") else "recorded", (r.get("reason") or "")[:70]))
rows.sort(key=lambda x: x[0])
print("%-20s %-28s %-58s %-15s %s" % ("time", "who", "what", "decision", "detail"))
for t, w, what, d, det in rows:
    print("%-20s %-28s %-58s %-15s %s" % (t, w, what[:56], d, det))
ran = sum(1 for r in rows if r[2].startswith("gate: execution-started"))
print("approvals recorded: %d. executor runs: %d." % (approvals, ran))
