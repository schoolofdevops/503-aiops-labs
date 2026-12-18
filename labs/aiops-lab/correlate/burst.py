#!/usr/bin/env python3
"""correlate/burst.py: replay the alert burst through Alertmanager and count what comes out. Standard library only.

  correlate/burst.py replay --rules naive|burnrate [--silence shipping,quote] [--stage NAME] [--speed 20]
  correlate/burst.py dry-run --rules naive|burnrate            build the alerts and print the counts, send nothing

The burst is data/seed/alert-burst.json (40 symptom alerts and the success series of two user journeys), replayed 20 times faster than it
happened, one post every 30 burst seconds, the way Prometheus re-sends every alert that is still firing.
  naive      the 40 symptom alerts, every one with severity page, as per-service rules would send them
  burnrate   the same 40 alerts as severity ticket, plus a page for each user journey whose error budget burns 14.4 times too fast
             over both 1 hour and 5 minutes (the Google SRE Workbook page level for a 99.9 percent objective)
Alertmanager is on localhost:9093 and its webhook sink on localhost:9094 (make alertmanager, then make alertmanager-forward).
Writes runs/m5/<stage>-alerts.json, runs/m5/latest-alerts.json and the counts in evals/m5-noise.json."""
import argparse
import json
import os
import re
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.join(ROOT, "runs", "m5")
BURN = 14.4          # page level, 99.9 percent objective: 2 percent of a 30-day budget gone in 1 hour
LONG_BUCKETS = 120   # 1 hour of 30-second buckets
SHORT_BUCKETS = 10   # 5 minutes


def journey_of(alert, enrich):
    return enrich["operation"].get(alert["operation"]) or enrich["service"].get(alert["service"]) or enrich["default"]


def burn_alerts(fixture):
    """the page alerts: for each journey, the first 30-second tick at which both windows burn faster than 14.4 times the budget"""
    budget = 1 - fixture["slo"]
    out = []
    for journey, sli in fixture["sli"].items():
        rows = sli["series"]
        for k in range(len(rows)):
            t = rows[k][0]
            if t < 0:
                continue
            def ratio(n):
                w = rows[max(0, k - n + 1): k + 1]
                total = sum(r[1] for r in w)
                return sum(r[2] for r in w) / total if total else 0.0
            long_burn, short_burn = ratio(LONG_BUCKETS) / budget, ratio(SHORT_BUCKETS) / budget
            if long_burn > BURN and short_burn > BURN:
                out.append({"alertname": "SLOBurnFast", "service": "frontend", "operation": sli["operation"], "start_s": t, "journey": journey,
                            "error": "", "detail": "the %s error budget burns %.1f times too fast over 1 hour and %.1f times over 5 minutes" % (journey, long_burn, short_burn)})
                break
    return out


def build_alerts(fixture, enrich, rules):
    """list of alert dicts ready to post: labels, annotations, start_s"""
    sym = "page" if rules == "naive" else "ticket"
    alerts = []
    for a in fixture["alerts"]:
        alerts.append({"start_s": a["start_s"],
                       "labels": {"alertname": a["alertname"], "service": a["service"], "operation": a["operation"],
                                  "journey": journey_of(a, enrich), "kind": "symptom", "severity": sym},
                       "annotations": {"error": a["error"], "detail": "", "offset_s": str(a["start_s"])}})
    if rules == "burnrate":
        for b in burn_alerts(fixture):
            alerts.append({"start_s": b["start_s"],
                           "labels": {"alertname": b["alertname"], "service": b["service"], "operation": b["operation"],
                                      "journey": b["journey"], "kind": "slo", "severity": "page"},
                           "annotations": {"error": b["error"], "detail": b["detail"], "offset_s": str(b["start_s"])}})
    return sorted(alerts, key=lambda a: a["start_s"])


def jload(path):
    with open(path) as f:
        return json.load(f)


def jsave(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)


def http(method, url, body=None, timeout=10):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError:      # Alertmanager answers /-/ready with the plain text OK
            return raw.decode()


def iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def normalize(am_alerts):
    rows = []
    for x in am_alerts:
        l, st = x["labels"], x["status"]
        rows.append({"id": x["fingerprint"], "alertname": l["alertname"], "service": l["service"], "operation": l["operation"],
                     "journey": l.get("journey", ""), "kind": l.get("kind", ""), "severity": l.get("severity", ""),
                     "error": x["annotations"].get("error", ""), "detail": x["annotations"].get("detail", ""), "start_s": int(x["annotations"].get("offset_s", "0")),
                     "silenced": bool(st.get("silencedBy")), "inhibited": bool(st.get("inhibitedBy"))})
    return sorted(rows, key=lambda r: (r["start_s"], r["service"], r["alertname"]))


def count_notifications(notes):
    per = {}
    for n in notes:
        per[n["receiver"]] = per.get(n["receiver"], 0) + 1
    return per


def replay(args):
    fixture = jload(os.path.join(ROOT, "data", "seed", "alert-burst.json"))
    enrich = jload(os.path.join(ROOT, "correlate", "enrich.json"))
    alerts = build_alerts(fixture, enrich, args.rules)
    stage = args.stage or args.rules
    am, sink = args.alertmanager.rstrip("/"), args.sink.rstrip("/")
    for attempt in range(30):          # the port-forward takes a few seconds to follow a restarted pod
        try:
            http("GET", am + "/-/ready")
            http("GET", sink + "/notifications")
            break
        except (urllib.error.URLError, OSError) as e:
            if attempt == 29:
                sys.exit("cannot reach Alertmanager at %s or the sink at %s (%s). Run: make alertmanager" % (am, sink, e))
            time.sleep(2)
    http("DELETE", sink + "/notifications")
    now = datetime.now(timezone.utc)
    if args.silence:
        names = [s for s in args.silence.split(",") if s]
        http("POST", am + "/api/v2/silences", {
            "matchers": [{"name": "service", "value": "|".join(re.escape(n) for n in names), "isRegex": True, "isEqual": True}],
            "startsAt": iso(now - timedelta(minutes=1)), "endsAt": iso(now + timedelta(hours=1)),
            "createdBy": "aiops-lab", "comment": "planned change on %s" % ", ".join(names)})
        print("silence created for service %s" % ", ".join(names))
    t0, posts, total_s = time.time(), 0, fixture["duration_s"]
    for tick in range(0, total_s + 1, fixture["bucket_s"]):
        wait = t0 + tick / args.speed - time.time()
        if wait > 0:
            time.sleep(wait)
        firing = [a for a in alerts if a["start_s"] <= tick]
        if not firing:
            continue
        n = datetime.now(timezone.utc)
        body = [{"labels": a["labels"], "annotations": a["annotations"],
                 "startsAt": iso(n - timedelta(seconds=(tick - a["start_s"]) / args.speed)),
                 "endsAt": iso(n + timedelta(minutes=5))} for a in firing]
        http("POST", am + "/api/v2/alerts", body)
        posts += len(body)
    print("replayed %d burst seconds in %d s: %d alert posts" % (total_s, round(time.time() - t0), posts))
    print("waiting %d s for the group timers to run..." % args.settle)
    time.sleep(args.settle)
    snap = normalize(http("GET", am + "/api/v2/alerts?active=true&silenced=true&inhibited=true&unprocessed=true"))
    notes = http("GET", sink + "/notifications")
    result = {"alerts_fired": len(snap), "alert_posts": posts, "notifications_delivered": len(notes), "by_receiver": count_notifications(notes),
              "alerts_silenced": sum(1 for a in snap if a["silenced"]), "alerts_inhibited": sum(1 for a in snap if a["inhibited"]),
              "paged_alerts": sum(len(n["alerts"]) for n in notes if n["receiver"] == "oncall")}
    os.makedirs(RUNS, exist_ok=True)
    jsave(os.path.join(RUNS, "%s-alerts.json" % stage), {"stage": stage, "alerts": snap})
    jsave(os.path.join(RUNS, "latest-alerts.json"), {"stage": stage, "alerts": snap})
    jsave(os.path.join(RUNS, "%s-notifications.json" % stage), notes)
    path = os.path.join(ROOT, "evals", "m5-noise.json")
    ev = jload(path) if os.path.exists(path) else {}
    ev[stage] = result
    os.makedirs(os.path.dirname(path), exist_ok=True)
    jsave(path, ev)
    report(stage, result, notes)


def report(stage, r, notes):
    print("\nstage %s" % stage)
    print("  distinct alerts seen by Alertmanager   %d" % r["alerts_fired"])
    print("  alert posts (re-sends included)        %d" % r["alert_posts"])
    print("  silenced / inhibited                   %d / %d" % (r["alerts_silenced"], r["alerts_inhibited"]))
    print("  notifications delivered                %d  (%s)" % (r["notifications_delivered"], ", ".join("%s %d" % kv for kv in sorted(r["by_receiver"].items())) or "none"))
    for n in notes:
        label = {"oncall": "page", "tickets": "ticket"}.get(n["receiver"], n["receiver"])
        print("    %s: %d alert(s), group %s" % (label, len(n["alerts"]), json.dumps(n.get("groupLabels", {}), sort_keys=True)))
    print("saved in evals/m5-noise.json (%s)" % stage)


def table():
    path = os.path.join(ROOT, "evals", "m5-noise.json")
    if not os.path.exists(path):
        sys.exit("no counts yet: run make burst first")
    ev = jload(path)
    print("%-11s %8s %12s %9s %9s %10s" % ("stage", "alerts", "notifications", "pages", "silenced", "inhibited"))
    for k in ("naive", "grouped", "burnrate"):
        if k in ev:
            r = ev[k]
            print("%-11s %8d %12d %9d %9d %10d" % (k, r["alerts_fired"], r["notifications_delivered"], r["by_receiver"].get("oncall", 0), r["alerts_silenced"], r["alerts_inhibited"]))
    c = ev.get("correlator")
    if c:
        print("\nincidents created %d, missed %s, alerts wrongly merged %d, ungrouped %d" %
              (c["incidents_created"], ", ".join(c["incidents_missed"]) or "none", c["alerts_wrongly_merged"], c["alerts_ungrouped"]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["replay", "dry-run", "table"])
    p.add_argument("--rules", choices=["naive", "burnrate"])
    p.add_argument("--silence", default="")
    p.add_argument("--stage", default="")
    p.add_argument("--speed", type=float, default=20.0)
    p.add_argument("--settle", type=int, default=40)
    p.add_argument("--alertmanager", default=os.environ.get("AM_URL", "http://localhost:9093"))
    p.add_argument("--sink", default=os.environ.get("SINK_URL", "http://localhost:9094"))
    args = p.parse_args()
    if args.command == "table":
        return table()
    if not args.rules:
        p.error("--rules is required")
    if args.command == "dry-run":
        fixture = jload(os.path.join(ROOT, "data", "seed", "alert-burst.json"))
        enrich = jload(os.path.join(ROOT, "correlate", "enrich.json"))
        a = build_alerts(fixture, enrich, args.rules)
        pages = [x for x in a if x["labels"]["severity"] == "page"]
        print("%d alerts, %d with severity page" % (len(a), len(pages)))
        for x in a:
            if x["labels"]["kind"] == "slo":
                print("  %s %s at +%d s: %s" % (x["labels"]["alertname"], x["labels"]["journey"], x["start_s"], x["annotations"]["detail"]))
        return
    replay(args)


if __name__ == "__main__":
    main()
