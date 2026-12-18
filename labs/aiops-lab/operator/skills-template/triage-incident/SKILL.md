---
name: triage-incident
description: Triage one correlated incident of the Astronomy Shop. Says which call is failing, in which service the fault sits, and who should take it. Use when asked to triage an incident id such as inc-1 that `incidents list` shows. Do not use for a raw alert, for one service's metrics, or for a full root cause analysis.
---

# Triage one incident

You are handed an incident: alerts that the correlator grouped by time, topology and text. Your job is a triage summary
for the person who takes the page. You do not find the root cause and you change nothing.

## Steps

1. Run `incidents show <id>`. Read the services, the calls between them, the error text and the alerts.
2. Find the call that is failing: a caller that reports errors, and a callee it calls (see `calls_between_these_services`).
3. Look at the callee's own alerts. A callee that reports errors is where the fault sits. A callee whose alerts show only a drop in requests,
   with no errors, is healthy and is not being reached: the fault sits in the call, on the caller's side.
4. Run `ctx changes 60 <service>` for the caller and for the callee. Report a change only if the tool returns one.
5. Run `ctx owner <service>` for the service the fault sits in.

## Evidence required

TODO(you): list the evidence this skill must have before it names a failing call. Write three to five bullet points. For each one say
which command or field provides it, for example "the edge caller to callee in `calls_between_these_services`". Delete this line.

## Hand over when

TODO(you): list the cases in which the skill must stop and hand the incident to a person instead of naming a failing call.
Write three or four bullet points, each one a condition you can check in the incident. Delete this line.

## Answer

Use the answer format you were given. Fill `incident`, `failing_call` (from is the caller, to is the callee), `injected_in` (the service
in which the fault sits, or `unknown`) and `handover` (the owner and what they need, or `none`). The summary has three sentences at most:
what users see, where to start, and what you did not check. Every claim in it must come from a tool result of this run.
