# Practice: Capacity Forecasting and Scheduled Agent Runs

What your agent can now do for you: it warns of an exhaustion ahead of time and writes a capacity review that says when the store runs out, how sure the date is, what the date assumes, and whether it still applies to the limit the store has today.

Course: AIOps for Enterprises, module m7. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it on a schedule (weekly is enough) or before a planning meeting, when someone asks "when does this store run out, and do we need to act now?" and the answer so far is a straight line drawn by eye. The review copies the date from a forecast file, shows its interval, and says whether the limit the forecast assumed is still the limit in force.

## Steps

The agent reads and writes one report. It does not change a limit, restart the store or fit a new model by hand. The human takes the decision.

1. Read the forecast: `bin/capacity forecast`. It prints the limit the forecast assumed (`limit_mib`), `time_to_exhaustion_days` (`point`, `earliest`, `latest`), `exhaustion_date`, `as_of`, the model, the interval level and the backtest with its reading. If it says there is no forecast yet, run `make forecast` once (it needs `uv`) and read again. Do not compute a date yourself.
2. Read the limit the store has now: `bin/capacity limit`. It needs `make valkey-forward` and prints `effective_limit_mib`, the smaller of the container limit and a nonzero valkey `maxmemory`. If the store cannot be reached, do not guess: ask the human for the current effective limit in MiB, and write in the report where the number came from. If the human's number and the tool's number disagree, use neither silently: report both, say which one the review uses, and ask the human to settle it before anyone acts.
3. Read the owner: `bin/ctx owner valkey-cart`. Copy the owner as given. If `stale` is true, say so.
4. Compare the two limits. If `effective_limit_mib` differs from `limit_mib` by more than 5 percent, the forecast does not apply: set `forecast_applies` to false, leave out `time_to_exhaustion_days` and `exhaustion_date`, and say in the summary what changed and that no trend forecast could have seen it.
5. If the limits match, copy `point` and `exhaustion_date` from the forecast file, and give `earliest` and `latest` in the summary. If the spread from earliest to latest is wider than 14 days, say the date is not precise and recommend deciding by the earliest date.
6. State the assumptions (at least three): where the history comes from (the course history is seeded and synthetic), that growth continues at the rate in the history, which limit is assumed and that nothing else caps the store, and that sale traffic is not in the forecast unless the forecast file says so. Do not compare the dates in the forecast file with today's date, and do not report the gap between a seeded history and the live use as a finding.
7. Write the report to `docs/capacity/valkey-cart/report.json` in the format of `operator/answer.schema.json`: `verdict` (`answered`), `summary` (plain sentences), `service`, `value` (the point estimate in days, only when the forecast applies), `evidence` (one entry per command you ran: `id`, `kind`, `query`, `finding`), `owners`, and `capacity_review` with `resource`, `limit_mib_assumed`, `limit_mib_now`, `forecast_applies`, `time_to_exhaustion_days` and `exhaustion_date` (only when it applies), `assumptions`, `owner` and `next_decision` (one decision, who takes it, by when). Do not open `runs/recorded/`; those reviews are for the human to compare with afterwards.
8. To run it on a schedule, use the crontab line in `capacity/schedule.crontab` (every Monday 06:00) or `bin/schedule start <seconds> -- <command>` to rehearse it. Stop a rehearsal with `bin/schedule stop`. Run the checks below and show the output with the report.

## Checks that prove it worked

Run these from the lab repository root and show the output.

The report matches the answer schema:

```
python3 operator/validate_answer.py docs/capacity/valkey-cart/report.json
```

Look for `valid`.

The numbers are the forecast's, not new ones:

```
jq -r '"applies \(.capacity_review.forecast_applies); days \(.capacity_review.time_to_exhaustion_days // "none"); date \(.capacity_review.exhaustion_date // "none"); assumed \(.capacity_review.limit_mib_assumed) now \(.capacity_review.limit_mib_now); owner \(.capacity_review.owner)"' docs/capacity/valkey-cart/report.json
jq -r '"forecast: days \(.time_to_exhaustion_days.point), date \(.exhaustion_date), limit \(.limit_mib)"' evals/m7-forecast.json
```

When `applies true`, the days, the date and the assumed limit equal the forecast's line. When `applies false`, days and date are `none` and `now` differs from `assumed`.

No placeholder text is left:

```
rg -n 'TBD|TODO' docs/capacity
```

The command prints nothing.

## What not to do

- Do not report a date for a limit the forecast never saw. A trend forecast cannot know the limit changed; when the limit now differs, the review says the forecast does not apply and names the change as the next thing to explain.
- Do not recompute or round the time to exhaustion, and do not call the date old or passed because of today's date. Copy it from the forecast file.
- Do not raise a limit, set `maxmemory`, restart the store or trip a fault to make the review look right. The review hands the decision to the owner.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/capacity/forecast.py`, `labs/aiops-lab/capacity/capacity.json`: the forecast, the backtest and the accelerated-clock replay, and their settings (limit 20 MiB, 80% interval, `warn_days` 14).
- `labs/aiops-lab/data/seed/valkey-memory-daily.parquet`: the seeded 42-day history (synthetic).
- `labs/aiops-lab/bin/capacity`, `labs/aiops-lab/bin/ctx`: the read helpers for the forecast, the limit now and the owner.
- `labs/aiops-lab/capacity/review-job.sh`, `labs/aiops-lab/capacity/schedule.crontab`, `labs/aiops-lab/bin/schedule`: the scheduled job and its stand-in clock.
- `labs/aiops-lab/data/seed/prepared/m7-capacity-review.SKILL.md`: the skill that carries steps 1 to 6 to an agent.
- `labs/aiops-lab/runs/recorded/m7-normal/`, `m7-limit-changed/`: one review where the forecast applies and one where it does not, to compare with.
- `labs/aiops-lab/bin/check-m7`: the read-only check. Its checks are listed in `labs/m7/checks.json`.

## Prompt card

Questions worth asking an agent about this topic:

- "When does this store reach its limit, how wide is the interval, and what does the date assume? Which limit does the forecast assume, and is it the limit in force now?"
- "How much better is the model than repeating last week at 8 to 14 days ahead, and what can the baseline not see?"
- "If I run this review every Monday, what should make it say the forecast no longer applies?"

What agents commonly get wrong here: they report the forecast date even when the limit has changed, or they work out a new date from the growth rate instead of copying it. Check that a review with `limit_mib_now` different from `limit_mib_assumed` by more than 5 percent has `forecast_applies` false and no `time_to_exhaustion_days`, and that every number in an applying review equals the line in `evals/m7-forecast.json`.
