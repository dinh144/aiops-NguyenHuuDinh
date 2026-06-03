# W1-D3 Architecture: Payment Service Anomaly Detection

Draw.io source: `architecture.drawio`

Exported image: `architecture.png`

Use case: detect anomaly on `payment-service`, then debug using the standard incident path:

```text
metric anomaly -> trace drilldown -> log root-cause evidence
```

## Pipeline

```text
Payment Service
-> OpenTelemetry Collector
-> Kafka
-> Stream Processor
-> VictoriaMetrics / Loki / Jaeger / S3 + Parquet
-> Grafana / Alertmanager / Anomaly Model / Athena-DuckDB
```

## Component Choices

| Stage | Choice | Reason |
|---|---|---|
| Instrumentation | OpenTelemetry SDK | Vendor-neutral metrics, logs, and traces. |
| Collection | OTel Collector DaemonSet | Batch, retry, and enrich telemetry with Kubernetes metadata. |
| Transport | Kafka | Buffer telemetry, replay after downstream failure, support many consumers. |
| Processing | Flink-style stream processor | Parse, filter, enrich, and compute rolling features. |
| Metrics | VictoriaMetrics | Prometheus-compatible time-series storage. |
| Logs | Grafana Loki | Lower-cost label-indexed hot log storage. |
| Traces | Jaeger | Request path and bottleneck drilldown with sampling. |
| Archive | S3 + Parquet | Cheap long-term storage for postmortem and model training. |

## Incident Flow

1. Anomaly model or metric rule detects `payment_latency_p99` spike.
2. Grafana shows service impact and SLO context.
3. Jaeger trace identifies the slow dependency or service span.
4. Loki log template spike explains the concrete error, such as DB timeout.
5. Alertmanager/PagerDuty routes the incident to the right owner.
