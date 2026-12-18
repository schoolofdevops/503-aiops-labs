# Practice: Anomaly Detection with Statistics and Machine Learning

What your agent can now do for you: it scores a detector on labelled history, so you know whether it raises a finding for a real fault and stays quiet on the Monday peak, before that detector is allowed to start an agent run.

Course: AIOps for Enterprises, module m4. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it before you wire a detector to a pager or to an agent, and again after you change a threshold, a sensitivity or the data the detector reads. A detector that was never scored against known good and bad days either pages the team for the weekly peak or sleeps through a slow leak, and an agent started by it inherits both faults.

## Steps

The agent reads, scores and reports. The human decides which detector goes live and approves any change to its settings.

1. Find the labelled history: a file or table of metrics over at least two weeks, with a column that marks windows as `fault` or `normal` and names the event. Read the schema from the file; do not guess column names. Record its path and the list of events with their label under `history` and `events` in `docs/detection/detector-check.json`. If no labelled history exists, stop and say so in the report: an unlabelled history cannot be scored.
2. Find the detector settings (thresholds, sensitivity, the first-week baseline length) and the commands that score a detector. Read them from the Makefile or the detector's own help. Do not invent a command.
3. Score the team's static rule first. Run its scoring command and keep the output. Score by episode, not by point: flagged points close together are one page. Record `precision`, `recall`, the false episodes and the missed fault events under `threshold`.
4. Score the seasonal baseline (the same time last week, smoothed) on the same window with the same scorer. Record the same fields under `seasonal`.
5. Name every labelled `normal` event (a weekly peak, a planned release) and say, for each detector, whether it raised an episode on it. Record this under `quiet_on_normal`. A detector that pages on a normal event has a false episode: say so, do not average it away.
6. For every fault event a detector missed, say which series carried it and which detector found it, if any. Record under `missed_by`. Do not tune a setting just to make a miss disappear.
7. If the repository can join a change ledger to each episode (a setting such as `join_change_ledger`), do this last, because the scorer overwrites its saved scores. Copy the saved scores file to a backup, switch the setting on, re-score the seasonal baseline, and record which false episodes now carry a recent change id. The join adds context for the agent; it must not drop the episode. Then restore the setting (`git checkout -- detect/detect.json`), copy the backup scores back, and confirm the check below shows the original numbers. If the commands are not permitted, say "not run" and ask the human.
8. If a finding schema and a finding checker exist, validate each finding file the detector wrote before any agent is started on it. A finding that fails the checker stops there.
9. Write a one-paragraph recommendation under `recommendation`: which detector to run live, what it still misses, and what the human must decide. Quote the numbers from the scorer output.
10. Show the human the file and the output of the checks below.

## Checks that prove it worked

Run these from the lab repository root (the folder that holds `detect/` and `evals/`; paths below are relative to it) and show the output.

Both detectors were scored and the scores are in a saved file, not only in the chat:

```
jq -r 'to_entries[] | select(.value|type=="object") | "\(.key) precision \(.value.precision) recall \(.value.recall) false \(.value.false_episodes)"' evals/m4-detectors.json
```

Look for one line per detector with numbers, not `null`. Your report must quote these same numbers:

```
jq -r '.threshold, .seasonal | "\(.precision) \(.recall)"' docs/detection/detector-check.json
```

The static rule missed the slow leak and the seasonal baseline found it, and both raised a false episode:

```
jq -r '"threshold missed: \(.threshold.events_missed | join(",")); seasonal found: \(.seasonal.events_found | keys | join(",")); false episodes \(.threshold.false_episodes) and \(.seasonal.false_episodes)"' evals/m4-detectors.json
```

Look for `emailMemoryLeak` in the missed list and in the found list, and a false count of at least 1 for each. If your history has other events, the names will differ; the pattern to look for is a fault the rule missed and the baseline found.

The module's own check agrees (it reads the saved scores and needs no cluster; lines about live findings may show `FAIL` until you have run the live part, which this practice does not need):

```
bin/check-m4
```

The first three lines should read `PASS`.

No placeholder text is left, and the settings file is back to its original values:

```
rg -n 'TBD|TODO' docs/detection
git diff --stat -- detect/detect.json
```

The first should print nothing. The second should print nothing.

## What not to do

- Do not change a threshold or a sensitivity, then report the better score as the detector's score. Score the settings the team runs; put any tuned run in a separate, labelled section.
- Do not score on the baseline week. The first week is the baseline and is not scored; scoring it flatters the detector.
- Do not report precision or recall from memory or from a lesson. Run the scorer and quote the file it saved.
- Do not start an agent run, trip a fault or call a model to produce evidence. The seeded or recorded history is enough.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/detect/detect.py` and `labs/aiops-lab/detect/detect.json`: the scorer (`score --method threshold|seasonal`, `sweep`) and its settings.
- `labs/aiops-lab/data/seed/metrics-14d.parquet` and `labs/aiops-lab/data/seed/changes.jsonl`: the labelled history and the change ledger.
- `labs/aiops-lab/detect/finding.py` and `labs/aiops-lab/schemas/finding.schema.json`: the finding format and its checker.
- `labs/aiops-lab/bin/check-m4`: the read-only check. Its checks are listed in `labs/m4/checks.json`.
- `labs/aiops-lab/detect/ml_show.py`: the prepared isolation forest comparison, for the question of whether a model helps.

## Prompt card

Questions worth asking an agent about this topic:

- "Score this detector per episode on our labelled history and tell me which normal events it pages on and which faults it misses."
- "If I raise the sensitivity until the missed fault is found, what happens to the false episodes?"
- "Would a model catch what this baseline misses, or does it only add false episodes?"

What agents commonly get wrong here: they score per point instead of per episode, which makes a detector that flags one long leak as 100 points look far better or worse than the one page an on-call person sees. Check that the scorer's output says "episodes".
