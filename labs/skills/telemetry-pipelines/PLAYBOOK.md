# Practice: Telemetry Pipelines for Logs, Metrics, Traces and Events

What your agent can now do for you: it shows that one request path is visible in all four signals, finds the attribute that multiplies your series, and exports a redacted window you can hand to someone else.

Course: AIOps for Enterprises, module m2. This file is plain markdown. Any coding agent can follow it.

## When to use it

Use it before you give a detector, a correlator or an AI agent your telemetry, and again after any change to the Collector or to a service's instrumentation. The agent can only reason about what the signals can show, and a card number or a per-request label in that data becomes a cost or a leak for everything downstream.

## Steps

The agent reads and queries. The human names the request path and approves any change to the pipeline.

1. Ask the human for one request path that matters, for example "checkout", and the services on it. Write the path and the services to `docs/telemetry/path-check.json` under `path` and `services`.
2. Find where your four signals are queried: metrics, traces, logs, and Kubernetes events (events usually travel as logs). Write the four query endpoints or commands under `endpoints`. Do not guess an address; read it from the repository's Makefile, scripts or telemetry config.
3. Metrics: query the error rate or request rate for the services on the path. Record the query and the top service under `signals.metric`.
4. Traces: find one recent trace that crosses the path, preferring a failing one. Record its id under `signals.trace.id` and the services it touches. If no failing trace exists, use a successful one and say so. Do not trip a fault, a flag or a load test to create one.
5. Logs: look up the log lines that carry that same trace id. Record how many you found and which services wrote them under `signals.log`. If there are none, wait a short while, then ask again, because logs arrive a little after traces.
6. Events: read the Kubernetes events for the path's namespace and the same time window. Events carry no trace id, so join them by service and time. Record one event name and the deployment it names under `signals.event`.
7. Write down the join keys you actually used under `join_keys` (for example service name, trace id, time window). If a key is spelled differently in two signals, record the mismatch. Do not hide it.
8. Cardinality: list the metrics with the most series, then the labels of the top path metric with the number of distinct values each. A label whose count grows with traffic and looks like an id (a trace id, a user id, a request id) is the cause. Count series that had a sample in the last minute, not the store's total, because stale series from old pods inflate the total; if you quote both, label them. Record the metric, the series count, the worst label and its distinct values under `cardinality`. Propose the edit that drops it, as a diff in the report. Do not apply it to the live Collector; the human decides.
9. Redaction on spans and logs: read the sensitive attributes (card number, CVV, email, tokens) on the spans of recent orders, and count the values that read masked and the values that are raw. Record `span_masked` and `span_raw` under `redaction`. If no span carries such an attribute, set `span_status` to `not proven`, say that an empty result proves nothing, and ask the human how to produce a test value safely. Do not switch on a flag that emits real or test secrets in a shared environment yourself.
10. Export one bounded window (for example the last 20 minutes) of metrics and logs to files, with each log line passing through the redaction filter before it is written. Record the folder and the row counts under `export`.
11. Scan the export for the secret patterns in your redaction file. Record the number of matching rows under `export.secret_rows`.
12. Show the human the file, the check output and the proposed cardinality edit.

## Checks that prove it worked

Run these from the repository root and show the output. Replace `<export folder>` with the folder you recorded.

All four signals are filled in, and the trace id is a real id:

```
jq -e '.signals | (.metric.query and .trace.id and .log.count != null and .event.name) and (.trace.id | test("^[0-9a-f]{32}$"))' docs/telemetry/path-check.json
```

Look for `true`. If a signal has no data, the field should say why, and the check will show `false` until a human accepts that.

The same trace id appears in the logs:

```
jq -r '.signals.trace.id' docs/telemetry/path-check.json
```

Run your log query with that id and confirm it returns at least one line. A claim that "the logs carry the trace id" is not evidence until a query returns a line.

The cardinality finding names a label with the largest count, and the count is in the stack:

```
jq -r '.cardinality | "\(.metric) \(.series) series, worst label \(.worst_label) with \(.worst_label_values) values"' docs/telemetry/path-check.json
```

Run your labels query for that metric and confirm the worst label's count agrees, allowing for time passing.

The export holds no secret the filter knows, and the row counts are real:

```
duckdb -c "SELECT 'logs' AS file, count(*) AS rows FROM '<export folder>/logs.parquet' UNION ALL SELECT 'metrics', count(*) FROM '<export folder>/metrics.parquet'"
duckdb -c "SELECT count(*) AS secrets_found FROM '<export folder>/logs.parquet' WHERE line LIKE '%@example.com%' OR regexp_matches(line, '[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{4}')"
```

Both row counts should be above zero, and `secrets_found` should be `0`. Zero on its own proves little when the secrets sit on spans, so the span counts under `redaction` are the real evidence: `span_masked` above zero and `span_raw` equal to `0`.

No placeholder text is left, and no credential is in the report:

```
rg -n 'TBD|TODO' docs/telemetry
rg -n 'password|secret|token' docs/telemetry
```

The first should print nothing. The second should show only field names, never values.

## What not to do

- Do not trip a fault, set a feature flag, restart a service or run a load test to make the data you need. Use what the system already shows, and say when it shows nothing.
- Do not edit the live Collector, the redaction processor or any pipeline yourself. Propose the diff and let the human apply it.
- Do not treat a zero count of secrets in logs as proof of redaction. Check the spans, and say `not proven` when you cannot.
- Do not copy a raw secret into the report, the chat or a commit. Record counts and attribute names only.

## Reusable assets

These stay in the labs repository. Reference them by path; do not copy them into this file.

- `labs/aiops-lab/bin/tq`: saved queries for the error rate, a failing trace, the logs of a trace id, events, series count, labels, the top series, and the sensitive attributes on spans.
- `labs/aiops-lab/bin/export-window`: exports a bounded window of metrics and logs to Parquet, redacting each log line.
- `labs/aiops-lab/govern/redaction.json`: the secret patterns the export and the agent hooks remove.
- `labs/aiops-lab/telemetry/collector-values.yaml`: the Collector pipelines, the `redaction` processor and the `attributes/metrics` processor where a label is dropped.
- `labs/aiops-lab/evals/cardinality.json` and `labs/aiops-lab/evals/redaction.json`: examples of the evidence files.
- `labs/aiops-lab/bin/check-m2` and `labs/m2/checks.json`: the lab's read-only checks, for the shape of an evidence check.

## Prompt card

Questions worth asking an agent about this topic:

- "Which key joins each pair of signals here, and where did you see it spelled differently?"
- "Which label has the most distinct values, does it grow with traffic, and what exactly would dropping it change?"
- "Where could a secret reach storage without passing the redaction step: logs, span attributes, metric labels, or events?"

What agents commonly get wrong here: they report redaction as working because a search of the logs found no secret, when the secret only ever lived on span attributes. Check that the report counts masked and raw values on spans, and that it says `not proven` when no span carried one.
