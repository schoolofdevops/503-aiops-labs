---
name: runbook-flag-off
description: Request that one feature flag in flagd is turned off, when the evidence says a flag causes the problem. Use only for a flag the registry lists. Do not use to guess: a flag is the cause only if something you observed points to it.
---

# Runbook: turn a feature flag off

You do not change a flag. You ask for it. A person approves, and a separate executor runs it and checks the result.

## When it applies

- A restart did not fix the service, or a person tells you which flag was turned on.
- The flag is one the registry lists (`remediate runbooks`).

## When it does not apply

- You only suspect a flag and nothing you observed points to it: report that, and ask a person.
- The flag is not in the registry: the request will be refused, and you do not try another spelling.

## Preconditions

- The registry lists the flag, and a person or an earlier failed fix points to it.
- The service the flag affects is the one that is unhealthy (`remediate observe <service>`).

## Request

```
remediate request runbook-flag-off flag=<flag> --reason "<what points to this flag>"
```

Then stop and report the request id.

## Verify

The executor checks that all pods of the affected service are ready and that it answers inside its time limit.

## If verification fails

- Stop. Do not request another runbook on your own.
- Escalate to a person with what you observed and which flag you asked to turn off.
