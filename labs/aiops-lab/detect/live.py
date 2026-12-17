#!/usr/bin/env python3
"""detect/live.py: a detector for the running shop. Standard library only, and it needs only kubectl and the metrics server.

  detect/live.py sample [--seconds 600]    read each watched service's pod memory every step_s seconds and keep it in data/live/samples.jsonl
  detect/live.py learn                     learn what is normal from the newest learn_minutes of samples: a median and a spread for each service
  detect/live.py watch [--wait 300] [--investigate] [--again]
                                           compare new samples with that baseline. When the last `consecutive` samples of a service are
                                           all z_threshold or more away (z = miss / spread), write a finding to runs/findings/ and, with
                                           --investigate, start an agent run from it (bin/investigate). --again looks at the same samples
                                           once more and writes a new finding even if one exists (use it after you change detect/detect.json)

Why this is not the seasonal baseline of the lab's first part: the live shop has minutes of history, not a week. So the baseline is
short. It learns from the minutes before you start a fault. The idea is the same (compare with what was normal), only the memory
is shorter, and it cannot know that Monday is busy.
The spread is 1.4826 x the median absolute deviation (MAD) of the learning samples, but never less than floor_pct of the median or
floor_mib MiB, whichever is larger, because a quiet pod can have a MAD of almost zero and then every small wobble looks enormous.
The metric is the memory of all pods of a service added together, as the metrics server reports it (the same numbers as kubectl top).
detect/detect.json holds the settings; set join_change_ledger to true to add the recorded change to a finding."""
import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
LIVE = os.path.join(ROOT, "data", "live")
SAMPLES = os.path.join(LIVE, "samples.jsonl")
BASELINE = os.path.join(LIVE, "baseline.json")
EMITTED = os.path.join(LIVE, "emitted.json")
FINDINGS = os.path.join(ROOT, "runs", "findings")
UNITS = {"Ki": 1 / 1024, "Mi": 1.0, "Gi": 1024.0, "K": 1e3 / 2**20, "M": 1e6 / 2**20, "G": 1e9 / 2**20}


def cfg():
    c = json.load(open(os.path.join(ROOT, "detect", "detect.json")))
    live = c["live"]
    live.setdefault("services", ["email", "product-catalog"])
    live["join_change_ledger"] = c.get("join_change_ledger", False)
    return live


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def parse_mem(s):
    s = str(s)
    for suffix, k in UNITS.items():
        if s.endswith(suffix) and s[: -len(suffix)].replace(".", "", 1).isdigit():
            return float(s[: -len(suffix)]) * k
    return float(s) / 2**20 if s.replace(".", "", 1).isdigit() else 0.0


def read_metrics(c):
    fixture = os.environ.get("LIVE_FIXTURE")
    if fixture:
        return json.load(open(fixture))
    r = subprocess.run(["kubectl", "get", "--raw", "/apis/metrics.k8s.io/v1beta1/namespaces/%s/pods" % c["namespace"]], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300] or "kubectl get --raw failed (is the metrics server running? kubectl top pod)")
    return json.loads(r.stdout)


def poll(c):
    """one record per watched service: {ts, service, mib (sum over pods), pods {name: mib}}, ts = newest metrics timestamp"""
    items = read_metrics(c).get("items", [])
    by = {}
    for it in items:
        meta = it["metadata"]
        svc = (meta.get("labels") or {}).get("app.kubernetes.io/component") or meta["name"].rsplit("-", 2)[0]
        if svc not in c["services"]:
            continue
        mib = sum(parse_mem(ct["usage"]["memory"]) for ct in it.get("containers", []))
        rec = by.setdefault(svc, {"ts": "", "service": svc, "mib": 0.0, "pods": {}})
        rec["pods"][meta["name"]] = round(mib, 2)
        rec["mib"] = round(rec["mib"] + mib, 2)
        rec["ts"] = max(rec["ts"], it["timestamp"])
    return list(by.values())


def load_samples():
    if not os.path.exists(SAMPLES):
        return []
    return [json.loads(line) for line in open(SAMPLES) if line.strip()]


def append_new(c):
    seen = {}
    for s in load_samples():
        seen[s["service"]] = max(seen.get(s["service"], ""), s["ts"])
    os.makedirs(LIVE, exist_ok=True)
    n = 0
    with open(SAMPLES, "a") as f:
        for rec in poll(c):
            if rec["ts"] > seen.get(rec["service"], ""):
                f.write(json.dumps(rec) + "\n")
                n += 1
    return n


def cmd_sample(a):
    c = cfg()
    end = time.time() + a.seconds
    total = 0
    while True:
        try:
            total += append_new(c)
        except Exception as e:  # keep sampling through a dropped call
            print("%s sample failed: %s" % (time.strftime("%H:%M:%S", time.gmtime()), e), flush=True)
        if time.time() >= end:
            break
        time.sleep(c["step_s"])
    print("sampling finished: %d new points in %s" % (total, os.path.relpath(SAMPLES, ROOT)))


def stats_of(values, floor_pct, floor_mib=0.0):
    med = statistics.median(values)
    mad = statistics.median([abs(v - med) for v in values])
    return {"median": round(med, 3), "mad": round(mad, 3), "scale": round(max(1.4826 * mad, floor_pct * med, floor_mib), 3), "n": len(values)}


def cmd_learn(a):
    c = cfg()
    allsamples = load_samples()
    if not allsamples:
        print("no samples yet: run `make sample` and wait a couple of minutes")
        return 1
    newest = max(s["ts"] for s in allsamples)
    if (datetime.now(timezone.utc) - parse_iso(newest)).total_seconds() > 180 and not os.environ.get("LIVE_FIXTURE"):
        print("note: the newest sample is more than 3 minutes old (%s). Is `make sample` still running?" % newest)
    since = iso(parse_iso(newest) - timedelta(minutes=c["learn_minutes"]))
    mine = [s for s in allsamples if s["ts"] >= since]
    out = {"learned_at": newest, "learn_minutes": c["learn_minutes"], "floor_pct": c["floor_pct"], "floor_mib": c.get("floor_mib", 0.0), "services": {}}
    for svc in c["services"]:
        vals = [s["mib"] for s in mine if s["service"] == svc]
        if len(vals) < 3:
            print("not enough samples for %s: %d in the last %d minutes, need 3. Is `make sample` running? The metrics server may update less often than every %d s." % (svc, len(vals), c["learn_minutes"], c["step_s"]))
            return 1
        out["services"][svc] = stats_of(vals, c["floor_pct"], c.get("floor_mib", 0.0))
    json.dump(out, open(BASELINE, "w"), indent=2)
    if os.path.exists(EMITTED):
        os.remove(EMITTED)
    for svc, b in out["services"].items():
        print("%-16s normal %.1f MiB, spread %.2f MiB (%d samples)" % (svc, b["median"], b["scale"], b["n"]))
    print("saved in %s" % os.path.relpath(BASELINE, ROOT))
    return 0


def recent_change(svc, start, end, c):
    path = os.path.join(ROOT, "context", "changes.jsonl")
    if not c["join_change_ledger"] or not os.path.exists(path):
        return None
    best = None
    for line in open(path):
        if not line.strip():
            continue
        ch = json.loads(line)
        if ch["service"] != svc or ch["kind"] == "rollback":
            continue
        t = parse_iso(ch["ts"])
        if start - timedelta(minutes=c["ledger_window_minutes"]) <= t <= end:
            best = {"id": ch["id"], "service": svc, "kind": ch["kind"], "summary": ch["summary"], "minutes_before": max(0, int((start - t).total_seconds() // 60))}
            if ch.get("last_good_revision"):
                best["summary"] += " (last good revision %s)" % ch["last_good_revision"]
    return best


def make_finding(svc, window, base, z, c):
    now = datetime.now(timezone.utc)
    f = {"schema": "finding/v1", "id": "fnd-%s-%s-memory" % (now.strftime("%Y%m%dT%H%M%SZ"), svc), "ts": iso(now),
         "detector": {"name": "live-short-baseline", "method": "short-baseline"}, "service": svc, "signal": "memory_mib", "unit": "MiB",
         "observed": window[-1]["mib"], "expected": base["median"], "score": round(z, 2), "window": {"start": window[0]["ts"], "end": window[-1]["ts"]}}
    ch = recent_change(svc, parse_iso(window[0]["ts"]), parse_iso(window[-1]["ts"]), c)
    if ch:
        f["recent_change"] = ch
    return f


def cmd_watch(a):
    c = cfg()
    if not os.path.exists(BASELINE):
        print("no baseline yet: run `make learn` first (after `make sample` has run for a couple of minutes)")
        return 1
    base = json.load(open(BASELINE))
    emitted = json.load(open(EMITTED)) if os.path.exists(EMITTED) else []
    end = time.time() + a.wait
    last_new = time.time()
    count = 0
    while time.time() < end:
        mine = [s for s in load_samples() if s["ts"] > base["learned_at"]]
        newest = max((s["ts"] for s in mine), default="")
        if newest and newest != getattr(cmd_watch, "_newest", None):
            cmd_watch._newest = newest
            last_new = time.time()
        shown = []
        for svc, b in base["services"].items():
            vals = [s for s in mine if s["service"] == svc]
            if not vals:
                continue
            z = (vals[-1]["mib"] - b["median"]) / b["scale"]
            shown.append("%s %.1f MiB (z %+.1f)" % (svc, vals[-1]["mib"], z))
            tail = vals[-c["consecutive"]:]
            if (svc in emitted and not a.again) or len(tail) < c["consecutive"]:
                continue
            zs = [(s["mib"] - b["median"]) / b["scale"] for s in tail]
            if all(x >= c["z_threshold"] for x in zs) or all(x <= -c["z_threshold"] for x in zs):
                f = make_finding(svc, tail, b, zs[-1], c)
                os.makedirs(FINDINGS, exist_ok=True)
                path = os.path.join(FINDINGS, f["id"] + ".json")
                with open(path, "w") as fh:
                    json.dump(f, fh, indent=2)
                    fh.write("\n")
                if not a.again:
                    emitted.append(svc)
                    json.dump(emitted, open(EMITTED, "w"))
                print("%s FINDING %s: %s is %.1f MiB, normal is %.1f MiB (z %+.1f)%s" % (time.strftime("%H:%M:%S", time.gmtime()), f["id"], svc, f["observed"], f["expected"], f["score"],
                      "; recent change %s" % f["recent_change"]["id"] if "recent_change" in f else ""), flush=True)
                print("finding written to %s" % os.path.relpath(path, ROOT), flush=True)
                count += 1
                if a.investigate:
                    subprocess.run([os.path.join(ROOT, "bin", "investigate"), path])
        print("%s %s" % (time.strftime("%H:%M:%S", time.gmtime()), "; ".join(shown) or "no samples after the baseline yet"), flush=True)
        if count and not a.keep_going:
            return 0
        if time.time() - last_new > 90:
            print("no new sample for 90 s: is `make sample` still running? (runs/sample.log)")
            last_new = time.time()
        time.sleep(c["step_s"])
    print("no finding in %d seconds" % a.wait)
    return 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample"); s.add_argument("--seconds", type=int, default=600)
    sub.add_parser("learn")
    w = sub.add_parser("watch"); w.add_argument("--wait", type=int, default=300); w.add_argument("--investigate", action="store_true"); w.add_argument("--keep-going", action="store_true")
    w.add_argument("--again", action="store_true")
    a = ap.parse_args()
    return {"sample": cmd_sample, "learn": cmd_learn, "watch": cmd_watch}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main())
