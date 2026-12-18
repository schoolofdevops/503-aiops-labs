#!/usr/bin/env python3
"""bin/drift-classify <baseline.json> <result.json>...: name the TYPE of a change in results (module 11).
Three types, each told apart by what stays the same:
  input shift          the live data moved (more than 1 baseline standard deviation) while the replay of labelled windows and recorded cases did not
  detector regression  recall on the fixed, labelled windows fell by 0.15 or more
  agent regression     the evidence score on the fixed, recorded cases fell by 0.15 or more (claims whose reference opens and whose quote is in it)
The replays use fixed inputs, so a model, a detector or a skill that got worse shows there, and a moved input cannot. Standard library only."""
import json, sys

DROP = 0.15


def recall(r):
    d = r["detector_replay"]
    return d["found"] / d["labelled_windows"]


def evidence(r):
    a = r["agent_replay"]
    return a["claims_verified"] / a["claims"]


def classify(b, r):
    types, why = [], []
    for s, v in r["input"].items():
        z = abs(v["mean"] - b["input"][s]["mean"]) / b["input"][s]["std"]
        if z >= 1.0:
            types.append("input shift"); why.append("%s mean %.0f -> %.0f (%.1f baseline std)" % (s, b["input"][s]["mean"], v["mean"], z))
    if recall(b) - recall(r) >= DROP:
        types.append("detector regression"); why.append("recall %.2f -> %.2f on %d labelled windows" % (recall(b), recall(r), r["detector_replay"]["labelled_windows"]))
    if evidence(b) - evidence(r) >= DROP:
        types.append("agent regression"); why.append("evidence score %.2f -> %.2f, correct service %d/%d" % (evidence(b), evidence(r), r["agent_replay"]["correct_service"], r["agent_replay"]["cases"]))
    return types, why


NEXT = {"input shift": "check the change ledger for the cause; if it is a normal change, re-baseline. Do not retrain or roll back the model",
        "detector regression": "roll back the detector version, or fix it against the labelled windows. The agent is not the cause",
        "agent regression": "pin the model version or fix the skill, then replay the recorded cases again. The detector and the data are not the cause"}


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    b = json.load(open(sys.argv[1]))
    print("reference %s: recall %.2f, evidence score %.2f, live findings/day %d" % (b["id"], recall(b), evidence(b), b["live_findings_per_day"]))
    for p in sys.argv[2:]:
        r = json.load(open(p))
        types, why = classify(b, r)
        print("\n%s   (changed: %s)" % (r["id"], r["changed"]))
        print("  recall %.2f | evidence score %.2f | live findings/day %d" % (recall(r), evidence(r), r["live_findings_per_day"]))
        if not types:
            print("  type: none, results match the reference")
        for t, w in zip(types, why):
            print("  type: %-20s %s" % (t, w))
            print("        next: %s" % NEXT[t])


main()
