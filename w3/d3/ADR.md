# ADR-001: Use ensemble anomaly detection with regex-aware pre-deploy analysis over single-threshold alerting

## Status

Accepted

## Context

During the Cloudflare 2019 regex outage reproduction (W3-D3), our AIOps pipeline detected the CPU spike and latency anomaly within 5 seconds — well within the 30-second target. However, two critical gaps were observed:

1. **Gap 1 — No pre-deployment regex analysis:** The pipeline had no capability to detect ReDoS-vulnerable regex patterns before they reached production. The catastrophic backtracking pattern `.*(?:.*=.*)` was only caught at runtime after causing a full outage.

2. **Gap 2 — No CPU-to-middleware correlation:** The CPU spike and latency spike were detected as separate anomalies. The pipeline could not automatically pinpoint which middleware function (out of potentially many) was responsible for the CPU exhaustion.

These gaps highlight that our detection stack needs to:
- Catch certain failure modes **before** they hit production (shift-left)
- Correlate infrastructure-level signals (CPU, memory) with application-level components (specific middleware, functions)
- Handle both gradual degradation AND sudden spike patterns

Forces at play:
- False positive rate must remain < 5% to avoid alert fatigue
- Detection latency must remain < 30 seconds for SEV-1 incidents
- Solution must work for microservices with 20-100 services
- Engineering team has 2 SREs — solution must not require dedicated ML expertise to maintain

## Decision

We adopt an **ensemble anomaly detection approach** combining three independent detectors, plus a **pre-deploy static analysis gate** for known dangerous patterns:

### Detection ensemble (runtime)
1. **3σ statistical detector** — z-score on sliding window (5-min, 30-min) for metric anomalies (latency, error rate, CPU). Fast, interpretable, good for sudden spikes.
2. **Isolation Forest** — unsupervised anomaly detection on multi-dimensional metric vectors. Catches correlated anomalies across metrics that individual thresholds miss.
3. **LSTM Autoencoder** — trained on normal operating patterns, detects temporal anomalies where the *sequence* of metric values is abnormal even if individual values are not.

Alert fires when **≥ 2 of 3 detectors agree** (majority vote), reducing false positives.

### Pre-deploy analysis (shift-left)
4. **Regex complexity gate** — CI/CD step that runs `recheck` / `safe-regex` on any regex pattern in config changes. Blocks deployment if catastrophic backtracking potential is detected.

### Correlation layer
5. **Trace-to-metric correlation** — OpenTelemetry spans per middleware layer, correlated with infrastructure metrics via service+timestamp join. When CPU spikes, automatically identify which span/function accounts for the compute time.

## Alternatives Considered

### Alternative A: Single-threshold alerting (current state)

Each metric gets a fixed threshold (e.g., CPU > 80%, latency_p99 > 500ms). Alert fires when threshold is breached.

**Pros:**
- Simple to implement and understand
- Low compute cost (just comparisons)
- No training data required

**Cons:**
- High false positive rate (30%+) due to one-size-fits-all thresholds
- Cannot detect correlated multi-metric anomalies
- Cannot adapt to changing baselines (seasonal traffic patterns)
- **Missed the regex pattern entirely** — threshold-based detection has zero shift-left capability

**Why rejected:** Too many false positives, no pre-deploy capability, misses correlated anomalies that were critical in our reproduction.

### Alternative B: LLM-based anomaly detection (GPT-4/Claude for metric analysis)

Feed metric time series + logs to an LLM and ask it to identify anomalies and root causes.

**Pros:**
- Extremely flexible — can handle novel failure modes
- Natural language explanations for operators
- Can incorporate contextual knowledge (deployment history, change logs)

**Cons:**
- High latency (2-10 seconds per inference) — violates our <30s detection target for streaming analysis
- Hallucination risk: LLM may produce confident-but-wrong root cause analysis
- Cost: $0.03-0.10 per analysis at GPT-4 pricing × thousands of metric windows = $1000+/month
- Dependency on external API availability (ironic for a reliability tool)
- Not deterministic — same inputs can produce different outputs

**Why rejected:** Latency and hallucination risks make it unsuitable as the *primary* detection mechanism. However, we keep it as an optional secondary analysis layer for post-detection RCA enrichment.

### Alternative C: Graph-based PageRank anomaly propagation

Build a service dependency graph; when anomalies are detected, propagate scores through the graph using PageRank to identify the root service.

**Pros:**
- Topology-aware — correctly handles cascading failures
- Well-studied algorithm with predictable behavior
- Works well for multi-service architectures

**Cons:**
- Requires accurate, up-to-date service dependency graph (operational burden)
- Does not capture temporal causality (first-to-drift vs. loudest-alert)
- **Does not help with our Gap 1** — pre-deploy analysis is orthogonal to graph-based detection
- In our reproduction (single service), graph-based detection adds no value

**Why rejected as standalone:** Missing temporal causality and pre-deploy capability. However, graph-based correlation is incorporated into the ensemble for multi-service scenarios.

## Consequences

### Positive

1. **Majority-vote ensemble reduces false positives** by requiring 2+ detectors to agree. Expected false positive rate drops from 30% (single threshold) to < 5% based on ensemble diversity.
2. **Pre-deploy regex gate catches ReDoS patterns before production** — directly addresses Gap 1 observed in the Cloudflare reproduction. This would have prevented the outage entirely.
3. **Each detector degrades gracefully** — if the LSTM model hasn't been retrained recently, the 3σ and IF detectors still work. If training data is insufficient for IF, 3σ + LSTM still provide coverage.
4. **Trace-to-metric correlation addresses Gap 2** — CPU spikes are automatically linked to the specific middleware/function responsible, reducing MTTR by eliminating manual profiling.

### Negative (trade-offs accepted)

1. **Higher compute cost** — running 3 detectors + an LSTM model requires ~2x the compute of single-threshold alerting. Estimated $200-400/month additional infrastructure cost. Accepted because the value of faster detection far exceeds this cost (see cost_model.py).
2. **Operational complexity** — LSTM autoencoder requires periodic retraining (weekly/monthly) on new baseline data. If neglected, model drift will increase false negatives. Mitigation: automated retraining pipeline with drift detection alerts.
3. **Pre-deploy gate adds CI/CD latency** — regex analysis adds 5-15 seconds to the deployment pipeline. Accepted as a small price for preventing catastrophic regex deployments.

### Risks

1. **Ensemble weight tuning** — the relative weights and voting threshold of the 3 detectors need tuning per environment. Default majority-vote (2/3) may not be optimal for all workloads. Mitigation: A/B test different thresholds during initial rollout.
2. **Training data cold start** — LSTM and IF require 2+ weeks of normal operating data before they can reliably detect anomalies. During cold start, the system falls back to 3σ-only detection. Mitigation: document this limitation and set expectations.

## References

- Cloudflare 2019 regex outage reproduction (this project): `postmortem.md`, `rca_observed.json`
- Gap 1 (no pre-deploy regex analysis): `rca_observed.json` → `gaps_identified[0]`
- Gap 2 (no CPU-to-middleware correlation): `rca_observed.json` → `gaps_identified[1]`
- LSTM-AE for anomaly detection: Malhotra et al., "Long Short Term Memory Networks for Anomaly Detection in Time Series", 2015
- Isolation Forest: Liu et al., "Isolation Forest", ICDM 2008
- ReDoS detection tools: `recheck` (npm), `safe-regex` (npm), `rxxr2` (academic)
