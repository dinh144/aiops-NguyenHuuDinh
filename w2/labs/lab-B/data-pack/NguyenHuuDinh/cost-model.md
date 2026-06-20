# Cost Model (Current vs Target State)

| Line item | Vendor / Tool | Monthly Cost (Today) | Target Cost | Unit driver | Assumed Scale | Sensitivity (if data volume 2x) |
|---|---|---|---|---|---|---|
| APM + Hosts | Datadog Pro/APM | $12,100 | $0 | $40/host + add-on | 295 hosts | $0 (Switched to OTel/Tempo per GB) |
| Infrastructure Metrics | Datadog Pro | $5,400 | $0 | $18/host | 300 hosts | $0 |
| Custom Metrics | Datadog / Mimir | $2,200 | $3,200 | Active series | 400k series (after OTel drop) | Cost doubles to $6,400. Still well within budget. |
| Logs (Hot) | Datadog Logs | $1,800 | $0 | Events indexed | 1.05B events | $0 |
| Logs (Cold/Search) | Splunk Cloud / Loki | $13,900 | $1,000 | GB Ingested | 2000 GB/mo | Cost doubles to $2,000. Negligible impact. |
| Distributed Traces | Grafana Tempo | $0 | $250 | GB Ingested | 500 GB/mo (Tail-sampled) | Cost doubles to $500. Negligible impact. |
| Incident Routing | PagerDuty / OnCall | $3,900 | $0 | Users | 65 active users | $0 (Included in Grafana Pro) |
| Dashboards & Users | Grafana Cloud Pro | $1,050 | $2,535 | Per user ($39) | 65 users | User seats don't scale with data volume. |
| Status Page | Statuspage | $290 | $290 | Tier | Business Tier | Unchanged. |
| Synthetic Checks | Datadog / Grafana | $1,360 | $500 | Check runs | 270 checks | Check volume is static, unaffected by data. |
| OTel Gateway | AWS EKS (Self-host) | $0 | $400 | EC2 Instances | 4 x t3.xlarge | Autoscales to $800. |
| **Total** | | **$42,000** | **$8,175** | | | **~$10,925** |

**Reduction achieved:** ~$33,825 / month (**~80.5% reduction**).
**Credibility Check:** Grafana Cloud Pro pricing is public ($39/user/mo, $8 per 1000 active metrics series, $0.50/GB for Logs and Traces). Even with conservative estimates (2TB logs, 400k active series), the $8k target is robust and leaves massive headroom against the $25,200 (40% cut) constraint.
