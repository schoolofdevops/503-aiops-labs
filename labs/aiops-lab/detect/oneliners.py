#!/usr/bin/env python3
"""detect/oneliners.py: two one-line baselines on the labelled history (Deep Dive of module 4).

  moving-window variance   the standard deviation of the last 8 points (two hours)
  squared difference       (value now - value one step ago) squared
The ICLR 2026 paper "When Foundation Models are One-Liners" compares time-series foundation models with exactly these two
baselines. Here they are scored the way detect.py scores everything: per episode, on the second week, flag at k robust
standard deviations of the score itself, at least min_run points in a row.
Run with: uv run --no-project --with numpy --with "pandas<3" --with pyarrow python detect/oneliners.py"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect as D  # noqa: E402

K = 6.0


def one_liners(v):
    var8 = pd.Series(v).rolling(8).std().to_numpy()
    sq = np.concatenate([[0.0], np.diff(v) ** 2])
    return {"moving-window variance": var8, "squared difference": sq}


def main():
    cfg = D.load_config()
    df = D.load_history(cfg)
    wins = D.fault_windows(df)
    start = cfg["score_from_point"]
    out = {}
    for name in sorted(df.series.unique()):
        v = D.series_of(df, name).value.to_numpy()
        for method, score in one_liners(v).items():
            sc = np.nan_to_num(score)
            ref = sc[start:]
            med = np.median(ref)
            scale = 1.4826 * np.median(np.abs(ref - med))
            flags = (sc - med) / max(scale, 1e-9) >= K
            flags[:start] = False
            flags = D.run_lengths(flags, cfg["min_run"])
            r = out.setdefault(method, {"episodes": 0, "true": 0, "found": set()})
            for a, b in D.episodes_of(flags, cfg["gap_points"]):
                r["episodes"] += 1
                hit = [e for e, w in wins.items() if name in w and a <= w[name][1] + cfg["grace_points"] and b >= w[name][0]]
                if hit:
                    r["true"] += 1
                    r["found"].update(hit)
    print("one-line baselines, second week, flag at %.1f robust standard deviations of the score, at least %d points in a row" % (K, cfg["min_run"]))
    print("%-26s %-9s %-6s %-6s %-10s %-7s %s" % ("baseline", "episodes", "true", "false", "precision", "recall", "events missed"))
    for m, r in out.items():
        prec = round(r["true"] / r["episodes"], 3) if r["episodes"] else None
        print("%-26s %-9d %-6d %-6d %-10s %-7s %s" % (m, r["episodes"], r["true"], r["episodes"] - r["true"], prec, round(len(r["found"]) / len(wins), 3), ", ".join(sorted(set(wins) - r["found"])) or "none"))


if __name__ == "__main__":
    main()
