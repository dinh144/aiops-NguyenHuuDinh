# ADR 001: Standardize Ingestion on OpenTelemetry (OTel) Collector

**Context:**
The current stack relies on vendor-specific agents (Datadog Agent, Splunk Forwarder). This causes vendor lock-in (costing $11,800/mo just for APM hosts) and limits our ability to control data volume before it hits the vendor's billing meter. Tracing currently samples at 1% randomly, hiding tail latency root causes (Pain Point 2). Custom metric cardinality recently exploded, costing $2,200 (Pain Point 4). We need an ingestion layer we control.

**Decision:**
We will deploy the OpenTelemetry Collector in a two-tier architecture:
1. **DaemonSet (Agent) Tier:** Deployed on all nodes to collect logs, metrics, and traces from local pods.
2. **Gateway Tier:** A centralized cluster of OTel Collectors that performs processing, cardinality filtering, and tail-based sampling before routing data to the backend.

**Alternatives considered + rejected:**
1. **Datadog Agent with Vector:** Use Vector to route logs to a cheaper store while keeping Datadog APM.
   *Rejected because:* It does not solve the $11,800 APM host tax, and does not allow for cross-service tail-based sampling of traces.
2. **Direct-to-SaaS SDKs:** Instrument applications to send directly to Grafana Cloud.
   *Rejected because:* We lose the ability to drop high-cardinality tags centrally or buffer data during SaaS outages.

**Consequences:**
* **Positive:** Vendor lock-in is broken. We can implement tail-based sampling at the Gateway (retaining 100% of errors while dropping 95% of successful requests) to fix the tracing visibility gap. We can drop `customer_id` tags centrally to prevent billing spikes.
* **Negative:** We lose Datadog's proprietary auto-instrumentation and out-of-the-box infrastructure dashboards. The platform team must now operate the Gateway cluster (adding ~$400/mo in compute and some operational burden).
