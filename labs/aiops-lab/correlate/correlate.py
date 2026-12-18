#!/usr/bin/env python3
"""correlate/correlate.py: turn the alerts that are still firing into incidents, by time, topology and text. Standard library only.

  correlate/correlate.py run [alerts.json]   read the alerts (default runs/m5/latest-alerts.json), write runs/m5/incidents.json, print the incidents
  correlate/correlate.py show                print the incidents of the last run
  correlate/correlate.py score               compare the last run with the known truth of the burst and write evals/m5-noise.json

Two alerts are linked when ALL of these hold (settings in correlate/correlate.json):
  time      their start times are at most window_s seconds apart
  topology  their services are the same service, or at most topology_hops calls apart in context/topology.json
  text      they share at least min_shared_terms words (from the operation and the error text, after the stop words are dropped)
Linked alerts form an incident (a chain of links is enough). A group smaller than min_alerts stays ungrouped.
Silenced alerts are left out: someone already decided they are not an incident. Inhibited alerts are kept, because a page that hides
its symptoms still has to keep them for whoever investigates."""
import json
import os
import re
import sys
from collections import defaultdict, deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.join(ROOT, "runs", "m5")


def jload(path):
    with open(path) as f:
        return json.load(f)


def jsave(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)


def load_settings():
    return jload(os.path.join(ROOT, "correlate", "correlate.json"))


def terms(alert, stop):
    words = re.findall(r"[a-z0-9]+", ("%s %s" % (alert.get("operation", ""), alert.get("error", ""))).lower())
    return {w for w in words if w not in stop}


def hops(edges):
    """distance between services in calls, either direction: {(a, b): n}"""
    graph = defaultdict(set)
    for e in edges:
        graph[e["from"]].add(e["to"])
        graph[e["to"]].add(e["from"])
    dist = {}
    for start in graph:
        seen, queue = {start: 0}, deque([start])
        while queue:
            n = queue.popleft()
            for m in graph[n]:
                if m not in seen:
                    seen[m] = seen[n] + 1
                    queue.append(m)
        for k, v in seen.items():
            dist[(start, k)] = v
    return dist


def correlate(alerts, edges, s):
    """alerts: list of dicts with id, service, operation, error, start_s, silenced. Returns (incidents, ungrouped ids, silenced count)."""
    live = [a for a in alerts if not a.get("silenced")]
    stop = set(s["stop_words"])
    dist = hops(edges)
    toks = {a["id"]: terms(a, stop) for a in live}
    parent = {a["id"]: a["id"] for a in live}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, a in enumerate(live):
        for b in live[i + 1:]:
            if abs(a["start_s"] - b["start_s"]) > s["window_s"]:
                continue
            d = 0 if a["service"] == b["service"] else dist.get((a["service"], b["service"]))
            if d is None or d > s["topology_hops"]:
                continue
            if len(toks[a["id"]] & toks[b["id"]]) < s["min_shared_terms"]:
                continue
            parent[find(a["id"])] = find(b["id"])
    groups = defaultdict(list)
    for a in live:
        groups[find(a["id"])].append(a)
    incidents, ungrouped = [], []
    for members in sorted(groups.values(), key=lambda g: min(m["start_s"] for m in g)):
        if len(members) < s["min_alerts"]:
            ungrouped += [m["id"] for m in members]
            continue
        services = sorted({m["service"] for m in members})
        incidents.append({
            "id": "inc-%d" % (len(incidents) + 1),
            "started_s": min(m["start_s"] for m in members),
            "alerts": [m["id"] for m in sorted(members, key=lambda m: (m["start_s"], m["id"]))],
            "services": services,
            "edges": [{"from": e["from"], "to": e["to"], "requests": e.get("requests")} for e in edges if e["from"] in services and e["to"] in services],
            "errors": sorted({m["error"] for m in members if m.get("error")}),
            "details": sorted({m["detail"] for m in members if m.get("detail")}),
        })
    return incidents, sorted(ungrouped), len(alerts) - len(live)


def truth_of(a, truth):
    if a.get("kind") == "slo":
        return truth["burn_truth"][a["journey"]]
    return truth["truth"].get("%s|%s|%s" % (a["alertname"], a["service"], a["operation"]), "unknown")


def score(incidents, ungrouped, alerts, truth):
    by_id = {a["id"]: a for a in alerts}
    real = {"payment", "cart"}
    found, wrong = set(), 0
    detail = []
    for inc in incidents:
        kinds = [truth_of(by_id[i], truth) for i in inc["alerts"]]
        major = max(set(kinds), key=lambda k: (kinds.count(k), k in real, k))
        if major in real:
            found.add(major)
        w = [i for i, k in zip(inc["alerts"], kinds) if k != major]
        wrong += len(w)
        detail.append({"incident": inc["id"], "is_about": major, "alerts": len(kinds), "wrongly_merged": len(w)})
    return {"incidents_created": len(incidents), "incidents_missed": sorted(real - found), "alerts_wrongly_merged": wrong,
            "alerts_ungrouped": len(ungrouped), "per_incident": detail}


def read_alerts(path):
    return jload(path)["alerts"]


def edges_now():
    return jload(os.path.join(ROOT, "context", "topology.json"))["edges"]


def show(doc):
    s = doc["settings"]
    print("correlator: window %d s, topology hops %d, shared terms %d (alerts used %d, silenced and left out %d)" %
          (s["window_s"], s["topology_hops"], s["min_shared_terms"], doc["alerts_used"], doc["silenced"]))
    by_id = {a["id"]: a for a in doc["alert_detail"]}
    for inc in doc["incidents"]:
        print("%s  %d alerts, services %s, first alert at +%d s" % (inc["id"], len(inc["alerts"]), ", ".join(inc["services"]), inc["started_s"]))
    print("ungrouped: %d (%s)" % (len(doc["ungrouped"]), ", ".join("%s on %s" % (by_id[i]["alertname"], by_id[i]["service"]) for i in doc["ungrouped"]) or "none"))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    out = os.path.join(RUNS, "incidents.json")
    if cmd == "run":
        src = argv[2] if len(argv) > 2 else os.path.join(RUNS, "latest-alerts.json")
        if not os.path.exists(src):
            sys.exit("no alerts at %s: run make burst first" % src)
        s, alerts = load_settings(), read_alerts(src)
        incidents, ungrouped, silenced = correlate(alerts, edges_now(), s)
        doc = {"settings": s, "alerts_used": len(alerts) - silenced, "silenced": silenced, "incidents": incidents, "ungrouped": ungrouped,
               "alert_detail": [a for a in alerts if not a.get("silenced")]}
        os.makedirs(RUNS, exist_ok=True)
        jsave(out, doc)
        show(doc)
    elif cmd == "show":
        show(jload(out))
    elif cmd == "score":
        doc = jload(out)
        truth = jload(os.path.join(ROOT, "data", "seed", "alert-burst.truth.json"))
        r = score(doc["incidents"], doc["ungrouped"], doc["alert_detail"], truth)
        r["settings"] = {k: doc["settings"][k] for k in ("window_s", "topology_hops", "min_shared_terms")}
        path = os.path.join(ROOT, "evals", "m5-noise.json")
        ev = jload(path) if os.path.exists(path) else {}
        ev["correlator"] = r
        ev["correlator_history"] = (ev.get("correlator_history", []) + [{k: r[k] for k in ("settings", "incidents_created", "incidents_missed", "alerts_wrongly_merged")}])[-10:]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        jsave(path, ev)
        print("incidents created: %d   incidents missed: %s   alerts wrongly merged: %d   alerts ungrouped: %d" %
              (r["incidents_created"], ", ".join(r["incidents_missed"]) or "none", r["alerts_wrongly_merged"], r["alerts_ungrouped"]))
        for d in r["per_incident"]:
            print("  %s is about %s: %d alerts, %d wrongly merged" % (d["incident"], d["is_about"], d["alerts"], d["wrongly_merged"]))
        print("saved in evals/m5-noise.json (correlator)")
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
