# ADR 002: Replace Splunk with Grafana Loki for Log Storage

**Context:**
Log storage in Splunk currently costs $13,900/month. Additionally, queries crossing a 7-day window suffer from >25s latency (Pain Point 1), and index rotations occasionally break dashboards mid-incident (Pain Point 6). The cost-to-signal ratio is poor. We need a cheaper log store that integrates directly with traces and metrics to reduce context switching (Pain Point 3 & 8).

**Decision:**
Migrate log ingestion and storage to Grafana Loki (managed in Grafana Cloud). Loki uses label-based indexing rather than full-text indexing and stores chunks natively in S3, radically reducing costs to ~$0.50/GB. 

**Alternatives considered + rejected:**
1. **Self-Hosted OpenSearch (ELK):**
   *Rejected because:* While hardware costs are low, managing JVM heaps, sharding, and index lifecycles requires dedicated SRE headcount, violating the principle of not substituting SaaS cost for hidden operational labor.
2. **Datadog Logs (Cold Tier):** Move Splunk logs to Datadog's cold tier.
   *Rejected because:* Datadog cold logs must be "rehydrated" to be searched, causing massive MTTR delays during an incident if older context is suddenly needed.

**Consequences:**
* **Positive:** Saves over $12,000/month immediately. Logs will be queryable in the exact same UI as metrics and traces. Because Loki indexes trace IDs natively, engineers can jump from a trace to the exact logs for that request instantly.
* **Negative:** Loki does not parse and index every word. Free-text regex searches over unstructured logs (e.g., `grep "some random string"`) will be slower than Splunk. Engineering teams will be forced to adopt structured JSON logging and attach proper labels for performant queries.
