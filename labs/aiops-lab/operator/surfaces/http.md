Tool surface for this run: the Grafana HTTP API, through the Bash tool and curl only. Use no other command, and no shell operators.
Send this header on every call: -H "Authorization: Bearer $GRAFANA_SERVICE_ACCOUNT_TOKEN". Use curl -s -G with --data-urlencode.
Prometheus: http://localhost:3000/api/datasources/proxy/uid/prometheus/api/v1/query, parameter query.
The service graph is the metric traces_service_graph_request_total, with the labels client and server. The callers of a service are the client values where server is that service.
Kubernetes events are logs in Loki: http://localhost:3000/api/datasources/proxy/uid/loki/loki/api/v1/query_range, parameter query. Without start and end it returns the last hour.
Events query: {service_name="unknown_service", k8s_namespace_name="shop"} | json | line_format "{{.object_reason}} {{.object_regarding_name}}: {{.object_note}}"
