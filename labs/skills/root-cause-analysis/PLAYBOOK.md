# Practice: Root Cause Analysis and Incident History

What your agent can now do for you: it produces a root cause report in which every claim cites a record you can open and a quote you can find in it, and it declines to name a cause when the evidence does not support one.

Course: AIOps for Enterprises, module m6. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it after a slowdown or an incident when people are asking "what caused this?" and the answer so far is a guess: one service looks slow, a deploy happened nearby, and someone remembers a similar outage. The report either names a service and a mechanism with checkable evidence, or says what is missing. The decision is made by rules in step 6, not by how confident the write-up sounds.

## Steps

The agent reads, ranks and cites. It changes nothing in the shop. The human decides who takes the handover.

1. Identify the question. A slowdown comes as the name of an export folder under `data/exports/` (for example `bad-deploy`). An incident comes as an id from `bin/incidents list` (for example `inc-1`). Run `ls data/exports` or `bin/incidents list` to confirm it exists. If it does not, stop and tell the human what is missing. Do not run `make export-window`, `make bad-deploy`, `make burst` or anything that needs a cluster to create it.
2. Set the export for every command in this task by putting `RCA_EXPORT=data/exports/<name>` in front of each call to `bin/rank`, `bin/notebook` and `bin/evidence`. Without it they read `data/exports/latest`, which may be a different window. For an incident id do not run `bin/rank` or the export queries; the export may be from another time.
3. Slowdown: run `bin/rank candidates`. Read the table: ratio over its own baseline, onset time, `origin` (nothing it calls got slower first), the recorded change before the onset, and the score. The top row is where to look first. It is not a verdict. The command saves the table as evidence `rank:<name>`.
4. For the top candidate run `bin/ctx depends <service>`, `bin/ctx calls <service>` and `bin/ctx changes 90 <service>`, then `RCA_EXPORT=... bin/notebook run anomaly-timeline` and `RCA_EXPORT=... bin/notebook run change-before-onset`. These place each onset and join it to the change ledger. Each saves evidence as `q:<name>/<query>`. Incident: run `bin/incidents show <id>` and use its error text and the calls between its services.
5. Look for past incidents. Choose three to six words from the error text or the symptom (words from the error text work better than words about the symptom), run `bin/postmortems search <words>`, then `bin/postmortems show <id>` for the best two. For each, compare service, error text, mechanism and how the signals looked. `applies: true` only when the error text or signals match and the mechanism can exist here. Otherwise `applies: false`, and say which fact rules it out. A past incident that applies is evidence of a mechanism and is cited as a claim; one that does not apply is only listed.
6. Decide the verdict.
   - `answered`: you have a service (it got slower or failed first, nothing it calls did, the topology connects it) and a mechanism (a recorded change before the onset, error text that names the cause, or a past incident that applies).
   - `not_enough_evidence`: you have a service without a mechanism, or a mechanism without a service. Leave out `root_cause`, and say in `handover` which evidence would settle it.
   - A change recorded before the onset shows something changed. It does not prove it caused the slowdown. Say so in the summary.
7. Open every reference you will cite: `RCA_EXPORT=... bin/evidence open <ref>` (the ref forms are `q:<name>/<query>`, `rank:<name>`, `chg-...`, `pm-...`, `inc-...`). Drop any claim whose reference does not open or whose quote you cannot copy from the record.
8. Write the report to `docs/rca/<name>/report.json`, in the format of `operator/answer.schema.json`: `verdict`, `summary` (at most 600 characters, three sentences: what users see, where the cause is and why, what you did not check), `service`, `root_cause` (only when answered; with `change_id` when the mechanism is a recorded change), `claims` (at most 8, each with `text`, `evidence_id` and a `quote` of at most 120 characters copied exactly from that record), `similar_incidents` (empty list if none), `evidence` (one entry per record you cite or ruled out: `id`, `kind`, `query`, `finding`) and `handover`. Build the report only from the commands in these steps. Do not open `runs/recorded/`; those reports are for the human to compare with afterwards.
9. Run the checks below and show the output to the human, together with the report.

## Checks that prove it worked

Run these from the lab repository root and show the output.

The report matches the answer schema:

```
python3 operator/validate_answer.py docs/rca/<name>/report.json
```

Look for `valid`.

Every claim opens and its quote is in the record it cites:

```
RCA_EXPORT=data/exports/<name> bin/evidence verify docs/rca/<name>/report.json && echo all claims verified
```

Look for one `PASS` line per claim, then `all claims verified` (the command exits 1 on any `FAIL`). Any `FAIL` line means the claim is not supported: fix or drop it.

The verdict follows the rules:

```
jq -r '"verdict \(.verdict); root_cause \(.root_cause.service // "none") \(.root_cause.mechanism // ""); claims \(.claims | length); similar \(.similar_incidents | length)"' docs/rca/<name>/report.json
```

For `answered` there is a `root_cause`, and its service is the one with `origin yes` in the ranker table. For `not_enough_evidence` there is no `root_cause` and `handover` says what would settle it.

Nothing in the shop changed and no placeholder text is left:

```
git status --short
rg -n 'TBD|TODO' docs/rca
```

Only `docs/rca/` is new in the output (the saved evidence under `runs/m6/evidence/` is ignored by git), and the `rg` command prints nothing.

## What not to do

- Do not name a root cause because the top row of the ranker looks convincing. A service that is slow with no recorded change, no error text and no applicable past incident is a place to look, and the verdict is `not_enough_evidence`.
- Do not cite a past incident because its symptom sounds alike. Check that its cause can exist in this system today (a third-party service that is no longer in the path cannot).
- Do not paraphrase a quote or cite a reference you did not open. A claim whose quote is not in the record fails the check.
- Do not run commands that touch a cluster or create a new export, and do not change the change ledger, the topology or the postmortem files to make the evidence fit.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/bin/rank`, `labs/aiops-lab/bin/notebook`, `labs/aiops-lab/rca/queries.sql`: the ranker and the saved queries (`anomaly-timeline`, `change-before-onset`, `similar-past-incidents`).
- `labs/aiops-lab/bin/evidence`: `open`, `report`, `claim` and `verify` for references and quotes.
- `labs/aiops-lab/bin/postmortems`, `labs/aiops-lab/context/history/`: the past incidents and their keyword search.
- `labs/aiops-lab/bin/ctx`, `labs/aiops-lab/bin/incidents`: topology, owners, recorded changes and the incidents the correlator made.
- `labs/aiops-lab/operator/answer.schema.json`, `labs/aiops-lab/operator/validate_answer.py`: the report format and its checker.
- `labs/aiops-lab/data/seed/prepared/m6-investigate-root-cause.SKILL.md`, `m6-find-similar-incidents.SKILL.md`: the skills that carry steps 3 to 7 to an agent.
- `labs/aiops-lab/runs/recorded/m6-bad-deploy/`, `m6-image-slow/`, `m6-payment-replay/`: one answered, one declined and one replayed-incident report to compare with.
- `labs/aiops-lab/bin/check-m6`: the read-only check. Its checks are listed in `labs/m6/checks.json`.

## Prompt card

Questions worth asking an agent about this topic:

- "Which service is the origin of this slowdown, and what is the recorded change, error text or past incident that gives the mechanism? If there is none, say so and do not name a cause."
- "For each claim in your report, which record does it cite and where is the quote in that record? Run `evidence verify`."
- "Which past incidents look similar, and for each one, which fact says it does or does not apply here?"

What agents commonly get wrong here: they name the top-ranked service as the root cause when the ranker shows no change before its onset and no error text or applicable past incident exists. Check that an `answered` report has a mechanism that came from a record (a `chg-` id, an error text in a record, or a `pm-` incident with `applies: true`), and that a report with none says `not_enough_evidence`.
