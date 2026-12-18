#!/usr/bin/env python3
"""security/adwin.py: feed the seeded history of one series to River's ADWIN drift detector, once as it is and once with a level shift added
from the midpoint (what a normal deploy can do to the live input). Needs: uv run --no-project --with river --with pandas --with pyarrow python security/adwin.py
The shift is added by this script and is labelled in its output; the rest is the seeded history."""
import sys
import pandas as pd
from river import drift

SERIES = sys.argv[1] if len(sys.argv) > 1 else "checkout_p95_ms"
SHIFT = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
df = pd.read_parquet("data/seed/metrics-14d.parquet")
v = df[df["series"] == SERIES].sort_values("ts")["value"].tolist()
for label, add in (("as seeded", 0.0), ("with +%.0f from the midpoint" % SHIFT, SHIFT)):
    a, hits = drift.ADWIN(), []
    for i, x in enumerate(v):
        a.update(x + (add if i >= len(v) // 2 else 0.0))
        if a.drift_detected:
            hits.append(i)
    print("%-32s %d samples, drift flagged at sample(s): %s" % (label, len(v), hits[:6] if hits else "none"))
