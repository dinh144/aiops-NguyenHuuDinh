# Component Decision Table

| Capability | Chosen Component / Vendor | Why this one | What gets worse if we change our mind in six months |
|---|---|---|---|
| Metrics ingestion + storage + query | **Grafana Mimir (Cloud)** | Consolidates metrics with traces/logs in one UI (Grafana) and scales linearly via object storage. | We have to rewrite all PromQL alerts and dashboards to a new vendor's proprietary query language. |
| Logs ingestion + storage + search | **Grafana Loki (Cloud)** | Drops the $13.9k Splunk bill by using S3-backed label-indexing, seamlessly linking with trace IDs. | Regex-heavy unstructured log searches become significantly slower than Splunk's inverted index. |
| Distributed tracing | **Grafana Tempo + OTel Gateway** | Allows tail-based sampling (100% of errors) without vendor SDK lock-in or high host-based agent costs. | Developers lose Datadog's out-of-the-box auto-instrumentation magic and must tune OTel explicitly. |
| Alerting + correlation | **Grafana Alerting** | Natively groups alerts by service graph labels, preventing the 47-alert storms seen in PagerDuty. | Moving away means re-implementing complex service-graph grouping logic in another rules engine. |
| Incident routing + paging | **Grafana OnCall** | Included in Grafana Cloud Pro ($39/user), eliminating PagerDuty's $3.9k/mo bill while keeping the single pane of glass. | We lose access to PagerDuty's massive ecosystem of third-party integrations and advanced scheduling. |
| Dashboards + SLO tracking | **Grafana UI** | Industry standard, already partially adopted, prevents mid-incident context switching across 4 tools. | If we leave, we lose the unified correlation (Trace to Log to Metric) built natively into the UI. |
