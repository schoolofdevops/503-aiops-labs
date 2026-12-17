"""Checks an answer file against operator/answer.schema.json, outside the agent. Standard library only.
Usage: python3 operator/validate_answer.py answer.json   (exit 0 valid, 1 invalid)"""
import json, os, sys

schema = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "answer.schema.json")))
TYPES = {"string": str, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def check(value, sch, path, errors):
    if "enum" in sch and value not in sch["enum"]:
        errors.append("%s: %r is not one of %s" % (path, value, sch["enum"]))
    t = sch.get("type")
    if t and not isinstance(value, TYPES[t]):
        errors.append("%s: expected %s" % (path, t)); return
    if t == "string" and "maxLength" in sch and len(value) > sch["maxLength"]:
        errors.append("%s: longer than %d characters" % (path, sch["maxLength"]))
    if t == "array":
        if len(value) < sch.get("minItems", 0): errors.append("%s: needs at least %d item(s)" % (path, sch["minItems"]))
        if len(value) > sch.get("maxItems", 10**9): errors.append("%s: more than %d items" % (path, sch["maxItems"]))
        for i, v in enumerate(value): check(v, sch.get("items", {}), "%s[%d]" % (path, i), errors)
    if t == "object":
        props = sch.get("properties", {})
        for r in sch.get("required", []):
            if r not in value: errors.append("%s: missing %s" % (path, r))
        for k, v in value.items():
            if k in props: check(v, props[k], "%s.%s" % (path, k), errors)
            elif sch.get("additionalProperties") is False: errors.append("%s: unexpected key %s" % (path, k))


answer = json.load(open(sys.argv[1]))
errors = []
body = {k: v for k, v in answer.items() if k in schema["properties"] or k not in ("schema", "run", "tokens", "cost_usd", "duration_s", "turns")}
check(body, schema, "answer", errors)
if errors:
    print("INVALID", *errors, sep="\n  "); sys.exit(1)
print("valid")
