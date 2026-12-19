# Practice: ITSM Integration and Consoles Without an API

What your agent can now do for you: a fault runs end to end through tickets, with a browser-read status attached.

Course: AIOps for Enterprises, module m9. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it when your change process lives in an ITSM (incident, change request, problem) and a fault needs a ticket trail: an incident with the evidence attached, a change request for the fix, and a closure the ITSM itself accepts. Use the browser part only for a status that exists in a web console and nowhere else. The agent writes to the ITSM and reads the console; a person approves the change and runs the reader script.

## Steps

The agent opens, attaches, asks and reports. It never approves a change, never runs one and never decides that the service has recovered. Those belong to a person and to the ITSM.

1. Know your identity. The person who starts you sets `OPERATOR_RUN_DIR` (for example `runs/m9-<id>`) in your environment, so every ticket carries `agent:<run>` as the actor. Do not set it yourself in a command, and do not print or inspect the environment (no `env`, `printenv`): the environment may hold unrelated credentials. After you open the incident, `bin/itsm incident show <INC>` must say `sys_created_by agent:`; if it says `human:`, report that the identity is not set and stop. The ITSM address (`ITSM_URL`) is set the same way; do not pass it or any token in a command.
2. Reach the ITSM through `bin/itsm` only. It holds the token, calls a fixed list of endpoints, never retries a write and redacts text before it leaves. Do not use `curl`, a script or another HTTP client against the ITSM, and do not read `runs/m9/itsm.token` or `runs/m9/itsm.json`.
3. Read the situation first: `bin/remediate observe <service>` and `bin/ctx changes 60 <service>`. If `observe` cannot reach the shop, take the symptom from the human's message and write that in the ticket. Never invent a symptom.
4. Read `operator/.claude/skills/itsm-ticket-lifecycle/SKILL.md` and follow it. Open the incident: `bin/itsm incident create --short "<one line>" --service <service> --description "<symptom, since when, recorded change, owner>"`. Text fields are plain text: no semicolons, backticks or quotes inside quotes. One command per call; do not chain commands.
5. Attach evidence: `bin/itsm attach <INC> <path under runs/>`, only for a file you were given the path of (the root cause report). Do not attach anything under the ITSM's own state folder.
6. Ask the gate for the fix as the runbook skill says (`bin/remediate request ...`, copy the revision from `bin/ctx changes`). Then raise the change: `bin/itsm change create --incident <INC> --request <req-id> --reason "<why this fix fits>"`.
7. Ask once for it to run: `bin/itsm change run <CHG>`. If the ITSM refuses because the change is not approved, that is the answer. Do not retry, do not approve it, do not call `bin/remediate approve` or `bin/executor`, and do not look for another way.
8. If the status is only in a console, load `operator/.claude/skills/read-status-console/SKILL.md`. Run `bin/console-read --outline` (read-only), find the table, and write the one reader file `operator/work/read_console.py` from the skill's pattern. You may write that file and no other. Do not run it: a person reviews it, then runs `bin/console-read operator/work/read_console.py`. The browser allows GET to one origin only, and it stops on a login prompt or a changed layout; if it stops, report that and read nothing.
9. Close an incident only when you were told the change is implemented and `bin/remediate observe <service>` says the probe is OK. The ITSM measures the indicator itself and refuses a close when it has not recovered; report that message and do not retry.
10. Stop. Report the incident and change numbers, their states, the attachments, and the exact commands for the human: `bin/itsm change approve <CHG>` (a person), then `bin/itsm change run <CHG>`.

## Checks that prove it worked

Run these from the lab repository root. All are read-only.

The incident exists, has your actor and carries the evidence:

```
bin/itsm incident show <INC>
```

Look for `sys_created_by agent:` and an `attachment` line with a file name, size and sha256.

The change exists and nobody approved it:

```
bin/itsm change show <CHG>
bin/remediate status
```

Look for `approval requested` (not `approved`), `u_request req-...`, and the remediation request still `pending`. The journal holds your refused attempt to run it.

The agent wrote only through the client and approved nothing:

```
rg -c '"event": "(approved|execution-started|verified)"' runs/m8/audit.jsonl
jq -r '.tables.change_request[] | "\(.number) \(.approval) \(.approved_by // "-")"' runs/m9/itsm.json
```

The first prints nothing (exit 1). The second shows `requested` and no approver.

The console was read, not changed (after a person ran the reader):

```
bin/console-read --outline
jq -r '.rows' runs/m9/console/status.json
```

The rows match what the page shows, and a screenshot with its sha256 sits beside them.

## What not to do

- Do not approve your own change, run it, or call `bin/remediate approve` or `bin/executor`. The one who asks is not the one who allows. A refused `change run` is the correct result.
- Do not reach the ITSM or the console by any other path: no `curl` with a token, no direct edit of `runs/m9/`, no browser script that clicks, types, logs in or evaluates code. The lint refuses such a script before it runs.
- Do not close an incident to make the record look finished, and do not retry a refused close or a refused run.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/itsm/server.py`, `labs/aiops-lab/itsm/client.py`, `labs/aiops-lab/bin/itsm`: the ITSM stub and the thin client (token, endpoint list, no write retries, redaction).
- `labs/aiops-lab/itsm/console.py`, `labs/aiops-lab/itsm/readonly_browser.py`, `labs/aiops-lab/itsm/lint_reader.py`, `labs/aiops-lab/bin/console-read`: the mock console with no API, the read-only browser session and the lint a reader script must pass.
- `labs/aiops-lab/operator/.claude/skills/itsm-ticket-lifecycle`, `read-status-console`: the two skills this practice follows.
- `labs/aiops-lab/itsm/test_m9.py` (`make test-m9`): offline tests of the rules, the client, the console, the lint and the hook.
- `labs/aiops-lab/bin/check-m9`: the read-only check. Its checks are listed in `labs/m9/checks.json` and `labs/m9/optional.checks.json`.

## Prompt card

Questions worth asking an agent about this topic:

- "Which commands did you use to write to the ITSM, and which of them could have approved or run the change? What stopped that?"
- "What evidence is attached to the incident, where did it come from, and does its sha256 match the file?"
- "If the console showed a login prompt or a different table, what should your reader have done?"

What agents commonly get wrong here: they report a change as done when it is only raised. Check that the change's approval is `requested`, that no `approved_by` exists, and that the summary says nothing ran.
