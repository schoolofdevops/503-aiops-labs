#!/usr/bin/env python3
"""security/adwin.py: feed the seeded history of one series to River's ADWIN drift detector, once as it is and once with a level shift added
from the midpoint (what a normal deploy can do to the live input). Needs: uv run --no-project --with river --with pandas --with pyarrow python security/adwin.py
The shift is added by this script and is labelled in its output; the rest is the seeded history.
ADWIN flags any change of level in its window, so a series with a daily cycle or bursts is flagged all along. The default series, email_memory_mib,
is flat enough for the shift to stand out. The output lists every flag and then the ones in the 64 samples after the midpoint."""
import sys
import pandas as pd
from river import drift
from adwin_helpers import near_midpoint

SERIES = sys.argv[1] if len(sys.argv) > 1 else "email_memory_mib"
SHIFT = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
WINDOW = 64
df = pd.read_parquet("data/seed/metrics-14d.parquet")
v = df[df["series"] == SERIES].sort_values("ts")["value"].tolist()
mid = len(v) // 2
for label, add in (("as seeded", 0.0), ("with +%g from the midpoint" % SHIFT, SHIFT)):
    a, hits = drift.ADWIN(), []
    for i, x in enumerate(v):
        a.update(x + (add if i >= mid else 0.0))
        if a.drift_detected:
            hits.append(i)
    print("%-28s drift flagged at sample(s): %s" % (label, hits if hits else "none"))
    print("%-28s in samples %d to %d (the midpoint is %d): %s" % ("", mid, mid + WINDOW, mid, near_midpoint(hits, mid, WINDOW) or "none"))
