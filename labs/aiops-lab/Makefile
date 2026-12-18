# aiops-lab: short names for the commands the labs use. Every target is a plain command you could type by hand.
SHELL := /bin/bash
CHART_VERSION := 0.43.1
COLLECTOR_CHART := 0.185.0
LOCUST := uv run --with locust==2.48.0 locust
WAIT := 10m
USERS := 5
N := 8

.PHONY: check-tools check-agent cluster prep catch-up-m2 up-shop port-forward load stop fault-payment fault-list fault-clear check-m1 orders operator-setup grafana telemetry telemetry-down export-window check-m2 catch-up-m3 topology bad-deploy undo-bad-deploy check-mcp check-m3 score-threshold score-seasonal score-sweep ml-prepared ml-live sample learn fault-leak leak normal-deploy undo-normal-deploy watch watch-only rewatch four-ways check-m4 catch-up-m4 alertmanager alertmanager-down burst noise-table correlate install-skill triage group-agent check-m5 catch-up-m5 test-m5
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
	@nohup $(LOCUST) -f shop/load.py --headless -u $(USERS) -r 1 -t 60m -H http://localhost:8080 >runs/load.log 2>&1 & echo $$! > runs/load.pid; echo "load started, log in runs/load.log"

orders:         ## a short burst of test orders: make orders N=12 (default 8, four at a time). Gentler than make load on a small machine
	@bin/place-orders $(N)

stop:           ## stop the load and the port-forwards this Makefile started
	@for f in runs/load.pid runs/port-forward.pid runs/grafana.pid runs/sample.pid runs/alertmanager.pid runs/sink.pid; do [ -f $$f ] && { p=$$(cat $$f); c=$$(pgrep -P $$p 2>/dev/null); kill $$p $$c 2>/dev/null; }; rm -f $$f; done; echo stopped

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
