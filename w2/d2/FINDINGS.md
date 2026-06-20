# FINDINGS.md — W2-D2: RCA Analysis

**Author:** Nguyen Huu Dinh  
**Date:** 2026-06-20  
**Cluster analyzed:** c-000-000 (17 alerts, 7 services, 6 min 29s window)

---

## Root Cause Analysis: Cluster c-000-000

### Root Cause: `payment-svc` — Connection Pool Exhaustion

The RCA pipeline identified **payment-svc** as the root cause with **confidence 0.61** using the `graph+retrieval` method. The failure class is `connection_pool_exhaustion`, matching historical incident **INC-2025-11-08** (similarity 0.238).

**Evidence chain:**

1. **Temporal signal**: payment-svc fired the earliest alert (a-0001 at 09:42:01) — `db_connection_pool_used_ratio` crossed 80% warn threshold. Within 17 seconds it escalated to crit (a-0002, 99% pool usage). This is the textbook pattern of a connection leak: pool fills gradually, then hits ceiling.

2. **Graph signal**: In the alert subgraph, payment-svc has **out_degree=0** (it doesn't call any other alerting service) and **in_degree=1** (checkout-svc calls it). This makes it the "deepest" node — the terminal service where fault originates. Contrast with edge-lb which has out_degree=1 (calls checkout-svc) — a victim, not culprit.

3. **Cascade pattern**: payment-svc (09:42:01) → checkout-svc downstream_payment_error_rate (09:43:01, +60s) → edge-lb upstream_5xx_rate (09:43:15, +74s) → notification-svc queue_lag (09:43:50, +109s). Classic cascade: DB pool exhaustion → payment timeout → checkout fails → 5xx propagates upstream → async queues back up.

4. **Retrieval match**: INC-2025-11-08 describes an identical scenario: "Payment-svc v3.2 deploy at 09:42 leak DB pool. Pool 50/50 used trong 5 phút. Downstream checkout cascade. Notification queue backed up." The remediation from that incident (rollback + scale pool 50→100 + add monitor at 80%) is directly applicable.

### Confidence Assessment: Would I Deploy Auto-Remediation?

**No, not at confidence 0.61.** My threshold for auto-rollback would be **≥ 0.85**. Here's why:

- The retrieval similarity (0.238) is moderate — it correctly identified `connection_pool_exhaustion` but the low absolute similarity means the match could be coincidental. In a real system with 500+ incident history (not 30), similarity scores would be higher and more discriminating.
- The graph+temporal signal is strong (0.991) but the combined confidence is diluted by retrieval. If I trusted graph-only, I'd be at 0.99 — but graph-only doesn't give us the *class* label (connection_pool vs thread_starvation vs deadlock).
- Auto-rollback on a false positive payment-svc is expensive: it interrupts in-flight transactions. The cost of a wrong rollback (~5 min disruption) vs benefit of faster MTTR (~10 min saved) doesn't justify it below 0.85.

### Uncertain Case: recommender-svc

I'm **not confident** recommender-svc belongs in this cluster. Alert a-0013 (09:45:10) shows CPU at 91% with a note "unrelated — concurrent batch retrain." The community detection correctly separated it into its own community `['recommender-svc']`, distinct from the order-flow community `['cart-svc', 'checkout-svc', 'notification-svc', 'payment-svc']`.

Similarly, **search-svc** (a-0016 at 09:46:50) has a note "noise — independent slow query." Both are false-positive correlations from topology grouping in W2-D1. These services should ideally be in separate clusters, but topology-based correlation groups them due to graph proximity.

---

## Bonus Comparisons

### Bonus 1: Decision Tree vs kNN

| Metric | Decision Tree | kNN top-1 |
|--------|:---:|:---:|
| LOO-CV Accuracy | 6.90% (2/29) | 10.34% (3/29) |
| Prediction for c-000-000 | `ddos` (conf=1.00) | `connection_pool_exhaustion` (sim=0.238) |

**Analysis**: Both perform poorly in LOO-CV because 30 incidents have 22 unique classes — most classes have only 1 example. With 1 example per class, LOO always removes the only training sample of that class → impossible to predict correctly. 

The Decision Tree predicted `ddos` for our cluster because the feature vector (7 services including edge-lb, severity=critical) most closely resembles INC-2026-03-20 (DDoS incident with 3 of these services). This is **incorrect** — the tree overfits to service presence without understanding metric semantics.

kNN top-1 correctly predicted `connection_pool_exhaustion` because keyword matching on `db_connection_pool_used_ratio` metrics matches the `connection_pool_exhaustion` class label. **kNN wins here** because it captures semantic similarity that a pure feature-vector Decision Tree misses.

**Conclusion**: For our 30-incident dataset, kNN with keyword similarity is superior to Decision Tree. Decision Tree would need ≥100 incidents with balanced class distribution to be viable.

### Bonus 2: TF-IDF vs Keyword Retrieval

| Rank | TF-IDF Retrieval | Keyword Retrieval |
|------|---------|---------|
| 1 | INC-2026-03-20 (0.134) ❌ DDoS | INC-2025-11-08 (0.238) ✅ connection_pool |
| 2 | INC-2025-07-19 (0.105) ❌ eviction | INC-2025-09-05 (0.187) ✅ connection_pool |
| 3 | INC-2025-11-08 (0.101) ✅ connection_pool | INC-2026-03-20 (0.180) ❌ DDoS |

**Analysis**: Keyword retrieval outperforms TF-IDF here because:

1. **Token-level matching**: Splitting `db_connection_pool_used_ratio` into tokens `{db, connection, pool, used, ratio}` directly matches `connection_pool_exhaustion` tokens `{connection, pool, exhaustion}`. TF-IDF treats the whole metric name as one document, losing this granularity.
2. **Root cause class bonus**: The keyword method includes a 15% weight for root_cause_class keyword overlap, which TF-IDF doesn't explicitly model.
3. **IDF weighting hurts**: TF-IDF downweights common terms like "payment" and "checkout" that appear in many incident documents. But for our use case, these service names ARE the most important matching signals.

**Conclusion**: For structured operational data (metrics, services, classes), tokenized keyword matching with domain-specific weighting beats generic TF-IDF. TF-IDF would excel with longer free-text incident summaries.

### Bonus 3: LLM Enrichment (Stub)

No LLM API key was provided, so this path was not executed. The pipeline includes a full prompt template (§4.3 style) and API integration for Groq (free tier) and OpenAI, with hallucination guard that validates:
- root_cause is a known service in the cluster
- confidence is in [0, 1]
- all required fields present

**Why retrieval-only is sufficient for this case**: The retrieval correctly identified INC-2025-11-08 and the class label + remediation steps are specific and actionable. LLM enrichment would add natural-language reasoning but wouldn't change the conclusion. LLM's value would increase when retrieval returns low-similarity matches and the system needs to *reason* about novel failure modes not seen in history.

---

## Graph Metrics

- **Betweenness centrality**: checkout-svc = 0.10 (chokepoint — all user traffic flows through it). All other services = 0.0.
- **Communities** (Louvain): 
  - `[edge-lb, search-svc]` — edge layer
  - `[cart-svc, checkout-svc, notification-svc, payment-svc]` — order flow core
  - `[recommender-svc]` — ML (should not be in this cluster)
