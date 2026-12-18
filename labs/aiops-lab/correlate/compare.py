#!/usr/bin/env python3
"""correlate/compare.py: how much do repeated agent groupings agree with each other and with the rules? Standard library only.

  correlate/compare.py prompt                 print the alerts as the agent sees them (a01, a02, ...) and write runs/m5/group-ids.json
  correlate/compare.py compare <run-dir>...   read answer.json of each run, compare the groupings

Agreement is the share of alert pairs on which two groupings give the same verdict: together, or apart (the Rand index).
1.0 means the same grouping. An alert the agent left out counts as a group of its own."""
import itertools
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.join(ROOT, "runs", "m5")


def jload(path):
    with open(path) as f:
        return json.load(f)


def live_alerts():
    return [a for a in jload(os.path.join(RUNS, "latest-alerts.json"))["alerts"] if not a["silenced"]]


def short_ids(alerts):
    return {a["id"]: "a%02d" % (i + 1) for i, a in enumerate(sorted(alerts, key=lambda a: (a["start_s"], a["service"], a["alertname"])))}


def partition(groups, ids):
    """alert id -> group label. Alerts not named in any group stand alone."""
    out = {}
    for g in groups:
        for a in g["alert_ids"]:
            if a in ids and a not in out:
                out[a] = g["name"]
    for a in ids:
        out.setdefault(a, "alone-" + a)
    return out


def agreement(p, q):
    ids = sorted(p)
    pairs = list(itertools.combinations(ids, 2))
    same = sum((p[a] == p[b]) == (q[a] == q[b]) for a, b in pairs)
    return same / len(pairs)


def rules_partition(ids_map):
    doc = jload(os.path.join(RUNS, "incidents.json"))
    groups = [{"name": i["id"], "alert_ids": [ids_map[a] for a in i["alerts"] if a in ids_map]} for i in doc["incidents"]]
    return partition(groups, set(ids_map.values()))


def main(argv):
    if len(argv) >= 2 and argv[1] == "prompt":
        alerts = live_alerts()
        m = short_ids(alerts)
        json.dump(m, open(os.path.join(RUNS, "group-ids.json"), "w"), indent=1)
        print("Group these %d alerts into incidents. An incident is a set of alerts with one cause. Use the topology with `ctx depends <service>` if you need it, "
              "but you may also decide from the alerts alone. Put each incident in `groups` as a name and the alert ids. Leave an alert out of every group if it belongs to none. "
              "Put one `state` item in `evidence` that says the rule you used to group.\n" % len(alerts))
        for a in alerts:
            print("%s | %s | %s | %s | at +%d s | %s" % (m[a["id"]], a["alertname"], a["service"], a["operation"], a["start_s"], a["error"] or "-"))
        return
    if len(argv) >= 3 and argv[1] == "compare":
        m = jload(os.path.join(RUNS, "group-ids.json"))
        ids = set(m.values())
        rules = rules_partition(m)
        runs = []
        for d in argv[2:]:
            ans = jload(os.path.join(d, "answer.json"))
            runs.append((os.path.basename(d.rstrip("/")), partition(ans.get("groups", []), ids), len([g for g in ans.get("groups", []) if g["alert_ids"]])))
        print("%-26s %7s %18s" % ("run", "groups", "agreement with rules"))
        for name, p, n in runs:
            print("%-26s %7d %18.3f" % (name, n, agreement(p, rules)))
        pair = [agreement(p, q) for (_, p, _), (_, q, _) in itertools.combinations(runs, 2)]
        if pair:
            print("\nagreement between the runs, over %d pairs: lowest %.3f, highest %.3f" % (len(pair), min(pair), max(pair)))
        os.makedirs(os.path.join(ROOT, "evals"), exist_ok=True)
        with open(os.path.join(ROOT, "evals", "m5-consistency.json"), "w") as f:
            json.dump({"runs": len(runs), "agreement_with_rules": [round(agreement(p, rules), 3) for _, p, _ in runs],
                       "agreement_between_runs": {"pairs": len(pair), "lowest": round(min(pair), 3) if pair else None, "highest": round(max(pair), 3) if pair else None}}, f, indent=1)
        print("saved in evals/m5-consistency.json")
        return
    print(__doc__)
    sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
