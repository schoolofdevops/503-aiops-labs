#!/usr/bin/env python3
"""bin/control-map: print the control map (control, owner, evidence, retention) and check that every evidence file exists. Exit 1 on a missing file. (module 11)"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = json.load(open(os.path.join(ROOT, "security", "control-map.json")))["controls"]
fw = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--framework" else None
if fw:   # module 11 deep dive: one framework, control by control, and the controls it has no mapping for
    print("%-3s %-70s %s" % ("id", "control", fw))
    gaps = 0
    for r in rows:
        refs = r.get("frameworks", {}).get(fw, [])
        gaps += not refs
        print("%-3s %-70s %s" % (r["id"], r["control"][:68], ", ".join(refs) if refs else "(no mapping: a gap or a row to add)"))
    print("%d controls, %d with no %s mapping" % (len(rows), gaps, fw))
    sys.exit(0)
bad = 0
print("%-3s %-70s %-18s %-8s %s" % ("id", "control", "owner", "evidence", "retention"))
for r in rows:
    miss = [e for e in r["evidence"] if not os.path.exists(os.path.join(ROOT, e))]
    bad += len(miss)
    print("%-3s %-70s %-18s %-8s %s" % (r["id"], r["control"][:68], r["owner"], "%d/%d" % (len(r["evidence"]) - len(miss), len(r["evidence"])), r["retention"][:50]))
    for e in miss:
        print("      MISSING evidence: %s" % e)
print("%d controls, %d missing evidence file(s)" % (len(rows), bad))
sys.exit(1 if bad else 0)
