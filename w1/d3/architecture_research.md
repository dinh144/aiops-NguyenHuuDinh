# W1-D3 Architecture Research Notes

Research date: 2026-06-03

| Topic | Source | Design impact |
|---|---|---|
| Kubernetes telemetry collection | https://opentelemetry.io/docs/platforms/kubernetes/getting-started/ | Use OTel Collector for Kubernetes telemetry collection. |
| Collector deployment | https://opentelemetry.io/docs/platforms/kubernetes/helm/collector/ | Model the collector as a dedicated collection layer. |
| Kafka retention/replay | https://kafka.apache.org/documentation/ | Use Kafka between collection and processing to buffer and replay telemetry. |
| Loki labels | https://grafana.com/docs/loki/latest/get-started/labels/ | Keep log labels low-cardinality and use Loki for hot log storage. |
| VictoriaMetrics | https://docs.victoriametrics.com/victoriametrics/ | Use a Prometheus-compatible store for metric retention. |
| Jaeger sampling | https://www.jaegertracing.io/docs/sampling/ | Use sampled traces to control trace storage cost. |
| Athena/S3 query | https://docs.aws.amazon.com/athena/ | Store cold data in S3 + Parquet for SQL-style postmortem queries. |

## Final Design

The final diagram uses an OpenTelemetry-first architecture:

```text
Service -> OTel Collector -> Kafka -> Stream Processor -> hot stores + cold archive
```

This design keeps app instrumentation portable, avoids direct coupling between producers and storage, and supports replay when feature extraction or log parsing logic changes.
