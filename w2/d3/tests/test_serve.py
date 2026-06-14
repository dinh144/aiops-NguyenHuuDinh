#!/usr/bin/env python3
"""Integration tests for W2-D3 serve.py

Note: These tests require a running uvicorn server on localhost:8000.
Run with: AIOPS_USE_LLM=false uvicorn serve:app --port 8000 &
Then: python -m pytest tests/test_serve.py -v

Unit tests that don't require lifespan can run with TestClient.
"""

import json
import pytest
import requests
import time
import subprocess
import os
import signal

# Test configuration
BASE_URL = os.getenv("AIOPS_TEST_URL", "http://localhost:8000")
SERVER_START_TIMEOUT = 5


def is_server_ready(url: str, timeout: int = 5) -> bool:
    """Check if server is ready to accept requests."""
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.get(f"{url}/healthz", timeout=1)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.2)
    return False


class TestServerMixin:
    """Mixin to manage test server lifecycle."""

    server_process: subprocess.Popen | None = None
    server_started: bool = False

    @classmethod
    def start_server(cls):
        """Start uvicorn server for integration tests."""
        if cls.server_started:
            return

        env = os.environ.copy()
        env["AIOPS_USE_LLM"] = "false"
        
        cls.server_process = subprocess.Popen(
            ["python", "-m", "uvicorn", "serve:app", "--host", "0.0.0.0", "--port", "8000"],
            cwd="/home/dinh/workspace/aiops-NguyenHuuDinh/w2/d3",
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        
        if not is_server_ready(BASE_URL, SERVER_START_TIMEOUT):
            cls.stop_server()
            raise RuntimeError("Server failed to start")
        
        cls.server_started = True

    @classmethod
    def stop_server(cls):
        """Stop uvicorn server."""
        if cls.server_process:
            cls.server_process.terminate()
            try:
                cls.server_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.server_process.kill()
                cls.server_process.wait()
            cls.server_process = None
            cls.server_started = False


class TestHealthEndpoints(TestServerMixin):
    """Test health and readiness endpoints."""

    @classmethod
    def setup_class(cls):
        cls.start_server()

    @classmethod
    def teardown_class(cls):
        cls.stop_server()

    def test_healthz(self):
        """Liveness endpoint returns ok"""
        response = requests.get(f"{BASE_URL}/healthz", timeout=2)
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_readyz(self):
        """Readiness endpoint returns ok when graph/history loaded"""
        response = requests.get(f"{BASE_URL}/readyz", timeout=2)
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


class TestVersionEndpoint(TestServerMixin):
    """Test version endpoint."""

    @classmethod
    def setup_class(cls):
        cls.start_server()

    @classmethod
    def teardown_class(cls):
        cls.stop_server()

    def test_version(self):
        """Version endpoint returns app + graph metadata"""
        response = requests.get(f"{BASE_URL}/version", timeout=2)
        assert response.status_code == 200
        data = response.json()
        assert data["app"] == "1.0.0"
        assert data["graph_version"].startswith("g-")
        assert data["graph_source"] == "local_json"
        assert data["graph_node_count"] > 0
        assert data["graph_edge_count"] > 0


class TestIncidentEndpoint(TestServerMixin):
    """Test main incident endpoint."""

    @classmethod
    def setup_class(cls):
        cls.start_server()

    @classmethod
    def teardown_class(cls):
        cls.stop_server()

    def test_incident_valid(self):
        """Valid incident request returns full response"""
        with open("dataset/alerts_sample.jsonl") as f:
            alerts = [json.loads(line) for line in f if line.strip()]

        response = requests.post(
            f"{BASE_URL}/incident",
            json={"alerts": alerts},
            timeout=10
        )
        assert response.status_code == 200

        data = response.json()
        # Check required fields
        assert "clusters" in data
        assert "root_cause" in data
        assert "recommended_actions" in data
        assert "similar_incidents" in data
        assert "pipeline_latency_ms" in data
        assert "graph_version" in data

        # Check structure
        assert len(data["clusters"]) >= 1
        cluster = data["clusters"][0]
        assert "cluster_id" in cluster
        assert "services" in cluster
        assert "alert_count" in cluster

        rc = data["root_cause"]
        assert "service" in rc
        assert "class" in rc
        assert "confidence" in rc
        assert "method" in rc

        assert data["pipeline_latency_ms"] > 0


class TestMetricsEndpoint(TestServerMixin):
    """Test Prometheus metrics endpoint."""

    @classmethod
    def setup_class(cls):
        cls.start_server()

    @classmethod
    def teardown_class(cls):
        cls.stop_server()

    def test_metrics_endpoint(self):
        """Prometheus metrics endpoint accessible"""
        response = requests.get(f"{BASE_URL}/metrics", timeout=2)
        assert response.status_code == 200
        content = response.text
        assert "aiops_incident_requests_total" in content
        assert "aiops_incident_latency_seconds" in content
        assert "aiops_llm_failures_total" in content
        assert "aiops_clusters_per_request" in content


# Unit tests using TestClient (no lifespan needed)
def test_pydantic_schemas():
    """Test Pydantic validation works correctly"""
    from serve import Alert, IncidentRequest, AlertLabel
    
    # Valid alert
    alert = Alert(
        id="a-001",
        ts="2026-06-12T09:42:01Z",
        service="payment-svc",
        metric="latency_p99_ms",
        severity="crit",
        value=1000,
        threshold=500,
        labels=AlertLabel(env="prod", region="ap-southeast-1")
    )
    assert alert.severity == "crit"
    
    # Invalid severity should raise
    with pytest.raises(ValueError):
        Alert(
            id="a-002",
            ts="2026-06-12T09:42:01Z",
            service="payment-svc",
            metric="latency_p99_ms",
            severity="invalid",
            value=1000,
            threshold=500,
        )


def test_empty_alerts_rejected():
    """Empty alerts list should be rejected by Pydantic"""
    from serve import IncidentRequest
    
    with pytest.raises(ValueError):
        IncidentRequest(alerts=[])


def test_fingerprint_function():
    """Test fingerprint excludes timestamp and value"""
    from serve import fingerprint
    
    alert1 = {
        "id": "a-001", "ts": "2026-06-12T09:42:01Z",
        "service": "payment-svc", "metric": "latency_p99_ms",
        "severity": "crit", "value": 1000, "threshold": 500,
        "labels": {}
    }
    alert2 = {
        "id": "a-002", "ts": "2026-06-12T09:43:01Z",  # Different timestamp
        "service": "payment-svc", "metric": "latency_p99_ms",
        "severity": "crit", "value": 2000, "threshold": 500,  # Different value
        "labels": {}
    }
    # Same fingerprint despite different ts and value
    assert fingerprint(alert1) == fingerprint(alert2) == "payment-svc|latency_p99_ms|crit"


def test_correlate_alerts_basic():
    """Test D1 correlation produces expected cluster structure"""
    from serve import correlate_alerts
    import json
    
    with open("dataset/alerts_sample.jsonl") as f:
        alerts = [json.loads(line) for line in f if line.strip()]
    with open("dataset/services.json") as f:
        services_data = json.load(f)
    
    clusters = correlate_alerts(alerts, services_data)
    
    assert len(clusters) >= 1
    main_cluster = clusters[0]
    assert "cluster_id" in main_cluster
    assert "services" in main_cluster
    assert "alert_count" in main_cluster
    assert "time_range" in main_cluster
    assert "max_severity" in main_cluster
    assert "fingerprints" in main_cluster
    assert "alert_ids" in main_cluster


def test_graph_traversal_scoring():
    """Test D2 graph traversal scoring"""
    import networkx as nx
    from serve import graph_traversal_score, build_undirected_graph
    import json
    
    with open("dataset/services.json") as f:
        services_data = json.load(f)
    
    G = nx.DiGraph()
    for svc in services_data["services"]:
        G.add_node(svc["name"], **svc)
    for edge in services_data["edges"]:
        G.add_edge(edge["from"], edge["to"])
    
    G_rev = G.reverse()
    pagerank = nx.pagerank(G_rev, alpha=0.85)
    
    # Create a test cluster
    test_cluster = {
        "cluster_id": "c-test",
        "alert_count": 3,
        "services": ["payment-svc", "checkout-svc", "edge-lb"],
        "time_range": ["2026-06-12T09:42:01Z", "2026-06-12T09:42:30Z"],
        "max_severity": "crit",
        "fingerprints": [],
        "alert_ids": ["a-001", "a-002", "a-003"],
        "alerts": [
            {"id": "a-001", "ts": "2026-06-12T09:42:01Z", "service": "payment-svc", "metric": "latency", "severity": "crit", "value": 1000, "threshold": 500, "labels": {}},
            {"id": "a-002", "ts": "2026-06-12T09:42:15Z", "service": "checkout-svc", "metric": "latency", "severity": "crit", "value": 1000, "threshold": 500, "labels": {}},
            {"id": "a-003", "ts": "2026-06-12T09:42:30Z", "service": "edge-lb", "metric": "latency", "severity": "warn", "value": 100, "threshold": 50, "labels": {}},
        ]
    }
    
    results = graph_traversal_score(test_cluster, G, G_rev, pagerank)
    assert len(results) > 0
    for svc, meta in results:
        assert "score" in meta
        assert "pagerank" in meta
        assert "depth" in meta
        assert "overlap" in meta
        assert "weighted_overlap" in meta


if __name__ == "__main__":
    # Run unit tests
    pytest.main([__file__, "-v", "-k", "not TestServerMixin"])