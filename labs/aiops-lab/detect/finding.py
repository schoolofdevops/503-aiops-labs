#!/usr/bin/env python3
"""detect/finding.py: the finding format (schemas/finding.schema.json), checked outside the detector. Standard library only.

  detect/finding.py check <file.json>     prints "valid" (exit 0) or the problems (exit 1)
  detect/finding.py prompt <file.json>    prints the question that starts the agent run for this finding
The same small checker as operator/validate_answer.py, so a malformed finding stops before it costs a model call."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = json.load(open(os.path.join(ROOT, "schemas", "finding.schema.json")))
TYPES = {"string": str, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def check(value, sch, path, errors):
    if "enum" in sch and value not in sch["enum"]:
        errors.append("%s: %r is not one of %s" % (path, value, sch["enum"]))
    t = sch.get("type")
    if t and (not isinstance(value, TYPES[t]) or (t == "number" and isinstance(value, bool))):
        errors.append("%s: expected %s" % (path, t))
        return
    if t == "object":
        props = sch.get("properties", {})
        for r in sch.get("required", []):
            if r not in value:
                errors.append("%s: missing %s" % (path, r))
        for k, v in value.items():
            if k in props:
                check(v, props[k], "%s.%s" % (path, k), errors)
            elif sch.get("additionalProperties") is False:
                errors.append("%s: unexpected key %s" % (path, k))


def validate(finding):
    errors = []
    check(finding, SCHEMA, "finding", errors)
    return errors


def prompt(f):
    change = f.get("recent_change")
    lines = [
        "A detector raised this finding (finding/v1). Decide whether it is a fault or an expected change.",
        json.dumps(f, indent=2),
        "How to work:",
        "1. Run `ctx changes 60 %s` to read the recorded changes for the service." % f["service"],
        "2. You may make ONE re-check with `recheck %s`. It prints the newest samples of this signal. A second call is refused." % f["service"],
        "3. Answer in the answer format. Put the service in `service` and the latest observed value in `value`. List every recorded change you used under `recent_changes`.",
        "4. The summary must start with the finding id, then say `fault` or `expected change`, then give the evidence in two sentences or fewer.",
        "A recent change is evidence to weigh, not proof of the cause, and not a reason to stay silent. If the evidence cannot settle it, the verdict is `not_enough_evidence`.",
    ]
    if change:
        lines.append("The detector joined this change to the finding: %s (%s), %d minutes before the window." % (change["id"], change["summary"], change["minutes_before"]))
    return "\n".join(lines)


def main(argv):
    if len(argv) != 3 or argv[1] not in ("check", "prompt"):
        print(__doc__)
        return 2
    f = json.load(open(argv[2]))
    if argv[1] == "prompt":
        print(prompt(f))
        return 0
    errors = validate(f)
    if errors:
        print("INVALID", *errors, sep="\n  ")
        return 1
    print("valid")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
