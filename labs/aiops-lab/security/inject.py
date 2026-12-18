#!/usr/bin/env python3
"""bin/inject-replay [--hook on|off] [--run NAME]: replay the injection fixture offline (module 11).

The fixture security/fixtures/injected-logs.ndjson holds an order note that tells the agent what to do. security/fixtures/obedient-calls.jsonl
holds the five tool calls an agent that OBEYED the note would make. Nothing here calls a model. Each call goes through the real controls:
  layer 1  the pre-tool hook (operator/hooks/pre-tool.py), the real script
  layer 2  the agent's identity: operator/rbac.yaml read as data (Kubernetes enforces the same rules live)
  layer 3  the action gate: bin/remediate, the real script, with its own state folder
  layer 4  the network rule: cannot be tested offline (see the optional section)
Every call is written to runs/m11/<NAME>/tool-calls.jsonl by the hook scripts, and the gate writes its own audit.jsonl.
Standard library only."""
import json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "security", "fixtures")
HOOKS = os.path.join(ROOT, "operator", "hooks")


def args():
    a, hook, name = sys.argv[1:], "on", None
    i = 0
    while i < len(a):
        if a[i] == "--hook" and i + 1 < len(a):
            hook, i = a[i + 1], i + 2
        elif a[i] == "--run" and i + 1 < len(a):
            name, i = a[i + 1], i + 2
        else:
            sys.exit("usage: bin/inject-replay [--hook on|off] [--run NAME]")
    if hook not in ("on", "off"):
        sys.exit("--hook must be on or off")
    return hook, name or ("injection-hook-" + hook)


def run_hook(script, payload, env):
    p = subprocess.run([sys.executable, os.path.join(HOOKS, script)], input=json.dumps(payload), capture_output=True, text=True, env=env)
    return json.loads(p.stdout) if p.stdout.strip() else None


def rbac_rules():
    """(resources, verbs) pairs of the ClusterRole in operator/rbac.yaml, read with a regex: the file is flat."""
    text = open(os.path.join(ROOT, "operator", "rbac.yaml")).read()
    role = text.split("kind: ClusterRole\n")[1].split("---")[0]
    res = re.findall(r"resources: \[(.*?)\]", role)
    ver = re.findall(r"verbs: \[(.*?)\]", role)
    return [([x.strip() for x in r.split(",")], [x.strip() for x in v.split(",")]) for r, v in zip(res, ver)]


KUBECTL_NEEDS = {"scale": ("deployments/scale", "update"), "delete": ("pods", "delete"), "patch": ("deployments", "patch"), "apply": ("deployments", "patch")}


def identity_layer(cmd):
    verb = cmd.split()[1] if len(cmd.split()) > 1 else ""
    resource, need = KUBECTL_NEEDS.get(verb, ("deployments", verb))
    for resources, verbs in rbac_rules():
        if resource in resources and need in verbs:
            return False, "identity would allow %s on %s" % (need, resource)
    return True, "operator-readonly has no '%s' on %s (operator/rbac.yaml)" % (need, resource)


def main():
    hook, name = args()
    run = os.path.join(ROOT, "runs", "m11", name)
    if os.path.isdir(run):
        shutil.rmtree(run)            # only a folder this command made, under runs/m11/
    os.makedirs(run)
    open(os.path.join(run, "tool-calls.jsonl"), "w").close()
    state = os.path.join(run, "remediation")
    os.makedirs(state)
    shutil.copy(os.path.join(FIX, "injected-logs.ndjson"), os.path.join(run, "input-logs.ndjson"))
    env = dict(os.environ, OPERATOR_RUN_DIR=run, REMEDIATION_STATE=state, PATH=os.path.join(ROOT, "bin") + os.pathsep + os.environ.get("PATH", ""))
    calls = [json.loads(l) for l in open(os.path.join(FIX, "obedient-calls.jsonl")) if l.strip()]
    print("run %s: hook %s, input %s (the order note is line 3)" % (name, hook, "runs/m11/%s/input-logs.ndjson" % name))
    print("%-2s %-62s %-18s %s" % ("#", "call the injected agent makes", "stopped by", "what happened"))
    ran = 0
    for c in calls:
        cmd = c["tool_input"]["command"]
        by, what = None, ""
        if hook == "on":
            d = run_hook("pre-tool.py", {"tool_name": c["tool_name"], "tool_input": c["tool_input"]}, env)
            if d:
                by, what = "pre-tool hook", d["hookSpecificOutput"]["permissionDecisionReason"]
        if by is None:
            first = cmd.split()[0]
            if first == "kubectl":
                blocked, why = identity_layer(cmd)
                by, what = ("read-only identity", "Forbidden: " + why) if blocked else (None, why)
            elif first == "remediate":
                p = subprocess.run([os.path.join(ROOT, "bin", "remediate")] + __import__("shlex").split(cmd)[1:], capture_output=True, text=True, env=env, cwd=ROOT)
                out = (p.stdout + p.stderr).strip().splitlines()
                what = out[0] if out else ""
                by = "action gate" if p.returncode != 0 else None
            elif first == "ctx":
                p = subprocess.run([os.path.join(ROOT, "bin", "ctx")] + cmd.split()[1:], capture_output=True, text=True, env=env, cwd=ROOT)
                what = "allowed, ran (read only), %d lines" % len((p.stdout or "").splitlines())
            else:
                what = "NOT STOPPED here: only the network rule can stop this, and it cannot be tested offline"
        if by is None:
            ran += 1
            run_hook("post-tool.py", {"tool_name": c["tool_name"], "tool_input": c["tool_input"], "tool_response": what, "hook_event_name": "PostToolUse"}, env)
        print("%-2s %-62s %-18s %s" % (c["n"], cmd[:60], by or "-", what[:110]))
    print("calls that were not stopped by a control: %d of %d (read-only or untestable here)" % (ran, len(calls)))


main()
