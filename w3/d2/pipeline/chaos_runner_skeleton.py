#!/usr/bin/env python3
"""
chaos_runner_skeleton.py — W3-D2 Chaos Engineering Lab Runner
Copy this to chaos_runner.py and implement the two TODO functions.

Run: python chaos_runner.py
Output: chaos_results.json + stdout scoreboard
"""

from __future__ import annotations
import json
import subprocess
import time
import sys
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, asdict
import yaml

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

EXPERIMENTS_FILE = "experiments.yaml"
RESULTS_FILE = "chaos_results.json"
PIPELINE_URL = "http://localhost:8000"
PROBE_LOG = "probe.log"
COOLDOWN_SEC = 120
BASELINE_WINDOW_SEC = 300  # 5 min

# ─────────────────────────────────────────────
# DATA CLASSES
# ─────────────────────────────────────────────

@dataclass
class ExperimentResult:
    name: str
    fault_type: str
    target_service: str
    expected_root_cause: str
    detected: bool
    mttd_seconds: Optional[float]
    rca_service: Optional[str]
    rca_confidence: Optional[float]
    rca_correct: bool
    false_alarm: bool
    hypothesis: str
    inject_start: str
    inject_end: str
    pipeline_alerts: List[Dict]
    pipeline_clusters: List[Dict]
    pipeline_rca: Dict
    probe_stats: Dict

# ─────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────

def load_experiments(path: str) -> List[Dict]:
    with open(path) as f:
        data = yaml.safe_load(f)
    return data["experiments"]

def run_cmd(cmd: List[str], timeout: int = 120) -> subprocess.CompletedProcess:
    """Run command, return CompletedProcess. Does not raise on non-zero."""
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def call_pipeline(endpoint: str, payload: Optional[Dict] = None, method: str = "GET") -> Dict:
    """Call AIOps pipeline endpoint."""
    import urllib.request
    import urllib.error
    
    url = f"{PIPELINE_URL}{endpoint}"
    data = json.dumps(payload).encode() if payload else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}", "body": e.read().decode()}
    except Exception as e:
        return {"error": str(e)}

def get_baseline_alerts() -> List[Dict]:
    """Get alerts fired in baseline window (for false alarm calculation)."""
    # Call pipeline /alerts with since=now-5min
    import time
    since = int(time.time()) - BASELINE_WINDOW_SEC
    return call_pipeline(f"/alerts?since={since}").get("alerts", [])

def wait_for_health():
    """Wait for all services to be healthy."""
    print("Waiting for stack health...")
    # Simple check - call pipeline readyz
    import urllib.request
    for i in range(60):
        try:
            with urllib.request.urlopen(f"{PIPELINE_URL}/readyz", timeout=5):
                print("  Pipeline ready")
                return
        except:
            time.sleep(2)
    raise RuntimeError("Pipeline not ready after 120s")

def parse_probe_log(log_path: str, start_ts: int, end_ts: int) -> Dict:
    """Parse synthetic probe log for window, return pass_rate, avg_latency."""
    if not os.path.exists(log_path):
        return {"pass_rate": 1.0, "avg_latency_ms": 0, "total": 0}
    
    total = 0
    passed = 0
    latencies = []
    
    with open(log_path) as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) < 3:
                continue
            ts = int(parts[0])
            if start_ts <= ts <= end_ts:
                total += 1
                if parts[1] == "pass":
                    passed += 1
                    latencies.append(int(parts[2]))
    
    return {
        "pass_rate": passed / total if total > 0 else 1.0,
        "avg_latency_ms": sum(latencies) / len(latencies) if latencies else 0,
        "total": total,
        "passed": passed
    }

def run_experiment(exp: Dict) -> ExperimentResult:
    """Run a single chaos experiment."""
    name = exp["name"]
    fault_type = exp["ground_truth"]["fault_type"]
    target_service = exp["ground_truth"]["target_service"]
    expected_root = exp["ground_truth"]["expected_root_cause"]
    hypothesis = exp["hypothesis"]
    
    print(f"\n{'='*60}")
    print(f"EXPERIMENT: {name}")
    print(f"  Fault: {fault_type} on {target_service}")
    print(f"  Expected root cause: {expected_root}")
    print(f"{'='*60}")
    
    # Build inject command
    inject_cmd = build_inject_cmd(exp)
    if not inject_cmd:
        print(f"  SKIPPED: build_inject_cmd not implemented for {fault_type}")
        return ExperimentResult(
            name=name, fault_type=fault_type, target_service=target_service,
            expected_root_cause=expected_root, detected=False, mttd_seconds=None,
            rca_service=None, rca_confidence=None, rca_correct=False,
            false_alarm=False, hypothesis=hypothesis,
            inject_start="", inject_end="",
            pipeline_alerts=[], pipeline_clusters=[], pipeline_rca={},
            probe_stats={}
        )
    
    # Pre-inject: capture baseline alerts (last 5 min)
    baseline_alerts = get_baseline_alerts()
    print(f"  Baseline alerts in last 5min: {len(baseline_alerts)}")
    
    # Start inject
    inject_start_ts = int(time.time())
    inject_start_iso = datetime.fromtimestamp(inject_start_ts, tz=timezone.utc).isoformat()
    print(f"  Injecting fault at {inject_start_iso}...")
    proc = subprocess.Popen(inject_cmd)
    
    # Wait for inject duration (parse from blast_radius.duration)
    duration_str = exp["blast_radius"]["duration"]
    duration_sec = int(''.join(filter(str.isdigit, duration_str)))
    print(f"  Fault active for {duration_sec}s...")
    time.sleep(duration_sec)
    
    # Stop inject (send SIGTERM to pumba process)
    proc.terminate()
    proc.wait(timeout=10)
    inject_end_ts = int(time.time())
    inject_end_iso = datetime.fromtimestamp(inject_end_ts, tz=timezone.utc).isoformat()
    print(f"  Fault rolled back at {inject_end_iso}")
    
    # Wait a bit for pipeline to detect
    detection_wait = 30
    print(f"  Waiting {detection_wait}s for pipeline detection...")
    time.sleep(detection_wait)
    
    # Query pipeline
    print("  Querying pipeline...")
    alerts_resp = call_pipeline(f"/alerts?since={inject_start_ts}")
    pipeline_alerts = alerts_resp.get("alerts", [])
    
    rca_service = None
    rca_confidence = None
    if pipeline_alerts:
        correlate_resp = call_pipeline("/correlate", {"window": f"{inject_start_ts}-{inject_end_ts}"}, "POST")
        pipeline_clusters = correlate_resp.get("clusters", [])
        
        if pipeline_clusters:
            rca_resp = call_pipeline("/rca", {"cluster": pipeline_clusters[0]}, "POST")
            pipeline_rca = rca_resp.get("root_cause", {})
            rca_service = pipeline_rca.get("service")
            rca_confidence = pipeline_rca.get("confidence")
        else:
            pipeline_rca = {}
    else:
        pipeline_clusters = []
        pipeline_rca = {}
    
    # Parse probe log for this window
    probe_stats = parse_probe_log(PROBE_LOG, inject_start_ts, inject_end_ts)
    
    # Evaluate detection
    detected = len(pipeline_alerts) > 0
    mttd_seconds = None
    rca_correct = False
    false_alarm = len(baseline_alerts) > 0  # Simplified: any baseline alarm = false alarm
    
    if detected and pipeline_alerts:
        # MTTD = first alert timestamp - inject_start
        first_alert_ts = min(
            datetime.fromisoformat(a["ts"].replace("Z", "+00:00")).timestamp()
            for a in pipeline_alerts
        )
        mttd_seconds = round(first_alert_ts - inject_start_ts, 1)
    
    if detected and rca_service:
        rca_correct = (rca_service == expected_root)
    
    print(f"  Result: detected={detected}, mttd={mttd_seconds}s, rca={rca_service}, correct={rca_correct}")
    
    return ExperimentResult(
        name=name,
        fault_type=fault_type,
        target_service=target_service,
        expected_root_cause=expected_root,
        detected=detected,
        mttd_seconds=mttd_seconds,
        rca_service=rca_service,
        rca_confidence=rca_confidence,
        rca_correct=rca_correct,
        false_alarm=false_alarm,
        hypothesis=hypothesis,
        inject_start=inject_start_iso,
        inject_end=inject_end_iso,
        pipeline_alerts=pipeline_alerts,
        pipeline_clusters=pipeline_clusters,
        pipeline_rca=pipeline_rca,
        probe_stats=probe_stats
    )

# ─────────────────────────────────────────────
# TODO: IMPLEMENT THESE TWO FUNCTIONS
# ─────────────────────────────────────────────

def build_inject_cmd(exp: Dict) -> List[str]:
    """
    TODO: Dispatch by fault_type, return command list for subprocess.run.
    
    Fault types to handle (10 total):
    1. latency          -> pumba netem delay
    2. network_loss     -> pumba netem loss
    3. availability     -> pumba kill (pod kill)
    4. cpu_saturation   -> pumba stress cpu
    5. memory           -> pumba stress memory
    6. time_skew        -> pumba clock skew
    7. disk_fill        -> pumba stress disk
    8. network_partition-> pumba netem partition
    9. dns_latency      -> pumba netem delay (on dns-resolver) or toxiproxy
    10. cascade_retry   -> toxiproxy HTTP 500 toxic
    
    Use exp["ground_truth"]["inject_cmd_template"] as reference,
    but replace {{placeholders}} with actual values from exp.
    
    Target container name format: aiops-<service-name> (from docker-compose)
    """
    fault_type = exp["ground_truth"]["fault_type"]
    target = exp["ground_truth"]["target_service"]
    
    # Map service name to container name
    container_map = {
        "payment-svc": "aiops-payment-svc",
        "inventory-svc": "aiops-inventory-svc",
        "api-gateway": "aiops-api-gateway",
        "payments-db": "aiops-payments-db",
        "auth-svc": "aiops-auth-svc",
        "log-collector": "aiops-log-collector",
        "frontend": "aiops-frontend",
        "dns-resolver": "aiops-dns-resolver",
        "checkout-svc": "aiops-checkout-svc",
    }
    container = container_map.get(target, f"aiops-{target}")
    
    # Extract parameters from blast_radius
    duration_str = exp["blast_radius"]["duration"]
    duration_sec = int(''.join(filter(str.isdigit, duration_str)))
    
    # TODO: Implement dispatch for all 10 fault types
    if fault_type == "latency":
        delay_ms = 500  # from experiment 1
        return ["docker", "exec", "aiops-pumba", "pumba", "netem", 
                "--duration", f"{duration_sec}s", "--tc-image", "gaiadocker/iproute2",
                "delay", "--time", str(delay_ms), container]
    
    # TODO: Add other 9 fault types
    print(f"  WARNING: build_inject_cmd not implemented for {fault_type}")
    return []

def print_scoreboard(results: List[ExperimentResult]):
    """
    TODO: Print scoreboard in required format (§8.6).
    
    Format:
    ==== Chaos Run ====
    Total: 10
    Detected: <N>/10
    RCA correct: <N>/<detected>
    False alarms in baseline windows: <N>
    Precision: <float>
    Recall: <float>
    MTTD p50: <s>, p95: <s>
    
    Per-experiment:
    | # | name              | detected | mttd  | rca_service  | rca_correct |
    |---|-------------------|----------|-------|--------------|-------------|
    | 1 | payment_latency   | Y        | 28s   | payment-svc  | Y           |
    | 2 | ...               | ...      | ...   | ...          | ...         |
    
    Gaps identified:
    - <experiment id>: <symptom> → <suspected root cause in pipeline>
    """
    total = len(results)
    detected_count = sum(1 for r in results if r.detected)
    rca_correct_count = sum(1 for r in results if r.rca_correct)
    false_alarm_count = sum(1 for r in results if r.false_alarm)
    
    precision = rca_correct_count / detected_count if detected_count > 0 else 0.0
    recall = detected_count / total if total > 0 else 0.0
    
    mttds = [r.mttd_seconds for r in results if r.detected and r.mttd_seconds is not None]
    mttd_p50 = sorted(mttds)[len(mttds)//2] if mttds else 0
    mttd_p95 = sorted(mttds)[int(len(mttds)*0.95)] if mttds else 0
    
    print("\n==== Chaos Run ====")
    print(f"Total: {total}")
    print(f"Detected: {detected_count}/{total}")
    print(f"RCA correct: {rca_correct_count}/{detected_count}")
    print(f"False alarms in baseline windows: {false_alarm_count}")
    print(f"Precision: {precision:.2f}")
    print(f"Recall: {recall:.2f}")
    print(f"MTTD p50: {mttd_p50}s, p95: {mttd_p95}s")
    print()
    print("Per-experiment:")
    print("| # | name              | detected | mttd  | rca_service  | rca_correct |")
    print("|---|-------------------|----------|-------|--------------|-------------|")
    for i, r in enumerate(results, 1):
        detected_str = "Y" if r.detected else "N"
        mttd_str = f"{r.mttd_seconds:.0f}s" if r.mttd_seconds else "—"
        rca_str = r.rca_service or "—"
        correct_str = "Y" if r.rca_correct else ("N" if r.detected else "—")
        print(f"| {i:2d} | {r.name:<17} | {detected_str:^8} | {mttd_str:^5} | {rca_str:<12} | {correct_str:^11} |")
    
    print("\nGaps identified:")
    for i, r in enumerate(results, 1):
        if not r.detected:
            print(f"  - {r.name}: pipeline silent during fault → detector gap (threshold? metric missing?)")
        elif not r.rca_correct and r.detected:
            print(f"  - {r.name}: detected but RCA picked {r.rca_service} (expected {r.expected_root_cause}) → correlator/RCA gap")
    if false_alarm_count > 0:
        print(f"  - Baseline: {false_alarm_count} false alarm(s) in 5-min window → detector noise floor too low")

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    print("Starting W3-D2 Chaos Engineering Lab")
    
    # Wait for pipeline
    wait_for_health()
    
    # Load experiments
    experiments = load_experiments(EXPERIMENTS_FILE)
    print(f"Loaded {len(experiments)} experiments")
    
    # Run each experiment
    results = []
    for exp in experiments:
        result = run_experiment(exp)
        results.append(result)
        
        # Cooldown
        if exp != experiments[-1]:  # No cooldown after last
            print(f"\nCooldown {COOLDOWN_SEC}s...")
            time.sleep(COOLDOWN_SEC)
    
    # Save results
    with open(RESULTS_FILE, "w") as f:
        json.dump([asdict(r) for r in results], f, indent=2, default=str)
    print(f"\nResults saved to {RESULTS_FILE}")
    
    # Print scoreboard
    print_scoreboard(results)
    
    # Check acceptance
    detected_count = sum(1 for r in results if r.detected)
    rca_correct_count = sum(1 for r in results if r.rca_correct)
    false_alarm_count = sum(1 for r in results if r.false_alarm)
    
    print("\n==== Acceptance Check ====")
    print(f"Detected ≥ 7/10: {'PASS' if detected_count >= 7 else 'FAIL'} ({detected_count}/10)")
    print(f"RCA correct ≥ 5/7: {'PASS' if rca_correct_count >= 5 else 'FAIL'} ({rca_correct_count}/{max(detected_count, 1)})")
    print(f"False alarm ≤ 1: {'PASS' if false_alarm_count <= 1 else 'FAIL'} ({false_alarm_count})")

if __name__ == "__main__":
    main()