"""The redaction filter. Reads govern/redaction.json and replaces matches with [REDACTED:<name>].
redact(value) works on text or on any JSON structure and keeps the structure. Standard library only."""
import json, os, re

_HERE = os.path.dirname(os.path.abspath(__file__))
_RULES = os.environ.get("OPERATOR_REDACTION", os.path.join(_HERE, "..", "..", "govern", "redaction.json"))
_patterns = [(p["name"], re.compile(p["regex"])) for p in json.load(open(_RULES))["patterns"]]


def redact(value):
    """Return (clean_value, number_of_replacements)."""
    if isinstance(value, str):
        n = 0
        for name, rx in _patterns:
            value, k = rx.subn("[REDACTED:%s]" % name, value)
            n += k
        return value, n
    if isinstance(value, list):
        out, n = [], 0
        for v in value:
            c, k = redact(v)
            out.append(c); n += k
        return out, n
    if isinstance(value, dict):
        out, n = {}, 0
        for key, v in value.items():
            c, k = redact(v)
            out[key] = c; n += k
        return out, n
    return value, 0


if __name__ == "__main__":      # echo 'text' | python3 redact.py
    import sys
    clean, n = redact(sys.stdin.read())
    sys.stdout.write(clean)
    sys.stderr.write("%d replacement(s)\n" % n)
