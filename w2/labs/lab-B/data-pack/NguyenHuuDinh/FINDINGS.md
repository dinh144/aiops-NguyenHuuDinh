# Findings & Reflections

### 1. Hardest capability to replace
The hardest capability to replace was **PagerDuty's incident routing**. PagerDuty has deeply embedded tribal knowledge in its routing rules and a massive ecosystem of integrations. We compromised by choosing **Grafana OnCall**, trading PagerDuty's rich third-party ecosystem for tighter native correlation (alert grouping by service graph). This addresses Pain Point 5 (47 alerts in 90 seconds) but requires rebuilding all schedules from scratch.

### 2. Resilience vs. Cost trade-off
We traded raw log query speed on unstructured text for massive cost savings. By dropping Splunk's inverted index in favor of Grafana Loki's label-based indexing, we saved **~$12,900/month**. The trade-off is that unstructured regex searches (e.g., `grep "exception context"`) may take 5-10 seconds longer per query. We mitigated this MTTR risk by injecting `trace_id` into logs via the OTel Collector, allowing engineers to bypass text search entirely by clicking directly from a slow trace to its exact log lines.

### 3. Impact of a 60% budget cut constraint
Our design achieved an ~80.5% reduction (dropping from $42,000 to ~$8,175/month), so a 60% constraint would not change our architecture. However, if forced to cut *even further* (e.g., 95%), we would drop Grafana Cloud SaaS entirely and self-host VictoriaMetrics (for metrics) and ClickHouse (for logs/traces). This tells us that the structure of observability cost is dominated by **SaaS vendor margins on commodity storage**. The actual compute/storage cost is low; we are paying for managed convenience.

### 4. Pattern copied from a real-world system
The **OTel Collector Gateway tier with tail-based sampling** is a pattern heavily utilized by Uber (Jaeger) and Pinterest. They use gateway buffers to wait for a request to complete before deciding to keep the trace. I adapted this pattern by replacing their complex, self-hosted Cassandra/Kafka backend with managed Grafana Tempo, keeping the intelligence at the edge (Gateway) but offloading the storage operational burden to SaaS.

### 5. Biggest unknown & POC Plan
The biggest unknown that could derail the migration at Week 4 is the **OTel Gateway's tail-based sampling memory footprint and accuracy**. If the buffer drops traces during high load, we lose visibility into critical errors.
**POC Plan:**
* **Component:** OTel Collector Gateway (Tail-Sampling Processor).
* **Assumption to validate:** A single 8GB memory Gateway node can buffer 30 seconds of traces for 10 services at peak load and accurately retain 100% of injected errors.
* **Measurement:** Generate 10x normal trace volume via a load test with a 1% injected error rate. Monitor Gateway memory usage (must stay < 80%) and verify that exactly 100% of the injected errors appear in the Grafana Tempo backend.
