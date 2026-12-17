#!/usr/bin/env python3
"""detect/ml_compare.py: the classical ML comparison behind module 4. It scores three detectors on the SAME labelled week,
at the level of the whole system (a flag on any series counts), so that they sit in one table.

  seasonal baseline                          the module's detector, any of the four series flagged
  isolation forest on raw values             the four series plus the hour of the week, no baseline
  isolation forest on all four misses        the four z-scores from the seasonal baseline, looked at together
  isolation forest on two related misses     only the z-scores of orders and checkout latency, which move together

An isolation forest scores a point by how few random splits it takes to isolate it from the others: the scikit-learn user
guide says shorter paths mean the point is more likely an anomaly. It is unsupervised and knows nothing about a week, which
is why the raw variant is given the hour of the week.

  detect/ml_compare.py --write      recompute and write data/seed/prepared/m4-ml-comparison.json (this is how that file was made)
  detect/ml_compare.py --lib pyod   run the same forest from PyOD instead of scikit-learn, print the table and save evals/m4-ml-live.json
Run with: uv run --no-project --with numpy --with "pandas<3" --with pyarrow --with statsmodels==0.15.0 --with scikit-learn==1.10.0 [--with pyod==3.6.9] python detect/ml_compare.py"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect as D  # noqa: E402  (this also changes into the lab folder)

NAMES = ["orders_per_min", "checkout_p95_ms", "email_memory_mib", "currency_p95_ms"]
CONTAMINATION = 0.05   # a guess about how much of the data is abnormal; --contamination changes it
TREES = 200
SEED = 0


def forest(lib, contamination=None):
    """returns a function that fits the forest on X and says which rows it calls anomalies, and the library version"""
    if lib == "pyod":
        import pyod
        from pyod.models.iforest import IForest

        def run(X):
            m = IForest(n_estimators=TREES, contamination=contamination or CONTAMINATION, random_state=SEED)
            m.fit(X)
            return m.labels_ == 1
        return run, "pyod " + pyod.__version__
    import sklearn
    from sklearn.ensemble import IsolationForest

    def run(X):
        m = IsolationForest(n_estimators=TREES, contamination=contamination or CONTAMINATION, random_state=SEED)
        return m.fit(X).predict(X) == -1
    return run, "scikit-learn " + sklearn.__version__


def system_score(flags, cfg, df):
    wins = D.fault_windows(df)
    flags = flags.copy()
    flags[: cfg["score_from_point"]] = False
    flags = D.run_lengths(flags, cfg["min_run"])
    eps = D.episodes_of(flags, cfg["gap_points"])
    found, true_n = set(), 0
    for a, b in eps:
        hit = [e for e, w in wins.items() if any(a <= wb + cfg["grace_points"] and b >= wa for wa, wb in w.values())]
        if hit:
            true_n += 1
            found.update(hit)
    return {"episodes": len(eps), "true_episodes": true_n, "false_episodes": len(eps) - true_n, "events": sorted(wins),
            "events_found": sorted(found), "events_missed": sorted(set(wins) - found),
            "precision": round(true_n / len(eps), 3) if eps else None, "recall": round(len(found) / len(wins), 3)}


def compare(lib, contamination=None):
    cfg = D.load_config()
    df = D.load_history(cfg)
    season, smooth = cfg["seasonal"]["season_points"], cfg["seasonal"]["smooth_points"]
    vals = {n: D.series_of(df, n).value.to_numpy() for n in NAMES}
    z = {n: D.seasonal_fit(vals[n], season, smooth)[1] for n in NAMES}
    n_pts = len(vals[NAMES[0]])
    out = {}

    flags = np.zeros(n_pts, dtype=bool)
    for n in NAMES:   # the same rule as detect.py: a series needs min_run points in a row before it counts
        f = np.abs(z[n]) >= cfg["seasonal"]["k"]
        f[: cfg["score_from_point"]] = False
        flags |= D.run_lengths(f, cfg["min_run"])
    out["seasonal baseline"] = system_score(flags, cfg, df)

    ts = D.series_of(df, NAMES[0]).ts
    how = (ts.dt.dayofweek.to_numpy() * 24 + ts.dt.hour.to_numpy() + ts.dt.minute.to_numpy() / 60) / 168.0
    raw = np.column_stack([vals[n] for n in NAMES] + [np.sin(2 * np.pi * how), np.cos(2 * np.pi * how)])
    resid = np.column_stack([z[n] for n in NAMES])
    pair = np.column_stack([z["orders_per_min"], z["checkout_p95_ms"]])
    run, version = forest(lib, contamination)
    for tag, X in (("isolation forest on raw values", raw), ("isolation forest on all four misses", resid), ("isolation forest on two related misses", pair)):
        f = np.zeros(n_pts, dtype=bool)
        f[season:] = run(X[season:])
        out[tag] = system_score(f, cfg, df)
    return out, version


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", choices=["sklearn", "pyod"], default="sklearn")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--contamination", type=float, default=None)
    a = ap.parse_args()
    out, version = compare(a.lib, a.contamination)
    print("scored on the second week, whole system (any series flagged); forest: %d trees, contamination %.2f, random_state %d, %s" % (TREES, a.contamination or CONTAMINATION, SEED, version))
    print("%-42s %-9s %-6s %-6s %-10s %-7s %s" % ("detector", "episodes", "true", "false", "precision", "recall", "events missed"))
    for k, r in out.items():
        print("%-42s %-9d %-6d %-6d %-10s %-7s %s" % (k, r["episodes"], r["true_episodes"], r["false_episodes"], r["precision"], r["recall"], ", ".join(r["events_missed"]) or "none"))
    if a.write:
        path = os.path.join(D.ROOT, "data", "seed", "prepared", "m4-ml-comparison.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump({"note": "Prepared result, made by detect/ml_compare.py --write on the seeded history in data/seed/. The data is synthetic: read the pattern, not the numbers.",
                   "library": version, "trees": TREES, "contamination": CONTAMINATION, "random_state": SEED, "scored": "second week, whole system",
                   "detectors": out}, open(path, "w"), indent=2)
        print("wrote", os.path.relpath(path, D.ROOT))
    elif a.lib == "pyod":
        os.makedirs("evals", exist_ok=True)
        json.dump(out, open("evals/m4-ml-live.json", "w"), indent=2)
        print("saved in evals/m4-ml-live.json")


if __name__ == "__main__":
    sys.exit(main())
