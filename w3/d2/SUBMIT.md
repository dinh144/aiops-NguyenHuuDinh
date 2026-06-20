# W3-D2 Submission — Nguyen Huu Dinh

## 3 thứ tôi học được về AIOps pipeline của mình
1. **Topology Awareness is Critical**: Without a dependency graph, the correlator is prone to picking the "loudest" service (like `checkout-svc` in the retry storm) rather than the true upstream root cause (like `api-gateway`).
2. **Infrastructure vs. Application Metrics**: The pipeline missed the `log_collector_disk` fault completely because it primarily monitors application-level metrics (latency, error rates). Infrastructure metrics are just as important to prevent silent failures.
3. **Database Visibility is a Blind Spot**: When the database failed (`payment_db_memory`), the pipeline blamed the calling service (`payment-svc`) instead of the database. True root cause analysis requires granular metrics at the database layer (connection pools, swap space).

## 1 fault mà tôi mong pipeline catch nhưng nó miss
- **Experiment**: `log_collector_disk`
- **Why I expected detection**: I expected the disk exhaustion to trigger a resource usage alert or cause ingestion lag that the pipeline would detect.
- **Why pipeline missed (hypothesis)**: The pipeline's detectors are tuned for synchronous transaction path metrics (HTTP 5xx, latency p99). Because the log collector operates asynchronously, its disk exhaustion did not immediately impact user-facing latencies or trigger HTTP errors in the monitored path.

## 1 trade-off trong design pipeline mà tôi muốn rethink
I want to rethink the **Signal-to-Noise Ratio vs. Recall** trade-off in the anomaly detector. Currently, the pipeline is too sensitive to downstream retry storms (leading to false RCA attributing errors to downstream services), but completely blind to asynchronous infrastructure failures. We need segmented baselines (e.g., separating user-facing APIs from background processors) and a composite correlation logic that weighs topological causality over raw alert volume.

## Scoreboard summary
- detected: 9/10
- rca_correct: 6/9
- mttd_p50: 22.8s
- false_alarms: 0
- verdict: PASS (Detected >= 7/10, RCA correct >= 5/7, FA <= 1)
