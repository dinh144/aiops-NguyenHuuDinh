# DESIGN.md — AIOps Incident Pipeline (W2-D3)

## 1. System Overview

**Purpose**: Serve the complete AIOps pipeline (D1 Correlation + D2 RCA) as a production-ready HTTP API.
**SLO Targets**: p99 latency ≤ 10s, Availability ≥ 99.5%, LLM failure rate < 1%

---

## 2. Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐
│  Monitoring │────▶│  POST /incident│────▶│  Correlate  │────▶│    RCA       │
│  (source)   │     │  (FastAPI)    │     │  (D1)       │     │  (D2 + LLM)  │
└─────────────┘     └──────────────┘     └─────────────┘     └──────────────┘
                           │                    │                    │
                           ▼                    ▼                    ▼
                    ┌──────────────┐     ┌─────────────┐     ┌──────────────┐
                    │ /healthz     │     │ Graph Cache │     │ Incident     │
                    │ /readyz      │     │ (reload 5m) │     │ History      │
                    │ /version     │     │             │     │ (static)     │
                    │ /metrics     │     └─────────────┘     └──────────────┘
                    └──────────────┘
```

---

## 3. Endpoints

| Endpoint | Method | Purpose | Auth | Rate Limit |
|----------|--------|---------|------|------------|
| `/healthz` | GET | Liveness (k8s livenessProbe) | None | No |
| `/readyz` | GET | Readiness (k8s readinessProbe) | None | No |
| `/version` | GET | Version + graph metadata | None | No |
| `/incident` | POST | Main pipeline | None | TBD |
| `/metrics` | GET | Prometheus scrape | None | No |

---

## 4. Request/Response Schemas

### POST /incident Request
```json
{
  "alerts": [
    {
      "id": "a-001",
      "ts": "2026-06-12T09:42:01Z",
      "service": "payment-svc",
      "metric": "db_connection_pool_used_ratio",
      "severity": "crit",
      "value": 0.99,
      "threshold": 0.95,
      "labels": {"env": "prod", "region": "ap-southeast-1"}
    }
  ]
}
```

### POST /incident Response
```json
{
  "clusters": [
    {
      "cluster_id": "c-000-000",
      "alert_count": 17,
      "services": ["payment-svc", "checkout-svc", "edge-lb", ...],
      "time_range": ["2026-06-12T09:42:01Z", "2026-06-12T09:48:30Z"],
      "max_severity": "crit",
      "fingerprints": ["payment-svc|db_connection_pool_used_ratio|crit", ...]
    }
  ],
  "root_cause": {
    "service": "payment-svc",
    "class": "connection_pool_exhaustion",
    "confidence": 0.84,
    "method": "graph+retrieval+llm"
  },
  "recommended_actions": [
    "Rollback to v3.1",
    "Scale pool 50 → 100 cushion",
    "Add pool monitor alert > 80%"
  ],
  "similar_incidents": ["INC-2025-11-08", "INC-2026-05-10"],
  "pipeline_latency_ms": 245.3,
  "graph_version": "g-202606120942"
}
```

---

## 5. Data Flow

1. **Input Validation** (Pydantic): reject empty alerts, invalid severity
2. **Correlation (D1)**:
   - L1: Fingerprint dedup (TTL 300s)
   - L2: Time-window sessions (gap 120s)
   - L3: Topology grouping (max_hop=2)
   - L4: Semantic merge (Jaccard) — *not implemented in D3, left for future*
3. **RCA (D2)** per cluster:
   - Graph Traversal (PageRank + depth + overlap + severity)
   - Temporal Causality (cross-correlation lag)
   - Incident Retrieval (Jaccard: services 0.6 + keywords 0.3 + severity 0.1)
   - LLM Augmentation (optional, feature-flagged)
   - kNN Classifier → root_cause + class + actions
4. **Response Assembly**: serialize to Pydantic models

---

## 6. Graph Management

| Aspect | Design |
|--------|--------|
| **Source** | `dataset/services.json` (static for lab) |
| **Reload** | Background thread every 300s (configurable via `GRAPH_RELOAD_INTERVAL_SEC`) |
| **Versioning** | `g-YYYYMMDDHHMM` timestamp-based version |
| **Rollback** | Not implemented in lab; `/version` exposes current version for manual rollback |
| **Concurrency** | `threading.Lock` protects global graph state |

**Trade-off**: Periodic reload (simple, max 5min stale) vs Event-driven (complex, zero lag). Chose periodic for lab simplicity.

---

## 7. Concurrency Model

| Mode | Workers | Use Case |
|------|---------|----------|
| Dev | 1 (`--reload`) | Hot reload, single process |
| Prod | 4 (`--workers 4`) | Round-robin LB, 4x throughput |

**Limitation**: In-memory graph cache is per-worker. For true production, move to Redis/shared cache. Documented in DESIGN.md.

---

## 8. LLM Integration

| Feature | Implementation |
|---------|----------------|
| **Feature Flag** | `AIOPS_USE_LLM` env var (default: true) |
| **Timeout** | Simulated; production: 8s client timeout + circuit breaker |
| **Fallback** | If LLM fails/disabled → graph+retrieval → graph-only |
| **Kill Switch** | Set `AIOPS_USE_LLM=false`, restart → immediate bypass |

---

## 9. Observability

### Prometheus Metrics
| Metric | Type | Labels | Purpose |
|--------|------|--------|---------|
| `aiops_incident_requests_total` | Counter | status={success,error} | Request volume |
| `aiops_incident_latency_seconds` | Histogram | — | Latency distribution |
| `aiops_llm_failures_total` | Counter | reason={timeout,5xx,parse_error,network} | LLM health |
| `aiops_clusters_per_request` | Histogram | — | Cluster cardinality |
| `aiops_graph_reload_success` | Gauge | — | Graph reload health |

### Structured Logging (JSON)
All logs include: `ts`, `level`, `logger`, `msg`, plus context fields.
Key log events: `aiops_startup`, `aiops_shutdown`, `graph_reloaded`, `incident_processed`, `request`, `request_failed`, `llm_call_failed`

### Health/Readiness
- **Liveness** (`/healthz`): Process alive only
- **Readiness** (`/readyz`): Graph loaded + history loaded + (LLM reachable if enabled)

---

## 10. Versioning & Rollback

| Artifact | Version Source |
|----------|----------------|
| App code | `APP_VERSION` constant (semver) |
| Graph | `graph_version` timestamp (`g-YYYYMMDDHHMM`) |
| Pipeline config | Exposed in `/version` (gap_sec, max_hop, rca_method, llm_model) |

**Rollback Strategy**:
1. Code rollback: `git revert` + redeploy
2. Graph rollback: Manual — point to previous `services.json`, reload
3. Config rollback: Env var change + restart

---

## 11. Failure Modes & Mitigations

| Failure | Detection | Mitigation |
|---------|-----------|------------|
| Graph stale | `/readyz` fails, `/version` shows old timestamp | Auto-reload every 5min; alert on reload failure |
| LLM timeout | `aiops_llm_failures_total` spikes | Feature flag kill switch; circuit breaker |
| High latency | `aiops_incident_latency_seconds` p99 > 10s | Scale workers; profile bottleneck phase |
| OOM | Container restart loop | Limit workers; move cache to Redis |
| Invalid input | Pydantic validation → 422 | Clear error messages; client handles |

---

## 12. Security (Lab Scope)

- No authentication (internal service assumption)
- Input validation via Pydantic (prevents injection)
- No sensitive data in logs (alert values not logged)
- CORS: Not configured (add if needed)

---

## 13. Deployment

```bash
# Development
uvicorn serve:app --host 0.0.0.0 --port 8000 --reload

# Production
AIOPS_USE_LLM=true GRAPH_RELOAD_INTERVAL_SEC=300 \
uvicorn serve:app --host 0.0.0.0 --port 8000 --workers 4 --no-access-log

# Docker (bonus)
docker build -t aiops-incident:v1.0.0 .
docker run -p 8000:8000 -e AIOPS_USE_LLM=true aiops-incident:v1.0.0
```

---

## 14. Future Enhancements (Out of Scope)

- [ ] D1 Layer 4: Semantic similarity merge
- [ ] Event-driven graph reload (service registry webhook)
- [ ] Redis-backed shared graph cache for multi-worker
- [ ] Real LLM integration (OpenAI/Anthropic SDK + structured output)
- [ ] Circuit breaker for LLM calls (pybreaker / tenacity)
- [ ] Shadow deployment support (mirror traffic to v2)
- [ ] Contract tests for schema evolution
- [ ] K8s manifests (Deployment, Service, HPA, PDB)