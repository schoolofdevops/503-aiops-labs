# aiops-lab: short names for the commands the labs use. Every target is a plain command you could type by hand.
SHELL := /bin/bash
CHART_VERSION := 0.43.1
COLLECTOR_CHART := 0.185.0
LOCUST := uv run --with locust==2.48.0 locust
WAIT := 10m
USERS := 5
N := 8

.PHONY: check-tools check-agent cluster prep catch-up-m2 up-shop port-forward load stop fault-payment fault-list fault-clear check-m1 orders operator-setup grafana telemetry telemetry-down export-window check-m2 catch-up-m3 topology bad-deploy undo-bad-deploy check-mcp check-m3
BAD_CPU := 10m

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
	@for f in runs/load.pid runs/port-forward.pid runs/grafana.pid; do [ -f $$f ] && { pkill -P $$(cat $$f) 2>/dev/null; kill $$(cat $$f) 2>/dev/null; }; rm -f $$f; done; echo stopped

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
	$(MAKE) up-shop
	bin/fault clear
	$(MAKE) telemetry
	$(MAKE) grafana
	$(MAKE) operator-setup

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
