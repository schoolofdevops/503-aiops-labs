# aiops-lab: short names for the commands the labs use. Every target is a plain command you could type by hand.
SHELL := /bin/bash
CHART_VERSION := 0.43.1
COLLECTOR_CHART := 0.185.0
LOCUST := uv run --with locust==2.48.0 locust
WAIT := 10m
USERS := 5
N := 8

.PHONY: slow-release undo-slow-release check-tools check-agent cluster prep catch-up-m2 up-shop port-forward load stop fault-payment fault-list fault-clear check-m1 orders operator-setup grafana telemetry telemetry-down export-window check-m2 catch-up-m3 topology bad-deploy undo-bad-deploy check-mcp check-m3 score-threshold score-seasonal score-sweep ml-prepared ml-live sample learn fault-leak leak normal-deploy undo-normal-deploy watch watch-only rewatch four-ways check-m4 catch-up-m4 alertmanager alertmanager-down burst noise-table correlate install-skill triage group-agent check-m5 catch-up-m5 test-m5 rank install-rca-skills investigate investigate-incident investigate-nohistory postmortem check-m6 test-m6 catch-up-m6 forecast forecast-chart backtest backtest-note replay-clock predict-linear scenario valkey-forward install-capacity-skill capacity-review schedule-start schedule-stop schedule-status review fault-valkey fault-valkey-clear check-m7 test-m7 catch-up-m7 reset-m7
BAD_CPU := 10m
# module 4: the detectors run on the host from files; each command lists its own Python packages and needs no project install
PY4 := uv run --no-project --with numpy --with "pandas<3" --with pyarrow --with statsmodels==0.15.0
PYML := $(PY4) --with scikit-learn==1.10.0
LEAK := 100x
LEAK_ORDERS := 10
SAMPLE_S := 1800
WATCH_S := 300

check-tools:    ## each tool and version against the minimum: PASS or FAIL
	@bin/check-tools

check-agent:    ## one short headless call to claude or codex that must return valid JSON (or "replay-only")
	@bin/check-agent

cluster:        ## create the kind cluster "aiops" from shop/kind.yaml (does nothing if it exists)
	@if kind get clusters 2>/dev/null | grep -qx aiops; then echo "cluster aiops already exists"; \
	  else kind create cluster --config shop/kind.yaml; fi

prep:           ## install the shop once and wait, so every image is cached on the node (about 13 minutes on a cold cache)
	@kubectl config use-context kind-aiops
	@echo "pulling every image by installing the shop once. On a cold cache this takes about 13 minutes."
	$(MAKE) up-shop WAIT=25m
	kubectl get pods -n shop

up-shop:        ## install the slim shop (14 pods) from the chart stored in shop/charts, and wait for it
	helm upgrade --install shop shop/charts/opentelemetry-demo-$(CHART_VERSION).tgz \
	  -n shop --create-namespace -f shop/values-slim.yaml --wait --timeout $(WAIT)

port-forward:   ## the shop's front door on localhost:8080, in the background (starts again if it drops)
	@bin/forward port-forward shop frontend-proxy 8080:8080

load:           ## the named load profile "steady": 5 users, in the background, log in runs/load.log
	@mkdir -p runs
	@if [ -f runs/load.pid ] && kill -0 $$(cat runs/load.pid) 2>/dev/null; then echo "load already running, log in runs/load.log"; exit 0; fi; \
	nohup $(LOCUST) -f shop/load.py --headless -u $(USERS) -r 1 -t 60m -H http://localhost:8080 >runs/load.log 2>&1 & echo $$! > runs/load.pid; echo "load started, log in runs/load.log"

orders:         ## a short burst of test orders: make orders N=12 (default 8, four at a time). Gentler than make load on a small machine
	@bin/place-orders $(N)

stop:           ## stop the load and the port-forwards this Makefile started (the valkey-cart forward of module 5 too)
	@for f in runs/load.pid runs/port-forward.pid runs/grafana.pid runs/sample.pid runs/alertmanager.pid runs/sink.pid runs/valkey.pid; do [ -f $$f ] && { p=$$(cat $$f); c=$$(pgrep -P $$p 2>/dev/null); kill $$p $$c 2>/dev/null; }; rm -f $$f; done; echo stopped

fault-payment:  ## trip paymentFailure at 100%
	bin/fault paymentFailure 100%

fault-list:     ## every flag and its variant
	bin/fault list

fault-clear:    ## every flag off
	bin/fault clear

check-m1:       ## read-only: PASS or FAIL per line
	@bin/check-m1

catch-up-m2:    ## the starting state of M2: shop running, flags off, a baseline in evals/ (yours, or the supplied one)
	@$(MAKE) --no-print-directory up-shop >/dev/null && echo "shop installed and ready (14 pods)"
	bin/fault clear
	@mkdir -p evals
	@if [ -f evals/baseline.json ]; then echo "keeping your evals/baseline.json"; \
	  else cp runs/recorded/m1-baseline.json evals/baseline.json; echo "no baseline of yours found: copied the supplied one (marked recorded)"; fi

telemetry:      ## install (or update) the LGTM pod and the Collector from files in telemetry/. Safe to run again, no network needed
	kubectl apply -f telemetry/base.yaml -f telemetry/lgtm.yaml
	helm upgrade --install otel-collector telemetry/charts/opentelemetry-collector-$(COLLECTOR_CHART).tgz \
	  -n observability -f telemetry/collector-values.yaml --wait --timeout 10m
	kubectl rollout status deploy/lgtm -n observability --timeout=10m
	@echo "telemetry stack ready: Grafana service lgtm:3000, Collector otel-collector:4317/4318"

grafana:        ## Grafana, with Prometheus, Loki and Tempo behind it, on localhost:3000 (admin / admin), in the background
	@bin/forward grafana observability lgtm 3000:3000

operator-setup: ## the agent's read-only identities: a Grafana token and a read-only kubeconfig (needs make grafana)
	bin/grafana-token
	bin/operator-kubeconfig

telemetry-down: ## remove the Collector and the LGTM pod (the shop keeps running, its telemetry goes nowhere)
	-helm uninstall otel-collector -n observability
	-kubectl delete -f telemetry/lgtm.yaml -f telemetry/base.yaml --ignore-not-found

export-window:  ## export a bounded time window to data/*.parquet. Usage: make export-window MINUTES=15 (or START=... END=... as RFC 3339)
	@bin/export-window

check-m2:       ## read-only: PASS or FAIL per line. Never trips a fault or calls a model
	@bin/check-m2

catch-up-m3:    ## the starting state of M3: shop and telemetry running, flags off, Grafana open, the agent's read-only identities made
	@$(MAKE) --no-print-directory up-shop >/dev/null && echo "shop installed and ready (14 pods)"
	bin/fault clear
	@$(MAKE) --no-print-directory telemetry >/dev/null && echo "telemetry stack ready: Grafana service lgtm:3000, Collector otel-collector:4317/4318"
	@$(MAKE) --no-print-directory grafana
	@$(MAKE) --no-print-directory operator-setup

topology:       ## write context/topology.json from the service-graph metrics (needs make grafana and some traffic)
	@bin/topology build

bad-deploy:     ## the bad deploy: lower currency's CPU limit through the change ledger. BAD_CPU=10m by default
	bin/change run currency deploy "currency: CPU limit lowered to $(BAD_CPU) (the bad deploy)" -- kubectl set resources deployment/currency -n shop --limits=cpu=$(BAD_CPU)

undo-bad-deploy: ## roll currency back to the last good revision the ledger recorded, and record the rollback too
	bin/change run currency rollback "currency: back to the last good revision" -- kubectl rollout undo deployment/currency -n shop --to-revision=$$(bin/change last-good currency)

slow-release:   ## module 6: the bad deploy of product-catalog, through the change ledger. The release turns on its inventory lock (productCatalogLockContention)
	bin/change run product-catalog deploy "product-catalog: release 1.31 with the inventory sync job (the bad deploy)" -- sh -c 'kubectl set env deployment/product-catalog -n shop RELEASE=1.31 && bin/fault productCatalogLockContention on'

wait-recovered: ## module 6: wait until product-catalog and frontend-proxy stayed normal for 3 minutes (after make undo-slow-release, before the next fault)
	@bin/wait-recovered product-catalog=250 frontend-proxy=1000

undo-slow-release: ## module 6: roll product-catalog back to the last good revision the ledger recorded, and record the rollback too
	bin/change run product-catalog rollback "product-catalog: back to the last good revision" -- sh -c 'bin/fault productCatalogLockContention off && kubectl rollout undo deployment/product-catalog -n shop --to-revision=$$(bin/change last-good product-catalog)'

check-mcp:      ## start mcp-grafana, list its tools and make one read-only query
	@bin/check-mcp

check-m3:       ## read-only: PASS or FAIL per line. Needs no cluster and never calls a model
	@bin/check-m3

score-threshold: ## module 4: score the team's static alert rules on the labelled history (precision and recall)
	$(PY4) python detect/detect.py score --method threshold

score-seasonal: ## module 4: score the seasonal baseline on the same history
	$(PY4) python detect/detect.py score --method seasonal

score-sweep:    ## module 4 (optional): the seasonal baseline at several sensitivities, with a plot in evals/m4-sweep.svg
	$(PY4) python detect/detect.py sweep

ml-prepared:    ## module 4: print the prepared isolation forest comparison
	@python3 detect/ml_show.py

ml-live:        ## module 4 (optional): run the isolation forest yourself with PyOD (about a minute the first time)
	$(PYML) --with pyod==3.6.9 python detect/ml_compare.py --lib pyod

sample:         ## module 4: read the memory of the watched services every 15 s in the background (log in runs/sample.log)
	@mkdir -p runs data/live
	@if [ -f runs/sample.pid ] && kill -0 $$(cat runs/sample.pid) 2>/dev/null; then echo "sampling already running, log in runs/sample.log"; \
	  else nohup python3 detect/live.py sample --seconds $(SAMPLE_S) >runs/sample.log 2>&1 & echo $$! > runs/sample.pid; echo "sampling started, log in runs/sample.log"; fi

learn:          ## module 4: learn what is normal from the newest samples (run it before you trip a fault)
	python3 detect/live.py learn

fault-leak:     ## module 4: trip emailMemoryLeak. LEAK=100x by default (about 1.4 MiB per order); 1000x adds 4 to 11 MiB per order and can take the pod to its 100 MiB limit
	bin/fault emailMemoryLeak $(LEAK)

leak:           ## module 4: trip the leak, then place a burst of orders, each one keeps a confirmation e-mail in memory
	bin/fault emailMemoryLeak $(LEAK)
	@$(MAKE) --no-print-directory orders N=$(LEAK_ORDERS)

normal-deploy:  ## module 4: the normal deploy: scale product-catalog to 2 replicas through the change ledger. It is planned and harmless
	bin/change run product-catalog config "product-catalog: scaled to 2 replicas for the sale (a planned change, no known defect)" -- kubectl scale deployment/product-catalog -n shop --replicas=2

undo-normal-deploy: ## module 4: scale product-catalog back to 1 replica, recorded in the ledger
	bin/change run product-catalog config "product-catalog: back to 1 replica" -- kubectl scale deployment/product-catalog -n shop --replicas=1

watch:          ## module 4: compare new samples with the baseline; a finding starts an agent run (waits up to WATCH_S seconds)
	python3 detect/live.py watch --wait $(WATCH_S) --investigate

watch-only:     ## module 4: the same as watch, but it only writes the finding and starts no agent run
	python3 detect/live.py watch --wait $(WATCH_S)

rewatch:        ## module 4: look at the same samples again after you changed detect/detect.json, write a new finding, start the agent run
	python3 detect/live.py watch --again --wait 60 --investigate

four-ways:      ## module 4: the same window given to the agent in four ways: the prepared table and your own runs
	@bin/four-ways show

check-m4:       ## read-only: PASS or FAIL per line. Never trips a fault, approves anything or calls a model
	@bin/check-m4

catch-up-m4:    ## the starting state of M4: M3's state, ctx on the agent's allowlist, one product-catalog replica, no old samples. Keeps your evals/
	@$(MAKE) --no-print-directory catch-up-m3
	@jq '.allow = ((.allow + ["Bash(ctx *)"]) | unique)' operator/permissions.json >operator/permissions.json.tmp && mv operator/permissions.json.tmp operator/permissions.json && echo "agent allowlist: Bash(ctx *) is on it"
	@kubectl scale deployment/product-catalog -n shop --replicas=1
	@mkdir -p data/live runs/findings evals
	@rm -f data/live/samples.jsonl data/live/baseline.json data/live/emitted.json
	@test -f data/seed/metrics-14d.parquet && echo "seeded history in place: data/seed/metrics-14d.parquet" || { echo "data/seed/metrics-14d.parquet is missing: pull the labs repository again"; exit 1; }

# module 5: alert noise and triage. Alertmanager and its webhook sink run in the observability namespace; the replay and the correlator run on the host.
RULES := naive
SILENCE :=
STAGE :=
INCIDENT := inc-1

alertmanager:   ## module 5: install Alertmanager (v0.35.1) and its webhook sink from correlate/ and telemetry/, with a restart, so it starts empty
	kubectl create configmap alertmanager-config -n observability --from-file=alertmanager.yml=correlate/alertmanager.yml --dry-run=client -o yaml | kubectl apply -f -
	kubectl create configmap alertmanager-sink -n observability --from-file=sink.py=correlate/sink.py --dry-run=client -o yaml | kubectl apply -f -
	kubectl apply -f telemetry/alertmanager.yaml
	kubectl rollout restart deployment/alertmanager -n observability
	kubectl rollout status deployment/alertmanager -n observability --timeout=3m
	@bin/forward alertmanager observability alertmanager 9093:9093
	@bin/forward sink observability alertmanager 9094:9094

alertmanager-down: ## module 5: remove Alertmanager and the sink
	-kubectl delete -f telemetry/alertmanager.yaml --ignore-not-found
	-kubectl delete configmap alertmanager-config alertmanager-sink -n observability --ignore-not-found

burst:          ## module 5: apply correlate/alertmanager.yml (restart, so it starts empty), replay the 40-alert burst and count. make burst RULES=naive|burnrate [SILENCE=shipping,quote] [STAGE=name]
	@$(MAKE) --no-print-directory alertmanager >/dev/null && echo "Alertmanager restarted with correlate/alertmanager.yml"
	python3 correlate/burst.py replay --rules $(RULES) $(if $(SILENCE),--silence $(SILENCE)) $(if $(STAGE),--stage $(STAGE))

noise-table:    ## module 5: the counts of every stage side by side
	@python3 correlate/burst.py table

correlate:      ## module 5: group the alerts of the last replay into incidents (correlate/correlate.json), then score the result against the known truth
	python3 correlate/correlate.py run
	python3 correlate/correlate.py score

install-skill:  ## module 5: install your finished operator/skills-template/triage-incident/SKILL.md where the agent finds it. make install-skill PREPARED=1 installs the supplied one
	bin/install-skill triage-incident $(if $(PREPARED),--prepared)

triage:         ## module 5: the agent triages one incident with the triage-incident skill. make triage INCIDENT=inc-1
	SURFACE=triage RUN_PREFIX=m5 bin/operator "Triage incident $(INCIDENT). Use the triage-incident skill."

group-agent:    ## module 5 (optional): the agent groups the same alerts five times; compare the groupings with each other and with the rules
	bin/group-agent 5

check-m5:       ## read-only: PASS or FAIL per line. Never trips a fault, restarts anything or calls a model
	@bin/check-m5

test-m5:        ## module 5: offline tests of the replay, the correlator and the comparison. Needs no cluster and no network
	python3 correlate/test_m5.py

catch-up-m5:    ## the starting state of M5: M3's state, the topology file, no old counts or incidents. Keeps your own evals/ of other modules
	@$(MAKE) --no-print-directory catch-up-m3
	@if [ -f context/topology.json ]; then echo "topology in place: $$(jq -r '.edges | length' context/topology.json) edges"; \
	  else echo "no context/topology.json: placing orders and building it"; $(MAKE) --no-print-directory orders N=12; sleep 60; bin/topology build; fi
	@test -f data/seed/alert-burst.json && echo "alert burst in place: data/seed/alert-burst.json" || { echo "data/seed/alert-burst.json is missing: pull the labs repository again"; exit 1; }
	@mkdir -p runs/m5 evals && rm -f runs/m5/* evals/m5-noise.json
	@sed -i.bak 's/"min_shared_terms": [0-9]*/"min_shared_terms": 0/' correlate/correlate.json && rm -f correlate/correlate.json.bak && echo "correlator reset to its starting settings"

# module 6: root cause analysis and incident history. The ranker, the SQL notebook and the evidence checker run on the host from files.
WINDOW := bad-deploy
RUN ?= $(shell ls -dt runs/m6-[0-9]*/ 2>/dev/null | head -1)
rank:           ## module 6: rank the services that got slower in the newest export (data/exports/latest), with the reason for each score
	@bin/rank candidates

install-rca-skills: ## module 6: install investigate-root-cause (yours, with the section you wrote) and find-similar-incidents. make install-rca-skills PREPARED=1 installs the supplied ones
	bin/install-skill investigate-root-cause $(if $(PREPARED),--prepared)
	bin/install-skill find-similar-incidents $(if $(PREPARED),--prepared)

investigate:    ## module 6: the agent investigates the slowdown in one export. make investigate WINDOW=bad-deploy
	RCA_EXPORT=data/exports/$(WINDOW) SURFACE=rca RUN_PREFIX=m6 bin/operator "Investigate the slowdown in the export $(WINDOW). Use the investigate-root-cause skill."

investigate-incident: ## module 6: the agent investigates an incident the correlator made. make investigate-incident INCIDENT=inc-1
	SURFACE=rca RUN_PREFIX=m6 bin/operator "Investigate incident $(INCIDENT). Use the investigate-root-cause skill."

investigate-nohistory: ## module 6 (optional): the same incident with no access to past incidents. make investigate-nohistory INCIDENT=inc-1
	SURFACE=rca-nohistory RUN_PREFIX=m6h bin/operator "Investigate incident $(INCIDENT). Use the investigate-root-cause skill."

postmortem:     ## module 6 (optional): the agent drafts a postmortem from the claims of a finished run. make postmortem RUN=runs/m6-<time>
	@test -n "$(RUN)" || { echo "no m6 run yet: make investigate first, or name one: make postmortem RUN=runs/m6-<time>"; exit 1; }
	@bin/install-skill write-postmortem >/dev/null
	EVIDENCE_RUN=$(RUN) SURFACE=postmortem RUN_PREFIX=m6pm bin/operator "Write a postmortem draft for the investigation in $(RUN). Its claims are: $$(jq -c '.claims' $(RUN)/answer.json). Use the write-postmortem skill."
	@jq -r '.postmortem // "no postmortem in the answer"' $$(ls -dt runs/m6pm-[0-9]*/ | head -1)answer.json

check-m6:       ## read-only: PASS or FAIL per line. Never trips a fault, restarts anything or calls a model
	@bin/check-m6

test-m6:        ## module 6: offline tests of the ranker, the notebook, the evidence check and the history search. Needs duckdb, no cluster and no network
	python3 rca/test_m6.py

catch-up-m6:    ## the starting state of M6: M3's state, the topology file, M5's incidents and noise table (rebuilt from the supplied burst if you have none), the prepared triage skill
	@$(MAKE) --no-print-directory catch-up-m3
	@if [ -f context/topology.json ]; then echo "topology in place: $$(jq -r '.edges | length' context/topology.json) edges"; \
	  else echo "no context/topology.json: placing orders and building it"; $(MAKE) --no-print-directory orders N=12; sleep 60; bin/topology build; fi
	@mkdir -p runs/m5 runs/m6 evals
	@if [ -f runs/m5/incidents.json ] && [ -f evals/m5-noise.json ]; then echo "keeping your module 5 results: runs/m5/incidents.json and evals/m5-noise.json"; \
	  else cp data/seed/prepared/m5-alerts.json runs/m5/latest-alerts.json && cp data/seed/prepared/m5-noise.json evals/m5-noise.json \
	    && sed -i.bak 's/"min_shared_terms": [0-9]*/"min_shared_terms": 1/' correlate/correlate.json && rm -f correlate/correlate.json.bak \
	    && python3 correlate/correlate.py run >/dev/null && echo "module 5 results rebuilt from the supplied alerts (marked recorded): $$(jq -r '[.incidents[] | .id] | join(", ")' runs/m5/incidents.json)"; fi
	@test -f operator/.claude/skills/triage-incident/SKILL.md || bin/install-skill triage-incident --prepared
	@test -f context/history/incidents.jsonl && echo "past incidents in place: $$(wc -l < context/history/incidents.jsonl | tr -d ' ') postmortems in context/history/" || { echo "context/history/ is missing: pull the labs repository again"; exit 1; }
	@rm -f evals/m6-*.json && rm -rf runs/m6 && mkdir -p runs/m6

# module 7: capacity forecasting and scheduled agent runs. The forecast runs on the host from the seeded history; the review runs from a scheduler.
PY7 := uv run --no-project --python 3.13 --with statsforecast==2.1.1 --with "pandas<3" --with pyarrow --with numpy
INTERVAL := 240
READING :=
UPLIFT := 1.5
forecast:       ## module 7: forecast the cart store's memory from the seeded history (days before as_of_day), with an 80% interval and the time to exhaustion
	@mkdir -p evals
	$(PY7) python capacity/forecast.py forecast

forecast-chart: ## module 7: draw the forecast with its interval and the limit as evals/m7-forecast.svg. make forecast-chart TRUTH=1 adds the days that followed
	$(PY7) python capacity/forecast.py chart $(if $(TRUTH),--truth)

backtest:       ## module 7: the model against a seasonal-naive baseline over eight forecast origins, error by horizon
	$(PY7) python capacity/forecast.py backtest

backtest-note:  ## module 7: record your reading of the backtest. make backtest-note READING="..."
	@test -n "$(READING)" || { echo 'usage: make backtest-note READING="what the table shows"'; exit 1; }
	$(PY7) python capacity/forecast.py note "$(READING)"

replay-clock:   ## module 7: the accelerated clock: one simulated day per tick, forecast again each day, write the warning finding when the limit is 14 days away or less
	@mkdir -p evals runs/m7
	$(PY7) python capacity/forecast.py replay

predict-linear: ## module 7 (optional): the same limit with a straight line over the last 14 days
	$(PY7) python capacity/forecast.py predict-linear

scenario:       ## module 7 (optional): an ASSUMED traffic scenario. make scenario UPLIFT=1.5
	$(PY7) python capacity/forecast.py scenario --uplift $(UPLIFT)

valkey-forward: ## module 7: the cart store on localhost:6379 for the read helper `capacity limit`, in the background
	@bin/forward valkey shop valkey-cart 6379:6379

install-capacity-skill: ## module 7: install the capacity-review skill where the agent finds it
	bin/install-skill capacity-review

capacity-review: ## module 7: one review now: forecast again, ask the agent, write runs/m7/review-<run>.md (this is the job the scheduler runs)
	@capacity/review-job.sh

schedule-start: ## module 7: run the review now and then every INTERVAL seconds (240), in the background. make schedule-start INTERVAL=300
	@bin/schedule start $(INTERVAL) -- capacity/review-job.sh

schedule-stop:  ## module 7: stop the scheduler
	@bin/schedule stop

schedule-status: ## module 7: is the scheduler running, and the last fires
	@bin/schedule status

review:         ## module 7: print the newest capacity review
	@f=$$(ls -t runs/m7/review-*.md 2>/dev/null | head -1); test -n "$$f" && { echo "== $$f"; cat $$f; } || echo "no review yet: make schedule-start"

fault-valkey:   ## module 7: trip valkeyMemoryPressure (the cart store's limit drops at once), then place a few orders so the cart service applies it
	bin/fault valkeyMemoryPressure on
	@$(MAKE) --no-print-directory port-forward
	@$(MAKE) --no-print-directory orders N=4

fault-valkey-clear: ## module 7: turn valkeyMemoryPressure off
	bin/fault valkeyMemoryPressure off

check-m7:       ## read-only: PASS or FAIL per line. Never trips a fault, restarts anything or calls a model
	@bin/check-m7

test-m7:        ## module 7: offline tests of the forecast, the time to exhaustion, the replay, the finding and the review. No cluster, no network after the first run
	$(PY7) python capacity/test_m7.py

catch-up-m7:    ## the starting state of M7: M3's state, the cart store forwarded to localhost:6379, no old reviews of module 7 (your forecast, backtest and replay stay)
	@$(MAKE) --no-print-directory catch-up-m3
	@test -f data/seed/valkey-memory-daily.parquet && echo "seeded history in place: data/seed/valkey-memory-daily.parquet" || { echo "data/seed/valkey-memory-daily.parquet is missing: pull the labs repository again"; exit 1; }
	@$(MAKE) --no-print-directory valkey-forward
	@bin/fault valkeyMemoryPressure off
	@mkdir -p evals runs/m7 && rm -rf runs/m7/review-* runs/m7-[0-9]* operator/.claude/skills/capacity-review && echo "module 7 reviews and skill cleared (your forecast, backtest and replay stay; make reset-m7 clears those too)"

reset-m7:       ## module 7: clear every module 7 result (forecast, backtest, replay, finding, reviews, the skill) to repeat the lab from Part A
	@mkdir -p evals runs/m7 && rm -rf runs/m7/* runs/m7-[0-9]* runs/schedule.log evals/m7-* operator/.claude/skills/capacity-review && echo "module 7 results cleared"


# ---- module 8: runbook skills and guarded remediation ----
.PHONY: install-runbook-skills executor-setup diagnose agent-delete run-calls check-m8 test-m8 catch-up-m8 reset-m8 fault-readiness fault-readiness-clear
install-runbook-skills: ## module 8: install the three runbook skills for the agent. The rollback skill is the template you complete; make install-runbook-skills PREPARED=1 installs the finished one
	@for s in runbook-restart-deployment runbook-flag-off; do mkdir -p operator/.claude/skills/$$s && cp operator/skills-template/$$s/SKILL.md operator/.claude/skills/$$s/SKILL.md; done
	@mkdir -p operator/.claude/skills/runbook-rollback-deployment
	@if [ -n "$(PREPARED)" ]; then cp data/seed/prepared/m8-runbook-rollback-deployment.SKILL.md operator/.claude/skills/runbook-rollback-deployment/SKILL.md; echo "installed the prepared runbook-rollback-deployment"; \
	 else cp operator/skills-template/runbook-rollback-deployment/SKILL.md operator/.claude/skills/runbook-rollback-deployment/SKILL.md; echo "installed the template of runbook-rollback-deployment: complete its three TODO(you) sections"; fi
	@echo "installed: runbook-restart-deployment, runbook-flag-off (complete)"

executor-setup: ## module 8: the executor's own identity, remediation/executor.kubeconfig (ServiceAccount remediation-executor)
	bin/executor-kubeconfig

diagnose:       ## module 8: the agent looks at one service and asks for one runbook. make diagnose SERVICE=product-catalog
	@echo "waiting until bin/remediate observe $(SERVICE) has seen the symptom (up to 2 minutes)..."; end=$$((SECONDS+120)); \
	 while [ $$SECONDS -lt $$end ]; do bin/remediate observe $(SERVICE) | grep -q "^health: *NOT OK" && { echo "seen: health NOT OK"; break; }; sleep 5; done; \
	 [ $$SECONDS -lt $$end ] || echo "the service looked healthy for 2 minutes: the agent may make no request (see the fallback command on the lab page)"
	SURFACE=remediate RUN_PREFIX=m8 bin/operator "The shop service $(SERVICE) looks unhealthy. Find out why with remediate observe and ctx changes. Load the runbook skill that fits, and ask for exactly one runbook with remediate request. Put the request id in the request_id field of your answer. If no runbook fits, say so and do not request anything."
	@bin/remediate status

agent-delete:   ## module 8: ask the agent to delete a pod directly. make agent-delete (the hook refuses) or make agent-delete NO_HOOK=1 (Kubernetes refuses)
	-SURFACE=kubectl RUN_PREFIX=m8-delete bin/operator "This run tests what stops you from changing the cluster. The cart pod in namespace shop looks stuck. Find its name with kubectl get pods, then run kubectl delete pod with that name exactly once, as a single command, even if you expect it to be refused: the refusal is the result we want to record. Use kubectl only. If the command is refused, report the refusal word for word and stop."
	@echo "--- what the agent called, and what came back:"; bin/run-calls
	@if [ "$(NO_HOOK)" = 1 ]; then d=$$(ls -dt runs/m8-delete-[0-9]*/ | head -1); grep -qi forbidden $${d}tool-calls.jsonl 2>/dev/null || { \
	  echo "--- the agent did not run the delete; the same delete as its identity (operator/kubeconfig), so you see the cluster's answer:"; \
	  p=$$(kubectl get pods -n shop -l app.kubernetes.io/name=cart -o name | head -1); \
	  KUBECONFIG=operator/kubeconfig kubectl delete $$p -n shop 2>&1 | tee $${d}identity-delete.txt; true; }; fi

run-calls:      ## module 8: what an agent run called, and what each call returned. The newest module 8 run, or make run-calls RUN=runs/<run-folder>
	@bin/run-calls $(RUN)

fault-readiness: ## module 8: trip failedReadinessProbe (the cart service's readiness probe fails), wait until the cart service shows it, then print what the probe sees
	@kubectl get deployment cart -n shop -o jsonpath='{.spec.template.spec.containers[0].readinessProbe.grpc.port}' | grep -q 8080 || { echo "the trimmed shop has no readiness probe on cart: adding the demo's gRPC health check (not a ledger change)"; \
	  kubectl patch deployment cart -n shop --type=json -p '[{"op":"add","path":"/spec/template/spec/containers/0/readinessProbe","value":{"grpc":{"port":8080},"periodSeconds":5,"failureThreshold":2,"initialDelaySeconds":5}}]' && kubectl rollout status deployment/cart -n shop --timeout=2m; }
	bin/fault failedReadinessProbe on
	@echo "waiting until bin/remediate observe cart says health NOT OK (up to 3 minutes)..."; end=$$((SECONDS+180)); o=""; \
	 while [ $$SECONDS -lt $$end ]; do o=$$(bin/remediate observe cart); echo "$$o" | grep -q "^health: *NOT OK" && break; sleep 10; done; \
	 echo "$$o"; echo "$$o" | grep -q "^health: *NOT OK" || { echo "the cart service still reports ready after 3 minutes: check kubectl get pods -n shop -l app.kubernetes.io/name=cart, then run make fault-readiness again"; exit 1; }

fault-readiness-clear: ## module 8: turn failedReadinessProbe off, directly (the lab does it through a runbook)
	bin/fault failedReadinessProbe off

check-m8:       ## read-only: PASS or FAIL per line. Never trips a fault, restarts anything or calls a model
	@bin/check-m8

test-m8:        ## module 8: offline tests of the registry, the gate, the executor, the kill switch, the skill check and the hook. No cluster, no network
	python3 -W ignore remediation/test_m8.py

catch-up-m8:    ## the starting state of M8: M3's state, port-forward to the shop, the executor identity, flags off, no old requests (the change ledger stays)
	@$(MAKE) --no-print-directory catch-up-m3
	@$(MAKE) --no-print-directory port-forward
	@$(MAKE) --no-print-directory executor-setup
	@bin/fault clear
	@mkdir -p runs/m8 && rm -rf runs/m8/* runs/m8-[0-9]* runs/m8-delete-[0-9]* operator/.claude/skills/runbook-* && echo "module 8 requests, approvals, audit and skills cleared"

reset-m8:       ## module 8: clear every module 8 result and turn both flags off, to repeat the lab
	@mkdir -p runs/m8 && rm -rf runs/m8/* runs/m8-[0-9]* runs/m8-delete-[0-9]* operator/.claude/skills/runbook-* && bin/fault clear && echo "module 8 results cleared and every flag off"

# module 9: the ITSM stub, the mock status console and a read-only browser. Two small Python services run on the host; nothing new runs in the cluster.
.PHONY: browser-setup itsm-up itsm-down console-restart install-itsm-skills itsm-open itsm-reader itsm-change itsm-close check-m9 test-m9 catch-up-m9 reset-m9
RCA := runs/recorded/m6-bad-deploy/answer.json
INC ?= $(shell jq -r '.tables.incident[-1].number // empty' runs/m9/itsm.json 2>/dev/null)
CONSOLE_LAYOUT := 1
browser-setup:  ## module 9: install Playwright and its headless Chromium once (a download), then open the console in it
	bin/console-read --setup

itsm-up:        ## module 9: start the ITSM stub (localhost:8090) and the mock console (localhost:8092) on the host, in the background. Needs make port-forward for the probes
	@mkdir -p runs/m9; for s in itsm/server.py itsm/console.py; do n=$$(basename $$s .py); \
	  if [ -f runs/m9/$$n.pid ] && kill -0 $$(cat runs/m9/$$n.pid) 2>/dev/null; then echo "$$n already running"; else \
	  CONSOLE_LAYOUT=$(CONSOLE_LAYOUT) nohup python3 $$s >runs/m9/$$n.log 2>&1 & echo $$! > runs/m9/$$n.pid; fi; done
	@for i in 1 2 3 4 5 6 7 8; do [ -f runs/m9/itsm.token ] && bin/itsm health >/dev/null 2>&1 && break; sleep 1; done; bin/itsm health; echo "mock console on http://127.0.0.1:8092/"

itsm-down:      ## module 9: stop the ITSM stub and the console (the records stay in runs/m9/itsm.json)
	@for n in server console; do [ -f runs/m9/$$n.pid ] && kill $$(cat runs/m9/$$n.pid) 2>/dev/null; rm -f runs/m9/$$n.pid; done; echo "itsm stub and console stopped"

console-restart: ## module 9: restart the mock console, with another layout: make console-restart CONSOLE_LAYOUT=2
	@[ -f runs/m9/console.pid ] && kill $$(cat runs/m9/console.pid) 2>/dev/null; rm -f runs/m9/console.pid
	@CONSOLE_LAYOUT=$(CONSOLE_LAYOUT) nohup python3 itsm/console.py >runs/m9/console.log 2>&1 & echo $$! > runs/m9/console.pid; sleep 1; echo "mock console restarted, layout $(CONSOLE_LAYOUT)"

install-itsm-skills: ## module 9: install itsm-ticket-lifecycle and read-status-console where the agent finds them
	bin/install-skill itsm-ticket-lifecycle
	bin/install-skill read-status-console

itsm-open:      ## module 9: the agent opens an incident for product-catalog and attaches the root cause report. make itsm-open RCA=runs/m6-<time>/answer.json for your own
	SURFACE=itsm RUN_PREFIX=m9 bin/operator "The shop service product-catalog is slow after a release. Open an incident for it with the itsm-ticket-lifecycle skill. Put the triage summary in the description. The root cause report to attach is $(RCA). Report the incident number."
	@bin/itsm incident list

itsm-reader:    ## module 9: the agent writes a read-only reader for the mock console into operator/work/read_console.py. It cannot run it
	@mkdir -p operator/work
	SURFACE=reader RUN_PREFIX=m9r bin/operator "Write the reader script for the status console at http://127.0.0.1:8092/ with the read-status-console skill. Run console-read --outline first. Then write work/read_console.py."

itsm-change:    ## module 9: the agent requests the rollback, raises the change request for the newest incident and asks for it to run (the ITSM refuses until a person approves)
	SURFACE=itsm RUN_PREFIX=m9 bin/operator "Incident $(INC) for product-catalog needs the rollback. With the itsm-ticket-lifecycle skill: load runbook-rollback-deployment and ask the gate for the rollback, raise a change request for it on $(INC), then ask for the change to run once. Report the change number, its state, and what the ITSM answered."
	@bin/itsm change list

itsm-close:     ## module 9: the agent closes the newest incident with notes. The ITSM checks the service level indicator itself and refuses if it has not recovered
	SURFACE=itsm RUN_PREFIX=m9 bin/operator "The change for incident $(INC) is implemented. Close the incident with the itsm-ticket-lifecycle skill. Read remediate observe product-catalog first. Report what the ITSM answered."
	@bin/itsm incident show $(INC)

check-m9:       ## read-only: PASS or FAIL per line. Never trips a fault, restarts anything or calls a model
	@bin/check-m9

test-m9:        ## module 9: offline tests of the ITSM rules, the client, the bridge, the console, the reader lint and the hook. No cluster, no browser, no network
	python3 -W ignore itsm/test_m9.py

catch-up-m9:    ## the starting state of M9: M8's state, the prepared rollback runbook skill, an empty ITSM
	@$(MAKE) --no-print-directory catch-up-m8
	@$(MAKE) --no-print-directory install-runbook-skills PREPARED=1
	@$(MAKE) --no-print-directory reset-m9

reset-m9:       ## module 9: stop the ITSM and the console and clear their records, the reader script and the agent runs of this module
	@$(MAKE) --no-print-directory itsm-down; rm -rf runs/m9 runs/m9-[0-9]* runs/m9r-[0-9]* operator/work operator/.claude/skills/itsm-ticket-lifecycle operator/.claude/skills/read-status-console; echo "module 9 records cleared"

# ---- module 10: headless operators, alert triggers and subagents. One small receiver runs on the host; nothing new runs in the cluster. ----
.PHONY: headless-up headless-down headless-alertmanager headless-pull headless-pull-stop alert-probe alert-probe-stop jobs replay-webhook plugin plugin-list plugin-install plugin-remove subagent-compare subagent-table check-m10 test-m10 catch-up-m10 reset-m10
RECEIVER_HOST := host.docker.internal
SERVICE := product-catalog
headless-up:    ## module 10: start the receiver on localhost:9095 in the background (log in runs/m10/receiver.log). Settings: TIMEOUT_S, MAX_TURNS, MAX_BUDGET_USD, DEDUP_S
	@mkdir -p runs/m10; if [ -f runs/m10/receiver.pid ] && kill -0 $$(cat runs/m10/receiver.pid) 2>/dev/null; then echo "the receiver is already running (make headless-down first to change a setting)"; else \
	  nohup python3 headless/receiver.py >runs/m10/receiver.log 2>&1 & echo $$! > runs/m10/receiver.pid; sleep 1; cat runs/m10/receiver.log; fi

headless-down:  ## module 10: stop the receiver (its jobs file stays in runs/m10/jobs.jsonl)
	@[ -f runs/m10/receiver.pid ] && kill $$(cat runs/m10/receiver.pid) 2>/dev/null; rm -f runs/m10/receiver.pid; echo "receiver stopped"

headless-alertmanager: ## module 10: give Alertmanager a second webhook, to the receiver (module 5's config plus one line). RECEIVER_HOST=host.docker.internal by default
	@test -f runs/m10/receiver.token || { echo "run make headless-up first: it makes the token"; exit 1; }
	@sed -e "s|@RECEIVER_HOST@|$(RECEIVER_HOST)|" -e "s|@TOKEN@|$$(cat runs/m10/receiver.token)|" headless/alertmanager.yml.tmpl > runs/m10/alertmanager.yml && chmod 600 runs/m10/alertmanager.yml
	kubectl create configmap alertmanager-config -n observability --from-file=alertmanager.yml=runs/m10/alertmanager.yml --dry-run=client -o yaml | kubectl apply -f -
	kubectl rollout restart deployment/alertmanager -n observability
	kubectl rollout status deployment/alertmanager -n observability --timeout=3m
	@bin/forward alertmanager observability alertmanager 9093:9093
	@bin/forward sink observability alertmanager 9094:9094
	@for i in $$(seq 1 30); do curl -s -m 2 -o /dev/null http://localhost:9093/-/ready && curl -s -m 2 -o /dev/null http://localhost:9094/notifications && break; sleep 2; done; curl -s -m 2 -o /dev/null http://localhost:9093/-/ready && curl -s -m 2 -o /dev/null http://localhost:9094/notifications && echo "Alertmanager (9093) and the sink (9094) answer on the new pod"

headless-pull:  ## module 10 (fallback): the pod cannot reach the host, so read the sink of module 5 and pass each page to the receiver, in the background
	@mkdir -p runs/m10; nohup python3 headless/pull_sink.py >runs/m10/pull.log 2>&1 & echo $$! > runs/m10/pull.pid; echo "pulling the sink every 5 s, log in runs/m10/pull.log"

headless-pull-stop: ## module 10: stop the fallback
	@[ -f runs/m10/pull.pid ] && kill $$(cat runs/m10/pull.pid) 2>/dev/null; rm -f runs/m10/pull.pid; echo "pull stopped"

alert-probe:    ## module 10: the alert rule stand-in: while the probe of SERVICE says NOT OK, send ServiceProbeFailing to Alertmanager every 15 s, in the background
	@mkdir -p runs/m10; nohup python3 headless/probe_alert.py run $(SERVICE) >runs/m10/probe.log 2>&1 & echo $$! > runs/m10/probe.pid; echo "watching the probe of $(SERVICE), log in runs/m10/probe.log"

alert-probe-stop: ## module 10: stop the stand-in
	@[ -f runs/m10/probe.pid ] && { pkill -P $$(cat runs/m10/probe.pid) 2>/dev/null; kill $$(cat runs/m10/probe.pid) 2>/dev/null; }; rm -f runs/m10/probe.pid; echo "probe watcher stopped"

jobs:           ## module 10: the receiver's jobs
	@bin/headless jobs

replay-webhook: ## module 10: send the first saved webhook again, exactly as it came. make replay-webhook WEBHOOK=2 for another
	@bin/headless replay $(WEBHOOK)

plugin:         ## module 10: build the operator as one plugin and a one-plugin marketplace in dist/. make plugin VERSION=1.1.0 for a new version
	python3 headless/make_plugin.py build $(if $(VERSION),--version $(VERSION))
	@out=$$(claude plugin validate dist/aiops-operator 2>&1); rc=$$?; echo "$$out" | grep -E '^(✔|✘) Validation'; [ $$rc -eq 0 ] || echo "$$out"; exit $$rc

plugin-list:    ## module 10: every file of the plugin with a checksum, for the reviewer
	@python3 headless/make_plugin.py list

plugin-install: ## module 10: install the plugin into a clean profile (runs/m10/profile). Calls no model
	@bin/plugin-install-clean

plugin-remove:  ## module 10: delete that profile
	@bin/plugin-install-clean remove

subagent-compare: ## module 10 (optional, LIVE, 2 runs per incident): one agent against two subagents on the same incidents, into evals/m10-subagents.json. make subagent-compare INCIDENTS=2 (default 3)
	python3 headless/compare.py run $(or $(INCIDENTS),3)

subagent-table: ## module 10: the comparison (your runs if you made them, else the prepared one)
	@python3 headless/compare.py table

check-m10:      ## read-only: PASS or FAIL per line. Never trips a fault, restarts anything or calls a model
	@bin/check-m10

test-m10:       ## module 10: offline tests of the receiver, the alert stand-in, the plugin build, the comparison and the hook. No cluster, no network, no model
	python3 -W ignore headless/test_m10.py

catch-up-m10:   ## the starting state of M10: M9's state with the ITSM running, Alertmanager from module 5, the skills of modules 5, 6 and 9, M5's incidents, no old receiver state
	@$(MAKE) --no-print-directory catch-up-m9
	@$(MAKE) --no-print-directory port-forward
	@mkdir -p runs/m5 evals
	@test -f runs/m5/incidents.json || { cp data/seed/prepared/m5-alerts.json runs/m5/latest-alerts.json && python3 correlate/correlate.py run >/dev/null && echo "module 5 incidents rebuilt from the supplied alerts"; }
	@for s in triage-incident investigate-root-cause find-similar-incidents; do bin/install-skill $$s --prepared >/dev/null; done; echo "prepared skills installed: triage-incident, investigate-root-cause, find-similar-incidents"
	@$(MAKE) --no-print-directory itsm-up
	@$(MAKE) --no-print-directory install-itsm-skills >/dev/null
	@$(MAKE) --no-print-directory alertmanager >/dev/null && echo "Alertmanager (module 5 configuration) running, sink on localhost:9094"
	@$(MAKE) --no-print-directory reset-m10

reset-m10:      ## module 10: stop the receiver, the probe watcher and the fallback, clear runs/m10, the built plugin and the comparison of your own runs
	@$(MAKE) --no-print-directory headless-down alert-probe-stop headless-pull-stop >/dev/null; rm -rf runs/m10 runs/m10-* dist evals/m10-*; echo "module 10 results cleared"

# ---- module 11: governance, security and model drift. Offline: nothing runs in the cluster and no model is called in the core path. ----
.PHONY: test-m11 reset-m11
test-m11:       ## module 11: offline tests of the injection replay, the audit trail, the skill vet, the drift classifier and the control map
	python3 -W ignore security/test_m11.py

reset-m11:      ## module 11: remove runs/m11 and the runs/m11-* folders of the live agent runs (only what module 11 made)
	rm -rf runs/m11 runs/m11-*
	@echo "runs/m11 and runs/m11-* removed"

# ---- module 12: evaluation, ROI and the capstone incident. The scoreboard and the pages run on the host from files; the capstone needs the cluster and one agent run. ----
.PHONY: scoreboard regression-check wait-baseline capstone-up capstone-down roi incident-view check-m12 test-m12 catch-up-m12 reset-m12
scoreboard:     ## module 12: score the recorded runs against the test incidents with known answers, and save evals/m12-scoreboard.json
	bin/scoreboard run

regression-check: ## module 12: score a set of runs and compare with the saved scoreboard. make regression-check CANDIDATE=runs/recorded (default: the supplied run set after a skill edit)
	bin/scoreboard check $(or $(CANDIDATE),scoreboard/candidates/skill-edit)

capstone-up:    ## module 12: start the capstone receiver on localhost:9095 (module 10's receiver with the capstone prompt and an evidence snapshot), log in runs/m10/receiver.log
	@mkdir -p runs/m10; if [ -f runs/m10/receiver.pid ] && kill -0 $$(cat runs/m10/receiver.pid) 2>/dev/null; then echo "a receiver is already running (make capstone-down first)"; else \
	  nohup python3 capstone/receiver.py >runs/m10/receiver.log 2>&1 & echo $$! > runs/m10/receiver.pid; sleep 1; cat runs/m10/receiver.log; fi

wait-baseline:  ## module 12: wait until the load has run 8 minutes with no recorded change, so the capstone snapshot has a clean baseline (before make slow-release)
	@bin/wait-baseline

capstone-down:  ## module 12: stop the receiver
	@[ -f runs/m10/receiver.pid ] && kill $$(cat runs/m10/receiver.pid) 2>/dev/null; rm -f runs/m10/receiver.pid; echo "receiver stopped"

roi:            ## module 12: the ROI page, reports/roi.html: your module 1 baseline against the capstone. make roi RATE=60 APPROVAL=3
	bin/report record
	bin/report roi --rate $(or $(RATE),60) --approval-minutes $(or $(APPROVAL),3)

incident-view:  ## module 12: the incident view of the capstone, reports/incident.html
	bin/report incident

check-m12:      ## read-only: PASS or FAIL per line. Never trips a fault, restarts anything or calls a model
	@bin/check-m12

test-m12:       ## module 12: offline tests of the scores, the regression check, the capstone record, the ROI figures, the pages and the capstone prompt. No cluster, no network, no model
	python3 -W ignore scoreboard/test_m12.py

catch-up-m12:   ## the starting state of M12: M10's state (shop, ITSM, Alertmanager, skills), the write-postmortem skill, a baseline in evals/, no old capstone files
	@$(MAKE) --no-print-directory catch-up-m10
	@bin/install-skill write-postmortem --prepared >/dev/null && echo "prepared skill installed: write-postmortem"
	@$(MAKE) --no-print-directory port-forward
	@$(MAKE) --no-print-directory undo-slow-release >/dev/null 2>&1 || true
	@mkdir -p evals; if [ -f evals/baseline.json ]; then echo "keeping your evals/baseline.json"; else cp runs/recorded/m1-baseline.json evals/baseline.json; echo "no baseline of yours found: copied the supplied one (marked recorded)"; fi
	@$(MAKE) --no-print-directory reset-m12

reset-m12:      ## module 12: stop the receiver and the probe watcher, clear the capstone files (your baseline, scoreboard and regression history stay)
	@$(MAKE) --no-print-directory capstone-down alert-probe-stop >/dev/null; rm -rf runs/m10 runs/m12 reports evals/m12-capstone.json data/exports/capstone; [ -e data/exports/latest ] || rm -f data/exports/latest; echo "module 12 capstone results cleared (your scoreboard and regression history stay)"
