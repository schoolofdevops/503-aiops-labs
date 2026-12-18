-- The figures of the ROI page (module 12). Run by bin/report roi. Two tables are loaded from evals/m12-capstone.json and evals/baseline.json:
--   timeline(side, fault_start, detected, diagnosed, restored)   one row per side: 'manual' (module 1) and 'agent' (the capstone)
--   costs(side, item, per, usd, minutes)                         every cost of both sides; per is 'incident' or 'release'
-- Each query is one statement. A person reads these before trusting a figure on the page.

-- name: times
-- Seconds from the fault to each stage, per side. MTTA is detect_s: fault start to the first sign (a person noticing, or the alert starting a run).
-- MTTR is total_s: fault start to restored. restore_s is the part after the diagnosis: for the agent side it includes waiting for the approval.
SELECT side,
       date_diff('second', fault_start, detected)  AS detect_s,
       date_diff('second', detected, diagnosed)    AS diagnose_s,
       date_diff('second', diagnosed, restored)    AS restore_s,
       date_diff('second', fault_start, restored)  AS total_s
FROM timeline
ORDER BY side

-- name: toil
-- Minutes a person spent working on this incident, per side. This is the figure that moves the cost, so the page shows which rows it adds.
SELECT side, item, minutes
FROM costs
WHERE per = 'incident' AND minutes > 0
ORDER BY side, item

-- name: spend
-- Money per incident, per side, with every row counted: the agent run, the person's time at the hourly rate, and the platform share.
SELECT side, round(sum(usd), 2) AS usd_per_incident
FROM costs
WHERE per = 'incident'
GROUP BY side
ORDER BY side

-- name: release-cost
-- The costs that do not belong to one incident: running the scoreboard before a release.
SELECT item, round(sum(usd), 2) AS usd_per_release
FROM costs
WHERE per = 'release'
GROUP BY item
