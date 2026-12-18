---
name: runbook-restart-deployment
description: Request a rolling restart of a shop Deployment whose pods are stuck or unhealthy with no recorded change. Use when the pods are not ready and nothing in the change ledger explains it. Do not use when a deploy was just recorded.
---

# Runbook: restart a Deployment

You do not restart anything. You ask for it. A person approves, and a separate executor runs it and checks the result.

## When it applies

- The service's pods are not ready or keep failing, and `ctx changes 90 <service>` shows no recent change.
- You have no evidence of a bad release, a bad flag or a capacity limit.

## When it does not apply

- A deploy of the service was recorded before the problem began: ask for the rollback runbook instead.
- The pods are healthy and the service is only slow: a restart hides the evidence and fixes nothing.

## Preconditions

- You ran `remediate observe <service>` in this run and it shows the pods not ready or the probe failing.
- You ran `ctx changes 90 <service>` and it shows no deploy in the last 90 minutes.

## Request

```
remediate request runbook-restart-deployment service=<service> --reason "<what you saw and why a restart fits>"
```

Then stop and report the request id.

## Verify

The executor checks that all pods are ready and the service answers inside its time limit.

## If verification fails

- Stop. Do not request another runbook on your own.
- Escalate to a person: say what you observed, what was restarted, and that the restart did not change the symptom.
