# aiops-lab: short names for the commands the labs use. Every target is a plain command you could type by hand.
SHELL := /bin/bash
CHART_VERSION := 0.43.1
LOCUST := uv run --with locust==2.48.0 locust
WAIT := 10m

.PHONY: check-tools check-agent cluster prep catch-up-m2 up-shop port-forward load stop fault-payment fault-list fault-clear check-m1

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

port-forward:   ## the shop's front door on localhost:8080, in the background
	@mkdir -p runs
	@curl -s -o /dev/null localhost:8080 && echo "localhost:8080 already answers" || \
	  { nohup kubectl port-forward -n shop svc/frontend-proxy 8080:8080 >runs/port-forward.log 2>&1 & echo $$! > runs/port-forward.pid; sleep 3; echo "port-forward started"; }

load:           ## the named load profile "steady": 5 users, in the background, log in runs/load.log
	@mkdir -p runs
	@nohup $(LOCUST) -f shop/load.py --headless -u 5 -r 1 -t 60m -H http://localhost:8080 >runs/load.log 2>&1 & echo $$! > runs/load.pid; echo "load started, log in runs/load.log"

stop:           ## stop the load and the port-forward this Makefile started
	@for f in runs/load.pid runs/port-forward.pid; do [ -f $$f ] && kill $$(cat $$f) 2>/dev/null; rm -f $$f; done; echo stopped

fault-payment:  ## trip paymentFailure at 100%
	bin/fault paymentFailure 100%

fault-list:     ## every flag and its variant
	bin/fault list

fault-clear:    ## every flag off
	bin/fault clear

check-m1:       ## read-only: PASS or FAIL per line
	@bin/check-m1

catch-up-m2:    ## the starting state of M2: shop running, flags off, a baseline in evals/ (yours, or the supplied one)
	$(MAKE) up-shop
	bin/fault clear
	@mkdir -p evals
	@if [ -f evals/baseline.json ]; then echo "keeping your evals/baseline.json"; \
	  else cp runs/recorded/m1-baseline.json evals/baseline.json; echo "no baseline of yours found: copied the supplied one (marked recorded)"; fi
