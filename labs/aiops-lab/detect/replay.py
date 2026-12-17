#!/usr/bin/env python3
"""detect/replay.py: record a window of one latency series from the live shop, then replay it through the short baseline
(optional section of module 4). Standard library only; needs the Grafana port-forward (make grafana).

  detect/replay.py record <name> [--minutes 10]    save the p95 latency of one service, one point every 15 s, in data/replay/<name>.json
  detect/replay.py replay <name> [--fault-flag intlShippingSlowdown]
                                                   learn normal from the points BEFORE the time runs/faults.log says the flag was tripped,
                                                   then flag the points after it; saves evals/m4-replay.json

A recording can be replayed as often as you like, at any sensitivity, with no cluster. The p95 comes from Tempo's span metrics:
histogram_quantile(0.95, ... traces_spanmetrics_latency_bucket ...), the server spans of the service, in milliseconds."""
import argparse
import base64
import json
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "detect", "detect.json")))["live"]
G = os.environ.get("GRAFANA_URL", "http://localhost:3000") + "/api/datasources/proxy/uid/prometheus/api/v1/query_range"
AUTH = base64.b64encode(os.environ.get("GRAFANA_AUTH", "admin:admin").encode()).decode()
SERVICE = os.environ.get("REPLAY_SERVICE", "shipping")


def record(a):
    end = int(time.time())
    start = end - 60 * a.minutes
    q = 'histogram_quantile(0.95, sum by (le) (rate(traces_spanmetrics_latency_bucket{service="%s",span_kind="SPAN_KIND_SERVER"}[2m])))' % SERVICE
    req = urllib.request.Request(G + "?" + urllib.parse.urlencode({"query": q, "start": start, "end": end, "step": 15}), headers={"Authorization": "Basic " + AUTH})
    res = json.load(urllib.request.urlopen(req, timeout=60))["data"]["result"]
    if not res:
        sys.exit("no latency points for %s in the last %d minutes: place some orders first (make orders N=20)" % (SERVICE, a.minutes))
    pts = [[int(t), round(float(v) * 1000, 2)] for t, v in res[0]["values"] if v != "NaN"]
    os.makedirs(os.path.join(ROOT, "data", "replay"), exist_ok=True)
    path = os.path.join(ROOT, "data", "replay", a.name + ".json")
    json.dump({"service": SERVICE, "unit": "ms", "step_s": 15, "points": pts}, open(path, "w"))
    print("recorded %d points of %s p95 latency in data/replay/%s.json (%s to %s)" % (len(pts), SERVICE, a.name,
          datetime.fromtimestamp(pts[0][0], timezone.utc).strftime("%H:%M:%SZ"), datetime.fromtimestamp(pts[-1][0], timezone.utc).strftime("%H:%M:%SZ")))


def fault_time(flag):
    path = os.path.join(ROOT, "runs", "faults.log")
    t = None
    if os.path.exists(path):
        for line in open(path):
            p = line.split()
            if len(p) >= 4 and p[1] == "fault" and p[2] == flag and p[3] not in ("off",):
                t = int(datetime.strptime(p[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    return t


def replay(a):
    rec = json.load(open(os.path.join(ROOT, "data", "replay", a.name + ".json")))
    pts = rec["points"]
    t0 = fault_time(a.fault_flag)
    if t0 is None:
        sys.exit("runs/faults.log has no line for %s: trip it with bin/fault %s 5sec first" % (a.fault_flag, a.fault_flag))
    before = [v for t, v in pts if t < t0]
    after = [(t, v) for t, v in pts if t >= t0]
    if len(before) < 4 or not after:
        sys.exit("need at least 4 points before and 1 after the fault time: record a longer window that starts before you trip the flag")
    med = statistics.median(before)
    mad = statistics.median([abs(v - med) for v in before])
    scale = max(1.4826 * mad, CFG["floor_pct"] * med)
    flagged = [(t, v) for t, v in after if (v - med) / scale >= CFG["z_threshold"]]
    first = flagged[0][0] - t0 if flagged else None
    print("normal before the fault: %.1f ms (spread %.1f ms, %d points). Flag trips at z >= %.1f" % (med, scale, len(before), CFG["z_threshold"]))
    print("%d of %d points after the fault are flagged; first flagged %s after the flag was tripped" % (len(flagged), len(after), "%d s" % first if first is not None else "never"))
    os.makedirs(os.path.join(ROOT, "evals"), exist_ok=True)
    json.dump({"service": rec["service"], "flag": a.fault_flag, "normal_ms": round(med, 1), "scale_ms": round(scale, 1), "points_after": len(after), "flagged_points": len(flagged),
               "first_flagged_after_s": first}, open(os.path.join(ROOT, "evals", "m4-replay.json"), "w"), indent=2)
    print("saved in evals/m4-replay.json")


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
r = sub.add_parser("record"); r.add_argument("name"); r.add_argument("--minutes", type=int, default=10)
p = sub.add_parser("replay"); p.add_argument("name"); p.add_argument("--fault-flag", default="intlShippingSlowdown")
a = ap.parse_args()
{"record": record, "replay": replay}[a.cmd](a)
