---
name: write-postmortem
description: Write a blameless postmortem draft from a finished root cause report. Use only after a run of investigate-root-cause has produced claims whose references open. Do not use to investigate.
---

# Write a postmortem draft

You are given the folder of a finished investigation. Write the draft from its claims only.

## Steps

1. Run `evidence open` on each claim's reference. Use only facts you can read there.
2. Write the draft in the `postmortem` field as Markdown with these headings, in this order: Impact, Error text, Cause, What the signals looked like, Fix, Follow-ups.
3. Under Cause, write the mechanism the report found and put at least one reference in square brackets in that section, for example `[chg-...]` or `[pm-...]`, even when the cause is not confirmed. If the report declined, write "Cause: not established" and list what is missing.
4. Under Fix, name only a fix that a past incident or the change ledger gives (for example the last good revision). Do not invent one.
5. Name no person as the cause. Say what the system allowed.
