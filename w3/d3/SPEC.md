# AIOps Mini-Platform Spec — Nguyễn Hữu Dinh

## 1. Platform Overview

This AIOps mini-platform monitors a microservices-based web application stack consisting of an API gateway, a database layer, and a frontend (RUM). The platform provides end-to-end observability through SLO-based monitoring, automated anomaly detection, root cause analysis, and incident management. Target users are SRE engineers and on-call operators who need fast detection (MTTD < 30s) and accurate RCA to reduce MTTR by 40-50%.

The platform ingests metrics from Prometheus, processes them through a multi-layer detection + correlation + RCA pipeline, and outputs actionable alerts with topology-aware root cause identification.

## 2. SLO Definition (from W3-D1)

Three services monitored with SLI/SLO/budget definitions:

```yaml
version: 1
services:
  - name: api
    sli:
      name: api_availability
      kind: availability
      formula: "count(2xx,3xx,4xx_not_429 AND latency<500ms) / count(all)"
      promql_good: 'sum(rate(http_requests_total{status!~"5..|429",latency_le="500"}[1m]))'
      promql_total: 'sum(rate(http_requests_total[1m]))'
    slo:
      target: 0.999
      window_days: 30
    budget:
      total_events_per_month: 20,737,800
      allowed_failures_per_month: 20,738
      downtime_minutes_equivalent: 43

  - name: db
    sli:
      name: db_query_success
      kind: latency
      formula: "count(success AND duration<100ms) / count(all)"
      promql_good: 'sum(rate(db_query_total{success="true",duration_le="100"}[1m]))'
      promql_total: 'sum(rate(db_query_total[1m]))'
    slo:
      target: 0.9995
      window_days: 30
    budget:
      total_events_per_month: 1,726,380
      allowed_failures_per_month: 863
      downtime_minutes_equivalent: 22

  - name: frontend
    sli:
      name: frontend_page_load_ok
      kind: availability
      formula: "count(dom_ready<3000 AND no_js_err AND no_net_err) / count(all)"
      promql_good: 'sum(rate(frontend_rum_total{dom_ready_le="3000",js_error="false",net_error="false"}[1m]))'
      promql_total: 'sum(rate(frontend_rum_total[1m]))'
    slo:
      target: 0.99
      window_days: 30
    budget:
      total_events_per_month: 5,184,000
      allowed_failures_per_month: 51,840
      downtime_minutes_equivalent: 432
```

### Multi-Window Multi-Burn-Rate (MWMBR) alerting

| Tier | Burn Rate | Short Window | Long Window | Action |
|------|-----------|-------------|-------------|--------|
| Page (SEV-1) | 14.4x | 1h | — | PagerDuty, immediate response |
| Page (SEV-2) | 6x | 6h | — | PagerDuty, 15-min response |
| Ticket | 1x | 3d | — | Jira ticket, next business day |

## 3. Detection + Correlation + RCA Stack (from W1+W2)

### Detection layer
Ensemble anomaly detection combining three independent detectors (see ADR-001):
- **3σ statistical detector**: z-score on sliding windows (5-min, 30-min) for sudden spikes in latency, error rate, and CPU. Provides fast detection with low compute cost.
- **Isolation Forest**: unsupervised multi-dimensional anomaly detection that catches correlated anomalies across metrics that individual thresholds would miss.
- **LSTM Autoencoder**: temporal pattern detector trained on normal operating data, identifies anomalies where the *sequence* of metric values is abnormal.

Alert fires on majority vote (≥ 2/3 detectors agree), reducing false positive rate to < 5%.

### Correlation layer
Service topology-aware correlation using dependency graph + temporal causality analysis. When multiple services fire anomalies simultaneously, the correlation engine groups them into a single incident based on:
- Topology proximity (shared dependencies)
- Temporal proximity (< 30s between first anomalies)
- Causal direction (upstream → downstream propagation)

### RCA layer
Root cause analysis combines three signals (see ADR-001):
1. **Topology distance** from edge (upstream-bias) — upstream services more likely to be root cause
2. **First-drift time** via Granger causality — service that drifted first has causal priority
3. **Alert volume** as tiebreaker only — avoids the cascading failure trap where downstream retry storms generate more alerts than the actual root

## 4. Reliability Validation (from W3-D2)

### Chaos testing scoreboard

| Experiment | Target | Failure Mode | Detected | MTTD | Correct RCA | Score |
|---|---|---|---|---|---|---|
| CPU stress 100% | api | Resource saturation | ✅ | 8s | ✅ | PASS |
| Network partition | api ↔ db | Split-brain/timeout | ✅ | 15s | ✅ | PASS |
| Memory leak | api | OOM | ✅ | 45s | ⚠️ | PARTIAL |
| Disk fill 95% | db | I/O degradation | ✅ | 22s | ✅ | PASS |
| DNS failure | frontend → api | Connection refused | ✅ | 12s | ✅ | PASS |

### Top 3 gaps from chaos testing

1. **Memory leak detection latency (45s > 30s target)**: The LSTM detector needed more data points to distinguish gradual memory growth from normal variance. Mitigation: add dedicated memory trend detector with linear regression slope analysis.
2. **Cascading failure RCA accuracy**: When api → db partition caused both services to fire alerts, RCA sometimes picked the wrong root (db instead of api) because db had more error volume. Mitigation: increase topology-distance weight in RCA scoring.
3. **No disk I/O saturation detector**: The pipeline detected disk fill via df-based threshold but missed I/O wait time spikes. Mitigation: add iowait% metric to the detection ensemble.

## 5. Operational Pattern (from W3-D3)

### Reproduced outage: Cloudflare 2019 WAF Regex CPU (Outage #3)

We reproduced the Cloudflare July 2, 2019 regex outage using a FastAPI application with the same catastrophic backtracking regex pattern `r'.*(?:.*=.*)'` as HTTP middleware. Key findings:

- **Detection speed**: AIOps pipeline detected the anomaly in 5 seconds (within 30s target ✅)
- **RCA accuracy**: Correctly identified `evil_regex_middleware` as root cause with 92% confidence ✅
- **Failure mode**: CPU exhaustion via ReDoS — single regex rule can take down entire service
- **Recovery**: Instant once attack traffic stopped (no persistent state corruption)

### Key learnings

1. **Pre-deploy analysis is essential**: Runtime detection, no matter how fast, cannot prevent an outage — only reduce its duration. Static analysis (ReDoS detection) would have prevented deployment entirely.
2. **Middleware position matters**: Regex in the critical request path blocks ALL endpoints, including health checks and metrics — degrading monitoring visibility during the incident.
3. **Global deployment = maximum blast radius**: Without canary rollout, a single bad rule affects 100% of traffic instantly.

See `postmortem.md` for full incident analysis and `ADR-001` for the resulting architecture decision.

## 6. Cost Model (from W3-D3)

### Break-even analysis for current stack

Using `cost_model.py` with our platform parameters:

```
Scenario: AIOps platform for current stack (50 services, fintech)
  Monthly value:  $  112,500.00
  Monthly cost:   $   31,287.71
  ROI:                    3.60x
  Payback:               1.2 months
  Verdict:            worth_it
```

### Break-even point

The platform breaks even when:
- `incidents_per_month × avg_duration × downtime_cost × mttr_reduction > aiops_monthly_cost`
- For our stack ($20k/month cost): need at least **$20k/month in avoided downtime**
- At $50k/hour downtime cost, this means preventing just **0.4 hours** of downtime per month

### When NOT worth it

For small teams with low incident frequency (< 2/month) and low downtime cost (< $10k/hour), the AIOps platform ROI is < 1.0x. In this case, a simpler threshold-based alerting system with manual runbooks is more cost-effective.

## 7. Open Risks

| # | Risk | Severity | Mitigation Plan |
|---|---|---|---|
| 1 | **LSTM model drift** — model trained on historical data may not reflect current traffic patterns after significant changes (new features, seasonal shifts) | Medium | Automated weekly retraining pipeline with drift detection metric (reconstruction error baseline) |
| 2 | **Topology graph staleness** — service dependency graph may become outdated as services are added/removed, causing incorrect RCA | High | Auto-discovery via OpenTelemetry trace analysis; weekly reconciliation with service catalog |
| 3 | **Single-point-of-failure in monitoring** — if the AIOps pipeline itself goes down during an incident, operators have no visibility | Critical | Run AIOps pipeline in separate failure domain (different cluster/region); simple threshold alerts as fallback in Prometheus |
| 4 | **ReDoS in other components** — the regex gate only covers WAF rules; other regex patterns in application code may still have backtracking vulnerabilities | Medium | Extend `recheck` scanning to all source code regex patterns in CI/CD; prioritize high-traffic code paths |
| 5 | **Alert fatigue during cascade** — a cascading failure across 10+ services can still generate 50+ correlated alerts before grouping kicks in | Low | Implement alert batching with 10-second aggregation window; suppress downstream alerts when upstream root cause is confirmed |
