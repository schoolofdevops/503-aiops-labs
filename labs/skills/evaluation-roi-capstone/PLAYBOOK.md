# Practice: Agent Evaluation, ROI and the Capstone Incident

What your agent can now do for you: The learner has a regression check, an incident view, an ROI page and a handled capstone.

Course: AIOps for Enterprises, module m12. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it before you ship a change to an operator skill, prompt or model, and after a handled incident when someone asks "what did the agent save us, and what happened?". The agent scores recorded runs, compares them with a saved scoreboard and builds two static pages from recorded files; a person owns the test cases, the baseline, the ROI assumptions and the decision to ship.

## Steps

The agent reads and runs the checks below. It never edits the test cases, the recorded runs or the saved scoreboard to make a check pass.

1. Do not print or inspect the environment (no `env`, `printenv`) and do not read token or kubeconfig files under `operator/`, `remediation/` or `runs/m9/`. Run one command per call, exactly as written here: no `;`, `&&`, `|` or `echo` between commands, so an allowlist can pass it. If one command is refused, go on to the next step rather than stopping. Nothing here needs a cluster or a model call.
2. Run the offline tests: `python3 -W ignore scoreboard/test_m12.py`. The last line must be `OK`. If not, stop and report the failing test.
3. Score the recorded runs and save the scoreboard: `bin/scoreboard run --save runs/m12/practice-scoreboard.json`. Report the `total` row; it must read `3/3`, `14/14` and `PASS`.
4. Check the supplied candidate set (the runs after a skill edit) against it: `bin/scoreboard check scoreboard/candidates/skill-edit --baseline runs/m12/practice-scoreboard.json --no-history`. Report the `type:` line, the `next:` line and the `CAUGHT` line. The command exits non-zero when it catches a regression; that is the expected result.
5. Check the recorded runs against the same scoreboard: `bin/scoreboard check runs/recorded --baseline runs/m12/practice-scoreboard.json --no-history`. It must say `type: none` and `OK  results match`.
6. Build the ROI page from the capstone record in `evals/m12-capstone.json`: `bin/report roi --rate 60 --approval-minutes 3`. Report the table and the `same fault as the baseline:` line. The rate and the approval minutes are assumptions; say so.
7. Build the incident view: `bin/report incident`. Report the number of claims it wrote.
8. Stop. Report the scoreboard total, the regression type and verdict, the ROI figures with their assumptions, and the incident view. Say what you did not test (for example, a live capstone run with `make capstone-up` and `bin/report record`).

## Checks that prove it worked

Run these from the lab repository root. They read files and write only under `runs/m12/` and `reports/`.

```
bin/scoreboard check scoreboard/candidates/skill-edit --baseline runs/m12/practice-scoreboard.json --no-history
```

Look for `type: agent regression`, `evidence score 1.00 -> 0.71` and `CAUGHT  1 regression. Do not ship this change.`

```
grep -c "Postmortem draft" reports/incident.html
grep -ci "<script" reports/incident.html
```

`1` and `0`: the incident view carries the postmortem draft and no script, so it opens anywhere. `reports/roi.html` contains both `Every cost counted` and `Assumptions you can change`.

## What not to do

- Do not edit `scoreboard/cases.json`, `runs/recorded/` or a saved scoreboard to turn a `FAIL` or a `CAUGHT` into a pass. A caught regression is fixed by fixing or reverting the skill, then re-scoring.
- Do not report the ROI figures as a measured saving. They compare one recorded capstone with the module 1 baseline, the fault is not the same, and the rate and approval minutes are assumptions a person sets.
- Do not run `bin/report record` or `make capstone-up` as part of this practice: they read or start the live capstone, which belongs to the person running the incident.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/bin/scoreboard`, `labs/aiops-lab/scoreboard/score.py`, `labs/aiops-lab/scoreboard/cases.json`: the test incidents with known answers and the scorer.
- `labs/aiops-lab/scoreboard/candidates/skill-edit/`, `labs/aiops-lab/runs/recorded/`: the supplied candidate set and the recorded runs.
- `labs/aiops-lab/bin/report`, `labs/aiops-lab/scoreboard/report.py`, `labs/aiops-lab/scoreboard/roi.sql`, `labs/aiops-lab/scoreboard/templates/`: the ROI page and the incident view.
- `labs/aiops-lab/scoreboard/ci/`: the regression check as a CI job.
- `labs/aiops-lab/scoreboard/test_m12.py` (`make test-m12`), `labs/m12/checks.json`: offline tests and the module checks.

## Prompt card

Questions worth asking an agent about this topic:

- "Score this skill change against the recorded cases. Which case moved, and is it an agent, detector or input change?"
- "Which numbers on the ROI page are measured and which are my assumptions?"
- "Could someone who never opened the agent session follow this incident from the incident view alone?"

What agents commonly get wrong here: they read `correct service 3/3` and call the skill change safe. Check the `evidence score` on the `type:` line of `bin/scoreboard check`: it fell from 1.00 to 0.71, so the change is an agent regression even though every answer named the right service.
