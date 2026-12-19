#!/usr/bin/env python3
"""headless/make_plugin.py: build the operator as ONE bundle (module 10). Standard library only.

  make_plugin.py build [--version 1.0.0] [--out dist]   write <out>/aiops-operator (the plugin) and <out>/marketplace (a one-plugin marketplace)
  make_plugin.py list  [--out dist]                    list the files of the plugin with their sha256, so a reviewer can read what ships

What goes in: the finished skills (the prepared copy where the course has one, else the template), the two subagents from headless/agents.json,
the hooks (refuse before a call, redact and record after it) with their redaction rules, and OPERATOR.md. What stays out: tokens, kubeconfig,
agent.env, runs/, the tools themselves (ctx, itsm, remediate ...): the plugin carries procedures and policy, the team's own bin/ carries the tools.
The layout follows https://code.claude.com/docs/en/plugins/create : .claude-plugin/plugin.json, skills/<name>/SKILL.md, agents/<name>.md, hooks/hooks.json."""
import glob
import hashlib
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = ["triage-incident", "investigate-root-cause", "find-similar-incidents", "write-postmortem", "capacity-review",
          "runbook-rollback-deployment", "runbook-restart-deployment", "runbook-flag-off", "itsm-ticket-lifecycle"]
NAME, MARKET = "aiops-operator", "aiops-team"


def skill_source(name):
    prepared = sorted(glob.glob(os.path.join(ROOT, "data", "seed", "prepared", "m[0-9]-%s.SKILL.md" % name)))
    path = prepared[0] if prepared else os.path.join(ROOT, "operator", "skills-template", name, "SKILL.md")
    text = open(path).read()
    if "TODO(you)" in text:
        raise SystemExit("FAIL  %s still has a TODO(you) line and no prepared copy exists" % path)
    return text


def agent_md(name, spec):
    tools = ", ".join(spec["tools"])
    desc = spec["description"].replace("\n", " ")
    return "---\nname: %s\ndescription: %s\ntools: %s\nmodel: %s\n---\n\n%s\n" % (name, desc, tools, spec.get("model", "inherit"), spec["prompt"])


def hooks_json():
    run = lambda script: 'OPERATOR_REDACTION="${CLAUDE_PLUGIN_ROOT}/hooks/redaction.json" python3 "${CLAUDE_PLUGIN_ROOT}/hooks/%s"' % script
    ev = lambda script: [{"matcher": "*", "hooks": [{"type": "command", "command": run(script)}]}]
    return {"hooks": {"PreToolUse": ev("pre-tool.py"), "PostToolUse": ev("post-tool.py"), "PostToolUseFailure": ev("post-tool.py")}}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


def build(version, out):
    plug = os.path.join(out, NAME)
    for d in (plug, os.path.join(out, "marketplace")):
        shutil.rmtree(d, ignore_errors=True)
    write(os.path.join(plug, ".claude-plugin", "plugin.json"), json.dumps(
        {"name": NAME, "version": version, "description": "The Astronomy Shop operations agent: read-only skills, triage and root cause subagents, and the hooks that refuse and redact.",
         "author": {"name": "Astronomy Shop platform team"}}, indent=2) + "\n")
    for s in SKILLS:
        write(os.path.join(plug, "skills", s, "SKILL.md"), skill_source(s))
    for n, spec in json.load(open(os.path.join(ROOT, "headless", "agents.json"))).items():
        write(os.path.join(plug, "agents", n + ".md"), agent_md(n, spec))
    write(os.path.join(plug, "hooks", "hooks.json"), json.dumps(hooks_json(), indent=2) + "\n")
    for f in ("pre-tool.py", "post-tool.py", "redact.py"):
        shutil.copy(os.path.join(ROOT, "operator", "hooks", f), os.path.join(plug, "hooks", f))
    shutil.copy(os.path.join(ROOT, "govern", "redaction.json"), os.path.join(plug, "hooks", "redaction.json"))
    shutil.copy(os.path.join(ROOT, "operator", "OPERATOR.md"), os.path.join(plug, "OPERATOR.md"))
    write(os.path.join(plug, "README.md"), "# aiops-operator %s\n\nSkills, two subagents (triage, rca) and the hooks of the Astronomy Shop operations agent.\n"
          "The tools the skills call (ctx, incidents, itsm, remediate ...) come from the team's own bin/ on PATH. Put OPERATOR.md in the project's CLAUDE.md.\n"
          "Install: /plugin install aiops-operator --marketplace <owner>/<repo>, or claude plugin install aiops-operator@aiops-team after claude plugin marketplace add <path>.\n"
          "Review: python3 headless/make_plugin.py list\n" % version)
    mp = os.path.join(out, "marketplace")
    shutil.copytree(plug, os.path.join(mp, "plugins", NAME))
    write(os.path.join(mp, ".claude-plugin", "marketplace.json"), json.dumps(
        {"name": MARKET, "owner": {"name": "Astronomy Shop platform team"},
         "plugins": [{"name": NAME, "source": "./plugins/" + NAME, "description": "The operations agent bundle", "version": version}]}, indent=2) + "\n")
    print("built %s %s: %d skills, %d agents, 3 hook events" % (plug, version, len(SKILLS), 2))
    print("marketplace: %s" % mp)


def listing(out):
    plug = os.path.join(out, NAME)
    for p in sorted(glob.glob(os.path.join(plug, "**", "*"), recursive=True) + glob.glob(os.path.join(plug, ".claude-plugin", "*"))):
        if os.path.isfile(p):
            print("%s  %s" % (hashlib.sha256(open(p, "rb").read()).hexdigest()[:12], os.path.relpath(p, plug)))


def main(a):
    out = a[a.index("--out") + 1] if "--out" in a else os.path.join(ROOT, "dist")
    version = a[a.index("--version") + 1] if "--version" in a else "1.0.0"
    if a[1:2] == ["build"]:
        build(version, out)
    elif a[1:2] == ["list"]:
        listing(out)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
