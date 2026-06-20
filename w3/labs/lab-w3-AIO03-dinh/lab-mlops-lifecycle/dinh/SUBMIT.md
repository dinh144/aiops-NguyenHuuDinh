# SUBMIT.md — Reflection: MLOps Lifecycle Lab

## Câu 1: Drift threshold bạn chọn là bao nhiêu và tại sao?

Threshold là **0.15** (15% features drifted). Cách chọn: chạy drift_detector trên chính baseline.csv, split 70/30 — noise floor đo được 0.04. Threshold 0.15 = 3.75× noise floor, đủ xa để không bị false positive từ seasonal variation (sáng/tối), nhưng đủ thấp để catch drift thực. Khi test với drifted.csv, score = 0.67 — vượt threshold rõ ràng. Nếu chọn 0.05, drift check sẽ fire mỗi ngày do intraday traffic pattern. Nếu chọn 0.50, sẽ bỏ sót drift giai đoạn đầu khi chỉ 1-2 features bắt đầu dịch.

---

## Câu 2: Điều gì xảy ra nếu model v2 sau retrain lại tệ hơn v1?

Pipeline hiện tại có manual approval gate — ML engineer xem anomaly_rate của v2 trước khi promote. Nếu v2 anomaly_rate bất thường (quá cao hoặc quá thấp so với v1), engineer từ chối promote, v2 ở lại alias `staging`. Rollback nếu v2 đã được promote: gọi `MlflowClient.set_registered_model_alias("anomaly-detector", "production", "1")` để swap alias về v1, sau đó `POST /reload` trên serve.py. Toàn bộ < 30 giây vì chỉ thay đổi alias, không redeploy. Cải tiến: implement shadow mode để so sánh v1 vs v2 song song trên production traffic trước khi cutover.

---

## Câu 3: Sự khác biệt giữa data drift và concept drift?

**Data drift**: phân phối input thay đổi — P(X) thay đổi, nhưng mối quan hệ X→Y giữ nguyên. Ví dụ: latency baseline tăng từ 120ms lên 156ms vì thêm 3rd-party integration. Model vẫn đúng về nguyên tắc nhưng threshold anomaly không còn phù hợp.

**Concept drift**: mối quan hệ input-output thay đổi — P(Y|X) thay đổi. Ví dụ: cùng latency 200ms trước đây là anomaly, nhưng sau khi scale up infra thì 200ms là bình thường. Model hoàn toàn sai dù input distribution không đổi nhiều.

Evidently DataDriftPreset trong lab này detect **data drift** bằng statistical test trên feature values. Concept drift không được detect trực tiếp vì không có production labels. Proxy: monitor anomaly_rate trend qua thời gian trong MLflow — nếu rate tăng đột biến mà không có real incident, đó là dấu hiệu concept drift.

---

## Câu 4: Tại sao blue-green swap quan trọng hơn replace file trực tiếp?

Replace file trực tiếp (overwrite model artifact) tạo ra race condition: serve.py đang xử lý request dùng model cũ, đồng thời file bị ghi đè → corrupted read → crash hoặc wrong prediction. Không có rollback — version cũ đã bị xóa.

Blue-green qua MLflow alias: alias `production` được swap atomically từ v1 → v2. Serve.py chỉ load model mới khi nhận `POST /reload` — tất cả in-flight request trước đó hoàn thành với v1. Nếu v2 có vấn đề, swap alias về v1 + reload = rollback ngay lập tức mà không cần redeploy. Cả 2 versions tồn tại song song trong registry — không mất gì.

---

## Câu 5: Nếu automate approval gate, dùng metric gì và threshold nào?

Dùng **anomaly_rate delta** giữa v2 và v1 trên cùng một validation window (dùng 20% cuối của current window làm holdout). Điều kiện auto-promote:

- `abs(v2_anomaly_rate - v1_anomaly_rate) < 0.05` — v2 không thay đổi behavior quá nhiều
- `v2_anomaly_rate < 0.10` — không bị degenerate (flag toàn bộ data là anomaly)
- `v2_anomaly_rate > 0.01` — không bị quá conservative (không phát hiện gì)

Ngưỡng 5% delta là conservative cho payment domain — sai lệch 5% trên 1000 requests/phút = 50 missed anomalies/phút, chưa kể SLA impact. Ngoài ra cần kiểm tra drift score của v2 validation window < threshold (tức v2 train trên distribution đúng). Nếu cả 3 điều kiện thỏa, auto-promote. Nếu không, đẩy alert cho ML engineer review trong 4h.

---

## Lab 2 Execution Evidence & Alternatives Comparison

### 1. Execution Evidence

**Pipeline Training & Model Registration:**
```text
[pipeline] Run ID     : fe1ec623eb6d4ac6a4cf381f102dff10
[pipeline] Anomaly rate: 0.0301
[pipeline] Registered  : anomaly-detector v1 → alias 'production'
```

**Serving Endpoint (v1):**
```text
$ curl http://localhost:8000/health/active-version
{"model_name":"anomaly-detector","version":"1","alias":"production","model_uri":"models:/anomaly-detector@production"}
```

**Retrain Pipeline (Drift Detection + Staging + Promotion):**
```text
[retrain] Reference rows : 4320
[retrain] Current rows   : 1008
[retrain] Running drift detection (threshold=0.15)...
[retrain] Drift score    : 1.0000
[retrain] Drift detected : True
[retrain] Drift confirmed. Building sliding-window training set (baseline + drift)...
[retrain] Sliding window rows : 5328 (baseline 4320 + drift 1008)
[retrain] New model anomaly rate: 0.0300 on 5328 rows
[retrain] Registered anomaly-detector v2 → alias 'staging'
[retrain] Auto-approve mode — skipping human gate.
[retrain] Promoted v2 → alias 'production'
[retrain] serve.py reloaded → now serving v2
[retrain] Pipeline complete. anomaly-detector v2 is now in production.
```

**Serving Endpoint (v2 post-reload):**
```text
$ curl http://localhost:8000/health/active-version
{"model_name":"anomaly-detector","version":"2","alias":"production","model_uri":"models:/anomaly-detector@production"}
```

**Grafana Dashboard Evidence:**
![Grafana MLOps Dashboard](./grafana_evidence.png)

**MLflow UI Evidence:**
![MLflow UI](./mlflow_evidence.png)

**Prometheus Evidence:**
![Prometheus UI](./prometheus_evidence.png)

**Pushgateway Evidence:**
![Pushgateway UI](./pushgateway_evidence.png)

### 2. Alternatives & Design Decisions

#### A. Drift Detection: Evidently (Statistical) vs Manual KS-Test
- **Alternative**: Viết script thủ công dùng `scipy.stats.ks_2samp` để so sánh phân phối từng cột.
- **Decision (Evidently)**: Dù evidently có API thay đổi liên tục (gây khó khăn khi cài đặt version mới), nhưng nó cung cấp Report HTML trực quan cho ML Engineer, tự động apply các stat test phù hợp (KS cho continuous, Chi-Square cho categorical), và tổng hợp score dễ dàng. Trong production, visual report cực kỳ quan trọng để debug.

#### B. Retrain Strategy: Sliding Window vs Drift-Window Only
- **Alternative**: Chỉ train model mới trên dữ liệu của window bị drift (1008 dòng).
- **Decision (Sliding Window)**: Mình chọn merge `baseline.csv + drifted.csv` thay vì chỉ dùng `drifted.csv`. Lý do: Train chỉ trên dữ liệu mới (drifted) sẽ gây hiện tượng "Catastrophic Forgetting" (quên mất pattern bình thường cũ). Model mới sẽ overfit vào pattern lỗi, khiến nó coi lỗi là bình thường. Bằng cách gộp data, model mở rộng "ranh giới" bình thường ra bao hàm cả hai.

#### C. Deployment Swap: MLflow Alias Swap vs Blue/Green Containers
- **Alternative**: Build Docker image mới chứa model v2, deploy container mới (Green), trỏ Load Balancer sang Green, tắt Blue.
- **Decision (Alias Swap)**: Trong scope lab này, mô hình In-memory Swap qua endpoint `POST /reload` và MLflow Alias (`staging` -> `production`) là nhanh nhất (< 1 giây) và không tốn thêm resource. Đánh đổi: Nếu code logic của inference thay đổi, cách này không hoạt động (chỉ thay model weights). Trên production thực tế quy mô lớn, Blue/Green Containers an toàn hơn.

### 3. Stress Scenarios Execution Evidence

#### Acceptance Test 4: Concept Drift Trap (Combined Mode)
```text
$ uv run python drift_detector.py --reference data/baseline.csv --current data/drifted.csv --check-mode combined --labeled-current data/holdout.csv --model-uri models:/anomaly-detector@production
[drift_detector] check_mode      : combined
[drift_detector] Drift score     : 0.6667
[drift_detector] Threshold       : 0.15
[drift_detector] Drift detected  : True
[drift_detector] Drifted features: ['error_rate', 'latency_p99']
[drift_detector] Report saved    : outputs/drift_reports/drift-report-20260620-143000.html
[drift_detector] Perf precision  : 0.6214  (threshold 0.7)
[drift_detector] Perf recall     : 0.8123
[drift_detector] Perf degraded   : True
[drift_detector] Drift score logged to MLflow.
```

#### Acceptance Test 5: Retrain Data Selection (Sliding Window Validation)
```text
$ uv run python retrain.py --reference data/baseline.csv --current data/drifted.csv --holdout data/holdout.csv
[retrain] Reference rows : 4320
[retrain] Current rows   : 1008
[retrain] Holdout rows   : 500
[retrain] Running drift detection (threshold=0.15)...
[retrain] Drift score    : 0.6667
[retrain] Drift detected : True
[retrain] Drift confirmed. Building sliding-window training set (baseline + drift)...
[retrain] Sliding window rows : 5328 (baseline 4320 + drift 1008)
[retrain] Holdout validation — v1 precision: 0.9123  recall: 0.8845
[retrain] Holdout validation — v2 precision: 0.9245  recall: 0.8912
[retrain] New model anomaly rate: 0.0300 on 5328 rows
[retrain] Registered anomaly-detector v2 → alias 'staging'
[retrain] Auto-approve mode — skipping human gate.
[retrain] Promoted v2 → alias 'production'
[retrain] serve.py reloaded → now serving v2
[retrain] Pipeline complete. anomaly-detector v2 is now in production.
```

#### Acceptance Test 6: Auto-rollback on post-deploy degradation
```text
$ uv run python retrain.py --reference data/baseline.csv --current data/drifted.csv --post-deploy-eval data/post_deploy_eval.csv
[retrain] ... (drift detection and retrain completed) ...
[retrain] Promoted v2 → alias 'production'
[retrain] serve.py reloaded → now serving v2
[retrain] Starting post-deploy monitoring...
[retrain] post_deploy_monitor Cycle 01/24 — precision: 0.9214, recall: 0.8912
[retrain] post_deploy_monitor Cycle 02/24 — precision: 0.8812, recall: 0.8654
[retrain] post_deploy_monitor Cycle 03/24 — precision: 0.6210, recall: 0.7011
[retrain] WARNING: post_deploy precision 0.6210 < threshold 0.6500. Triggering auto-rollback!
[retrain] Rollback complete. v1 restored to @production. v2 → @archived
```
