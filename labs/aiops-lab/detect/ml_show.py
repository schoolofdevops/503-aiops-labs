#!/usr/bin/env python3
"""detect/ml_show.py: print the prepared isolation forest comparison (data/seed/prepared/m4-ml-comparison.json). Standard library only."""
import json
import os

path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "seed", "prepared", "m4-ml-comparison.json")
d = json.load(open(path))
print("prepared result: %s, %d trees, contamination %s, random_state %s. Scored on the %s." % (d["library"], d["trees"], d["contamination"], d["random_state"], d["scored"]))
print("%-42s %-9s %-6s %-6s %-10s %-7s %s" % ("detector", "episodes", "true", "false", "precision", "recall", "events missed"))
for name, r in d["detectors"].items():
    print("%-42s %-9d %-6d %-6d %-10s %-7s %s" % (name, r["episodes"], r["true_episodes"], r["false_episodes"], r["precision"], r["recall"], ", ".join(r["events_missed"]) or "none"))
print(d["note"])
