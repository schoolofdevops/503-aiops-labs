Tool surface for this run: the Grafana tools only.
The data source uids are prometheus and loki.
The service graph is the metric traces_service_graph_request_total, with the labels client and server. The callers of a service are the client values where server is that service.
Kubernetes events are logs in Loki, for the last hour: {service_name="unknown_service", k8s_namespace_name="shop"} | json | line_format "{{.object_reason}} {{.object_regarding_name}}: {{.object_note}}"
