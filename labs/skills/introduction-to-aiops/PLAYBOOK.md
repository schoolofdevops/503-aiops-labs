# Practice: Introduction to AIOps and the Manual Baseline

What your agent can now do for you: it helps you write down how long your own team takes to fix a real incident by hand, and checks whether the automation you already run fixes causes or only symptoms.

Course: AIOps for Enterprises, module m1. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it before anyone proposes new automation or an AI agent for your on-call work. You need two things first: a number for the manual fix on one real incident, and a list of what your existing scripts and alert actions really do. Without the number you cannot show a saving, and without the list you may automate something that only hides the problem.

## Steps

Part 1 is the baseline. Part 2 is the automation check. The agent writes both files, and the human supplies every fact about the incident.

1. Ask the human for one real, closed incident in their own system: a postmortem, a ticket, a chat thread or a timeline. If there are several, pick one that was fixed by a person. Do not invent or estimate an incident.
2. Create `docs/aiops/baseline.json` with these keys: `incident` (a short name and a link or ticket id), `fault_start`, `detected`, `diagnosed`, `restored` (each a UTC timestamp like `2026-03-04T09:12:00Z`), `active_human_minutes` (a number), and `sources` (where each time came from, for example "alert fired time from the pager log").
3. Fill each time only from a document the human points to. Use these meanings. `fault_start` is when the failure began, not when someone noticed. `detected` is when a person or alert first knew. `diagnosed` is when someone named the cause. `restored` is when users were served normally again. If a time is not written anywhere, set it to `null`, say so, and ask the human. Never fill a gap with a guess.
4. Ask the human for `active_human_minutes`: the minutes people spent reading and typing on this incident, not the minutes spent waiting. Record the number as the human gives it. If they only have a range, record the upper end and note the range in `sources`.
5. Compute the elapsed time for each step (detect, diagnose, restore, and total) and write it to `docs/aiops/baseline.md` as a short table, with the incident name and the sources beside it. Use the command in the checks section so the arithmetic is not done by hand.
6. List the automation that already touches this kind of incident: scripts, cron jobs, alert rules with an action, restart policies, autoscalers, auto-remediation tools and runbooks. Search the repository and read the files. Write the list to `docs/aiops/automation.md`, one row per item: name, path, what triggers it, what it does.
7. For each item, copy the cause of the chosen incident from the human's diagnosis, in one sentence. Then answer one question per row: does the action change the thing that caused this failure? Mark the row `cause` if it changes that thing, `symptom` if it only restarts, retries, scales, silences or clears something downstream of it, and `unknown` if you cannot tell from the files. Add one line of evidence for each mark, naming the file and the line you read.
8. Replay the test on paper: would each `symptom` row have fired during the chosen incident, and would the failure have gone away? Write the answer in a `would_it_have_helped` column, with `yes`, `no` or `unknown`.
9. Show the human both files and the check output. Ask them to correct any row you marked from guesswork. Do not change any script, alert rule or schedule in this practice.

## Checks that prove it worked

Run these from the repository root and show the output.

Every one of the four times is a real timestamp, or an explicit `null` with a note, and the order is correct:

```
jq -e '[.fault_start,.detected,.diagnosed,.restored] | map(select(. != null) | fromdateiso8601) | . == sort' docs/aiops/baseline.json
```

Look for `true`. If it prints `false`, a time is out of order: go back to the source document.

The elapsed times, computed and not typed:

```
jq -r 'def d(a;b): if .[a] and .[b] then (((.[b]|fromdateiso8601)-(.[a]|fromdateiso8601))/60|floor|tostring)+" min" else "not recorded" end;
  "detect    " + d("fault_start";"detected"),
  "diagnose  " + d("detected";"diagnosed"),
  "restore   " + d("diagnosed";"restored"),
  "total     " + d("fault_start";"restored"),
  "active human minutes " + (.active_human_minutes|tostring)' docs/aiops/baseline.json
```

Look for four elapsed lines that match the table in `docs/aiops/baseline.md`, and an active human minutes number that is not larger than the total.

Every automation row has a mark and evidence:

```
rg -c '\| *(cause|symptom|unknown) *\|' docs/aiops/automation.md
rg -n 'TBD|TODO' docs/aiops
```

The first command should print a count equal to the number of automation items found, and the second should print nothing.

Every `sources` entry names a real document. Open at least one and confirm the timestamp is in it.

## What not to do

- Do not invent timestamps, minutes or an incident. A baseline built on guesses looks like evidence and is not.
- Do not edit, disable or "fix" any existing script, alert or schedule while doing this. This practice only measures and reads.
- Do not mark an item `cause` because its name sounds right ("auto-heal", "remediate"). Mark it from what the code does to the failing thing.
- Do not count waiting time as active human minutes. The two numbers answer different questions.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/bin/baseline`: the lab's helper that stamps the four times and the minutes into `evals/baseline.json`. If you have the labs repository, you may use it for the live stamping of a new incident, and keep your real incident in `docs/aiops/baseline.json` as above.
- `labs/aiops-lab/evals/baseline.json`: the lab's baseline file, as an example of the keys and the order.
- `labs/aiops-lab/bin/restart-on-errors`: an example of automation that treats a symptom. It counts failed orders and restarts a healthy service, and the cause was a flag.
- `labs/m1/checks.json`: the lab's checks, for the shape of an evidence check.

## Prompt card

Questions worth asking an agent about this topic:

- "Which of the four times in this incident did you copy from a document, and which did you work out? Show me the source line for each."
- "For each automation item, what is the one thing it changes, and is that thing the cause named in the postmortem?"
- "Would any of these items have fired during the incident, and would the failure have stopped?"

What agents commonly get wrong here: they fill a missing detection or diagnosis time with a plausible one, so the baseline looks complete. Check that every timestamp in `docs/aiops/baseline.json` appears in a source the human named, and that missing ones are `null`.
