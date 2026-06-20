# Eight-Week Migration Plan

**Principle:** No observability blackout. All cut-overs are done in parallel shadow mode first.

### Week 1: OTel Foundation & Dual-Write Metrics
* **Action:** Deploy OTel Collector DaemonSet alongside Datadog agents. Configure to scrape Prometheus metrics and send to Grafana Mimir.
* **Go/No-Go Gate:** CPU/Memory metrics in Mimir match Datadog within 5% variance for 24 hours.
* **Rollback:** Delete the OTel DaemonSet (0 mins MTTR).

### Week 2: Log Routing & Loki
* **Action:** Configure OTel DaemonSet to parse logs and send to Grafana Loki. Enforce structured JSON rules.
* **Go/No-Go Gate:** On-call engineer successfully locates logs for a synthetic error in Loki within 10 seconds.
* **Rollback:** Disable Loki exporter in OTel config (5 mins MTTR).

### Week 3: Gateway Tier & Tracing Pilot
* **Action:** Deploy OTel Gateway tier. Switch `recommender-svc` and `notification-svc` (low criticality) to OTel tracing instead of Datadog APM.
* **Go/No-Go Gate:** Tail-based sampling at Gateway correctly retains 100% of injected synthetic errors.
* **Rollback:** Re-enable Datadog APM SDK config for pilot services (10 mins MTTR via redeploy).

### Week 4: Tracing Rollout & Dashboard Translation
* **Action:** Roll out OTel tracing to all remaining services (`payment-svc`, `checkout-svc`, etc.). Migrate top 10 exec and service dashboards from Datadog to Grafana.
* **Go/No-Go Gate:** Distributed trace captures the full critical path from `edge-lb` to `catalog-db`.
* **Rollback:** Revert tracing configs to Datadog.

### Week 5: Alerting Shadow Mode
* **Action:** Translate all PagerDuty routing rules and Datadog monitors to Grafana Alerting. Route new alerts to a quiet Slack `#shadow-alerts` channel.
* **Go/No-Go Gate:** 95% of historical alert conditions fire in Grafana at the same time they fire in Datadog.
* **Rollback:** Discard the Grafana alert rules; keep DD active.

### Week 6: Cut Over Incident Routing
* **Action:** Switch PagerDuty integration endpoints to Grafana OnCall. Turn off Datadog monitors.
* **Go/No-Go Gate:** On-call engineer independently acknowledges a test page via Grafana OnCall mobile app.
* **Rollback:** Reactivate PagerDuty schedules and re-enable Datadog monitors (5 mins MTTR).

### Week 7: Decommissioning Phase 1
* **Action:** Remove Datadog Agents and Splunk Forwarders from all hosts. 
* **Go/No-Go Gate:** Verify no observability blackout during business hours following agent removal.
* **Rollback:** Re-apply helm charts for DD/Splunk agents.

### Week 8: Contract Termination & Cleanup
* **Action:** Execute Splunk non-renewal clause. Export any required historical audit logs from Splunk to AWS S3 Glacier. Terminate Datadog and PagerDuty subscriptions.
* **Rollback:** N/A (One-way door, gated by success of Weeks 1-7).
