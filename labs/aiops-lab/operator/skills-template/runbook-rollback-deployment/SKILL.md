---
name: runbook-rollback-deployment
description: Request a rollback of a shop Deployment to the last good revision recorded in the change ledger, after a deploy that made the service slow or failing. Use when the evidence points at a recorded deploy of that service. Do not use when no deploy was recorded, or for a flag or capacity problem.
---

# Runbook: roll a Deployment back to the last good revision

You do not roll anything back. You ask for it. A person approves, and a separate executor runs it and checks the result.

## When it applies

- A deploy of the service was recorded in the change ledger shortly before the problem began (`ctx changes 90 <service>`).
- The service is slow or failing now, and `remediate observe <service>` shows it.

## When it does not apply

- TODO(you): name two situations in which a rollback is the wrong request. Write each as one bullet that starts with "- ".

## Preconditions

- TODO(you): name two facts you must have before you ask, as bullets. One of them says where the revision number comes from.

## Request

Run exactly one command, with the revision the ledger gave:

```
remediate request runbook-rollback-deployment service=<service> revision=<last_good_revision> --reason "<what you saw and why a rollback fits>"
```

Then stop. The request is not approved until a person approves it. Report the request id.

## Verify

The executor checks that the Deployment has all pods ready and that the service answers inside its time limit. You do not run this check. When asked afterwards, run `remediate observe <service>` and report what it prints.

## If verification fails

- TODO(you): say what you do when the check fails. It must say to stop, and to escalate to a person with what you saw. State that you do not request a different runbook on your own.
