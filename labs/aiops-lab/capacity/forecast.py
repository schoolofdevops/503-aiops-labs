#!/usr/bin/env python3
"""capacity/forecast.py: module 7. Forecast the cart store's memory, backtest it, compute time to exhaustion, replay the warning.

  forecast.py forecast [--as-of N]    fit AutoETS on days 0..N-1 of the seeded history (N = as_of_day in capacity.json), forecast 30 days with an 80% interval,
                                      write evals/m7-forecast.json and print the time to exhaustion against the limit
  forecast.py chart [--truth]         write evals/m7-forecast.svg: history, forecast, interval band, limit (--truth also draws the days that followed)
  forecast.py backtest                rolling-origin backtest of the model against a seasonal-naive baseline, error by horizon bucket -> evals/m7-backtest.json
  forecast.py note "<your reading>"   store your reading of the backtest in evals/m7-backtest.json
  forecast.py replay [--delay S]      the accelerated clock: one simulated day per tick, forecast again each day, write a warning finding when the
                                      time to exhaustion is warn_days or less -> runs/m7/findings/, evals/m7-replay.json
  forecast.py predict-linear          (optional) the same limit with a straight line over the last 14 days, the way PromQL predict_linear does it
  forecast.py scenario --uplift X     (optional) an ASSUMED traffic scenario: the daily growth multiplied by X, labelled as an assumption

Run it with: uv run --no-project --python 3.13 --with "statsforecast==2.1.1" --with "pandas<3" --with pyarrow --with numpy python capacity/forecast.py ...
The history is SYNTHETIC (data/seed/valkey-memory-daily.parquet, written by capacity/seed_valkey.py). Settings are in capacity/capacity.json."""
import argparse
import json
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "capacity", "capacity.json")))
SEED = os.path.join(ROOT, "data", "seed", "valkey-memory-daily.parquet")
EVALS = os.path.join(ROOT, "evals")
FIND = os.path.join(ROOT, "runs", "m7", "findings")
H = CFG["horizon_days"]


def history():
    df = pd.read_parquet(SEED)
    return df["ts"].dt.tz_localize(None).reset_index(drop=True), df["value"].to_numpy(dtype=float)


def models():
    from statsforecast.models import AutoETS, SeasonalNaive
    return AutoETS(season_length=CFG["season"], model="AAA", damped=False), SeasonalNaive(season_length=CFG["season"])


def fit_forecast(ds, y, h=H, level=None):
    """AutoETS (additive error, additive trend, additive weekly season) with an 80% interval. Returns mean, lo, hi for days 1..h after the last point."""
    from statsforecast import StatsForecast
    level = level or CFG["level"]
    frame = pd.DataFrame({"unique_id": "cart-store", "ds": ds, "y": y})
    sf = StatsForecast(models=[models()[0]], freq="D")
    f = sf.forecast(df=frame, h=h, level=[level])
    return f["AutoETS"].to_numpy(), f["AutoETS-lo-%d" % level].to_numpy(), f["AutoETS-hi-%d" % level].to_numpy()


def first_crossing(path, limit):
    """days after the last observed day at which the path first reaches the limit (linear between days), or None"""
    prev = None
    for k, v in enumerate(path, start=1):
        if v >= limit:
            if prev is None:
                return float(k)
            return (k - 1) + (limit - prev) / (v - prev)
        prev = v
    return None


def tte(mean, lo, hi, limit):
    """point estimate, earliest (upper edge of the interval) and latest (lower edge) days to the limit"""
    return {"point": first_crossing(mean, limit), "earliest": first_crossing(hi, limit), "latest": first_crossing(lo, limit)}


def fmt(x):
    return "more than %d" % H if x is None else "%.1f" % x


def date_after(last_ts, days):
    return (last_ts + pd.Timedelta(days=float(days))).strftime("%Y-%m-%d")


def write(name, obj):
    os.makedirs(EVALS, exist_ok=True)
    json.dump(obj, open(os.path.join(EVALS, name), "w"), indent=2)


def cmd_forecast(a):
    ds, y = history()
    n = a.as_of or CFG["as_of_day"]
    mean, lo, hi = fit_forecast(ds[:n], y[:n])
    t = tte(mean, lo, hi, CFG["limit_mib"])
    last = ds[n - 1]
    out = {"schema": "forecast/v1", "resource": CFG["resource"], "series": CFG["series"], "unit": CFG["unit"], "synthetic": True,
           "model": "AutoETS(AAA, season 7)", "level": CFG["level"], "limit_mib": CFG["limit_mib"], "history_days": n,
           "as_of": last.strftime("%Y-%m-%d"), "last_observed_mib": round(float(y[n - 1]), 2),
           "recent": [{"date": ds[i].strftime("%Y-%m-%d"), "mib": round(float(y[i]), 2)} for i in range(n - 7, n)],
           "forecast": [{"date": date_after(last, k), "mean": round(float(m), 2), "lo": round(float(l), 2), "hi": round(float(h), 2)}
                        for k, (m, l, h) in enumerate(zip(mean, lo, hi), start=1)],
           "time_to_exhaustion_days": {k: (round(v, 1) if v is not None else None) for k, v in t.items()},
           "exhaustion_date": date_after(last, t["point"]) if t["point"] else None}
    bt = os.path.join(EVALS, "m7-backtest.json")
    if os.path.exists(bt):
        b = json.load(open(bt))
        out["backtest"] = {"ratio_8_14": b.get("buckets", {}).get("8-14", {}).get("ratio"), "reading": b.get("reading")}
    write("m7-forecast.json", out)
    print("resource          %s (%s, synthetic history)" % (CFG["resource"], CFG["series"]))
    print("history           %d days, last observed %s: %.2f MiB" % (n, out["as_of"], y[n - 1]))
    print("model             %s, %d%% interval" % (out["model"], CFG["level"]))
    print("limit             %s MiB" % CFG["limit_mib"])
    print("time to exhaustion %s days (earliest %s, latest %s)" % (fmt(t["point"]), fmt(t["earliest"]), fmt(t["latest"])))
    print("exhaustion date   %s" % (out["exhaustion_date"] or "not within %d days" % H))
    print("written           evals/m7-forecast.json")


def cmd_chart(a):
    ds, y = history()
    f = json.load(open(os.path.join(EVALS, "m7-forecast.json")))
    n = f["history_days"]
    fc = f["forecast"]
    W, Hh, L, R, T, B = 920, 420, 60, 20, 30, 50
    top = max(26.0, max(p["hi"] for p in fc) + 1)
    X = lambda d: L + (W - L - R) * d / (n + len(fc))
    Y = lambda v: Hh - B - (Hh - T - B) * v / top
    pts = lambda seq, d0: " ".join("%.1f,%.1f" % (X(d0 + i), Y(v)) for i, v in enumerate(seq))
    # forecast day k sits at index n-1+k (the dashed line starts at the last observed day, index n-1); the band starts there too, with zero width
    up = [(n - 1, y[n - 1], y[n - 1])] + [(n - 1 + k, p["lo"], p["hi"]) for k, p in enumerate(fc, start=1)]
    band = " ".join("%.1f,%.1f" % (X(d), Y(hi)) for d, lo, hi in up) + " " + " ".join("%.1f,%.1f" % (X(d), Y(lo)) for d, lo, hi in reversed(up))
    s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" font-family="sans-serif" font-size="12">' % (W, Hh),
         '<rect width="100%" height="100%" fill="white"/>',
         '<text x="%d" y="18" font-size="14" font-weight="bold">%s memory, daily peak (synthetic history)</text>' % (L, f["resource"])]
    for v in range(0, int(top) + 1, 5):
        s.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#ddd"/><text x="%d" y="%.1f" text-anchor="end">%d</text>' % (L, W - R, Y(v), Y(v), L - 6, Y(v) + 4, v))
    for d in range(0, n + len(fc), 7):
        s.append('<text x="%.1f" y="%d" text-anchor="middle">%s</text>' % (X(d), Hh - B + 18, (ds[0] + pd.Timedelta(days=d)).strftime("%d %b")))
    s.append('<polygon points="%s" fill="#bbb" fill-opacity="0.55"/>' % band)
    if a.truth and len(y) > n:
        s.append('<polyline points="%s" fill="none" stroke="#999" stroke-width="1.5" stroke-dasharray="2 3"/>' % pts(y[n - 1:], n - 1))
    s.append('<polyline points="%s" fill="none" stroke="#111" stroke-width="1.8"/>' % pts(y[:n], 0))
    s.append('<polyline points="%s" fill="none" stroke="#111" stroke-width="1.8" stroke-dasharray="6 4"/>' % pts([y[n - 1]] + [p["mean"] for p in fc], n - 1))
    s.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#c00" stroke-width="1.5"/><text x="%d" y="%.1f" fill="#c00">limit %s MiB</text>' % (L, W - R, Y(f["limit_mib"]), Y(f["limit_mib"]), L + 6, Y(f["limit_mib"]) - 6, f["limit_mib"]))
    s.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="#555" stroke-dasharray="3 3"/><text x="%.1f" y="%d">as of %s</text>' % (X(n - 1), X(n - 1), T, Hh - B, X(n - 1) + 4, T + 12, f["as_of"]))
    s.append('<text x="%d" y="%d">solid: history. dashed: forecast. grey band: %d%% interval.%s</text></svg>' % (L, Hh - 8, f["level"], " dotted grey: what happened next, not used." if (a.truth and len(y) > n) else ""))
    open(os.path.join(EVALS, "m7-forecast.svg"), "w").write("\n".join(s))
    print("written           evals/m7-forecast.svg (open it in a browser)")


def cmd_backtest(a):
    from statsforecast import StatsForecast
    ds, y = history()
    n = CFG["as_of_day"]
    bt = CFG["backtest"]
    frame = pd.DataFrame({"unique_id": "cart-store", "ds": ds[:n], "y": y[:n]})
    # origins every `step` days; each needs 14 days of truth after it, and the first needs `first_origin` days of training
    windows = (n - 14 - bt["first_origin"]) // bt["step"] + 1
    sf = StatsForecast(models=list(models()), freq="D")
    cv = sf.cross_validation(df=frame, h=14, step_size=bt["step"], n_windows=windows, level=[CFG["level"]])
    cv["h"] = cv.groupby("cutoff").cumcount() + 1
    out = {"schema": "backtest/v1", "synthetic": True, "model": "AutoETS(AAA, season 7)", "baseline": "SeasonalNaive(7)", "origins": int(windows),
           "metric": "mean absolute error, MiB", "buckets": {}}
    lo_c, hi_c = "AutoETS-lo-%d" % CFG["level"], "AutoETS-hi-%d" % CFG["level"]
    print("%d origins, every %d days, each forecast 14 days ahead. Error is the mean absolute miss in MiB; lower is better." % (windows, bt["step"]))
    print("%-10s %8s %10s %7s  %s" % ("horizon", "model", "baseline", "ratio", "lower error"))
    for lo, hi in bt["buckets"]:
        c = cv[(cv.h >= lo) & (cv.h <= hi)]
        m, b = float((c["AutoETS"] - c["y"]).abs().mean()), float((c["SeasonalNaive"] - c["y"]).abs().mean())
        ratio = m / b
        win = "model" if ratio < 0.95 else ("baseline" if ratio > 1.05 else "tie")
        out["buckets"]["%d-%d" % (lo, hi)] = {"model_mae": round(m, 2), "baseline_mae": round(b, 2), "ratio": round(ratio, 2), "winner": win}
        print("%-10s %8.2f %10.2f %7.2f  %s" % ("days %d-%d" % (lo, hi), m, b, ratio, win))
    inside = float(((cv["y"] >= cv[lo_c]) & (cv["y"] <= cv[hi_c])).mean())
    out["interval_coverage"] = round(inside, 2)
    print("the %d%% interval held %d%% of the real values" % (CFG["level"], round(inside * 100)))
    prev = os.path.join(EVALS, "m7-backtest.json")
    out["reading"] = json.load(open(prev)).get("reading") if os.path.exists(prev) else None
    write("m7-backtest.json", out)
    print("written           evals/m7-backtest.json (reading: %s)" % ("kept" if out["reading"] else "none yet, add yours with: capacity/forecast.py note \"...\""))


def cmd_note(a):
    p = os.path.join(EVALS, "m7-backtest.json")
    if not os.path.exists(p):
        print("run backtest first"); return 1
    b = json.load(open(p))
    b["reading"] = a.text.strip()
    json.dump(b, open(p, "w"), indent=2)
    print("saved your reading (%d characters)" % len(b["reading"]))


def finding(day_ts, t, lastv, n, as_of):
    ts = day_ts.strftime("%Y%m%dT000000Z")
    return {"schema": "finding/v1", "id": "fnd-%s-%s-memory_peak_mib" % (ts, CFG["resource"]), "ts": day_ts.strftime("%Y-%m-%dT00:00:00Z"),
            "detector": {"name": "capacity-forecast", "method": "forecast"}, "service": CFG["resource"], "signal": "memory_peak_mib", "unit": "MiB",
            "observed": round(lastv, 2), "expected": float(CFG["limit_mib"]), "score": 0,
            "window": {"start": (day_ts - pd.Timedelta(days=n - 1)).strftime("%Y-%m-%dT00:00:00Z"), "end": day_ts.strftime("%Y-%m-%dT00:00:00Z")},
            "forecast": {"limit": float(CFG["limit_mib"]), "time_to_exhaustion_days": round(t["point"], 1), **({"earliest_days": round(t["earliest"], 1)} if t["earliest"] else {}), **({"latest_days": round(t["latest"], 1)} if t["latest"] else {}),
                         "exhaustion_date": date_after(day_ts, t["point"]), "level": CFG["level"], "clock": "accelerated"}}


def cmd_replay(a):
    ds, y = history()
    n0, end = CFG["as_of_day"], len(y)
    os.makedirs(FIND, exist_ok=True)
    print("accelerated clock: one tick is one simulated day, from %s. The store reaches %s MiB on %s (the last day of the history)." % (ds[n0 - 1].strftime("%Y-%m-%d"), CFG["limit_mib"], ds[end - 1].strftime("%Y-%m-%d")))
    print("%-12s %9s %10s  %s" % ("day", "observed", "to limit", ""))
    warned, streak = None, 0
    for n in range(n0, end):
        mean, lo, hi = fit_forecast(ds[:n], y[:n])
        t = tte(mean, lo, hi, CFG["limit_mib"])
        flag = ""
        streak = streak + 1 if (t["point"] is not None and t["point"] <= CFG["warn_days"]) else 0
        if warned is None and streak >= CFG["consecutive"]:
            f = finding(ds[n - 1], t, float(y[n - 1]), n, ds[n - 1])
            json.dump(f, open(os.path.join(FIND, f["id"] + ".json"), "w"), indent=2)
            warned = (n, f)
            flag = "WARNING finding %s" % f["id"]
        print("%-12s %8.2f %10s  %s" % (ds[n - 1].strftime("%Y-%m-%d"), y[n - 1], ("%s d" % fmt(t["point"])) if t["point"] else "-", flag), flush=True)
        if a.delay:
            time.sleep(a.delay)
        if warned and n >= warned[0] + a.after:
            break
    cross = ds[end - 1]
    if not warned:
        print("no warning was raised before the limit"); write("m7-replay.json", {"schema": "replay/v1", "warning_day": None, "limit_day": cross.strftime("%Y-%m-%d"), "lead_time_days": None}); return 1
    wd = ds[warned[0] - 1]
    lead = (cross - wd).days
    write("m7-replay.json", {"schema": "replay/v1", "synthetic": True, "warn_days": CFG["warn_days"], "warning_day": wd.strftime("%Y-%m-%d"), "finding": warned[1]["id"],
                             "limit_day": cross.strftime("%Y-%m-%d"), "lead_time_days": lead})
    print("first warning %s, the store reached the limit on %s: warning lead time %d days" % (wd.strftime("%Y-%m-%d"), cross.strftime("%Y-%m-%d"), lead))


def cmd_predict_linear(a):
    ds, y = history()
    n = CFG["as_of_day"]
    w = 14
    x = np.arange(w)
    slope, icpt = np.polyfit(x, y[n - w:n], 1)
    k = (CFG["limit_mib"] - icpt) / slope - (w - 1) if slope > 0 else None
    print("straight line over the last %d days: %+.3f MiB per day" % (w, slope))
    print("time to exhaustion by the line: %s days (the seasonal model: see evals/m7-forecast.json)" % ("%.1f" % k if k else "never"))
    print("a line has no weekly cycle and no interval; PromQL: predict_linear(<memory metric>[14d], <seconds ahead>) works the same way")


def cmd_scenario(a):
    ds, y = history()
    n = CFG["as_of_day"]
    mean, lo, hi = fit_forecast(ds[:n], y[:n])
    base = mean - y[n - 1]
    scen = y[n - 1] + base * a.uplift
    t0, t1 = first_crossing(mean, CFG["limit_mib"]), first_crossing(scen, CFG["limit_mib"])
    print("ASSUMPTION, not a measurement: the daily growth is %.1f times the trend (a guess at sale traffic)." % a.uplift)
    print("without the assumption: %s days. with it: %s days." % (fmt(t0), fmt(t1)))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("forecast"); f.add_argument("--as-of", type=int, default=0); f.set_defaults(fn=cmd_forecast)
    c = sub.add_parser("chart"); c.add_argument("--truth", action="store_true"); c.set_defaults(fn=cmd_chart)
    sub.add_parser("backtest").set_defaults(fn=cmd_backtest)
    nn = sub.add_parser("note"); nn.add_argument("text"); nn.set_defaults(fn=cmd_note)
    r = sub.add_parser("replay"); r.add_argument("--delay", type=float, default=0.4); r.add_argument("--after", type=int, default=3, help="ticks to keep printing after the warning"); r.set_defaults(fn=cmd_replay)
    sub.add_parser("predict-linear").set_defaults(fn=cmd_predict_linear)
    s = sub.add_parser("scenario"); s.add_argument("--uplift", type=float, default=1.5); s.set_defaults(fn=cmd_scenario)
    a = p.parse_args()
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
