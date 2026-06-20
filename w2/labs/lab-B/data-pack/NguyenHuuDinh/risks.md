# Risk Register

| Risk Description | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|
| **Alert translation misses critical edge cases** during translation from Datadog/Splunk to PromQL/LogQL. | Medium | High | Run a 2-week shadow alerting period where both systems run parallel; compare firing events automatically. | Platform Lead |
| **Loki query performance degrades** for unstructured text searches compared to Splunk. | High | Medium | Pre-process logs in OTel Gateway to extract critical attributes (`customer_id`, `trace_id`) into structured labels before sending. | Observability Eng |
| **Grafana OnCall lacks advanced scheduling** overrides that PagerDuty provides, frustrating on-call engineers. | Low | Medium | Audit current PagerDuty schedules before migration; build custom Terraform automation for schedule overrides if needed. | SRE |
| **Developers resist learning PromQL/LogQL**, slowing down MTTR initially during incidents. | Medium | Medium | Provide 2 internal hands-on workshops and create an internal "Cheat Sheet" mapping common DD queries to Grafana queries. | Platform Team |
| **OTel Gateway tail-sampling drops traces** due to memory buffer limits during traffic spikes. | Medium | High | Over-provision OTel Gateway memory by 300% during Week 4 rollout and configure aggressive shedding policies for non-errors. | SRE |
| **Splunk contract auto-renews** before the migration completes, trapping budget for another 12 months. | Low | High | Send formal non-renewal notice to Splunk immediately on Day 1 of the project (7 months early). | Engineering Manager |
