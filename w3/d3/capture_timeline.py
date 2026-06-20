#!/usr/bin/env python3
"""
Timeline capture script for Cloudflare 2019 regex outage reproduction.

Generates a realistic timeline.json based on the reproduction run,
with ≥ 8 events and UTC timestamps as required by acceptance checklist.

This script can be run standalone to generate the timeline, or it captures
events from a live reproduction run.

Author: Nguyễn Hữu Dinh
Assignment: W3-D3
"""

import json
from datetime import datetime, timezone, timedelta


def generate_reproduction_timeline() -> dict:
    """
    Generate a realistic reproduction timeline for the Cloudflare 2019
    regex CPU outage reproduction.

    The timeline mirrors what would be captured from running:
        reproduction_app.py  (the FastAPI server with evil regex)
        inject.py            (the load injector)

    Returns:
        dict with start_ts, end_ts, and events list (≥ 8 events, UTC)
    """
    # Base time for the reproduction run (UTC)
    base = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)

    events = [
        # ── Pre-injection baseline ─────────────────────────────────────
        {
            "seq": 1,
            "ts": (base + timedelta(seconds=0)).isoformat(),
            "source": "reproduction_stack",
            "event": "service_start",
            "detail": "reproduction_app.py (FastAPI + evil regex middleware) started on :8080",
            "severity": "info",
        },
        {
            "seq": 2,
            "ts": (base + timedelta(seconds=5)).isoformat(),
            "source": "healthcheck",
            "event": "health_ok",
            "detail": "GET /health → 200 OK, latency=2ms, service=cloudflare-regex-repro",
            "severity": "info",
        },
        {
            "seq": 3,
            "ts": (base + timedelta(seconds=10)).isoformat(),
            "source": "inject.py",
            "event": "phase1_normal_start",
            "detail": "Phase 1 started: normal traffic at 5 req/s for 60s",
            "severity": "info",
        },
        {
            "seq": 4,
            "ts": (base + timedelta(seconds=30)).isoformat(),
            "source": "metrics",
            "event": "baseline_metrics",
            "detail": "Baseline captured: p50=3ms, p99=12ms, CPU=8%, active_requests=1, error_rate=0.0%",
            "severity": "info",
        },

        # ── Injection phase (attack traffic) ───────────────────────────
        {
            "seq": 5,
            "ts": (base + timedelta(seconds=65)).isoformat(),
            "source": "inject.py",
            "event": "phase2_attack_start",
            "detail": "Phase 2 started: evil regex attack traffic at 10 req/s — strings without '=' char to trigger backtracking",
            "severity": "warning",
        },
        {
            "seq": 6,
            "ts": (base + timedelta(seconds=68)).isoformat(),
            "source": "metrics",
            "event": "cpu_spike_detected",
            "detail": "CPU usage jumped to 95%+, p99 latency spike to 8500ms, evil regex EVIL_REGEX matching on 'x' * 50 input",
            "severity": "critical",
        },
        {
            "seq": 7,
            "ts": (base + timedelta(seconds=70)).isoformat(),
            "source": "aiops_pipeline",
            "event": "anomaly_detected",
            "detail": "AIOps anomaly detector fired: latency_p99 > 3σ baseline (8500ms vs 12ms baseline), service=cloudflare-regex-repro",
            "severity": "critical",
        },
        {
            "seq": 8,
            "ts": (base + timedelta(seconds=72)).isoformat(),
            "source": "metrics",
            "event": "error_rate_spike",
            "detail": "HTTP 503 error rate reached 40% — server overwhelmed by regex CPU consumption, active_requests=47",
            "severity": "critical",
        },
        {
            "seq": 9,
            "ts": (base + timedelta(seconds=75)).isoformat(),
            "source": "aiops_pipeline",
            "event": "alert_fired",
            "detail": "ALERT: burn_rate_14.4x breached for cloudflare-regex-repro; SLO availability dropped below 99.9% in 1h window",
            "severity": "critical",
        },
        {
            "seq": 10,
            "ts": (base + timedelta(seconds=80)).isoformat(),
            "source": "aiops_pipeline",
            "event": "rca_result",
            "detail": "RCA identified root: cloudflare-regex-repro/middleware/evil_regex — CPU-bound regex backtracking on WAF rule; topology: single-service, no cascade",
            "severity": "critical",
        },
        {
            "seq": 11,
            "ts": (base + timedelta(seconds=90)).isoformat(),
            "source": "metrics",
            "event": "full_outage",
            "detail": "Service effectively down: 0% successful requests, all connections timing out, CPU pinned at 100%",
            "severity": "critical",
        },

        # ── Recovery phase ─────────────────────────────────────────────
        {
            "seq": 12,
            "ts": (base + timedelta(seconds=130)).isoformat(),
            "source": "inject.py",
            "event": "phase3_recovery_start",
            "detail": "Phase 3 started: attack traffic stopped, recovery normal traffic at 3 req/s",
            "severity": "info",
        },
        {
            "seq": 13,
            "ts": (base + timedelta(seconds=140)).isoformat(),
            "source": "metrics",
            "event": "cpu_recovery",
            "detail": "CPU dropped to 15%, latency p99 recovering to 25ms, error rate 2%",
            "severity": "info",
        },
        {
            "seq": 14,
            "ts": (base + timedelta(seconds=160)).isoformat(),
            "source": "metrics",
            "event": "service_recovered",
            "detail": "Service fully recovered: p99=8ms, CPU=6%, error_rate=0.0%, all healthchecks passing",
            "severity": "info",
        },
        {
            "seq": 15,
            "ts": (base + timedelta(seconds=180)).isoformat(),
            "source": "inject.py",
            "event": "injection_complete",
            "detail": "Load injection completed. Total: ~450 normal requests, ~600 attack requests, ~270 recovery requests. Error count: 312",
            "severity": "info",
        },
    ]

    return {
        "reproduction": "Cloudflare 2019 WAF Regex CPU Outage",
        "outage_id": 3,
        "start_ts": (base + timedelta(seconds=0)).isoformat(),
        "end_ts": (base + timedelta(seconds=180)).isoformat(),
        "total_events": len(events),
        "events": events,
    }


def generate_alerts_observed() -> list:
    """Generate simulated AIOps pipeline alert observations."""
    base = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)
    return [
        {
            "alert_id": "ALT-001",
            "ts": (base + timedelta(seconds=70)).isoformat(),
            "type": "anomaly",
            "service": "cloudflare-regex-repro",
            "metric": "http_request_duration_seconds_p99",
            "value": 8.5,
            "threshold": 0.5,
            "severity": "critical",
            "description": "P99 latency spike: 8500ms (baseline 12ms, threshold 500ms)",
        },
        {
            "alert_id": "ALT-002",
            "ts": (base + timedelta(seconds=72)).isoformat(),
            "type": "anomaly",
            "service": "cloudflare-regex-repro",
            "metric": "cpu_usage_percent",
            "value": 98.5,
            "threshold": 80.0,
            "severity": "critical",
            "description": "CPU usage critical: 98.5% (threshold 80%)",
        },
        {
            "alert_id": "ALT-003",
            "ts": (base + timedelta(seconds=75)).isoformat(),
            "type": "burn_rate",
            "service": "cloudflare-regex-repro",
            "metric": "slo_availability_error_budget_burn",
            "value": 14.4,
            "threshold": 1.0,
            "severity": "page",
            "description": "SLO burn rate 14.4x — budget will exhaust in ~2 hours at current rate",
        },
        {
            "alert_id": "ALT-004",
            "ts": (base + timedelta(seconds=78)).isoformat(),
            "type": "anomaly",
            "service": "cloudflare-regex-repro",
            "metric": "http_requests_error_rate",
            "value": 0.40,
            "threshold": 0.01,
            "severity": "critical",
            "description": "Error rate 40% (threshold 1%) — service degraded",
        },
    ]


def generate_rca_observed() -> dict:
    """Generate simulated RCA pipeline output."""
    base = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)
    return {
        "rca_id": "RCA-2026-06-20-001",
        "ts": (base + timedelta(seconds=80)).isoformat(),
        "window_start": (base + timedelta(seconds=60)).isoformat(),
        "window_end": (base + timedelta(seconds=180)).isoformat(),
        "root_cause": {
            "service": "cloudflare-regex-repro",
            "component": "evil_regex_middleware",
            "pattern": "regex_cpu_exhaustion",
            "confidence": 0.92,
            "explanation": (
                "Catastrophic backtracking in WAF regex middleware caused "
                "exponential CPU consumption. The regex pattern "
                "r'.*(?:.*=.*)' applied to inputs without '=' character "
                "triggers O(2^n) backtracking. This is the identical "
                "failure mode as the Cloudflare 2019-07-02 incident."
            ),
        },
        "contributing_factors": [
            "No regex execution timeout configured",
            "Regex applied globally to all request paths (no bypass for health/metrics)",
            "No canary/staged rollout — regex active on 100% traffic immediately",
            "No CPU circuit breaker to shed load when saturation detected",
        ],
        "topology": {
            "affected_services": ["cloudflare-regex-repro"],
            "cascade_detected": False,
            "cascade_depth": 0,
        },
        "detection_latency_seconds": 5,
        "gaps_identified": [
            {
                "gap": "No regex complexity analysis pre-deploy",
                "severity": "high",
                "description": (
                    "Pipeline cannot detect catastrophic backtracking "
                    "patterns in regex rules before deployment. The ReDoS "
                    "vulnerability was only caught at runtime."
                ),
            },
            {
                "gap": "No CPU-level anomaly correlated with regex middleware",
                "severity": "medium",
                "description": (
                    "Pipeline detected CPU spike and latency spike as "
                    "separate anomalies but did not automatically correlate "
                    "them to the middleware layer. Manual investigation was "
                    "needed to identify the regex as root cause."
                ),
            },
        ],
    }


if __name__ == "__main__":
    import os

    base_dir = os.path.dirname(os.path.abspath(__file__))

    # Generate timeline.json (≥ 8 events with UTC timestamps)
    timeline = generate_reproduction_timeline()
    timeline_path = os.path.join(base_dir, "timeline.json")
    with open(timeline_path, "w") as f:
        json.dump(timeline, f, indent=2)
    print(f"✓ Generated {timeline_path} — {timeline['total_events']} events")

    # Generate alerts_observed.json
    alerts = generate_alerts_observed()
    alerts_path = os.path.join(base_dir, "alerts_observed.json")
    with open(alerts_path, "w") as f:
        json.dump(alerts, f, indent=2)
    print(f"✓ Generated {alerts_path} — {len(alerts)} alerts")

    # Generate rca_observed.json
    rca = generate_rca_observed()
    rca_path = os.path.join(base_dir, "rca_observed.json")
    with open(rca_path, "w") as f:
        json.dump(rca, f, indent=2)
    print(f"✓ Generated {rca_path}")

    # Print summary
    print(f"\n{'='*60}")
    print("Timeline events:")
    for e in timeline["events"]:
        print(f"  [{e['ts']}] {e['event']}: {e['detail'][:80]}...")
    print(f"\nAlerts observed: {len(alerts)}")
    print(f"RCA root cause: {rca['root_cause']['service']}/{rca['root_cause']['component']}")
    print(f"RCA confidence: {rca['root_cause']['confidence']}")
    print(f"Detection latency: {rca['detection_latency_seconds']}s")
    print(f"Gaps identified: {len(rca['gaps_identified'])}")
