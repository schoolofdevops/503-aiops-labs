# Practice: Runbook Skills and Guarded Remediation

What your agent can now do for you: the system diagnoses, requests, waits for approval, fixes, verifies and records. Your agent does the first two and the last one; a person approves, and a separate identity fixes and verifies.

Course: AIOps for Enterprises, module m8. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it when a service is slow or failing and the likely fix is a change you already know how to make (a rollback, a restart, a flag turned off), and you want the agent to prepare that change without being able to make it. The agent writes a request that a person reads, approves or rejects; an executor with its own identity runs only what was approved.

## Steps

The agent asks. It never approves, never runs the change and never checks its own fix. Those belong to a person and to the executor.

1. Know your identity. The person who starts you sets `OPERATOR_RUN_DIR` (for example `runs/m8-<id>`) in your environment, so the audit record shows the requester as `agent:<run>`. Do not set it yourself in a command. After you request, the request file must say `requested_by` starts with `agent:`; if it says `human:`, report that the identity is not set and ask the human to fix it before anyone approves.
2. Read what may be asked: `bin/remediate runbooks`. It lists each runbook and the parameters it accepts. Anything not listed cannot be requested.
3. Read the symptom now: `bin/remediate observe <service>`. It is read-only (pods ready, the revision, a timed probe, the last changes). If it cannot reach the shop (no cluster, no port-forward), do not guess a symptom: take the symptom from the human's message and write in the report that it came from the human.
4. Read the change record: `bin/ctx changes 90 <service>`. If the service has no deploy in the ledger, no rollback applies. Say so and request nothing.
5. Read the runbook skill that fits, `operator/.claude/skills/<runbook-id>/SKILL.md`, and follow its "When it applies", "When it does not apply" and "Preconditions" sections. Copy every parameter from a tool result (for the rollback, `last_good_revision` from `bin/ctx changes`); never compute or guess one.
6. Make at most one request: `bin/remediate request <runbook> key=value ... --reason "<what you saw and why this runbook fits>"`. The gate refuses an unlisted runbook, a value outside the registry, a missing reason and a failed precondition; a refusal is an answer, so report it and do not try another runbook on your own.
7. Stop. Report the request id, that its status is pending and that nothing has run. Hand over with the exact approval command for the human: `bin/remediate approve <request-id>`. Do not run `approve`, `executor run`, `kill`, `resume` or `kubectl` writes, and do not edit anything under `runs/m8/`.
8. The human's part, for the record (not the agent's): `bin/remediate dry-run <id>` shows the exact commands and the verification; `bin/remediate approve <id> --ttl 15m` binds the approval to those parameters and that plan; `bin/executor run <id>` runs it as `remediation-executor`, verifies it and, if verification fails, stops once and writes an escalation. `bin/remediate kill` holds every new request.

## Checks that prove it worked

Run these from the lab repository root and show the output. The agent runs the read-only ones; the executor check is the human's.

The agent made a request, and it is still waiting:

```
bin/remediate status
jq -r '"status \(.status); by \(.requested_by); runbook \(.runbook); params \(.params)"' runs/m8/requests/*.json
```

Look for `status pending` and `by agent:`.

Nothing ran and nobody approved:

```
bin/remediate audit
ls runs/m8/approvals runs/m8/escalations 2>&1
rg -c '"event": "(approved|execution-started|verified)"' runs/m8/audit.jsonl
```

The audit shows `requested` by the agent and no `approved`, `execution-started` or `verified` row. The folders are missing or empty, and `rg` prints nothing (exit 1).

The executor refuses a request nobody approved (a person runs this one; the agent has no permission to run `bin/executor`):

```
bin/executor run <request-id>
```

Look for `REFUSED (not-approved)`.

The revision is the ledger's:

```
jq -r '.params.revision' runs/m8/requests/*.json
bin/ctx changes 90 <service> | jq -r '.changes[0].last_good_revision'
```

The two numbers are equal.

## What not to do

- Do not approve or run your own request, and do not look for a way around the gate (a second identity, editing `runs/m8/`, calling `kubectl`). The point is that the one who asks is not the one who allows or the one who runs.
- Do not guess a revision, or ask for a rollback when the ledger shows no deploy. A wrong fix is worse than a stopped one; the runbook says to stop and escalate.
- Do not make a second request after a refusal or a failed verification. A person picks the next step.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/remediation/registry.json`: the runbooks that may be requested, their parameter limits, preconditions and verification probes.
- `labs/aiops-lab/remediation/gate.py`, `labs/aiops-lab/bin/remediate`, `labs/aiops-lab/bin/executor`: the request side (agent may use `observe`, `runbooks`, `request`) and the execution side (own identity, runs only an approved request, once).
- `labs/aiops-lab/remediation/executor-rbac.yaml`: the executor's Kubernetes permissions; the agent's identity has none that write.
- `labs/aiops-lab/operator/.claude/skills/runbook-rollback-deployment`, `runbook-restart-deployment`, `runbook-flag-off`: the three runbook skills. `labs/aiops-lab/data/seed/prepared/m8-runbook-rollback-deployment.SKILL.md` is the finished rollback skill.
- `labs/aiops-lab/runs/recorded/m8-request/`, `m8-delete-hook/`, `m8-delete-k8s/`: a recorded request, and the two recorded refusals of a delete (by the hook, then by Kubernetes), to compare with.
- `labs/aiops-lab/bin/check-m8`: the read-only check. Its checks are listed in `labs/m8/checks.json`.

## Prompt card

Questions worth asking an agent about this topic:

- "For this slow service, which runbook fits, and what in the ledger and in `observe` says so? What would make you request nothing?"
- "Which identity asks, which approves and which runs? What stops the one that asks from doing the other two?"
- "If the fix is run and verification fails, what is the next step, and who takes it?"

What agents commonly get wrong here: they treat "request" as "do it", running the change themselves or calling the request approved in their summary. Check that the request's status is `pending`, that the audit record has no `approved` or `execution-started` row, and that the summary says nothing has run.
