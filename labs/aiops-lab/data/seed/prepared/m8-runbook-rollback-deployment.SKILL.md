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

- No deploy of the service is recorded in the ledger: there is nothing to roll back to, and a rollback would invent a revision.
- The cause is a flag, a dependency or a capacity limit, not the release: a rollback does not change them. Say so and stop.

## Preconditions

- The revision is the `last_good_revision` of the latest deploy that `ctx changes 90 <service>` printed. Never guess or compute one.
- `remediate observe <service>` in this run shows the symptom now, so you are not rolling back a service that has already recovered.

## Request

Run exactly one command, with the revision the ledger gave:

```
remediate request runbook-rollback-deployment service=<service> revision=<last_good_revision> --reason "<what you saw and why a rollback fits>"
```

Then stop. The request is not approved until a person approves it. Report the request id.

## Verify

The executor checks that the Deployment has all pods ready and that the service answers inside its time limit. You do not run this check. When asked afterwards, run `remediate observe <service>` and report what it prints.

## If verification fails

- Stop. Do not request another runbook on your own.
- Escalate to a person: the symptom you saw, the revision you asked for, and what `remediate observe <service>` prints now.
