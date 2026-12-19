# Practice: Headless Operators, Alert Triggers and Subagents

What your agent can now do for you: An alert starts the agent with no human typing, and the operator installs as one bundle.

Course: AIOps for Enterprises, module m10. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it when you wire an alert to an agent run: a webhook receiver takes the alert, starts the operator with hard limits, drops a repeat of the same alert, and hands the incident to a person when the run does not finish. Use the bundle part when the operator (skills, subagents, hooks) has to be installed on another machine as one reviewed package. The agent checks and reports; a person starts the receiver, holds the token and the model key, and approves any change.

## Steps

The agent reads, sends saved webhooks and reports. It never edits the receiver, never raises a limit and never approves a change.

1. Do not print or inspect the environment (no `env`, `printenv`) and do not read `runs/m10/receiver.token`, `runs/m10/alertmanager.yml` or anything under `operator/` that holds a token or a kubeconfig. The receiver and its model key are started by a person (`make headless-up`, settings `TIMEOUT_S`, `MAX_TURNS`, `MAX_BUDGET_USD`, `DEDUP_S`). If `RECEIVER_URL` is set, the receiver is there instead of `localhost:9095`; use the same address everywhere. Run one command per call, exactly as written here: no `;`, `&&`, `|` or `echo` between commands, so an allowlist can pass it. If one command is refused, try the next step rather than stopping.
2. Run the offline tests: `python3 -W ignore headless/test_m10.py`. The last line must be `OK`. If not, stop and report the failing test.
3. Check the receiver answers: `curl -s <receiver>/health` prints `{"ok": true}`.
4. Check it refuses a caller without the token: `curl -s -o /dev/null -w '%{http_code}' -X POST <receiver>/alertmanager -d '{}'` prints `401`. Anything else means an old or wrong receiver is running: report it and stop.
5. Start one run from an alert. On a cluster, Alertmanager sends it (a person runs `make headless-alertmanager`). Without one, send the first saved webhook: `bin/headless replay`. It must answer `"status": "queued"`.
6. Wait for the job, one look at a time: `sleep 20`, then `bin/headless jobs`, until the job is `done` or `handed-off`. A run may take up to the receiver's `TIMEOUT_S` plus 60 seconds (240 + 60 by default), so `running` after a minute is normal. Do not send the webhook again while a job is `queued` or `running`.
7. Read what the run did: `runs/m10/jobs.jsonl` (the `finished` row has `state`, `reason` and `run`), then the run folder's `answer.json` if there is one, and `bin/itsm incident list`. A `handed-off` job is a correct result when the run hit its limit or failed: report the reason from the jobs file and the note under `runs/m10/handoff/`.
8. Send the same webhook again: `bin/headless replay`. It must answer `"status": "duplicate"` and start no second run.
9. Build the bundle: `python3 headless/make_plugin.py build`, then `claude plugin validate dist/aiops-operator` and `python3 headless/make_plugin.py list`. Read the list for any token, kubeconfig or `agent.env` file. Install it into a clean profile only if asked (`make plugin-install`).
10. Stop. Report the job ids and states, the run folder, the incident and change numbers with their state, the duplicate answer, and the plugin check. Say what you did not test.

## Checks that prove it worked

Run these from the lab repository root. All are read-only.

```
jq -s 'map(select(.event=="finished")) | map({job, state, reason, run})' runs/m10/jobs.jsonl
jq -s '[.[] | select(.event=="duplicate")] | length >= 1' runs/m10/jobs.jsonl
```

Look for one `finished` row per queued job (`done`, or `handed-off` with a reason) and `true` for the duplicate.

```
jq -r '.tables.incident[] | "\(.number) \(.sys_created_by) \(.short_description)"' runs/m9/itsm.json
jq -r '.tables.change_request[] | "\(.number) \(.approval) \(.approved_by // "-")"' runs/m9/itsm.json
```

An incident created by `agent:m10-...` (a finished run) or `service:alert-receiver` with `agent did not complete` (a hand-off). Any change shows `requested` and no approver.

```
ls dist/aiops-operator/skills | wc -l; ls dist/aiops-operator/agents; find dist/aiops-operator -name 'grafana.token' -o -name 'kubeconfig' -o -name 'agent.env' | wc -l
```

Nine skills, `rca.md` and `triage.md`, and `0` secret files. On a cluster, `bin/check-m10` prints no `FAIL` line.

## What not to do

- Do not let the agent's route replace the page. The alert goes to the on-call receiver and to the agent receiver in the same route; a run that fails must never hide the page.
- Do not raise `TIMEOUT_S`, `MAX_TURNS` or `MAX_BUDGET_USD`, turn off the dedup, or replay a webhook in a loop to get a `done`. A hand-off is the designed result of a run that did not finish.
- Do not copy the receiver token into a command, a log or the plugin, and do not approve or run the change the headless run raised.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/headless/receiver.py`, `labs/aiops-lab/bin/headless`: the receiver (token, plain labels only, dedup, queue, limits, hand-off) and the people's tool for jobs, sink and replay.
- `labs/aiops-lab/headless/alertmanager.yml.tmpl`, `headless/pull_sink.py`, `headless/probe_alert.py`: the second webhook route, the pull fallback and the alert stand-in.
- `labs/aiops-lab/headless/make_plugin.py`, `headless/agents.json`, `bin/plugin-install-clean`: the bundle build, the two subagents and the clean-profile install.
- `labs/aiops-lab/headless/test_m10.py` (`make test-m10`) and `labs/aiops-lab/bin/check-m10`: offline tests and the read-only check, listed in `labs/m10/checks.json`.

## Prompt card

Questions worth asking an agent about this topic:

- "What stops a second copy of the same alert from starting a second run, and how long does that memory last?"
- "Which alert labels does the receiver read, and what happens to text in an annotation?"
- "If the run hits its budget, who is told, where, and does the page still reach on-call?"

What agents commonly get wrong here: they report a headless run as successful because the job left the queue. Check the `finished` row: `state` must be `done` with a `run` folder whose `answer.json` passes `operator/validate_answer.py`; `handed-off` is not a success, it is a correct hand-off.
