# Optional Task B: Capacity Model

**12-Month Ingest Growth Forecast**

Using `incidents_history.json`, we observe that incidents are tightly coupled to data scaling issues (e.g., N+1 queries, connection pool exhaustion, feature flag spam). As the business scales, both telemetry volume and service count will increase.

| Scenario | Growth Assumption | Ingest Multiplier (12 months) | Target State Monthly Cost | Budget Constraint ($25,200) |
|---|---|---|---|---|
| **Slow** | 10% volume growth. No new services. | 1.1x | ~$9,000 | Safe |
| **Expected** | 30% volume growth. 2 new microservices. | 1.3x | ~$10,600 | Safe |
| **Fast** | 100% volume growth. 5 new microservices. | 2.0x | ~$16,350 | Safe |

**Defending the Assumptions:**
* **Storage cost scales linearly:** In Grafana Cloud, log ($0.50/GB) and trace ($0.50/GB) costs scale linearly with ingest.
* **Active Series efficiency:** Metric cardinality (Active Series) doesn't strictly double just because traffic doubles. It scales with new hosts and new services. Hence, a 100% traffic growth only leads to ~50% metric cost growth.
* **Tail-based sampling protects trace costs:** Under the Fast scenario, a 2x traffic spike doesn't mean 2x trace costs, because the OTel Gateway aggressively samples out the healthy baseline. Trace storage cost only scales proportionally with the *error rate*, decoupling observability cost from raw traffic growth.
