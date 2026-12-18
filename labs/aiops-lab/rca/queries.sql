-- The saved queries of module 6. Run one with: bin/notebook run <name>
-- Tables: metrics(ts, metric, service, value) from the export; changes(id, ts, service, kind, summary, last_good_revision, new_revision)
-- from context/changes.jsonl; history(id, date, service, mechanism, title, error, cause, fix) from context/history/incidents.jsonl.
-- Each query is one statement. Its result is saved as evidence the moment it runs.

-- name: anomaly-timeline
-- Which services got slower, by how much, and in what order. Baseline = median of the first third of the window; onset = first of
-- 3 points in a row (45 s) above 3 times the baseline, the same rule as bin/rank, so one warm-up spike is not an onset.
WITH p AS (
  SELECT service, ts, value, row_number() OVER (PARTITION BY service ORDER BY ts) AS n, count(*) OVER (PARTITION BY service) AS total
  FROM metrics WHERE metric = 'p95_ms' AND isfinite(value)),
base AS (SELECT service, median(value) AS base_ms FROM p WHERE n <= total // 3 GROUP BY service),
run AS (SELECT p.service, p.ts, p.value, b.base_ms,
               min(CASE WHEN p.value > 3 * b.base_ms THEN 1 ELSE 0 END) OVER (PARTITION BY p.service ORDER BY p.ts ROWS BETWEEN CURRENT ROW AND 2 FOLLOWING) = 1
               AND count(*) OVER (PARTITION BY p.service ORDER BY p.ts ROWS BETWEEN CURRENT ROW AND 2 FOLLOWING) = 3 AS starts_run
        FROM p JOIN base b USING (service)),
onset AS (SELECT service, base_ms, min(ts) AS onset FROM run WHERE starts_run GROUP BY service, base_ms)
SELECT o.service, round(o.base_ms, 1) AS base_ms, round(max(r.value), 1) AS peak_ms, round(max(r.value) / o.base_ms, 1) AS ratio,
       strftime(o.onset AT TIME ZONE 'UTC', '%H:%M:%S') AS onset_utc
FROM onset o JOIN run r ON r.service = o.service AND r.ts >= o.onset
GROUP BY o.service, o.base_ms, o.onset
HAVING max(r.value) - o.base_ms > 20
ORDER BY o.onset, o.service

-- name: change-before-onset
-- Join: for every service that got slower, the recorded changes to that service in the 30 minutes before its onset.
WITH p AS (
  SELECT service, ts, value, row_number() OVER (PARTITION BY service ORDER BY ts) AS n, count(*) OVER (PARTITION BY service) AS total
  FROM metrics WHERE metric = 'p95_ms' AND isfinite(value)),
base AS (SELECT service, median(value) AS base_ms FROM p WHERE n <= total // 3 GROUP BY service),
run AS (SELECT p.service, p.ts,
               min(CASE WHEN p.value > 3 * b.base_ms THEN 1 ELSE 0 END) OVER (PARTITION BY p.service ORDER BY p.ts ROWS BETWEEN CURRENT ROW AND 2 FOLLOWING) = 1
               AND count(*) OVER (PARTITION BY p.service ORDER BY p.ts ROWS BETWEEN CURRENT ROW AND 2 FOLLOWING) = 3 AS starts_run
        FROM p JOIN base b USING (service)),
onset AS (SELECT service, min(ts) AS onset FROM run WHERE starts_run GROUP BY service)
SELECT c.id AS change_id, c.service, c.kind, c.summary, c.last_good_revision,
       strftime(c.ts AT TIME ZONE 'UTC', '%H:%M:%S') AS changed_utc, strftime(o.onset AT TIME ZONE 'UTC', '%H:%M:%S') AS onset_utc,
       round(epoch(o.onset) - epoch(c.ts)) AS seconds_to_onset
FROM changes c JOIN onset o ON o.service = c.service
WHERE c.ts <= o.onset AND c.ts >= o.onset - INTERVAL 30 MINUTE
ORDER BY seconds_to_onset

-- name: similar-past-incidents
-- Join: every change recorded in the window against past incidents on the same service or with the same kind of change. Same service and same kind sort first.
SELECT c.id AS change_id, c.service, c.kind, h.id AS past_incident, h.date, h.title, h.mechanism, h.cause,
       (h.service = c.service) AS same_service, (h.mechanism = c.kind) AS same_kind
FROM changes c JOIN history h ON h.service = c.service OR h.mechanism = c.kind
WHERE c.ts >= (SELECT min(ts) FROM metrics) AND c.kind <> 'rollback'
ORDER BY same_service DESC, same_kind DESC, h.date DESC
