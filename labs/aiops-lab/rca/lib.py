"""Small shared helpers for bin/notebook, bin/rank and bin/evidence (module 6). Standard library only."""
import json
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def export_dir():
    """the export the tools read: RCA_EXPORT, or data/exports/latest. Returns (path, name)."""
    path = os.environ.get("RCA_EXPORT") or os.path.join(ROOT, "data", "exports", "latest")
    if not os.path.isabs(path):
        path = os.path.join(ROOT, path)
    path = os.path.realpath(path)
    return path, os.path.basename(path)


def evidence_dir():
    """where evidence is saved: the run folder while an agent runs, runs/m6/evidence/ otherwise"""
    d = os.path.join(os.environ["OPERATOR_RUN_DIR"], "evidence") if os.environ.get("OPERATOR_RUN_DIR") else os.path.join(ROOT, "runs", "m6", "evidence")
    os.makedirs(d, exist_ok=True)
    return d


def filename(ref):
    """q:bad-deploy/anomaly-timeline -> q.bad-deploy.anomaly-timeline.json"""
    return re.sub(r"[:/]", ".", ref) + ".json"


def save(ref, record):
    record = dict(record, id=ref)
    path = os.path.join(evidence_dir(), filename(ref))
    with open(path, "w") as f:
        json.dump(record, f, indent=1, default=str)
    return os.path.relpath(path, ROOT)


def duckdb_json(script):
    """run DuckDB on an in-memory database and return the rows of the last statement as a list of dicts"""
    r = subprocess.run(["duckdb", "-no-agent", ":memory:", "-json", "-c", script], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1][:300] if (r.stderr or r.stdout).strip() else "duckdb failed")
    return json.loads(r.stdout) if r.stdout.strip() else []


def table(rows):
    """rows (a list of dicts) as aligned text, the way a person reads a result"""
    if not rows:
        return "(no rows)"
    cols = list(rows[0])
    cells = [[str(r.get(c, "")) if r.get(c) is not None else "" for c in cols] for r in rows]
    width = [max(len(c), *(len(row[i]) for row in cells)) for i, c in enumerate(cols)]
    line = lambda vals: "  ".join(v.ljust(w) for v, w in zip(vals, width)).rstrip()
    return "\n".join([line(cols)] + [line(row) for row in cells])


def norm(text):
    """lower case, no quotes or JSON punctuation, one space between words: how a quote is compared with its source"""
    return re.sub(r"\s+", " ", re.sub(r"[\"'{}\[\],:;]", " ", str(text).lower())).strip()
