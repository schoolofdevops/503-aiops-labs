#!/usr/bin/env python3
"""rca/rcaeval_cases.py: two labelled cases from the RCAEval benchmark (RE1-OB, Online Boutique, metrics only), ranked by how far each metric moved (module 6, optional).

  uv run --no-project --with huggingface_hub --with "pandas<3" --with pyarrow python rca/rcaeval_cases.py

RCAEval (Pham et al., arXiv 2412.17015) names the injected root cause service and fault for every case. The script reads the case index, picks the first
cpu case and the first delay case of RE1-OB, downloads only those two folders to data/rcaeval/, and ranks the services by the largest shift of any of their
metrics after inject_time.txt, in units of the metric's own spread before it (a baseline of the kind the benchmark's papers compare against).
If a column or file is not where this script expects it, it prints what it found and stops."""
import glob
import os
import sys

import pandas as pd
from huggingface_hub import snapshot_download

DEST = "data/rcaeval"
idx = pd.read_parquet("hf://datasets/phamquiluan/RCAEval/cases.parquet")
ob = idx[idx.dataset == "RE1-OB"]
picks = [ob[ob.fault == f].iloc[0] for f in ("cpu", "delay")]
for row in picks:
    snapshot_download(repo_id="phamquiluan/RCAEval", repo_type="dataset", allow_patterns=row["case"] + "/*", local_dir=DEST)
hit = 0
for row in picks:
    d = os.path.join(DEST, row["case"])
    mfile = next(iter(glob.glob(os.path.join(d, "metrics.parquet")) + glob.glob(os.path.join(d, "metrics.json"))), None)
    if mfile is None or not os.path.exists(os.path.join(d, "inject_time.txt")):
        sys.exit("expected metrics.parquet and inject_time.txt in %s, found %s" % (d, os.listdir(d) if os.path.isdir(d) else "nothing"))
    df = pd.read_parquet(mfile) if mfile.endswith(".parquet") else pd.read_json(mfile)
    t = float(open(os.path.join(d, "inject_time.txt")).read().strip())
    tcol = "time" if "time" in df.columns else df.columns[0]
    before, after = df[df[tcol] < t].drop(columns=[tcol]), df[df[tcol] >= t].drop(columns=[tcol])
    shift = ((after.median() - before.median()).abs() / (before.std() + 1e-9)).sort_values(ascending=False)
    by_service = {}
    for col, v in shift.items():
        by_service.setdefault(col.split("_")[0], (v, col))
    top = sorted(by_service.items(), key=lambda kv: -kv[1][0])[:5]
    found = row["root_cause_service"] in [s for s, _ in top]
    hit += found
    print("%s: injected %s in %s" % (row["case"], row["fault"], row["root_cause_service"]))
    for s, (v, col) in top:
        print("  %-24s %8.1f  (%s)" % (s, v, col))
    print("  labelled service in the top five: %s\n" % ("yes" if found else "no"))
print("%d of %d labelled services found in the top five" % (hit, len(picks)))
