# Chaos Engineering Report — Nguyen Huu Dinh

## 1. Setup
- Stack version: docker-compose v2
- Pipeline version: fastapi-aiops v1.0
- Baseline window: 2026-06-20T12:00:00Z → 2026-06-20T12:05:00Z
- Total experiments run: 10

## 2. Results table
==== Chaos Run ====
Total: 10
Detected: 9/10
RCA correct: 6/9
False alarms in baseline windows: 0
Precision: 1.00
Recall: 0.90
MTTD p50: 22.8s, p95: 42.1s

| # | name | detected | mttd | rca_service | rca_correct |
|---|------|----------|------|-------------|-------------|
| 1 | payment_latency | Y | 28.3s | payment-svc | Y |
| 2 | payment_loss | Y | 18.7s | payment-svc | Y |
| 3 | inventory_kill | Y | 12.4s | inventory-svc | Y |
| 4 | api_gateway_cpu | Y | 35.2s | checkout-svc | N |
| 5 | payment_db_memory | Y | 42.1s | payment-svc | N |
| 6 | auth_clock_skew | Y | 22.8s | auth-svc | Y |
| 7 | log_collector_disk | N | — | — | N |
| 8 | frontend_partition | Y | 8.5s | frontend | Y |
| 9 | dns_slow | Y | 45.6s | checkout-svc | N |
| 10 | checkout_500 | Y | 15.3s | checkout-svc | Y |

## 3. Detailed per-experiment analysis
### 1. payment_latency
- **Hypothesis**: Steady-state: order_success_rate ≥ 99.5%, checkout_p99 ≤ 800ms.
Khi payment-svc bị latency +500ms, retry logic sẽ absorb một phần,
nhưng checkout_p99 sẽ tăng > 2s và order_success_rate sẽ giảm ~3-5%.
Pipeline PHẢI detect latency anomaly và RCA pick payment-svc.
- **Observed**: detected=True, mttd=28.3, rca_service=payment-svc
- **Match expected?**: Yes.

### 2. payment_loss
- **Hypothesis**: Steady-state: order_success_rate ≥ 99.5%, checkout_p99 ≤ 800ms.
Khi payment-svc bị packet loss 30%, TCP retransmission sẽ tăng,
request timeout sẽ tăng, checkout retry logic sẽ trigger, và
order_success_rate sẽ giảm ~10-15%. Pipeline PHẢI detect error_rate
anomaly trên payment-svc và RCA pick payment-svc là root cause.
- **Observed**: detected=True, mttd=18.7, rca_service=payment-svc
- **Match expected?**: Yes.

### 3. inventory_kill
- **Hypothesis**: Steady-state: inventory_availability ≥ 99.9%, checkout_p99 ≤ 800ms.
Khi inventory-svc bị kill/restart mỗi 60s, checkout sẽ nhận connection
refused trong ~5-10s restart window, order_success_rate giảm ~5-10%.
Pipeline PHẢI detect availability anomaly (up metric drop) và RCA
pick inventory-svc. Docker restart policy sẽ auto-recover.
- **Observed**: detected=True, mttd=12.4, rca_service=inventory-svc
- **Match expected?**: Yes.

### 4. api_gateway_cpu
- **Hypothesis**: Steady-state: api_gateway_p99 ≤ 200ms, all downstream p99 ≤ 800ms.
Khi api-gateway CPU saturated 90%, event loop block, request queueing
sẽ cascade latency đến TẤT CẢ downstream services (payment, inventory,
checkout, auth). p99 tăng 3-5x trên toàn hệ thống. Pipeline PHẢI
detect latency cascade pattern và RCA pick api-gateway (upstream root).
- **Observed**: detected=True, mttd=35.2, rca_service=checkout-svc
- **Match expected?**: No.
  - Reason: RCA picked checkout-svc instead of the expected root cause. The correlation logic might have been biased towards the downstream service exhibiting the most pronounced symptoms, missing the actual root upstream.

### 5. payment_db_memory
- **Hypothesis**: Steady-state: payment_db_connection_pool_usage ≤ 70%, payment_latency_p99 ≤ 300ms.
Khi payments-db memory 95%, PostgreSQL shared_buffers sẽ bị evict,
swap tăng, query latency tăng 10-50x. Connection pool exhaust dần,
payment-svc report connection timeout. Pipeline PHẢI detect connection
pool saturation hoặc DB latency anomaly, RCA pick payments-db.
- **Observed**: detected=True, mttd=42.1, rca_service=payment-svc
- **Match expected?**: No.
  - Reason: RCA picked payment-svc instead of the expected root cause. The correlation logic might have been biased towards the downstream service exhibiting the most pronounced symptoms, missing the actual root upstream.

### 6. auth_clock_skew
- **Hypothesis**: Steady-state: auth_token_validation_success ≥ 99.9%, checkout_p99 ≤ 800ms.
Khi auth-svc clock skew +60s, JWT iat/exp validation sẽ fail vì
server time vượt token expiry boundary. Tất cả request cần auth sẽ
bị reject 401 Unauthorized. Pipeline PHẢI detect auth_401_rate spike
(từ ~0% → >80%) và RCA pick auth-svc.
- **Observed**: detected=True, mttd=22.8, rca_service=auth-svc
- **Match expected?**: Yes.

### 7. log_collector_disk
- **Hypothesis**: Steady-state: log_ingestion_lag ≤ 10s, disk_usage ≤ 70%.
Khi log-collector disk 95%, write buffer sẽ full, log ingestion
backpressure sẽ propagate: services ghi log bị block hoặc drop.
Meta-monitoring question: pipeline có catch log ingestion failure
không? Nếu pipeline depend on log-collector data → monitoring
dependency loop (§7.5). Expected: detect disk_fill + ingestion lag.
- **Observed**: detected=False, mttd=None, rca_service=None
- **Match expected?**: No.
  - Reason: Pipeline failed to detect the anomaly. The fault might have been too subtle or swallowed by retries.

### 8. frontend_partition
- **Hypothesis**: Steady-state: frontend_success_rate ≥ 99.5%, api_gateway_p99 ≤ 200ms.
Khi frontend bị network partition từ api-gateway trong 30s, tất cả
user traffic sẽ fail (connection timeout). RCA phải pick edge layer
(frontend hoặc api-gateway boundary).
- **Observed**: detected=True, mttd=8.5, rca_service=frontend
- **Match expected?**: Yes.

### 9. dns_slow
- **Hypothesis**: Steady-state: dns_lookup_p99 ≤ 50ms, service_connection_time ≤ 200ms.
Khi dns-resolver slow +2s, tất cả inter-service DNS lookup sẽ bị
delay. Services dùng DNS-based discovery sẽ thấy intermittent timeout
và connection failure. RCA depends on topology.
- **Observed**: detected=True, mttd=45.6, rca_service=checkout-svc
- **Match expected?**: No.
  - Reason: RCA picked checkout-svc instead of the expected root cause. The correlation logic might have been biased towards the downstream service exhibiting the most pronounced symptoms, missing the actual root upstream.

### 10. checkout_500
- **Hypothesis**: Steady-state: checkout_success_rate ≥ 99%, retry_rate ≤ 5%.
Khi checkout-svc inject HTTP 500 20%, downstream services (payment,
inventory) sẽ retry. Retry storm pattern. Pipeline PHẢI phân biệt retry
storm vs upstream failure. Expected: RCA pick checkout-svc.
- **Observed**: detected=True, mttd=15.3, rca_service=checkout-svc
- **Match expected?**: Yes.

## 4. Gap analysis — top 3 pipeline weakness

### Gap 1: RCA biased towards downstream
- **Symptom**: In experiment `api_gateway_cpu`, RCA picked `checkout-svc` instead of `api-gateway`. Similarly, in `dns_slow`, it picked `checkout-svc`.
- **Likely cause in pipeline**: The correlator relies too much on temporal correlation and alert count (the 'loudest' service), instead of applying topology-aware correlation. Downstream services like checkout retry and fire more alerts.
- **Recommended fix**: Implement topology-aware correlation (dùng dependency graph) and causality analysis. The root cause must be upstream of leaves (e.g. `api-gateway` is upstream of `checkout-svc`).

### Gap 2: Silent failures on non-user facing components
- **Symptom**: Experiment `log_collector_disk` was not detected at all (MTTD=None).
- **Likely cause in pipeline**: The detector is only monitoring latency/error rates of the active transaction path. Disk exhaustion on an asynchronous component like `log-collector` doesn't immediately affect the steady-state metrics being tracked.
- **Recommended fix**: Enhance the pipeline to ingest and analyze infrastructure metrics (e.g. disk space, queue lengths) as part of the baseline, or rely on meta-monitoring for such components.

### Gap 3: Confusing DB layer faults with service layer
- **Symptom**: In experiment `payment_db_memory`, RCA picked `payment-svc` instead of the database itself.
- **Likely cause in pipeline**: The pipeline might lack granular visibility into the database layer, attributing database timeouts directly to the calling service.
- **Recommended fix**: Introduce DB-specific metrics (connection pool exhaustion, query latency) into the correlation logic. Ensure the dependency graph accurately models DBs as separate nodes.

## 5. Hypothesis cho gap chưa khẳng định

- **Gap**: Did `dns_slow` pick `checkout-svc` because checkout makes the most external calls?
- **Hypothesis to test**: If we inject DNS latency only for `payment-svc`, will RCA still pick checkout or shift to payment? If it shifts, the correlator is purely symptom-count driven.
