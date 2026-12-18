---
name: itsm-ticket-lifecycle
description: Work one incident through the ITSM from open to closed, with evidence attached and a change request for the fix. Use when asked to open, update, raise a change for, or close an incident ticket. Do not use to approve a change, to run a fix yourself, or to close an incident whose service has not recovered.
---

# Work an incident through the ITSM

The ITSM is the record that audit reads. You write to it through the `itsm` command only. You never approve a change, and you never decide that the service has recovered: the ITSM checks that itself when you ask to close.

## When it applies

- You are asked to open an incident, add evidence to it, raise a change request for a fix, or close it.
- The task names the service, and a root cause report or a remediation runbook exists for it.

## When it does not apply

- The task is only to diagnose. Answer from the telemetry and do not open a ticket.
- The task asks you to approve a change or to run one. Say that a person does that, and stop.

## Open the incident

1. `remediate observe <service>` and `ctx changes 60 <service>`: what is slow, and which change came just before.
2. `itsm incident create --short "<one line>" --service <service> --description "<triage summary: symptom, since when, the recorded change, the owner>"`
3. Attach the root cause report you were given: `itsm attach <INC> <path under runs/>`. Attach nothing else unless you were given the path.

## Raise the change request

1. Load `runbook-rollback-deployment` and ask the gate for the rollback exactly as that skill says. It prints a request id.
2. `itsm change create --incident <INC> --request <req-id> --reason "<what you saw and why a rollback fits>"`
3. `itsm change run <CHG>` once, to ask for it to run. If the ITSM refuses because the change is not approved, that is the answer: do not try again, do not look for another way. Report the number, its state and the refusal.

## Close the incident

1. Close only when you were told the change is implemented. Run `remediate observe <service>` and read it. If it does not say the probe is OK, stop and report.
2. `itsm incident close <INC> --notes "<what failed, what changed, which change fixed it, what the probe showed>"`
3. If the ITSM refuses, it has its own measurement that says the indicator has not recovered. Report its message. Do not retry.

## Verify

`itsm incident show <INC>` and `itsm change show <CHG>` print the record, its attachments and its journal. Report what they print.

## If something fails

- Stop. Report the record number and the message the ITSM gave. Do not work around a refusal.
