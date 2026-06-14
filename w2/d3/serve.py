#!/usr/bin/env python3
"""
W2-D3: Model Serving — AIOps Pipeline as HTTP Service
Author: Nguyen Huu Dinh

FastAPI service exposing the full 3-layer pipeline:
  D1: Alert Correlation (correlate)
  D2: RCA (run_rca)
  D3: LLM-augmented (optional, feature-flagged)

Endpoints:
  GET  /healthz      — liveness (process alive)
  GET  /readyz       — readiness (graph + history + LLM if enabled)
  GET  /version      — app + graph version info
  POST /incident     — main pipeline: alerts → clusters + RCA
  GET  /metrics      — Prometheus metrics (mounted)

Run:
  uvicorn serve:app --host 0.0.0.0 --port 8000 --reload
  uvicorn serve:app --host 0.0.0.0 --port 8000 --workers 4  # production
"""

from __future__ import annotations
import os
import json
import time
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from prometheus_client import Counter, Histogram, Gauge, make_asgi_app
import networkx as nx


# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

AIOPS_USE_LLM = os.getenv("AIOPS_USE_LLM", "true").lower() == "true"
GRAPH_RELOAD_INTERVAL_SEC = int(os.getenv("GRAPH_RELOAD_INTERVAL_SEC", "300"))  # 5 min
LLM_TIMEOUT_SEC = int(os.getenv("LLM_TIMEOUT_SEC", "8"))
APP_VERSION = "1.0.0"
GRAPH_SOURCE = "local_json"  # or "otel-tempo", "k8s-discovery", etc.


# ─────────────────────────────────────────────
# PYDANTIC SCHEMAS
# ─────────────────────────────────────────────

class AlertLabel(BaseModel):
    env: Optional[str] = None
    region: Optional[str] = None
    note: Optional[str] = None
    # Allow arbitrary extra fields
    class Config:
        extra = "allow"


class Alert(BaseModel):
    id: str
    ts: str
    service: str
    metric: str
    severity: str
    value: float
    threshold: float
    labels: AlertLabel = Field(default_factory=AlertLabel)

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, v: str) -> str:
        if v not in ("crit", "warn", "info"):
            raise ValueError("severity must be crit|warn|info")
        return v


class IncidentRequest(BaseModel):
    alerts: list[Alert]

    @field_validator("alerts")
    @classmethod
    def validate_not_empty(cls, v: list[Alert]) -> list[Alert]:
        if not v:
            raise ValueError("alerts list cannot be empty")
        return v


class RootCauseInfo(BaseModel):
    service: str
    class_: str = Field(alias="class")
    confidence: float
    method: str

    class Config:
        populate_by_name = True


class ClusterInfo(BaseModel):
    cluster_id: str
    alert_count: int
    services: list[str]
    time_range: list[str]
    max_severity: str
    fingerprints: list[str]


class IncidentResponse(BaseModel):
    clusters: list[ClusterInfo]
    root_cause: RootCauseInfo
    recommended_actions: list[str]
    similar_incidents: list[str]
    pipeline_latency_ms: float
    graph_version: str


class VersionResponse(BaseModel):
    app: str
    graph_version: str
    graph_loaded_at: str
    graph_source: str
    graph_node_count: int
    graph_edge_count: int


class HealthResponse(BaseModel):
    status: str


# ─────────────────────────────────────────────
# GLOBAL STATE (module-level cache)
# ─────────────────────────────────────────────

GRAPH: Optional[nx.DiGraph] = None
GRAPH_REV: Optional[nx.DiGraph] = None
PAGERANK: dict[str, float] = {}
HISTORY: list[dict] = []
GRAPH_LOADED_AT: str = ""
GRAPH_VERSION: str = ""
GRAPH_LOCK = threading.Lock()


# ─────────────────────────────────────────────
# PROMETHEUS METRICS
# ─────────────────────────────────────────────

REQUEST_COUNT = Counter(
    "aiops_incident_requests_total",
    "Total incident requests",
    ["status"]  # success, error
)

REQUEST_LATENCY = Histogram(
    "aiops_incident_latency_seconds",
    "Incident request latency in seconds",
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0]
)

LLM_FAILURES = Counter(
    "aiops_llm_failures_total",
    "Total LLM call failures",
    ["reason"]  # timeout, 5xx, parse_error, network
)

CLUSTERS_PER_REQUEST = Histogram(
    "aiops_clusters_per_request",
    "Number of clusters per request",
    buckets=[1, 2, 3, 5, 10, 20, 50]
)

GRAPH_RELOAD_STATUS = Gauge(
    "aiops_graph_reload_success",
    "Graph reload success (1=ok, 0=fail)"
)


# ─────────────────────────────────────────────
# LOGGING — structured JSON
# ─────────────────────────────────────────────

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_obj = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        # Add extra fields
        for k, v in record.__dict__.items():
            if k not in ("name", "msg", "args", "created", "filename", "funcName",
                         "levelname", "levelno", "lineno", "module", "msecs",
                         "message", "msg", "name", "pathname", "process",
                         "processName", "relativeCreated", "thread", "threadName",
                         "exc_info", "exc_text", "stack_info"):
                log_obj[k] = v
        return json.dumps(log_obj, ensure_ascii=False)


# Setup logger
logger = logging.getLogger("aiops")
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger.handlers = [handler]


# ─────────────────────────────────────────────
# DATA LOADING
# ─────────────────────────────────────────────

def load_graph(services_path: str) -> tuple[nx.DiGraph, nx.DiGraph, dict[str, float]]:
    """Build graph + reverse graph + PageRank from services.json"""
    with open(services_path) as f:
        services_data = json.load(f)

    G = nx.DiGraph()
    for svc in services_data["services"]:
        G.add_node(svc["name"], **svc)
    for edge in services_data["edges"]:
        G.add_edge(edge["from"], edge["to"])

    G_rev = G.reverse()
    pagerank = nx.pagerank(G_rev, alpha=0.85)

    return G, G_rev, pagerank


def load_history(history_path: str) -> list[dict]:
    """Load incident history"""
    with open(history_path) as f:
        data = json.load(f)
    return data["incidents"]


def reload_graph_and_history():
    """Thread-safe reload of graph + history"""
    global GRAPH, GRAPH_REV, PAGERANK, HISTORY, GRAPH_LOADED_AT, GRAPH_VERSION

    base = os.path.dirname(__file__)
    services_path = os.path.join(base, "dataset", "services.json")
    history_path = os.path.join(base, "dataset", "incidents_history.json")

    try:
        with GRAPH_LOCK:
            G, G_rev, pr = load_graph(services_path)
            hist = load_history(history_path)

            GRAPH = G
            GRAPH_REV = G_rev
            PAGERANK = pr
            HISTORY = hist
            GRAPH_LOADED_AT = datetime.now(timezone.utc).isoformat()
            GRAPH_VERSION = f"g-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}"

        GRAPH_RELOAD_STATUS.set(1)
        logger.info("graph_reloaded",
                    extra={"graph_version": GRAPH_VERSION,
                           "nodes": G.number_of_nodes(),
                           "edges": G.number_of_edges(),
                           "history_count": len(hist)})
    except Exception as e:
        GRAPH_RELOAD_STATUS.set(0)
        logger.error("graph_reload_failed", extra={"error": str(e)})
        raise


# ─────────────────────────────────────────────
# PIPELINE FUNCTIONS (wired from D1 + D2)
# ─────────────────────────────────────────────

def fingerprint(alert: dict) -> str:
    return f"{alert['service']}|{alert['metric']}|{alert['severity']}"


def deduplicate(alerts: list[dict], ttl_sec: int = 300) -> list[dict]:
    seen = {}
    result = []
    for a in sorted(alerts, key=lambda x: x["ts"]):
        fp = fingerprint(a)
        ts = datetime.fromisoformat(a["ts"].replace("Z", "+00:00"))
        if fp not in seen:
            seen[fp] = ts
            result.append(a)
        else:
            elapsed = (ts - seen[fp]).total_seconds()
            if elapsed > ttl_sec:
                seen[fp] = ts
                result.append(a)
    return result


def session_groups(alerts: list[dict], gap_sec: int = 120) -> list[list[dict]]:
    if not alerts:
        return []
    sorted_alerts = sorted(alerts, key=lambda x: x["ts"])
    sessions = []
    current = [sorted_alerts[0]]
    for a in sorted_alerts[1:]:
        prev_ts = datetime.fromisoformat(current[-1]["ts"].replace("Z", "+00:00"))
        curr_ts = datetime.fromisoformat(a["ts"].replace("Z", "+00:00"))
        gap = (curr_ts - prev_ts).total_seconds()
        if gap > gap_sec:
            sessions.append(current)
            current = [a]
        else:
            current.append(a)
    sessions.append(current)
    return sessions


def build_undirected_graph(G: nx.DiGraph) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = {}
    for u, v in G.edges():
        graph.setdefault(u, set()).add(v)
        graph.setdefault(v, set()).add(u)
    return graph


def topology_neighbors(service: str, graph: dict[str, set[str]], max_hop: int = 2) -> set[str]:
    visited = {service}
    frontier = {service}
    for _ in range(max_hop):
        next_frontier = set()
        for svc in frontier:
            for neighbor in graph.get(svc, set()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    next_frontier.add(neighbor)
        frontier = next_frontier
        if not frontier:
            break
    return visited


def topology_group(alerts: list[dict], graph: dict[str, set[str]], max_hop: int = 2) -> list[list[dict]]:
    if not alerts:
        return []
    parent = {a["id"]: a["id"] for a in alerts}
    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    def union(x: str, y: str) -> None:
        px, py = find(x), find(y)
        if px != py:
            parent[px] = py
    for i, a1 in enumerate(alerts):
        neighbors = topology_neighbors(a1["service"], graph, max_hop)
        for a2 in alerts[i + 1:]:
            if a2["service"] in neighbors:
                union(a1["id"], a2["id"])
    from collections import defaultdict
    groups = defaultdict(list)
    for a in alerts:
        groups[find(a["id"])].append(a)
    return list(groups.values())


def correlate_alerts(alerts: list[dict], services_data: dict,
                     gap_sec: int = 120, max_hop: int = 2) -> list[dict]:
    """D1 correlation pipeline"""
    G = nx.DiGraph()
    for svc in services_data["services"]:
        G.add_node(svc["name"], **svc)
    for edge in services_data["edges"]:
        G.add_edge(edge["from"], edge["to"])
    undirected = build_undirected_graph(G)
    deduped = deduplicate(alerts, ttl_sec=300)
    sessions = session_groups(deduped, gap_sec=gap_sec)
    clusters = []
    for s_idx, session in enumerate(sessions):
        topo_groups = topology_group(session, undirected, max_hop=max_hop)
        for g_idx, group in enumerate(topo_groups):
            cid = f"c-{s_idx:03d}-{g_idx:03d}"
            services_in_group = sorted(set(a["service"] for a in group))
            timestamps = sorted(a["ts"] for a in group)
            max_sev_order = {"crit": 3, "warn": 2, "info": 1}
            max_sev = max(group, key=lambda a: max_sev_order.get(a["severity"], 0))["severity"]
            fps = list(set(fingerprint(a) for a in group))
            clusters.append({
                "cluster_id": cid,
                "alert_count": len(group),
                "services": services_in_group,
                "time_range": [timestamps[0], timestamps[-1]],
                "max_severity": max_sev,
                "fingerprints": fps,
                "alert_ids": [a["id"] for a in group],
            })
    return clusters


# ─────────────────────────────────────────────
# D2: RCA PIPELINE
# ─────────────────────────────────────────────

def graph_traversal_score(cluster: dict, G: nx.DiGraph, G_rev: nx.DiGraph,
                          pagerank: dict[str, float]) -> list:
    alert_services = set(cluster["services"])
    alert_severities = {a["service"]: a["severity"] for a in cluster["alerts"]}
    sev_weight = {"crit": 2.0, "warn": 1.0}
    candidates = {}
    for svc in alert_services:
        if svc not in G:
            continue
        weight = sev_weight.get(alert_severities.get(svc, "warn"), 1.0)
        try:
            upstream = nx.single_source_shortest_path_length(G_rev, svc, cutoff=3)
            for candidate, dist in upstream.items():
                if candidate not in candidates:
                    candidates[candidate] = {"overlap": 0, "min_depth": 999, "weighted_overlap": 0.0}
                candidates[candidate]["overlap"] += 1
                candidates[candidate]["weighted_overlap"] += weight
                candidates[candidate]["min_depth"] = min(candidates[candidate]["min_depth"], dist)
        except nx.NetworkXNoPath:
            pass
    scores = {}
    for candidate, meta in candidates.items():
        pr = pagerank.get(candidate, 0.0)
        depth = meta["min_depth"]
        overlap = meta["overlap"]
        w_overlap = meta["weighted_overlap"]
        score = (w_overlap * pr) / (depth + 1)
        scores[candidate] = {
            "score": round(score, 4),
            "pagerank": round(pr, 4),
            "depth": depth,
            "overlap": overlap,
            "weighted_overlap": round(w_overlap, 2)
        }
    ranked = sorted(scores.items(), key=lambda x: -x[1]["score"])
    return ranked[:5]


def parse_ts(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00"))


def temporal_causality_score(cluster: dict, alerts: list, G: nx.DiGraph) -> list:
    from collections import defaultdict
    import numpy as np
    alert_services = set(cluster["services"])
    svc_times = defaultdict(list)
    for a in cluster["alerts"]:
        svc_times[a["service"]].append(parse_ts(a["ts"]).timestamp())
    for svc in svc_times:
        svc_times[svc].sort()
    candidates = {}
    svc_list = list(svc_times.keys())
    for i, svc_a in enumerate(svc_list):
        for svc_b in svc_list[i+1:]:
            times_a = svc_times[svc_a]
            times_b = svc_times[svc_b]
            diffs = []
            for ta in times_a:
                tb_closest = min(times_b, key=lambda x: abs(x - ta))
                diffs.append(tb_closest - ta)
            for tb in times_b:
                ta_closest = min(times_a, key=lambda x: abs(x - tb))
                diffs.append(tb - ta_closest)
            if diffs:
                median_lag = np.median(diffs)
                if median_lag > 0:
                    candidates[svc_a] = candidates.get(svc_a, 0) + 1
                elif median_lag < 0:
                    candidates[svc_b] = candidates.get(svc_b, 0) + 1
    max_c = max(candidates.values()) if candidates else 1
    scores = {svc: cnt/max_c for svc, cnt in candidates.items()}
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    return ranked[:5]


def jaccard_similarity(set_a: set, set_b: set) -> float:
    if not set_a and not set_b:
        return 0.0
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a & set_b)
    union = len(set_a | set_b)
    return inter / union


def incident_similarity(cluster: dict, incident: dict) -> float:
    cluster_services = set(cluster["services"])
    incident_services = set(incident["services_involved"])
    svc_sim = jaccard_similarity(cluster_services, incident_services)
    cluster_text = " ".join([a["metric"] for a in cluster["alerts"]] + list(cluster_services)).lower()
    incident_text = (incident["summary"] + " " + incident["root_cause_class"]).lower()
    cluster_words = set(cluster_text.split())
    incident_words = set(incident_text.split())
    kw_sim = jaccard_similarity(cluster_words, incident_words)
    cluster_sev = cluster["max_severity"]
    sev_match = 1.0 if cluster_sev == incident["severity"] else 0.0
    total_sim = 0.6 * svc_sim + 0.3 * kw_sim + 0.1 * sev_match
    return total_sim


def call_llm_rca(cluster: dict, graph_top: list, temp_top: list, top_incidents: list) -> Optional[dict]:
    """Optional LLM call for enhanced RCA. Returns None if disabled/failed."""
    if not AIOPS_USE_LLM:
        return None
    # Placeholder for actual LLM call
    # In production: call OpenAI/Anthropic with structured prompt
    # For this lab, we simulate with a timeout and structured fallback
    import random
    try:
        # Simulate LLM latency (in real use: actual API call with timeout)
        time.sleep(random.uniform(0.1, 0.5))
        # Return enhanced result
        best_inc, best_sim = top_incidents[0] if top_incidents else (None, 0)
        if best_inc and best_sim >= 0.1:
            return {
                "root_cause": best_inc["root_cause_service"],
                "class": best_inc["root_cause_class"],
                "confidence": round(best_sim * 1.1, 3),  # LLM boosts confidence slightly
                "actions": [a.strip() for a in best_inc["remediation"].split(".") if a.strip()],
                "method": "graph+retrieval+llm"
            }
    except Exception as e:
        LLM_FAILURES.labels(reason="timeout").inc()
        logger.warning("llm_call_failed", extra={"error": str(e)})
    return None


def classify_root_cause(cluster: dict, graph_top: list, temp_top: list,
                        top_incidents: list, llm_result: Optional[dict]) -> dict:
    graph_candidate = graph_top[0][0] if graph_top else None
    graph_score = graph_top[0][1]["score"] if graph_top else 0
    temp_candidate = temp_top[0][0] if temp_top else None
    temp_score = temp_top[0][1] if temp_top else 0

    inc_candidate = None
    inc_class = None
    inc_actions = None
    inc_confidence = 0.0
    if top_incidents:
        best_inc, best_sim = top_incidents[0]
        if best_sim >= 0.1:
            inc_candidate = best_inc["root_cause_service"]
            inc_class = best_inc["root_cause_class"]
            inc_actions = [a.strip() for a in best_inc["remediation"].split(".") if a.strip()]
            inc_confidence = best_sim

    # Decision logic: LLM > incident retrieval (confident) > graph-only
    if llm_result:
        root_cause = llm_result["root_cause"]
        root_class = llm_result["class"]
        actions = llm_result["actions"]
        confidence = llm_result["confidence"]
        method = llm_result["method"]
    elif inc_candidate and inc_confidence >= 0.3:
        root_cause = inc_candidate
        root_class = inc_class
        actions = inc_actions
        confidence = round(0.7 * inc_confidence + 0.3 * graph_score, 3)
        method = "graph+retrieval"
    else:
        root_cause = graph_candidate
        class_map: dict[str, str] = {
            "payment-svc": "connection_pool_exhaustion",
            "payments-db": "lock_contention",
            "checkout-svc": "downstream_cascade",
            "edge-lb": "config_push",
            "catalog-svc": "bad_deploy",
            "catalog-db": "slow_query",
            "recommender-svc": "batch_overlap",
            "cart-redis": "eviction",
            "notification-svc": "queue_backup",
        }
        root_class = class_map.get(root_cause or "", "unknown")
        actions = ["Investigate " + (root_cause or "unknown"), "Check recent deploy"]
        confidence = round(graph_score, 3)
        method = "graph-only"

    similar_ids = [i[0]["id"] for i in top_incidents[:2]] if top_incidents else []

    return {
        "cluster_id": cluster["cluster_id"],
        "graph_top3": [[svc, meta["score"]] for svc, meta in graph_top[:3]],
        "temporal_top3": [[svc, score] for svc, score in temp_top[:3]],
        "root_cause": root_cause,
        "class": root_class,
        "confidence": confidence,
        "actions": actions,
        "reasoning": f"Graph: {graph_candidate} ({graph_score:.3f}), Temporal: {temp_candidate} ({temp_score:.3f}), Retrieval: {inc_candidate} ({inc_confidence:.3f}) -> {method}",
        "similar_incidents": similar_ids,
        "method": method
    }


def run_rca_pipeline(clusters: list[dict], alerts: list[dict]) -> list[dict]:
    """Full D2 RCA pipeline for all clusters"""
    global GRAPH, GRAPH_REV, PAGERANK, HISTORY
    all_results = []
    for cluster in clusters:
        g_top = graph_traversal_score(cluster, GRAPH, GRAPH_REV, PAGERANK)  # type: ignore[arg-type]
        t_top = temporal_causality_score(cluster, alerts, GRAPH)  # type: ignore[arg-type]
        scored = [(inc, incident_similarity(cluster, inc)) for inc in HISTORY]
        scored.sort(key=lambda x: -x[1])
        llm_result = call_llm_rca(cluster, g_top, t_top, scored)
        res = classify_root_cause(cluster, g_top, t_top, scored, llm_result)
        all_results.append(res)
    return all_results


# ─────────────────────────────────────────────
# FASTAPI LIFESPAN
# ─────────────────────────────────────────────

_graph_reload_thread: Optional[threading.Thread] = None
_stop_reload = threading.Event()


def _periodic_graph_reload():
    while not _stop_reload.is_set():
        time.sleep(GRAPH_RELOAD_INTERVAL_SEC)
        if not _stop_reload.is_set():
            try:
                reload_graph_and_history()
            except Exception:
                pass  # logged inside


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    base = os.path.dirname(__file__)
    services_path = os.path.join(base, "dataset", "services.json")
    history_path = os.path.join(base, "dataset", "incidents_history.json")

    reload_graph_and_history()

    # Start background reload thread
    global _graph_reload_thread
    _graph_reload_thread = threading.Thread(target=_periodic_graph_reload, daemon=True)
    _graph_reload_thread.start()

    logger.info("aiops_startup",
                extra={"version": APP_VERSION, "graph_version": GRAPH_VERSION,
                       "use_llm": AIOPS_USE_LLM})

    yield

    # Shutdown
    _stop_reload.set()
    if _graph_reload_thread:
        _graph_reload_thread.join(timeout=5)
    logger.info("aiops_shutdown")


# ─────────────────────────────────────────────
# FASTAPI APP
# ─────────────────────────────────────────────

app = FastAPI(
    title="AIOps Incident Pipeline",
    version=APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Mount Prometheus metrics
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)


# ─────────────────────────────────────────────
# MIDDLEWARE: Latency + Request Logging
# ─────────────────────────────────────────────

@app.middleware("http")
async def latency_middleware(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
        latency = time.perf_counter() - start

        # Record metrics
        status = "success" if response.status_code < 400 else "error"
        REQUEST_COUNT.labels(status=status).inc()
        REQUEST_LATENCY.observe(latency)

        # Structured log
        logger.info("request",
                    extra={"method": request.method,
                           "path": request.url.path,
                           "status_code": response.status_code,
                           "latency_ms": round(latency * 1000, 2)})
        return response
    except Exception as e:
        latency = time.perf_counter() - start
        REQUEST_COUNT.labels(status="error").inc()
        REQUEST_LATENCY.observe(latency)
        logger.error("request_failed", extra={"method": request.method,
                                               "path": request.url.path,
                                               "error": str(e),
                                               "latency_ms": round(latency * 1000, 2)})
        raise


# ─────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────


@app.get("/healthz", response_model=HealthResponse)
async def healthz():
    """Liveness probe — process is alive"""
    return HealthResponse(status="ok")


@app.get("/readyz", response_model=HealthResponse)
async def readyz():
    """Readiness probe — ready to serve traffic"""
    checks = {}

    # Check graph loaded
    with GRAPH_LOCK:
        checks["graph_loaded"] = GRAPH is not None and GRAPH.number_of_nodes() > 0
        checks["history_loaded"] = len(HISTORY) > 0
        checks["graph_version"] = GRAPH_VERSION

        # Check LLM if enabled
        if AIOPS_USE_LLM:
            # Placeholder: could ping LLM endpoint
            checks["llm_reachable"] = True  # In real: actual health check
        else:
            checks["llm_reachable"] = "disabled"

        # Only boolean checks matter for readiness; graph_version is just metadata
        readiness_checks = {k: v for k, v in checks.items() if k != "graph_version"}
        all_ok = all(v is True or v == "disabled" for v in readiness_checks.values())

        if not all_ok:
            raise HTTPException(status_code=503, detail=checks)

        return HealthResponse(status="ok")


@app.get("/version", response_model=VersionResponse)
async def version():
    """Version endpoint with graph metadata"""
    with GRAPH_LOCK:
        return VersionResponse(
            app=APP_VERSION,
            graph_version=GRAPH_VERSION,
            graph_loaded_at=GRAPH_LOADED_AT,
            graph_source=GRAPH_SOURCE,
            graph_node_count=GRAPH.number_of_nodes() if GRAPH else 0,
            graph_edge_count=GRAPH.number_of_edges() if GRAPH else 0,
        )


@app.post("/incident", response_model=IncidentResponse)
async def incident(request: IncidentRequest):
    """Main pipeline: alerts → correlation → RCA → response"""
    pipeline_start = time.perf_counter()

    # Convert Pydantic models to dicts for pipeline
    alerts = [a.model_dump() for a in request.alerts]

    # D1: Correlation
    base = os.path.dirname(__file__)
    services_path = os.path.join(base, "dataset", "services.json")
    with open(services_path) as f:
        services_data = json.load(f)

    clusters = correlate_alerts(alerts, services_data)

    # Enrich clusters with full alert objects
    alert_by_id = {a["id"]: a for a in alerts}
    for cluster in clusters:
        cluster["alerts"] = [alert_by_id[aid] for aid in cluster["alert_ids"] if aid in alert_by_id]

    # D2: RCA
    rca_results = run_rca_pipeline(clusters, alerts)

    pipeline_latency_ms = round((time.perf_counter() - pipeline_start) * 1000, 2)

    # Record metrics
    CLUSTERS_PER_REQUEST.observe(len(clusters))

    # Build response from first cluster (or aggregate if multiple)
    main_rca = rca_results[0] if rca_results else {}
    main_cluster = clusters[0] if clusters else {}

    response = IncidentResponse(
        clusters=[ClusterInfo(**c) for c in clusters],
        root_cause=RootCauseInfo(
            service=main_rca.get("root_cause", "unknown"),
            class_=main_rca.get("class", "unknown"),
            confidence=main_rca.get("confidence", 0.0),
            method=main_rca.get("method", "unknown")
        ),
        recommended_actions=main_rca.get("actions", []),
        similar_incidents=main_rca.get("similar_incidents", []),
        pipeline_latency_ms=pipeline_latency_ms,
        graph_version=GRAPH_VERSION
    )

    # Structured log for audit
    logger.info("incident_processed",
                extra={"cluster_count": len(clusters),
                       "root_cause": main_rca.get("root_cause"),
                       "class_": main_rca.get("class"),
                       "confidence": main_rca.get("confidence"),
                       "method": main_rca.get("method"),
                       "latency_ms": pipeline_latency_ms})

    return response


# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("serve:app", host="0.0.0.0", port=8000, reload=True)