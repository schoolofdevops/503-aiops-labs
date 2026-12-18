#!/usr/bin/env python3
"""capacity/seed_valkey.py: writes the seeded history that module 7 forecasts. Run it only to regenerate the file.

  uv run --no-project --python 3.13 --with numpy --with "pandas<3" --with pyarrow python capacity/seed_valkey.py

The data is SYNTHETIC. One point per day: the highest memory of the cart store (valkey-cart) that day, in MiB. It starts on
Monday 2026-10-05 and ends on the day the store first reaches its 20 MiB limit (the chart's limit for valkey-cart), because
that is the day writes would start to fail. The story: carts that are never removed pile up, so the daily peak climbs, and the
weekend is busier than the week. A real store's numbers will differ. The file is stored in data/seed/ so the lab generates nothing."""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMIT = 20.0
WEEK = np.array([0.0, -0.3, -0.5, -0.4, 0.1, 0.9, 1.0])   # Monday to Sunday, MiB above the weekly mean


def build(seed=7, base=8.5, trend=0.17, sd=0.4, days=100):
    rng = np.random.default_rng(seed)
    d = np.arange(days)
    noise = rng.normal(0, sd, days)
    v = base + trend * d + WEEK[d % 7] + noise
    stop = int(np.argmax(v >= LIMIT))
    assert v[stop] >= LIMIT, "series never reaches the limit"
    v = v[: stop + 1]
    ts = pd.date_range("2026-10-05", periods=len(v), freq="D", tz="UTC")
    return pd.DataFrame({"ts": ts, "series": "valkey_memory_peak_mib", "value": np.round(v, 3)})


def main():
    df = build()
    out = os.path.join(ROOT, "data", "seed", "valkey-memory-daily.parquet")
    df.to_parquet(out, index=False)
    print("wrote %s: %d days, %s to %s, last value %.2f MiB" % (os.path.relpath(out, ROOT), len(df), df.ts.min().date(), df.ts.max().date(), df.value.iloc[-1]))


if __name__ == "__main__":
    sys.exit(main())
