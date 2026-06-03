# Assignment W1-D3: Data Layer Architecture + Observability Pipeline

## 1. Architecture Diagram

Files:
- `architecture.png` - exported architecture image for submission preview
- `architecture.drawio` - draw.io source diagram, open with diagrams.net
- `architecture.md` - markdown fallback
- `architecture_research.md` - source-backed research notes

![Architecture Diagram](architecture.png)

```mermaid
flowchart LR
    A[Payment Service<br/>OTel SDK]
    B[OTel Collector<br/>DaemonSet]
    C[Kafka<br/>Buffer + replay]
    D[Stream Processor<br/>parse, enrich, features]
    E1[VictoriaMetrics<br/>metrics]
    E2[Loki<br/>logs]
    E3[Jaeger<br/>traces]
    E4[S3 + Parquet<br/>cold archive]
    F1[Grafana]
    F2[Alertmanager]
    F3[Anomaly Detector]

    A --> B --> C --> D
    D --> E1 --> F1
    E1 --> F2
    D --> E2 --> F1
    D --> E3 --> F1
    D --> E4
    E1 --> F3
```

Use case: anomaly detection on payment service. The incident workflow is metric anomaly -> trace drilldown -> log RCA.

## 2. Pipeline Output

Script: `pipeline.py`

Command:
```bash
python aiops-NguyenHuuDinh/w1/d3/pipeline.py
```

Output summary:
```text
Input: aiops-NguyenHuuDinh/w1/d1/data/realKnownCause/ambient_temperature_system_failure.csv
Output: aiops-NguyenHuuDinh/w1/d3/features.json
Events processed: 7267
First feature: rolling_mean=69.880835, rolling_std=0.0, rate_of_change=0.0
Last feature: rolling_mean=69.114498, rolling_std=2.944078, rate_of_change=0.758862
```

The pipeline mocks: CSV source -> producer -> `queue.Queue` transport -> consumer/stream processor -> rolling features JSON.

## 3. Cost Estimate

File: `cost_estimate.md`

| Tier | Services | Logs/day | Metrics/sec | Build total | Datadog total | Recommendation |
|---|---:|---:|---:|---:|---:|---|
| Small | 10 | 50 GB | 100,000 | $1,038 | $1,510 | Buy: Datadog gets value faster and avoids platform ops burden. |
| Medium | 100 | 500 GB | 1,000,000 | $9,582 | $15,100 | Hybrid: start SaaS, migrate high-volume logs to Loki/S3. |
| Large | 1000 | 5000 GB | 10,000,000 | $95,816 | $151,000 | Hybrid: start SaaS, migrate high-volume logs to Loki/S3. |

Build cost breakdown:

| Tier | Hot logs | Warm logs | Cold archive | Metrics | Kafka | Processing | UI | Network |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Small | $63 | $63 | $35 | $477 | $150 | $120 | $100 | $30 |
| Medium | $630 | $632 | $350 | $4,769 | $1,200 | $900 | $800 | $300 |
| Large | $6,300 | $6,325 | $3,498 | $47,693 | $12,000 | $9,000 | $8,000 | $3,000 |

## 4. ADR Summary

File: `ADR-001.md`

Decision: use Kafka between OTel Collector and storage/processing.

Reason:
- Direct push is lower latency but fragile when Loki, S3 writer, or feature processor slows down.
- Kafka gives buffering, replay, and multiple independent consumers.
- At 100 services and 500 GB logs/day, the added operational cost is justified by lower data-loss risk.
- At very small scale, Kafka is overkill and direct push or managed SaaS is better.

## 5. Reflection

Nếu được hire làm Platform Engineer cho startup 50-service vừa raise Series A, tôi sẽ recommend **buy first, hybrid later**.

Lý do chính là time-to-value. Ở giai đoạn Series A, công ty cần dashboard, alerting, trace drilldown và incident workflow chạy được trong 1-2 tuần, không phải mất 3-6 tháng để tự vận hành Kafka, Loki, VictoriaMetrics, Jaeger, S3 lifecycle, on-call cho observability stack và cost control. Datadog hoặc một SaaS tương đương đắt hơn infra tự host, nhưng tiết kiệm thời gian của team platform nhỏ.

Tuy nhiên không nên lock-in hoàn toàn. Tôi vẫn sẽ instrument bằng OpenTelemetry để giữ đường thoát vendor-neutral. Với log volume cao, tôi sẽ chuyển dần high-volume logs sang Loki/S3 hoặc ClickHouse, còn giữ SaaS cho dashboard/APM quan trọng. Khi scale lên 100+ service và cost SaaS vượt build cost khoảng 3x, hybrid/self-host mới đáng làm.

## 6. Verification

Unit tests:
```bash
python -m unittest discover -s aiops-NguyenHuuDinh/w1/d3 -p 'test_*.py'
```

Result: 2 tests passed.
