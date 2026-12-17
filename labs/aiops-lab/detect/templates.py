#!/usr/bin/env python3
"""detect/templates.py: turn thousands of log lines into a few templates with Drain3 (optional section of module 4).

  detect/templates.py [data/exports/latest/logs.parquet]

Drain3 reads each line, splits it into words, and groups lines that differ only in the variable words (ids, numbers, times)
into one template, written with <*> where the words vary. A template count is a number a detector can watch: a template that
appears for the first time, or ten times as often as before, is a finding that needs no keyword list.
It reads the logs file that `make export-window` wrote (already redacted), uses the `msg` field of a JSON line when there is one,
and saves the ten biggest templates to evals/m4-templates.json.
Run with: uv run --no-project --with drain3 python detect/templates.py   (needs the duckdb command to read the Parquet file)"""
import json
import os
import subprocess
import sys

from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "exports", "latest", "logs.parquet")
if not os.path.exists(src):
    sys.exit("no logs file at %s: run `make export-window` first" % src)
r = subprocess.run(["duckdb", "-no-agent", "-json", "-c", "SELECT service, line FROM read_parquet('%s')" % src], capture_output=True, text=True)
if r.returncode != 0:
    sys.exit("duckdb could not read the file: " + r.stderr.strip()[:200])
rows = json.loads(r.stdout or "[]")
miner = TemplateMiner(config=TemplateMinerConfig())
for row in rows:
    text = row["line"]
    try:
        obj = json.loads(text)
        if isinstance(obj, dict) and isinstance(obj.get("msg"), str):
            text = obj["msg"]
    except ValueError:
        pass
    miner.add_log_message(text.strip()[:400])
clusters = sorted(miner.drain.clusters, key=lambda c: -c.size)
print("%d log lines became %d templates. The ten biggest:" % (len(rows), len(clusters)))
print("%-7s %s" % ("lines", "template"))
out = []
for c in clusters[:10]:
    print("%-7d %s" % (c.size, c.get_template()[:110]))
    out.append({"lines": c.size, "template": c.get_template()})
os.makedirs(os.path.join(ROOT, "evals"), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, "evals", "m4-templates.json"), "w"), indent=2)
print("saved in evals/m4-templates.json")
