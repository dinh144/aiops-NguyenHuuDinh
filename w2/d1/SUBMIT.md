# SUBMIT.md — W2-D1: Alert Correlation

**Author:** Nguyen Huu Dinh  
**Date:** 2026-06-12  
**Path:** `aiops-NguyenHuuDinh/w2/d1/`

---

## Pipeline Result

| Metric | Value |
|--------|-------|
| Input alerts | 20 |
| Output clusters | 1 main cluster (+ 3 deduped) |
| Reduction ratio | **95%** |
| Acceptance (≥0.5) | ✅ Pass |

---

## EOD Checkpoint — 5 Câu Hỏi

### 1. Vì sao fingerprint không include `timestamp` hay `value`?

Fingerprint dùng để nhận dạng **loại sự kiện**, không phải **instance của sự kiện**. Nếu include `timestamp`:
- Alert `payment-svc|latency_p99_ms|crit` fire lúc 09:42:22 và re-fire lúc 09:43:18 → hai timestamp khác nhau → 2 fingerprint khác nhau → hệ thống xem đây là 2 sự kiện độc lập, **không dedup được**.
- Kết quả: on-call nhận 3 notification cho cùng 1 vấn đề thay vì 1.

Tương tự nếu include `value`: value=1840ms (lần đầu) vs value=1840ms (lần sau) có thể bằng nhau nhưng value=1920ms (escalation) sẽ tạo fingerprint mới → miss dedup. Value là **triệu chứng**, không phải **danh tính** của alert.

**Quyết định thiết kế:** Fingerprint = `service|metric|severity` — đủ để xác định "loại lỗi", loại trừ mọi thông tin dynamic.

---

### 2. Sự khác biệt giữa "duplicate" và "correlated" alert?

- **Duplicate**: Cùng fingerprint (`service|metric|severity`), cùng loại lỗi, re-fire trong TTL window. Ví dụ từ dataset: `a-0003`, `a-0008`, `a-0015` đều là `payment-svc|latency_p99_ms|crit` — cùng service, cùng metric, cùng severity, tất cả trong 4 phút. Dedup giữ lại a-0003 (đầu tiên), loại bỏ a-0008 và a-0015.

- **Correlated**: Fingerprint **khác nhau** nhưng cùng nguyên nhân gốc. Ví dụ từ dataset: `a-0001` (`payment-svc|db_connection_pool_used_ratio|warn`) và `a-0005` (`checkout-svc|latency_p99_ms|warn`) có fingerprint khác nhau nhưng đều do payment-svc DB pool exhaustion gây ra — chúng **correlated**, không phải duplicate. Correlation layer (topology + time window) mới gom được chúng.

---

### 3. `gap_sec=30` vs `gap_sec=600` ảnh hưởng output thế nào?

- **`gap_sec=30`**: Tạo nhiều session nhỏ (~5-7 session) — alert cách nhau 45s bị split. Topology group chạy trên session nhỏ → cluster nhỏ hơn, nhiều hơn. Risk: miss cascade thật khi alert spread ra trong 2-3 phút.

- **`gap_sec=600`**: Toàn bộ 20 alerts trong 6.5 phút gom vào 1 session duy nhất. Topology group sau đó quyết định cluster → recommender-svc (batch retrain lúc 09:45, unrelated) vẫn bị gom vào. Risk: over-correlation, gom nhầm alert không liên quan.

**Chọn `gap_sec=120`**: P95 inter-arrival trong data là ~78s. Gap 120s đủ để gom cascade trong 2 phút mà không gom alert cách nhau >2 phút (risk over-correlation thấp).

---

### 4. ⭐ recommender-svc có bị gom vào cluster chính không? Tại sao?

**Có** — recommender-svc bị gom vào cluster chính (c-000-000). Lý do:

Topology path: `catalog-svc → recommender-svc` (hop 1 từ catalog-svc). Trong service graph, `checkout-svc → catalog-svc` (hop 1) → `catalog-svc → recommender-svc` (hop 2 từ checkout-svc). Tương tự, `cart-svc → catalog-svc → recommender-svc` = 2 hop. Với `max_hop=2`, recommender-svc nằm trong topology neighborhood của checkout-svc và cart-svc → Union-Find gom chúng vào cùng component.

**Vấn đề**: Alert `a-0013` của recommender-svc có note "unrelated — concurrent batch retrain" — đây là **false positive topology correlation**. Recommender-svc alert do CPU cao vì batch retrain (scheduled job), không liên quan đến payment-svc DB pool exhaustion.

**Bài học**: Topology-aware correlation có thể over-correlate khi 2 service topology-related nhưng alert của chúng độc lập về nguyên nhân. Cần layer bổ sung (causal inference, LLM context) để phân biệt.

---

### 5. Limitation lớn nhất của topology grouping + đề xuất fix

**Limitation**: Topology grouping dựa trên **static service dependency graph** — nó chỉ biết "A gọi B" chứ không biết "alert của A *thực sự* gây ra alert của B lần này". Kết quả:
- False positive: recommender-svc (batch retrain) bị gom cùng cluster với payment-svc incident.
- Không handle được dynamic routing (circuit breaker đã tắt route A→B nhưng graph vẫn có edge).

**Đề xuất fix**: Thêm **timestamp causality check** — trong cùng topology group, chỉ gom A và B nếu B alert **sau** A ít nhất `delta_t` giây (không phải trước). Điều này filter bỏ recommender-svc vì alert lúc 09:45 không "đến sau" payment-svc (09:42) theo đúng cascade direction. Implement đơn giản:

```python
def is_downstream_in_time(alert_a, alert_b, min_delta_sec=0):
    ta = datetime.fromisoformat(alert_a["ts"].replace("Z", "+00:00"))
    tb = datetime.fromisoformat(alert_b["ts"].replace("Z", "+00:00"))
    return (tb - ta).total_seconds() >= min_delta_sec
```

---

## Design Trade-off: gap_sec=120 vs max_hop=2

**gap_sec=120**: Chọn 120s thay vì 60s vì với data rate mỗi 15-30s/alert, gap 120s = 4-8 alerts có thể xảy ra giữa 2 event — đủ để bắt cascade 3-4 bước mà không quá rộng. Nếu gap_sec=60, a-0012 (09:44:30) và a-0014 (09:45:42) bị tách session mặc dù cùng incident.

**max_hop=2**: Chọn 2 thay vì 3 để tránh gom toàn bộ cluster vào 1 group. max_hop=3 từ payment-svc sẽ reach auth-svc, notification-svc, inventory-svc — quá rộng. max_hop=2 balance giữa bắt cascade thật và tránh noise.

---

## Files

```
w2/d1/
├── assignment.ipynb       ← 7 cells với output
├── correlate.py           ← 4-layer pipeline implementation
├── SUBMIT.md              ← file này
├── dataset/
│   ├── alerts_sample.jsonl
│   └── services.json
└── results/
    └── cluster_summary.json
```
