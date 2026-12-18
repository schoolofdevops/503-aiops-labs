#!/usr/bin/env python3
"""scoreboard/report.py (module 12): the incident view and the ROI page, generated from the files the capstone left behind.

  bin/report record [--job job-001]   read the receiver's job log, the change ledger, the gate's audit log and the ITSM file, and write
                                      evals/m12-capstone.json: the one record every figure comes from
  bin/report roi [options]            the ROI page: the module 1 manual baseline against the capstone. Writes reports/roi.html, prints the figures
  bin/report incident                 the incident view for the capstone: one static page for someone who never opened the agent session

Options of roi (each is an ASSUMPTION of yours, printed on the page): --rate USD per engineer hour (60), --approval-minutes the person spent reviewing and
approving (3), --platform-usd the platform's share per incident (0). Standard library only; the figures come from scoreboard/roi.sql run by duckdb."""
import glob
import html
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

RECORD = os.path.join(ROOT, "evals", "m12-capstone.json")
REPORTS = os.path.join(ROOT, "reports")


def jl(p):
    return [json.loads(l) for l in open(p) if l.strip()] if os.path.exists(p) else []


def js(p, default=None):
    return json.load(open(p)) if os.path.exists(p) else default


def t(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def mmss(sec):
    if sec is None:
        return "not recorded"
    return "%d min %02d s" % (sec // 60, sec % 60)


# ---------------------------------------------------------------- record
def build_record(job_id=None, root=ROOT):
    jobs = jl(os.path.join(root, "runs", "m10", "jobs.jsonl"))
    fin = [j for j in jobs if j["event"] == "finished" and (job_id is None or j["job"] == job_id)]
    if not fin:
        sys.exit("FAIL  no finished job in runs/m10/jobs.jsonl: the capstone alert has not produced a run yet (bin/headless jobs)")
    f = fin[-1]
    q = next(j for j in jobs if j["job"] == f["job"] and j["event"] == "queued")
    svc = f.get("service") or q.get("service")
    ledger = [c for c in jl(os.path.join(root, "context", "changes.jsonl")) if c["service"] == svc and c["kind"] == "deploy" and c["ts"] <= q["at"]]
    deploy = sorted(ledger, key=lambda c: c["ts"])[-1] if ledger else None
    audit = jl(os.path.join(os.environ.get("REMEDIATION_STATE") or os.path.join(root, "runs", "m8"), "audit.jsonl"))
    after = [a for a in audit if a["ts"] >= f["at"]]
    approved = next((a for a in after if a["event"] == "approved"), None)
    verified = next((a for a in after if a["event"] == "verified"), None)
    run = f.get("run")
    ans = js(os.path.join(root, run, "answer.json"), {}) if run else {}
    itsm = js(os.path.join(root, "runs", "m9", "itsm.json"), {"tables": {}})["tables"]
    inc = [i for i in itsm.get("incident", []) if str(i.get("sys_created_by", "")).startswith("agent:m")]
    chg = [c for c in itsm.get("change_request", []) if inc and c.get("incident") in (inc[-1]["number"], inc[-1].get("sys_id"))]
    rec = {"schema": "capstone-record/v1", "job": f["job"], "service": svc, "alertname": q.get("alertname"),
           "job_state": f.get("state"), "run": run,
           "fault_start": deploy["ts"] if deploy else None, "change": deploy["id"] if deploy else None,
           "detected": q["at"], "diagnosed": f["at"], "approved": approved["ts"] if approved else None,
           "approved_by": approved["actor"] if approved else None, "restored": verified["ts"] if verified else None,
           "agent": {"cost_usd": ans.get("cost_usd"), "duration_s": ans.get("duration_s"), "turns": ans.get("turns"), "tokens": ans.get("tokens"),
                     "verdict": ans.get("verdict"), "summary": ans.get("summary"), "root_cause": ans.get("root_cause"), "claims": ans.get("claims", []),
                     "handover": ans.get("handover"), "postmortem": ans.get("postmortem")},
           "itsm": {"incident": inc[-1]["number"] if inc else None, "incident_journal": inc[-1].get("journal", []) if inc else [],
                    "change": chg[-1]["number"] if chg else None, "change_state": chg[-1].get("state") if chg else None,
                    "approval": chg[-1].get("approval") if chg else None}}
    return rec


def cmd_record(a):
    job = a[a.index("--job") + 1] if "--job" in a else None
    rec = build_record(job)
    os.makedirs(os.path.dirname(RECORD), exist_ok=True)
    json.dump(rec, open(RECORD, "w"), indent=2)
    for k in ("job", "service", "fault_start", "detected", "diagnosed", "approved", "restored"):
        print("%-12s %s" % (k, rec[k] or "not recorded"))
    print("%-12s %s   cost $%s" % ("run", rec["run"], rec["agent"]["cost_usd"]))
    print("%-12s %s %s" % ("ITSM", rec["itsm"]["incident"], rec["itsm"]["change"]))
    print("saved %s" % os.path.relpath(RECORD, ROOT))


# ---------------------------------------------------------------- roi
def opt(a, name, default):
    return float(a[a.index(name) + 1]) if name in a else default


def baseline():
    b = js(os.path.join(ROOT, "evals", "baseline.json"))
    src = "evals/baseline.json (yours)"
    if b is None:
        b, src = js(os.path.join(ROOT, "runs", "recorded", "m1-baseline.json")), "runs/recorded/m1-baseline.json (supplied, recorded)"
    return b, src


def figures(b, rec, rate, approval_min, platform, sb):
    """the two tables and the SQL; returns {name: rows}"""
    tl = [{"side": "manual", "fault_start": b["fault_start"], "detected": b["detected"], "diagnosed": b["diagnosed"], "restored": b["restored"]},
          {"side": "agent", "fault_start": rec["fault_start"], "detected": rec["detected"], "diagnosed": rec["diagnosed"], "restored": rec["restored"]}]
    m = float(b["active_human_minutes"])
    costs = [{"side": "manual", "item": "engineer time", "per": "incident", "usd": round(m / 60 * rate, 4), "minutes": m},
             {"side": "agent", "item": "agent run (measured)", "per": "incident", "usd": float(rec["agent"]["cost_usd"] or 0), "minutes": 0.0},
             {"side": "agent", "item": "review and approval (assumed)", "per": "incident", "usd": round(approval_min / 60 * rate, 4), "minutes": approval_min},
             {"side": "agent", "item": "platform share (assumed)", "per": "incident", "usd": platform, "minutes": 0.0}]
    if sb:
        costs.append({"side": "agent", "item": "scoreboard run before a release (measured)", "per": "release", "usd": float(sb["totals"]["cost_usd"]), "minutes": 0.0})
    d = os.path.join(ROOT, "runs", "m12")
    os.makedirs(d, exist_ok=True)
    json.dump(tl, open(os.path.join(d, "timeline.json"), "w"))
    json.dump(costs, open(os.path.join(d, "costs.json"), "w"))
    pre = ("CREATE TABLE timeline AS SELECT side, CAST(fault_start AS TIMESTAMP) AS fault_start, CAST(detected AS TIMESTAMP) AS detected, "
           "CAST(diagnosed AS TIMESTAMP) AS diagnosed, CAST(restored AS TIMESTAMP) AS restored FROM read_json_auto('runs/m12/timeline.json'); "
           "CREATE TABLE costs AS SELECT * FROM read_json_auto('runs/m12/costs.json')")
    out, name, buf = {}, None, []
    for line in open(os.path.join(HERE, "roi.sql")).read().splitlines() + ["-- name: _end"]:
        if line.startswith("-- name:"):
            if name:
                out[name] = run_sql(pre + "; " + "\n".join(l for l in buf if not l.startswith("--")).strip())
            name, buf = line.split(":", 1)[1].strip(), []
        elif name:
            buf.append(line)
    return out, costs


HERE = os.path.dirname(os.path.abspath(__file__))


def run_sql(script):
    r = subprocess.run(["duckdb", "-no-agent", ":memory:", "-json", "-c", script], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    return json.loads(r.stdout) if r.stdout.strip() else []


def cmd_roi(a):
    rec = js(RECORD)
    if rec is None:
        sys.exit("FAIL  no evals/m12-capstone.json: run bin/report record after the capstone")
    if not rec.get("restored"):
        sys.exit("FAIL  the capstone record has no restored time: the rollback was not verified yet (bin/remediate audit)")
    rate, appr, plat = opt(a, "--rate", 60.0), opt(a, "--approval-minutes", 3.0), opt(a, "--platform-usd", 0.0)
    b, src = baseline()
    sb = js(os.path.join(ROOT, "evals", "m12-scoreboard.json"))
    fig, costs = figures(b, rec, rate, appr, plat, sb)
    times = {r["side"]: r for r in fig["times"]}
    spend = {r["side"]: r["usd_per_incident"] for r in fig["spend"]}
    matched = b.get("fault") == rec.get("alertname") or (b.get("fault") or "").lower() in (rec.get("change") or "").lower()
    saved_min = float(b["active_human_minutes"]) - appr
    net = spend["manual"] - spend["agent"]
    lines = ["%-26s %-16s %-16s" % ("", "manual (module 1)", "agent (capstone)"),
             "%-26s %-16s %-16s" % ("time to detect (MTTA)", mmss(times["manual"]["detect_s"]), mmss(times["agent"]["detect_s"])),
             "%-26s %-16s %-16s" % ("time to diagnose", mmss(times["manual"]["diagnose_s"]), mmss(times["agent"]["diagnose_s"])),
             "%-26s %-16s %-16s" % ("time to restore (MTTR)", mmss(times["manual"]["total_s"]), mmss(times["agent"]["total_s"])),
             "%-26s %-16s %-16s" % ("people's minutes (toil)", "%g" % float(b["active_human_minutes"]), "%g" % appr),
             "%-26s %-16s %-16s" % ("cost per incident", "$%.2f" % spend["manual"], "$%.2f" % spend["agent"]),
             "same fault as the baseline: %s" % ("yes" if matched else "NO. The baseline is %s; the capstone is a bad release of %s. Read the figures as indicative." % (b.get("fault"), rec["service"]))]
    print("\n".join(lines))
    os.makedirs(REPORTS, exist_ok=True)
    page = render_roi(b, src, rec, times, spend, fig, costs, rate, appr, plat, matched, saved_min, net, sb)
    open(os.path.join(REPORTS, "roi.html"), "w").write(page)
    print("\nwrote reports/roi.html")


CSS = ("body{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a;background:#fff}"
       "table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border:1px solid #bbb;padding:.35rem .6rem;text-align:left}th{background:#f0f0f0}"
       ".warn{border-left:4px solid #b45309;background:#fff7ed;padding:.5rem .8rem}pre{background:#f5f5f5;padding:.8rem;overflow:auto;white-space:pre-wrap}"
       "@media (prefers-color-scheme:dark){body{color:#eee;background:#111}th{background:#222}pre{background:#1c1c1c}td,th{border-color:#555}.warn{background:#2a1c08}}")


def page(title, body):
    return "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>%s</title><style>%s</style></head><body>%s</body></html>" % (
        html.escape(title), CSS, body)


def render_roi(b, src, rec, times, spend, fig, costs, rate, appr, plat, matched, saved_min, net, sb):
    e = html.escape
    row = lambda *c: "<tr>" + "".join("<td>%s</td>" % e(str(x)) for x in c) + "</tr>"
    h = ["<h1>Return on the operations agent: one incident</h1>",
         "<p>Before: your manual run of module 1 (%s). After: the capstone incident, handled through the alert-triggered flow. Every figure is computed by <code>scoreboard/roi.sql</code> from the two timelines and the cost rows below.</p>" % e(src)]
    if not matched:
        h.append("<p class=\"warn\"><b>Not a matched pair.</b> The baseline fault is %s. The capstone fault is a bad release of %s. The times are comparable in kind, not in size. A matched pair needs the same fault, the same load and the same checks.</p>" % (e(str(b.get("fault"))), e(rec["service"])))
    h.append("<table><tr><th></th><th>Manual (module 1)</th><th>Agent (capstone)</th></tr>" +
             row("Time to detect (MTTA)", mmss(times["manual"]["detect_s"]), mmss(times["agent"]["detect_s"])) +
             row("Time to diagnose", mmss(times["manual"]["diagnose_s"]), mmss(times["agent"]["diagnose_s"])) +
             row("Time to restore (MTTR)", mmss(times["manual"]["total_s"]), mmss(times["agent"]["total_s"])) +
             row("People's minutes (toil)", "%g" % float(b["active_human_minutes"]), "%g" % appr) +
             row("Cost per incident", "$%.2f" % spend["manual"], "$%.2f" % spend["agent"]) + "</table>")
    h.append("<h2>Every cost counted</h2><table><tr><th>Side</th><th>Item</th><th>Per</th><th>USD</th><th>Minutes</th></tr>" +
             "".join(row(c["side"], c["item"], c["per"], "%.2f" % c["usd"], "%g" % c["minutes"]) for c in costs) + "</table>")
    h.append("<h2>Assumptions you can change</h2><ul><li>Engineer time costs $%g per hour.</li><li>Reviewing and approving the change took %g minutes. The agent's own working time is not counted as a person's time.</li><li>The platform share is $%g per incident.</li><li>Restore time for the agent side ends when the executor verified the service, so it includes the wait for a person to approve.</li></ul>" % (rate, appr, plat))
    h.append("<h2>What this page does not show</h2><p>One incident on one fault is a measurement, not a rate. Nothing here says how often incidents happen, and the manual run was done by someone who knew the fault was coming.</p>")
    return page("ROI of the operations agent", "".join(h))


# ---------------------------------------------------------------- incident view
def cmd_incident(a):
    rec = js(RECORD)
    if rec is None:
        sys.exit("FAIL  no evals/m12-capstone.json: run bin/report record after the capstone")
    e = html.escape
    ag = rec["agent"]
    ev = [("alert queued", rec["detected"]), ("agent run finished (incident and change request opened)", rec["diagnosed"]),
          ("change approved by %s" % (rec["approved_by"] or "nobody"), rec["approved"]), ("rollback verified by the executor", rec["restored"])]
    h = ["<h1>Incident view: %s, %s</h1>" % (e(rec["service"]), e(rec["alertname"] or ""))]
    h.append("<p><b>Records:</b> incident %s, change %s (approval: %s). <b>Agent run:</b> %s.</p>" % (e(str(rec["itsm"]["incident"])), e(str(rec["itsm"]["change"])), e(str(rec["itsm"]["approval"])), e(str(rec["run"]))))
    h.append("<h2>What happened</h2><p>%s</p>" % e(ag.get("summary") or "The agent gave no summary."))
    h.append("<h2>Timeline</h2><table><tr><th>When (UTC)</th><th>What</th></tr><tr><td>%s</td><td>release recorded in the change ledger: %s</td></tr>%s</table>" % (
        e(str(rec["fault_start"])), e(str(rec["change"])), "".join("<tr><td>%s</td><td>%s</td></tr>" % (e(str(w or "not recorded")), e(x)) for x, w in ev)))
    rc = ag.get("root_cause")
    h.append("<h2>Root cause</h2><p>%s</p>" % (e("%s, %s (%s)" % (rc.get("service"), rc.get("mechanism"), rc.get("change_id", "no change id"))) if rc else "Not established. %s" % e(ag.get("handover") or "")))
    h.append("<h2>Evidence</h2><table><tr><th>Claim</th><th>Reference</th><th>Quote from the record</th></tr>" +
             "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (e(c["text"]), e(c["evidence_id"]), e(c["quote"])) for c in ag.get("claims", [])) + "</table>")
    h.append("<h2>Who does what next</h2><p>%s</p>" % e(ag.get("handover") or "Nothing was handed over."))
    h.append("<h2>Ticket journal</h2><table><tr><th>Time</th><th>By</th><th>Entry</th></tr>%s</table>" % "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (e(j["ts"]), e(j["by"]), e(j["text"])) for j in rec["itsm"].get("incident_journal", [])))
    h.append("<h2>Postmortem draft</h2><pre>%s</pre>" % e(ag.get("postmortem") or "The run wrote no postmortem."))
    h.append("<h2>Cost of this run</h2><p>$%s, %s s, %s turns.</p>" % (e(str(ag.get("cost_usd"))), e(str(ag.get("duration_s"))), e(str(ag.get("turns")))))
    os.makedirs(REPORTS, exist_ok=True)
    open(os.path.join(REPORTS, "incident.html"), "w").write(page("Incident view", "".join(h)))
    print("wrote reports/incident.html (%d claims, %d journal entries)" % (len(ag.get("claims", [])), len(rec["itsm"].get("incident_journal", []))))


def main(a):
    if a[:1] == ["record"]:
        return cmd_record(a[1:])
    if a[:1] == ["roi"]:
        return cmd_roi(a[1:])
    if a[:1] == ["incident"]:
        return cmd_incident(a[1:])
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
