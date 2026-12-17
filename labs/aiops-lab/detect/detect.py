#!/usr/bin/env python3
"""detect/detect.py: score a detector on the labelled 14-day history (data/seed/), with precision and recall.

  detect/detect.py score --method threshold      the team's static alert rules (detect/detect.json "threshold")
  detect/detect.py score --method seasonal       a seasonal baseline: the same time last week, smoothed with statsmodels, and a robust z-score of the miss
  detect/detect.py sweep [--ks 2,3,4,8,12,20,30,45]      the seasonal baseline at several sensitivities, and a plot in evals/m4-sweep.svg
  detect/detect.py window --start ... --end ...  (used by the other tools) not a command you type

The first week is the baseline and is not scored. Both detectors are scored on the second week (score_from_point).
Scoring is per EPISODE, not per point. A detector's flagged points that are close together (gap_points) form one alert
episode. An episode is true when it overlaps a fault window of the same series (grace_points after its end), and false
otherwise. A fault event is found when any of its labelled series has a true episode. This is what an on-call person
experiences: pages and misses, not points.
  precision = true episodes / all episodes        recall = fault events found / fault events
When join_change_ledger is true in detect/detect.json, each episode also carries the recorded change that happened just
before it (data/seed/changes.jsonl). The change is added to the finding for the agent to weigh. Nothing is dropped.
Run it with: uv run --no-project --with numpy --with "pandas<3" --with pyarrow --with statsmodels==0.15.0 python detect/detect.py ..."""
import argparse
import json
import os
import sys
import warnings

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
STEP_MIN = 15
SERVICE_OF = {"orders_per_min": "frontend", "checkout_p95_ms": "checkout", "email_memory_mib": "email", "currency_p95_ms": "currency"}


def load_config():
    return json.load(open(os.path.join(ROOT, "detect", "detect.json")))


def load_history(cfg):
    df = pd.read_parquet(os.path.join(ROOT, cfg["history"]))
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df


def series_of(df, name):
    s = df[df.series == name].sort_values("ts").reset_index(drop=True)
    return s


# ---------- detectors: each returns a boolean flag per point ----------

def run_lengths(flags, min_run):
    """keep a flagged point only when it sits in a run of at least min_run flagged points"""
    out = np.zeros(len(flags), dtype=bool)
    i = 0
    while i < len(flags):
        if flags[i]:
            j = i
            while j < len(flags) and flags[j]:
                j += 1
            if j - i >= min_run:
                out[i:j] = True
            i = j
        else:
            i += 1
    return out


def threshold_flags(values, rule):
    return values > rule["above"] if "above" in rule else values < rule["below"]


def seasonal_fit(values, season, smooth_points):
    """expected value and robust z-score of every point after the first season.
    Expected = the same time last week (season = 672 points of 15 minutes), smoothed with LOWESS from statsmodels so that the
    noise of one sample is not copied into the baseline. The score is the miss (value - expected) divided by its robust
    spread, 1.4826 x the median absolute deviation (MAD) of all misses in the scored week. Faults are rare, so the MAD ignores them."""
    from statsmodels.nonparametric.smoothers_lowess import lowess
    base = values[:season]
    x = np.arange(season)
    profile = lowess(base, x, frac=smooth_points / season, it=0, return_sorted=False)
    expected = np.full(len(values), np.nan)
    expected[season:2 * season] = profile[: len(values) - season]
    resid = values - expected
    r = resid[season:]
    med = np.median(r)
    scale = 1.4826 * np.median(np.abs(r - med))
    z = np.full(len(values), 0.0)
    z[season:] = (r - med) / max(scale, 1e-9)
    return expected, z


# ---------- episodes and scoring ----------

def episodes_of(flags, gap):
    """[(first, last)] of flagged runs; runs separated by gap or fewer quiet points are one episode"""
    idx = np.flatnonzero(flags)
    out = []
    for i in idx:
        if out and i - out[-1][1] <= gap + 1:
            out[-1][1] = int(i)
        else:
            out.append([int(i), int(i)])
    return [tuple(e) for e in out]


def fault_windows(df):
    """{event: {series: (first, last)}} from the label column"""
    out = {}
    for name in df.series.unique():
        s = series_of(df, name)
        fl = (s.label == "fault").to_numpy()
        i = 0
        while i < len(fl):
            if fl[i]:
                j = i
                while j + 1 < len(fl) and fl[j + 1]:
                    j += 1
                out.setdefault(s.event[i], {})[name] = (i, j)
                i = j + 1
            else:
                i += 1
    return out


def ledger_join(ts, service, cfg):
    path = os.path.join(ROOT, "data", "seed", "changes.jsonl")
    if not os.path.exists(path):
        return None
    best = None
    for line in open(path):
        if not line.strip():
            continue
        c = json.loads(line)
        if c["service"] != service:
            continue
        mins = (ts - pd.Timestamp(c["ts"])).total_seconds() / 60
        if 0 <= mins <= cfg["ledger_window_minutes"]:
            best = {"id": c["id"], "service": c["service"], "kind": c["kind"], "summary": c["summary"], "minutes_before": int(mins)}
    return best


def score(method, cfg, k=None, quiet=False):
    df = load_history(cfg)
    wins = fault_windows(df)
    rows, episodes = [], []
    names = list(cfg["threshold"]) if method == "threshold" else sorted(df.series.unique())
    for name in names:
        s = series_of(df, name)
        v = s.value.to_numpy()
        if method == "threshold":
            flags = threshold_flags(v, cfg["threshold"][name])
            expected, z = np.full(len(v), float(cfg["threshold"][name]["above"])), np.zeros(len(v))
        else:
            expected, z = seasonal_fit(v, cfg["seasonal"]["season_points"], cfg["seasonal"]["smooth_points"])
            flags = np.abs(z) >= (k if k is not None else cfg["seasonal"]["k"])
        flags[: cfg["score_from_point"]] = False
        flags = run_lengths(flags, cfg["min_run"])
        for a, b in episodes_of(flags, cfg["gap_points"]):
            ep = {"series": name, "start": s.ts[a], "end": s.ts[b], "first": a, "last": b, "peak": float(np.max(v[a:b + 1])),
                  "observed": round(float(v[b]), 2), "expected": round(float(expected[b]), 2), "score": round(float(z[b]), 1)}
            mine = [(e, w[name]) for e, w in wins.items() if name in w]
            hit = [e for e, (wa, wb) in mine if a <= wb + cfg["grace_points"] and b >= wa]
            ep["event"] = hit[0] if hit else None
            ep["true"] = bool(hit)
            if ep["event"]:
                wa = [w for e, w in mine if e == ep["event"]][0][0]
                ep["delay_min"] = max(0, a - wa) * STEP_MIN
            if cfg.get("join_change_ledger") and not ep["true"]:
                ep["recent_change"] = ledger_join(ep["start"], SERVICE_OF[name], cfg)
            episodes.append(ep)
    found = {}
    for ep in episodes:
        if ep["true"] and ep["event"] not in found:
            found[ep["event"]] = ep["delay_min"]
    tp = sum(1 for e in episodes if e["true"])
    fp = len(episodes) - tp
    missed = sorted(e for e in wins if e not in found)
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = len(found) / len(wins)
    result = {"method": method, "params": ({"rules": cfg["threshold"]} if method == "threshold" else {"season_points": cfg["seasonal"]["season_points"], "k": k if k is not None else cfg["seasonal"]["k"]}),
              "min_run": cfg["min_run"], "episodes": len(episodes), "true_episodes": tp, "false_episodes": fp,
              "events": sorted(wins), "events_found": {e: found[e] for e in sorted(found)}, "events_missed": missed,
              "precision": None if precision is None else round(precision, 3), "recall": round(recall, 3),
              "episode_list": [{"series": e["series"], "start": e["start"].strftime("%Y-%m-%dT%H:%MZ"), "end": e["end"].strftime("%Y-%m-%dT%H:%MZ"), "true": e["true"],
                                "event": e["event"], "observed": e["observed"], "expected": e["expected"], "score": e["score"]} for e in episodes]}
    if cfg.get("join_change_ledger"):
        result["false_episodes_with_recent_change"] = sum(1 for e in episodes if not e["true"] and e.get("recent_change"))
    if not quiet:
        report(result, episodes, cfg)
    return result, episodes


def when(ts):
    return ts.strftime("%a %d %b %H:%M")


def report(r, episodes, cfg):
    how = ("static rules %s" % ", ".join("%s > %s" % (n, v["above"]) for n, v in cfg["threshold"].items())) if r["method"] == "threshold" \
        else "seasonal baseline (the same time last week, smoothed), flag at %.1f robust standard deviations" % r["params"]["k"]
    print("method: %s; at least %d points in a row" % (r["method"], r["min_run"]))
    print("  " + how)
    print("%-18s %-14s %-14s %-6s %s" % ("series", "episode starts", "ends", "true?", "what it overlaps"))
    for e in episodes:
        label = e["event"] or "nothing labelled (a false alarm)"
        if e.get("recent_change"):
            label += "; recent change %s, %d min before" % (e["recent_change"]["id"], e["recent_change"]["minutes_before"])
        print("%-18s %-14s %-14s %-6s %s" % (e["series"], when(e["start"]), when(e["end"]), "yes" if e["true"] else "no", label))
    print("fault events: %d. found: %s. missed: %s" % (len(r["events"]), ", ".join("%s (+%d min)" % (k, v) for k, v in r["events_found"].items()) or "none", ", ".join(r["events_missed"]) or "none"))
    print("episodes: %d true, %d false   precision %s   recall %s" % (r["true_episodes"], r["false_episodes"], r["precision"], r["recall"]))
    if "false_episodes_with_recent_change" in r:
        print("false episodes that carry a recent change: %d (kept as findings, marked for the agent to weigh)" % r["false_episodes_with_recent_change"])


def save(key, result):
    os.makedirs(os.path.join(ROOT, "evals"), exist_ok=True)
    path = os.path.join(ROOT, "evals", "m4-detectors.json")
    data = json.load(open(path)) if os.path.exists(path) else {}
    data[key] = result
    json.dump(data, open(path, "w"), indent=2, default=str)
    print("saved in evals/m4-detectors.json (%s)" % key)


def sweep(cfg, ks):
    rows = []
    for k in ks:
        r, _ = score("seasonal", cfg, k=k, quiet=True)
        rows.append({"k": k, "episodes": r["episodes"], "false_episodes": r["false_episodes"], "precision": r["precision"], "recall": r["recall"]})
    print("%-6s %-10s %-8s %-10s %s" % ("k", "episodes", "false", "precision", "recall"))
    for r in rows:
        print("%-6s %-10d %-8d %-10s %s" % (r["k"], r["episodes"], r["false_episodes"], r["precision"], r["recall"]))
    os.makedirs(os.path.join(ROOT, "evals"), exist_ok=True)
    json.dump(rows, open(os.path.join(ROOT, "evals", "m4-sweep.json"), "w"), indent=2)
    pts = [(r["recall"], r["precision"] if r["precision"] is not None else 1.0, r["k"]) for r in rows]
    w, h, m = 420, 300, 40
    px = lambda x: m + x * (w - 2 * m)
    py = lambda y: h - m - y * (h - 2 * m)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="11">' % (w, h),
           '<rect width="100%" height="100%" fill="white"/>',
           '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="black"/>' % (m, h - m, w - m, h - m),
           '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="black"/>' % (m, m, m, h - m),
           '<text x="%d" y="%d">recall</text><text x="4" y="%d">precision</text>' % (w // 2 - 15, h - 8, h // 2),
           '<polyline fill="none" stroke="gray" points="%s"/>' % " ".join("%.1f,%.1f" % (px(x), py(y)) for x, y, _ in pts)]
    for x, y, kk in pts:
        svg.append('<circle cx="%.1f" cy="%.1f" r="4" fill="black"/><text x="%.1f" y="%.1f">k=%s</text>' % (px(x), py(y), px(x) + 6, py(y) - 6, kk))
    svg.append("</svg>")
    open(os.path.join(ROOT, "evals", "m4-sweep.svg"), "w").write("\n".join(svg))
    print("saved in evals/m4-sweep.json and evals/m4-sweep.svg (open the .svg in a browser)")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score"); s.add_argument("--method", choices=["threshold", "seasonal"], required=True); s.add_argument("--k", type=float)
    w = sub.add_parser("sweep"); w.add_argument("--ks", default="2,3,4,8,12,20,30,45")
    a = ap.parse_args()
    cfg = load_config()
    if a.cmd == "score":
        r, _ = score(a.method, cfg, k=a.k)
        save(a.method, r)
    else:
        sweep(cfg, [float(x) for x in a.ks.split(",")])


if __name__ == "__main__":
    sys.exit(main())
