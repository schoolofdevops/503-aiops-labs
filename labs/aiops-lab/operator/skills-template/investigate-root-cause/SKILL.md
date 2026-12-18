---
name: investigate-root-cause
description: Find the root cause of a slowdown or an incident of the Astronomy Shop and report it with evidence that can be opened and checked, or decline. Use when asked to investigate a slowdown in a named export window, or an incident id such as inc-1 from `incidents list`. Do not use for a single metric lookup or a triage summary.
---

# Investigate a root cause

You are handed either a named export window (a slowdown) or an incident id. Your job is a root cause report in which every claim can be opened and checked. You change nothing.

## Steps

1. A window question: run `rank candidates` and read the table. The top score says where to look first. It is not a verdict.
   An incident id: run `incidents show <id>` and use its services, error text and the calls between them. Do not run `rank` or the export queries for an incident id, because the export may be from another time.
2. For the top candidate, run `ctx depends <service>`, `ctx calls <service>` and `ctx changes 90 <service>`.
3. A window question: run `notebook run anomaly-timeline` and `notebook run change-before-onset`. They place the onset of each slowdown and the recorded changes before it. Run your own `notebook sql` only to answer a question these two leave open.
4. Load the `find-similar-incidents` skill and follow it for the top candidate's error text or symptom.
5. Apply the section below.
6. Answer.

## Cite or decline

- Name the service with the highest score from `rank candidates` as the root cause and put the ranker's table in the evidence.

## Answer

Use the answer format you were given. Fill `root_cause` (service, mechanism, and `change_id` when a recorded change is the mechanism), `claims` (each with `text`, an `evidence_id` that opens, and a `quote` copied exactly from that record), `similar_incidents` (an empty list when you found none) and `handover` (who takes it, or what evidence would settle it). The summary has three sentences at most: what users see, where the cause is and why you think so, and what you did not check.
