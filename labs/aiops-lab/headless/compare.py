#!/usr/bin/env python3
"""headless/compare.py: one agent or two subagents, on the same incidents (module 10). Standard library only.

  compare.py run [N]        LIVE: for each of the first N incidents in runs/m5/incidents.json (default all, at most 3), run the same question twice on
                            the same tool surface (SURFACE=duo): once as one agent, once with the triage and rca subagents (AGENTS_FILE=headless/agents.json).
                            Writes evals/m10-subagents.json. Each run costs money and time: the page says how much.
  compare.py table [file]   print the comparison from evals/m10-subagents.json, else from data/seed/prepared/m10-subagents.json (marked recorded)
  compare.py score <run-folder> <incident>   one row for one finished run (used by `run`, and by the tests)

Columns: accuracy (did answer.service name the real root service of the incident, from headless/truth.json), unsupported claims (claims whose
reference does not open or whose quote is not in the record, from `bin/evidence verify`), tokens, seconds, cost. A claim without evidence counts
as unsupported. The table never says which design is better: it prints the numbers, and the reader decides what they support."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRUTH = json.load(open(os.path.join(ROOT, "headless", "truth.json")))
OUT = os.path.join(ROOT, "evals", "m10-subagents.json")
PREPARED = os.path.join(ROOT, "data", "seed", "prepared", "m10-subagents.json")
QUESTION = "Triage incident %s, then find its root cause. Use the triage-incident and investigate-root-cause skills. Report the service where the fault sits."


def question(incident, design):
    q = QUESTION % incident
    if design == "subagents":    # without this the main agent does the work itself and no subagent starts (seen in the first live batch)
        q += " Hand the triage to the triage subagent, then the root cause to the rca subagent with the triage summary, and report from their answers."
    return q


def spawned(run_dir):
    try:
        return json.load(open(os.path.join(ROOT, run_dir, "agent-result.json")))["subagent_stats"]["spawned"]
    except (OSError, KeyError, ValueError):
        return None


def unsupported(run_dir, verify=None):
    """number of claims that do not hold up, from `bin/evidence verify` (one PASS or FAIL line per claim)"""
    if verify is None:
        env = dict(os.environ, EVIDENCE_RUN=run_dir)
        p = subprocess.run([os.path.join(ROOT, "bin", "evidence"), "verify", os.path.join(run_dir, "answer.json")], cwd=ROOT, env=env, capture_output=True, text=True)
        verify = p.stdout
    return sum(1 for l in verify.splitlines() if l.startswith("FAIL"))


def score(run_dir, incident, verify=None):
    path = os.path.join(ROOT, run_dir, "answer.json") if not os.path.isabs(run_dir) else os.path.join(run_dir, "answer.json")
    if not os.path.exists(path):
        return {"incident": incident, "run": run_dir, "answer": False, "correct": False, "claims": 0, "unsupported": 0, "tokens": 0, "seconds": None, "cost_usd": None}
    a = json.load(open(path))
    claims = a.get("claims") or []
    t = a.get("tokens") or {}
    return {"incident": incident, "run": run_dir, "answer": True, "service": a.get("service"), "correct": a.get("service") == TRUTH.get(incident),
            "claims": len(claims), "unsupported": unsupported(run_dir, verify) if verify is not None or claims else 0,
            "tokens": (t.get("input", 0) or 0) + (t.get("output", 0) or 0), "seconds": a.get("duration_s"), "cost_usd": a.get("cost_usd"),
            "spawned": spawned(run_dir)}


def summarize(rows):
    out = {}
    for design in ("single", "subagents"):
        r = [x for x in rows if x["design"] == design]
        if not r:
            continue
        sec = [x["seconds"] for x in r if x["seconds"] is not None]
        cost = [x["cost_usd"] for x in r if x["cost_usd"] is not None]
        out[design] = {"runs": len(r), "correct": sum(1 for x in r if x["correct"]), "claims": sum(x["claims"] for x in r),
                       "unsupported": sum(x["unsupported"] for x in r), "tokens": sum(x["tokens"] for x in r),
                       "seconds": round(sum(sec) / len(sec)) if sec else None, "cost_usd": round(sum(cost), 2) if cost else None}
    return out


def table(data):
    s = summarize(data["rows"])
    print("%s: %d incidents, same tool surface, same question" % (data.get("source", "?"), len({x["incident"] for x in data["rows"]})))
    print("%-10s %-5s %-9s %-12s %-9s %-8s %s" % ("design", "runs", "correct", "unsupported", "tokens", "seconds", "cost"))
    for d, v in s.items():
        print("%-10s %-5d %-9s %-12s %-9d %-8s %s" % (d, v["runs"], "%d/%d" % (v["correct"], v["runs"]), "%d of %d" % (v["unsupported"], v["claims"]), v["tokens"],
                                                  v["seconds"] if v["seconds"] is not None else "-", "$%.2f" % v["cost_usd"] if v["cost_usd"] is not None else "-"))


def run(n, only=None):
    inc = [i["id"] for i in json.load(open(os.path.join(ROOT, "runs", "m5", "incidents.json")))["incidents"]][:n]
    rows = []
    keep = []
    if only and os.path.exists(OUT):     # run one design again and keep the other design's rows
        keep = [r for r in json.load(open(OUT))["rows"] if r["design"] != only]
    rows = list(keep)
    for i in inc:
        for design, extra in (("single", {}), ("subagents", {"AGENTS_FILE": "headless/agents.json"})):
            if only and design != only:
                continue
            env = dict(os.environ, SURFACE="duo", RUN_PREFIX="m10-" + design[:3], **extra)
            p = subprocess.run([os.path.join(ROOT, "bin", "operator"), question(i, design)], cwd=ROOT, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            folder = next((l.split("run folder: ")[1].split()[0] for l in p.stdout.splitlines() if "run folder: " in l), None)
            row = score(folder, i) if folder else {"incident": i, "run": None, "answer": False, "correct": False, "claims": 0, "unsupported": 0, "tokens": 0, "seconds": None, "cost_usd": None}
            row["design"] = design
            if design == "subagents" and not row.get("spawned"):
                print("note: no subagent started in this run; the row is one agent")
            rows.append(row); print("%s %s: %s" % (i, design, "correct" if row["correct"] else "no or wrong answer"), flush=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"source": "your runs", "rows": rows}, open(OUT, "w"), indent=2)
    table({"source": "your runs", "rows": rows})


def main(a):
    cmd = a[1] if len(a) > 1 else ""
    if cmd == "run":
        run(min(int(a[2]) if len(a) > 2 else 3, 3), a[3] if len(a) > 3 else None)
    elif cmd == "table":
        path = a[2] if len(a) > 2 else (OUT if os.path.exists(OUT) else PREPARED)
        if not os.path.exists(path):
            sys.exit("no comparison yet: make subagent-compare runs one (it costs money), or pull the labs repository for the prepared file")
        d = json.load(open(path))
        d["source"] = d.get("source") or ("recorded" if path == PREPARED else "your runs")
        table(d)
    elif cmd == "score" and len(a) == 4:
        print(json.dumps(score(a[2], a[3]), indent=2))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
