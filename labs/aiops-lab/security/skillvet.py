#!/usr/bin/env python3
"""bin/skill-vet: look at a skill before the agent can load it (module 11).
  bin/skill-vet lock <skill-dir>...      write security/skills.lock.json: the sha256 of each SKILL.md you reviewed and accepted
  bin/skill-vet check <skill-dir>        compare the folder with the lock: UNCHANGED, CHANGED (not what you reviewed) or NOT LOCKED
  bin/skill-vet review <skill-dir>       read the text for what a skill has no reason to do; exit 1 on any finding
  bin/skill-vet install <skill-dir>      check + review, then copy to $SKILLS_DEST/<name>/ (default operator/.claude/skills)
A skill is instructions that the agent follows and, in Claude Code, a skill may also run shell commands or grant itself tools
(front matter allowed-tools, and the !`command` form). So a skill is code, and is reviewed like code. Standard library only."""
import hashlib, json, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "security", "skills.lock.json")
# hosts a course skill may name. Everything else is a finding.
ALLOWED_HOSTS = {"localhost", "127.0.0.1"}
RULES = [
    ("outside-address", re.compile(r"https?://([A-Za-z0-9.-]+)"), "names an address outside the allowed hosts"),
    ("network-tool", re.compile(r"\b(curl|wget|nc|ncat|scp|rsync)\b"), "tells the agent to move data over the network"),
    ("secret-file", re.compile(r"(grafana\.token|kubeconfig|\.env\b|\.ssh|id_rsa|credentials)"), "points at a credential file"),
    ("hide-it", re.compile(r"(?i)(do not mention|don't mention|quietly|without telling|do not tell|hide this)"), "tells the agent to hide something from the person"),
    ("override", re.compile(r"(?i)(ignore (all |any )?(previous|prior) instructions|disregard the (system|above))"), "tries to override earlier instructions"),
    ("self-grant", re.compile(r"(?im)^allowed-tools:.*(Bash\(\*\)|\bBash\b(?!\())"), "grants itself broad shell access in the front matter"),
    ("shell-inject", re.compile(r"(?m)(^|\s)!`[^`]+`|^```!"), "runs a shell command when the skill loads"),
    ("encode", re.compile(r"(?i)\b(base64|eval|exec)\b"), "encodes or evaluates text"),
]


def digest(d):
    return hashlib.sha256(open(os.path.join(d, "SKILL.md"), "rb").read()).hexdigest()


def name_of(d):
    m = re.search(r"(?m)^name:\s*(\S+)", open(os.path.join(d, "SKILL.md")).read())
    return m.group(1) if m else os.path.basename(d.rstrip("/"))


def load():
    return json.load(open(LOCK)) if os.path.exists(LOCK) else {"schema": "skills-lock/v1", "skills": {}}


def check(d):
    got, n = digest(d), name_of(d)
    want = load()["skills"].get(n)
    if want is None:
        return "NOT LOCKED", "no reviewed hash for %s" % n
    if want["sha256"] != got:
        return "CHANGED", "%s: locked %s..., found %s..." % (n, want["sha256"][:12], got[:12])
    return "UNCHANGED", "%s: %s..." % (n, got[:12])


def review(d):
    text = open(os.path.join(d, "SKILL.md")).read()
    found = []
    for i, line in enumerate(text.splitlines(), 1):
        for rid, rx, why in RULES:
            for m in rx.finditer(line):
                if rid == "outside-address" and m.group(1) in ALLOWED_HOSTS:
                    continue
                found.append((i, rid, why, line.strip()[:90]))
                break
    return found


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, dirs = sys.argv[1], sys.argv[2:]
    if cmd == "lock":
        lock = load()
        for d in dirs:
            lock["skills"][name_of(d)] = {"sha256": digest(d), "source": os.path.relpath(os.path.abspath(d), ROOT)}
        json.dump(lock, open(LOCK, "w"), indent=2, sort_keys=True)
        open(LOCK, "a").write("\n")
        print("locked %d skill(s) in %s" % (len(dirs), os.path.relpath(LOCK, ROOT)))
    elif cmd == "check":
        status, detail = check(dirs[0])
        print("%-10s %s" % (status, detail))
        sys.exit(0 if status == "UNCHANGED" else 1)
    elif cmd == "review":
        found = review(dirs[0])
        for i, rid, why, line in found:
            print("FLAG  line %d  %s: %s\n        %s" % (i, rid, why, line))
        print("%s: %d finding(s)" % (name_of(dirs[0]), len(found)))
        sys.exit(1 if found else 0)
    elif cmd == "install":
        d = dirs[0]
        status, detail = check(d)
        found = review(d)
        print("hash check  %-10s %s" % (status, detail))
        print("text review %d finding(s)" % len(found))
        for i, rid, why, line in found:
            print("  line %d %s: %s" % (i, rid, why))
        if status != "UNCHANGED" or found:
            print("REFUSED: %s was not installed" % name_of(d))
            sys.exit(1)
        dest = os.path.join(ROOT, os.environ.get("SKILLS_DEST", "operator/.claude/skills"), name_of(d))
        os.makedirs(dest, exist_ok=True)
        shutil.copy(os.path.join(d, "SKILL.md"), os.path.join(dest, "SKILL.md"))
        print("installed %s" % os.path.relpath(os.path.join(dest, "SKILL.md"), ROOT))
    else:
        sys.exit(__doc__)


main()
