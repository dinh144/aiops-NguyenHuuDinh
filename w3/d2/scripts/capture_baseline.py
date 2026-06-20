#!/usr/bin/env python3
"""
capture_baseline.py — Capture Prometheus baseline metrics
N-minute Prometheus snapshot → baseline.json

Usage: python capture_baseline.py --duration 300 --out baseline.json
"""

from __future__ import annotations
import argparse
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from typing import Dict, List, Any

PROMETHEUS_URL = "http://localhost:9090"

# Key metrics to capture for each service
METRICS = {
    "latency": [
        'histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[5m]))',
        'histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))',
        'histogram_quantile(0.50, rate(http_request_duration_seconds_bucket[5m]))',
    ],
    "error_rate": [
        'rate(http_requests_total{status=~"5.."}[5m])',
        'rate(http_requests_total{status=~"4.."}[5m])',
    ],
    "throughput": [
        'rate(http_requests_total[5m])',
    ],
    "availability": [
        'up',
    ],
    "system": [
        'container_cpu_usage_seconds_total',
        'container_memory_usage_bytes',
        'container_fs_usage_bytes',
    ]
}

SERVICES = [
    "frontend", "api-gateway", "auth-svc", "checkout-svc",
    "payment-svc", "inventory-svc", "notification-svc",
    "log-collector", "dns-resolver", "cache-svc",
    "payments-db", "catalog-db", "cart-redis", "kafka-events"
]

def query_prometheus(query: str, start: float, end: float, step: str = "15s") -> List[Dict]:
    """Query Prometheus range API."""
    url = f"{PROMETHEUS_URL}/api/v1/query_range"
    params = f"?query={urllib.parse.quote(query)}&start={start}&end={end}&step={step}"
    try:
        with urllib.request.urlopen(url + params, timeout=30) as resp:
            data = json.loads(resp.read().decode())
            if data["status"] == "success":
                return data["data"]["result"]
            return []
    except Exception as e:
        print(f"  Query failed: {query[:80]}... Error: {e}")
        return []

def query_instant(query: str) -> Any:
    """Query Prometheus instant API."""
    url = f"{PROMETHEUS_URL}/api/v1/query"
    params = f"?query={urllib.parse.quote(query)}"
    try:
        with urllib.request.urlopen(url + params, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            if data["status"] == "success":
                return data["data"]["result"]
            return []
    except Exception as e:
        print(f"  Instant query failed: {e}")
        return []

import urllib.parse

def capture_baseline(duration_sec: int) -> Dict:
    """Capture baseline metrics over duration window."""
    end_ts = time.time()
    start_ts = end_ts - duration_sec
    
    print(f"Capturing baseline from {datetime.fromtimestamp(start_ts, tz=timezone.utc).isoformat()} to {datetime.fromtimestamp(end_ts, tz=timezone.utc).isoformat()}")
    
    baseline = {
        "window": {
            "start": datetime.fromtimestamp(start_ts, tz=timezone.utc).isoformat(),
            "end": datetime.fromtimestamp(end_ts, tz=timezone.utc).isoformat(),
            "duration_sec": duration_sec
        },
        "services": {}
    }
    
    for service in SERVICES:
        print(f"  Capturing {service}...")
        svc_data = {}
        
        for category, queries in METRICS.items():
            cat_data = {}
            for i, query in enumerate(queries):
                # Add service label filter if query supports it
                if "{" in query and "}" in query:
                    # Insert service filter
                    pass  # Keep as-is for now
                
                result = query_prometheus(query, start_ts, end_ts)
                if result:
                    # Compute statistics
                    all_values = []
                    for series in result:
                        for _, val in series["values"]:
                            try:
                                all_values.append(float(val))
                            except:
                                pass
                    
                    if all_values:
                        cat_data[f"{category}_{i}"] = {
                            "mean": sum(all_values) / len(all_values),
                            "min": min(all_values),
                            "max": max(all_values),
                            "count": len(all_values),
                            "p50": sorted(all_values)[len(all_values)//2],
                            "p95": sorted(all_values)[int(len(all_values)*0.95)],
                            "p99": sorted(all_values)[int(len(all_values)*0.99)],
                        }
            if cat_data:
                svc_data[category] = cat_data
        
        if svc_data:
            baseline["services"][service] = svc_data
    
    return baseline

def main():
    parser = argparse.ArgumentParser(description="Capture Prometheus baseline")
    parser.add_argument("--duration", type=int, default=300, help="Duration in seconds (default: 300)")
    parser.add_argument("--out", type=str, default="baseline.json", help="Output file")
    args = parser.parse_args()
    
    baseline = capture_baseline(args.duration)
    
    with open(args.out, "w") as f:
        json.dump(baseline, f, indent=2)
    
    print(f"\nBaseline saved to {args.out}")
    print(f"Services captured: {list(baseline['services'].keys())}")

if __name__ == "__main__":
    main()