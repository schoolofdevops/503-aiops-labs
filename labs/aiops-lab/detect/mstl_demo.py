#!/usr/bin/env python3
"""detect/mstl_demo.py: why the seasonal baseline learns from the first week and is scored on the second (Deep Dive of module 4).

It fits MSTL (statsmodels: a trend, a daily pattern and a weekly pattern, each smoothed with LOESS) to ALL 14 days of the checkout
latency series, with robust weights, and looks at what is left over at the two Monday 09:00-11:00 peaks and at the fault.
The robust weights are meant to keep a fault out of the fit, and the weekly pattern has only two values per slot with two weeks of
data. You read the effect, not a rule: the script prints the largest robust z-score left over at each place, so you can see which
of the two Monday peaks and which of the two paymentSlowdown hours the fit explains.
Run with: uv run --no-project --with numpy --with "pandas<3" --with pyarrow --with statsmodels==0.15.0 python detect/mstl_demo.py   (takes about 10 seconds)"""
import os
import sys
import warnings

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect as D  # noqa: E402
from statsmodels.tsa.seasonal import MSTL  # noqa: E402

warnings.simplefilter("ignore")


def main():
    cfg = D.load_config()
    df = D.load_history(cfg)
    v = D.series_of(df, "checkout_p95_ms").value.to_numpy()
    res = MSTL(v, periods=[96, 672], stl_kwargs={"robust": True}).fit()
    r = np.asarray(res.resid)
    med = np.median(r)
    z = (r - med) / (1.4826 * np.median(np.abs(r - med)))
    wins = D.fault_windows(df)["paymentSlowdown"]["checkout_p95_ms"]
    places = {"Monday 30 Nov 09:00-11:00 (week 1)": (36, 44), "Monday 07 Dec 09:00-11:00 (week 2)": (672 + 36, 672 + 44),
              "paymentSlowdown, Wed 09 Dec (week 2)": (wins[0], wins[1] + 1), "the same hours one week earlier (week 1)": (wins[0] - 672, wins[1] + 1 - 672)}
    print("MSTL, periods 96 and 672, robust, fitted on all 14 days of checkout_p95_ms")
    print("%-44s %s" % ("place", "largest |z| of what is left over"))
    for k, (a, b) in places.items():
        print("%-44s %.1f" % (k, np.abs(z[a:b]).max()))
    print("compare: the week-1 baseline used by detect.py scores the second week only; this fit scores both weeks.")


if __name__ == "__main__":
    main()
