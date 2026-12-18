---
name: find-similar-incidents
description: Find past incidents like the one under investigation and judge whether each one applies. Use after you have a candidate service or an error text. Do not use to decide the root cause on its own: a similar incident is a lead, and the current evidence decides.
---

# Find similar incidents

## Steps

1. Pick three to six search words from the error text and the service names. Words from the error text are better than words about the symptom ("zero", "addresses", "payment" beat "slow").
2. Run `postmortems search <words>`. Read the `matched` words of each result.
3. Run `postmortems show <id>` for the best two matches.
4. For each one, compare four things with the current incident: the service, the error text, the mechanism, and how the signals looked.

## When an old cause applies

- It applies (`applies: true`) only when the error text or the signals match AND the mechanism matches. Quote the words that match in `reason`.
- It does not apply (`applies: false`) when the symptom is alike but the cause cannot exist here: for example a cause outside the cluster that is no longer in the path, or a different error text. Say which fact rules it out.
- A past incident that applies is evidence of a mechanism. Cite it as a claim with its `pm-` id as `evidence_id` and a quote from its Cause or Error text. One that does not apply is listed in `similar_incidents` and is not a claim.
- If nothing matches, `similar_incidents` is an empty list. That is a valid result: say it in the summary.
