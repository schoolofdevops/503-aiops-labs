# Practice: Alert Noise Reduction and Incident Triage

What your agent can now do for you: it turns an alert storm into a few incidents with a triage summary for each, and it measures the reduction, so the person who takes the page reads two incidents and not forty alerts.

Course: AIOps for Enterprises, module m5. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it after a burst of alerts (a bad deploy, a dependency that went down) when the on-call person got many pages for one fault, and again after you change a grouping rule, a silence or a correlator setting. Several services alert at once because one call between them failed, and nobody can see which incidents there really are or where each one starts.

## Steps

The agent reads, groups, measures and writes a summary. The human decides which settings stay and who takes each incident. Every step below says how to run it without overwriting results you already saved.

1. Find what is already saved: the alert burst as a file of alerts (`runs/m5/<stage>-alerts.json`, with `service`, `operation`, `error`, `start_s`, `silenced`, `inhibited` per alert), the notification counts in `evals/m5-noise.json` (keys such as `naive`, `grouped`, `burnrate`), the correlator settings in `correlate/correlate.json`, and the topology in `context/topology.json`. Without a cluster, read these files. Do not run `make burst`: it needs Alertmanager and it overwrites the saved counts. If no alert file exists, stop and say so.
2. Make a working folder and copy what you will compare against: `mkdir -p docs/triage`, then `cp evals/m5-noise.json docs/triage/m5-noise.before.json` and `cp correlate/correlate.json docs/triage/correlate.before.json`.
3. Report the reduction from the saved counts only. Using `jq` on `evals/m5-noise.json`, quote the alerts fired, the notifications delivered and the pages (receiver `oncall`) for each stage, and say which stage is the baseline. Do not recompute counts from memory.
4. Group the alerts with the current settings. Run `python3 correlate/correlate.py run runs/m5/burnrate-alerts.json` (use the alert file of the stage that has the silences and the burn-rate pages), then `python3 correlate/correlate.py score`. `run` overwrites `runs/m5/incidents.json`, so copy it right away: `cp runs/m5/incidents.json docs/triage/incidents-before.json`. `score` adds a `correlator` entry and a `correlator_history` row to `evals/m5-noise.json`; it leaves the stage counts alone.
5. Read the score. If `alerts_wrongly_merged` is above 0 or an incident is listed in `incidents_missed`, a loose setting joined two faults. Say which two. Do not accept a result with a wrong merge.
6. Narrow the setting that decides the merge: raise `min_shared_terms` in `correlate/correlate.json` from 0 to 1 (one shared word in the error text is required, along with time and topology). Edit that one number only, with your file-edit tool (not `sed -i`, which differs between macOS and Linux and can leave the file unchanged), and confirm with `diff docs/triage/correlate.before.json correlate/correlate.json` that the line changed before you re-run. Then run `python3 correlate/correlate.py run runs/m5/burnrate-alerts.json` and `python3 correlate/correlate.py score` again, and copy `runs/m5/incidents.json` to `docs/triage/incidents-after.json`. If the settings cannot be changed, say "not run" and ask the human.
7. List what is left: `bin/incidents list`. Each incident should be one fault. Silenced alerts are left out on purpose; inhibited alerts stay in the incident because the person investigating needs them.
8. For each incident run `bin/incidents show <id>`. Find the failing call: a caller that reports errors and a callee in `calls_between_these_services`. If the callee's own alerts show only a drop in requests and no errors, the callee is healthy and is not being reached, so the fault sits in the call, on the caller's side. If both the caller and the callee report errors of their own, the fault sits in the callee. If the incident has no caller and callee pair, say there is no failing call to name.
9. For the service the fault sits in, run `bin/ctx owner <service>` and `bin/ctx changes 60 <service>` (also for the callee). Report a change only if the tool returns one, and quote the owner and its `last_verified` date. If the owner is stale, say so.
10. Write `docs/triage/summary.md`: one block per incident with the incident id, the failing call (caller to callee), where the fault sits, the owner, any recent change, and what you did not check. Three sentences at most per incident, and every claim must come from a command you ran in this task. Add one line with the notification counts from step 3 and the incident counts from step 6.
11. Show the human the file and the output of the checks below.

## Checks that prove it worked

Run these from the lab repository root (the folder that holds `correlate/` and `evals/`) and show the output.

The saved counts are untouched, so the reduction you quote is the measured one:

```
jq -S 'del(.correlator, .correlator_history)' evals/m5-noise.json | diff - <(jq -S 'del(.correlator, .correlator_history)' docs/triage/m5-noise.before.json) && echo stage counts unchanged
```

Look for `stage counts unchanged` and no diff lines.

The last score shows the alert storm as two incidents, none missed and nothing wrongly merged:

```
jq -r '.correlator | "incidents \(.incidents_created) missed \(.incidents_missed | length) wrongly_merged \(.alerts_wrongly_merged)"' evals/m5-noise.json
```

Look for `incidents 2 missed 0 wrongly_merged 0`. The history should hold a row for the run before the change and a row for the run after it (an extra repeated row from a re-run is harmless):

```
jq -r '.correlator_history[] | "shared_terms \(.settings.min_shared_terms): incidents \(.incidents_created), wrongly merged \(.alerts_wrongly_merged)"' evals/m5-noise.json
```

Each incident in the summary names a failing call and an owner that the tools returned:

```
bin/incidents list
rg -n 'inc-[0-9]' docs/triage/summary.md
```

Every incident id from the first command should appear in the second output, with the services the first command listed.

The module's own check agrees (read-only, no cluster; the lines about the skill and the agent run may show `FAIL` until you do the live part, which this practice does not need):

```
bin/check-m5
```

The lines for the incident count and for no wrong merge should read `PASS`.

No placeholder text is left, and the only setting that changed is the one you meant to change:

```
rg -n 'TBD|TODO' docs/triage
diff docs/triage/correlate.before.json correlate/correlate.json
```

The first prints nothing. The second prints only the `min_shared_terms` line.

## What not to do

- Do not run `make burst`, `make alertmanager` or anything that restarts Alertmanager to get fresh counts. It overwrites the saved stage counts, and it needs a cluster.
- Do not merge two incidents to get a smaller number. Fewer incidents is only better when `alerts_wrongly_merged` stays at 0 and no real incident is missed.
- Do not name a root cause or change anything in the shop. Triage says which call fails, where to start and who owns it; it does not fix or diagnose further.
- Do not drop silenced or inhibited alerts from your count by hand, and do not write a change or an owner that no tool returned.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/correlate/correlate.py` and `labs/aiops-lab/correlate/correlate.json`: the correlator (`run`, `show`, `score`) and its settings (`window_s`, `topology_hops`, `min_shared_terms`, `min_alerts`).
- `labs/aiops-lab/data/seed/alert-burst.json` and `labs/aiops-lab/data/seed/alert-burst.truth.json`: the 40-alert burst and the truth only the scorer reads.
- `labs/aiops-lab/correlate/burst.py`, `labs/aiops-lab/correlate/alertmanager.yml`: the replay and the grouping, silence and inhibit rules (need a cluster).
- `labs/aiops-lab/bin/incidents`, `labs/aiops-lab/bin/ctx`: the read-only helpers for incidents, owners and changes.
- `labs/aiops-lab/operator/skills-template/triage-incident/SKILL.md`: the skill that has an agent triage one incident.
- `labs/aiops-lab/bin/check-m5`: the read-only check. Its checks are listed in `labs/m5/checks.json`.
- `labs/aiops-lab/correlate/test_m5.py`: offline tests of the replay, the correlator and the scoring (`make test-m5`).

## Prompt card

Questions worth asking an agent about this topic:

- "How many notifications did the on-call person get for this burst, and how many after grouping and burn-rate paging? Quote the saved counts."
- "Group these alerts into incidents and tell me whether any incident joins two separate faults."
- "For each incident, which call is failing, which service holds the fault, and who owns it?"

What agents commonly get wrong here: they name the service with the most alerts as the fault, when it is only a symptom. The fault sits where a caller reports errors against a callee that shows no errors of its own. Check that the summary names a caller and a callee, not a single noisy service.
