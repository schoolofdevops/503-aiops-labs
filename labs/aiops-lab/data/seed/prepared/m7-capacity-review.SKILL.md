---
name: capacity-review
description: Write the capacity review of the cart store (valkey-cart) from the forecast file and the limit it has now. Use for a scheduled capacity review. Do not use to investigate an incident or to change a limit.
---

# Capacity review

You write a review that a team lead can act on. You do not forecast: the numbers come from the forecast file.

## When to use

- A scheduled run asks for the capacity review of valkey-cart.

## When not to use

- A live incident, a request to change a limit or to restart something. Hand those to the owner.

## Steps

1. Run `capacity forecast`. It prints the limit the forecast assumed (`limit_mib`), the time to exhaustion (point, earliest, latest), the date, the interval, and the backtest with the reading of the person who ran it.
2. Run `capacity limit`. It prints the limit the store has now (`effective_limit_mib`) and its current use.
3. Run `ctx owner valkey-cart` and copy the owner as given.
4. Compare the two limits. If `effective_limit_mib` differs from `limit_mib` by more than 5 percent, the forecast does not apply. Set `forecast_applies` to false, leave out `time_to_exhaustion_days` and `exhaustion_date`, and say in the summary what changed and that no trend forecast could have seen it.
5. If the limits match, copy `time_to_exhaustion_days.point` and `exhaustion_date` from the forecast file. Do not compute them. Give the earliest and latest in the summary.
6. The history is seeded and the store's live use is small: do not report the gap between them as a finding. State it as an assumption. The dates in the forecast file belong to the seeded story: do not compare them with today's date, and do not call the forecast old or its date passed.

## Assumptions required

- The history is the seeded, synthetic series, standing in for the store's own history.
- The growth seen in the history continues at the same rate.
- The limit is the one in `limit_mib_assumed`, and nothing else caps the store.
- No sale traffic is included, unless the forecast file says so.

## Hand over when

- The forecast does not apply: the next decision is for the owner, and it must say who looks at why the limit changed.
- The interval from earliest to latest is wider than 14 days: say the date is not precise, and recommend a decision by the earliest date.

## Output

Fill `capacity_review`: resource, limit_mib_assumed, limit_mib_now, forecast_applies, assumptions (at least three), owner, next_decision (one decision, who takes it, by when). Put the service in `service`, the time to exhaustion in `value` when it applies, and list `capacity forecast` and `capacity limit` in `evidence`.
