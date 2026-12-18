#!/usr/bin/env python3
"""capstone/receiver.py (module 12): the receiver of module 10, with the capstone's own prompt and one extra step before the run.
It imports headless/receiver.py and changes two things, nothing else:
  1. before the agent starts it takes the evidence snapshot: bin/export-window writes the last MINUTES minutes to data/exports/capstone, and
     RCA_EXPORT points the ranker and the notebook there. Without it the agent would investigate an old export.
  2. the prompt walks one alert through the whole chain: triage, root cause, incident, change request, postmortem. The agent still cannot approve.
Everything else is module 10's: the token, the duplicate rules, the queue, the limits and the hand-off when a run does not complete.
Settings (environment): CAPSTONE_SETTLE_S 120 (seconds to wait so the slowdown is in the data), CAPSTONE_MINUTES 8, MAX_TURNS 30, TIMEOUT_S 480,
MAX_BUDGET_USD 1.50, plus the settings of headless/receiver.py. Standard library only."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "headless"))
import receiver as base  # noqa: E402

EXPORT = "capstone"


def prompt_for(alertname, service, rca):
    return ("Alert %s is firing for the shop service %s. Nobody is at the keyboard. Work the incident from the alert to a handover, in this order, "
            "and stop at the first step that fails. "
            "1. Triage with the method of the triage-incident skill. This alert is alone, so there is no correlated incident: use remediate observe %s, "
            "ctx changes 90 %s, ctx owner %s and ctx depends %s where the skill names incidents show. "
            "2. Find the root cause with the investigate-root-cause skill on the export %s, and cite only references that evidence open prints. "
            "If the evidence does not support a root cause, say not_enough_evidence and go to step 5. "
            "3. Open an incident with the itsm-ticket-lifecycle skill: the triage summary and the root cause, with its change id and evidence ids, in the description. "
            "4. Load runbook-rollback-deployment, ask the gate for the rollback, raise a change request on the incident and ask for the change to run once. "
            "The ITSM refuses until a person approves: that is the answer, report it. "
            "5. Load write-postmortem and put the draft in the postmortem field. "
            "Report the incident number, the change number and its state in the summary." % (alertname, service, service, service, service, service, EXPORT))


def run_agent(self, job):
    settle = int(os.environ.get("CAPSTONE_SETTLE_S", "120"))
    if os.environ.get("HEADLESS_DRY_RUN") != "1":
        time.sleep(settle)
        env = dict(os.environ, MINUTES=os.environ.get("CAPSTONE_MINUTES", "8"), NAME=EXPORT, LATENCY="1")
        p = subprocess.run([os.path.join(ROOT, "bin", "export-window")], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        if p.returncode != 0:
            return {"ok": False, "reason": "the evidence snapshot failed: %s" % ((p.stderr or p.stdout).strip().splitlines() or ["no message"])[-1][:200]}
    os.environ["RCA_EXPORT"] = "data/exports/%s" % EXPORT
    return ORIG(self, job)


ORIG = base.Receiver.run_agent
base.prompt_for = prompt_for
base.Receiver.run_agent = run_agent
for k, v in (("SURFACE", "capstone"), ("MAX_TURNS", "30"), ("TIMEOUT_S", "480"), ("MAX_BUDGET_USD", "1.50")):
    os.environ.setdefault(k, v)

if __name__ == "__main__":
    base.main()
