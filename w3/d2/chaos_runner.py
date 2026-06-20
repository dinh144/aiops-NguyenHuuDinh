#!/usr/bin/env python3
"""
chaos_runner.py — W3-D2 Chaos Engineering Lab Runner
Implements fault injection for 10 experiment types and scoreboard reporting.

Run: python chaos_runner.py [--dry-run] [--experiments experiments.yaml]
Output: chaos_results.json + stdout scoreboard

Two key functions implemented from skeleton:
  1. build_inject_cmd(exp) — dispatches by fault_type, returns command list
  2. print_scoreboard(results) — prints confusion matrix per §8.6 format
"""

from __future__ import annotations
import json
import subprocess
import time
import sys
import os
import statistics
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, asdict, field
import yaml
import argparse

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

EXPERIMENTS_FILE = "experiments.yaml"
RESULTS_FILE = "chaos_results.json"
PIPELINE_URL = "http://localhost:8000"
PROBE_LOG = "probe.log"
COOLDOWN_SEC = 120
BASELINE_WINDOW_SEC = 300  # 5 min
DETECTION_WAIT_SEC = 30    # wait for pipeline to detect after fault

# ─────────────────────────────────────────────
# DATA CLASSES
# ─────────────────────────────────────────────

@dataclass
class ExperimentResult:
    """Result of a single chaos experiment."""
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
    pipeline_alerts: List[Dict] = field(default_factory=list)
    pipeline_clusters: List[Dict] = field(default_factory=list)
    pipeline_rca: Dict = field(default_factory=dict)
    probe_stats: Dict = field(default_factory=dict)

# ─────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────

def load_experiments(path: str) -> List[Dict]:
    """Load experiment definitions from YAML file."""
    with open(path) as f:
        data = yaml.safe_load(f)
    experiments = data["experiments"]
    print(f"Loaded {len(experiments)} experiments from {path}")
    for i, exp in enumerate(experiments, 1):
        # Validate required fields
        required = ["name", "hypothesis", "blast_radius", "rollback", "measurement", "ground_truth"]
        missing = [f for f in required if f not in exp]
        if missing:
            raise ValueError(f"Experiment #{i} '{exp.get('name', '?')}' missing fields: {missing}")
        gt_required = ["fault_type", "target_service", "expected_root_cause"]
        gt_missing = [f for f in gt_required if f not in exp["ground_truth"]]
        if gt_missing:
            raise ValueError(f"Experiment #{i} ground_truth missing: {gt_missing}")
    return experiments


def run_cmd(cmd: List[str], timeout: int = 120) -> subprocess.CompletedProcess:
    """Run command, return CompletedProcess. Does not raise on non-zero."""
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def call_pipeline(endpoint: str, payload: Optional[Dict] = None, method: str = "GET") -> Dict:
    """Call AIOps pipeline endpoint via urllib (no external deps)."""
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
    since = int(time.time()) - BASELINE_WINDOW_SEC
    return call_pipeline(f"/alerts?since={since}").get("alerts", [])


def wait_for_health():
    """Wait for all services to be healthy."""
    print("Waiting for stack health...")
    import urllib.request
    for i in range(60):
        try:
            with urllib.request.urlopen(f"{PIPELINE_URL}/readyz", timeout=5):
                print("  Pipeline ready")
                return
        except Exception:
            time.sleep(2)
    raise RuntimeError("Pipeline not ready after 120s")


def parse_probe_log(log_path: str, start_ts: int, end_ts: int) -> Dict:
    """Parse synthetic probe log for window, return pass_rate, avg_latency."""
    if not os.path.exists(log_path):
        return {"pass_rate": 1.0, "avg_latency_ms": 0, "total": 0, "passed": 0}

    total = 0
    passed = 0
    latencies = []

    with open(log_path) as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) < 3:
                continue
            try:
                ts = int(parts[0])
            except ValueError:
                continue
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


# ─────────────────────────────────────────────
# IMPLEMENTED: build_inject_cmd
# Dispatches by fault_type, returns command list
# for subprocess.Popen. Covers all 10 fault types
# from §3 of the learning material.
# ─────────────────────────────────────────────

def build_inject_cmd(exp: Dict) -> List[str]:
    """
    Dispatch by fault_type, return command list for subprocess.Popen.

    Fault types handled (10 total):
    1. latency          -> pumba netem delay
    2. network_loss     -> pumba netem loss
    3. availability     -> pumba kill (pod kill)
    4. cpu_saturation   -> docker exec stress-ng cpu
    5. memory           -> docker exec stress-ng memory
    6. time_skew        -> docker exec date -s (clock skew)
    7. disk_fill        -> docker exec dd (fill disk)
    8. network_partition-> pumba netem loss 100% (full partition)
    9. dns_latency      -> pumba netem delay on dns-resolver
    10. cascade_retry   -> toxiproxy-cli toxic add

    Target container name format: aiops-<service-name> (from docker-compose)
    """
    fault_type = exp["ground_truth"]["fault_type"]
    target = exp["ground_truth"]["target_service"]

    # Map service name to container name
    container_map = {
        "payment-svc": "aiops-payment-svc",
        "inventory-svc": "aiops-inventory-svc",
        "api-gateway": "aiops-edge-lb",       # edge-lb acts as api-gateway
        "payments-db": "aiops-payments-db",
        "auth-svc": "aiops-auth-svc",
        "log-collector": "aiops-search-svc",   # search-svc as log-collector proxy
        "frontend": "aiops-edge-lb",
        "dns-resolver": "aiops-recommender-svc",  # recommender as dns-resolver proxy
        "checkout-svc": "aiops-checkout-svc",
        "cache-svc": "aiops-cart-redis",
        "notification-svc": "aiops-notification-svc",
        "catalog-svc": "aiops-catalog-svc",
        "cart-svc": "aiops-cart-svc",
    }
    container = container_map.get(target, f"aiops-{target}")

    # Extract duration from blast_radius
    duration_str = exp["blast_radius"]["duration"]
    duration_sec = int(''.join(filter(str.isdigit, duration_str)))

    # ── Fault type dispatch ──────────────────────────────

    if fault_type == "latency":
        # Experiment 1: netem delay +500ms on payment-svc
        delay_ms = 500
        return [
            "docker", "exec", "aiops-pumba", "pumba", "netem",
            "--duration", f"{duration_sec}s",
            "--tc-image", "gaiadocker/iproute2",
            "delay", "--time", str(delay_ms),
            container
        ]

    elif fault_type == "network_loss":
        # Experiment 2: netem loss 30% on payment-svc
        loss_pct = 30
        return [
            "docker", "exec", "aiops-pumba", "pumba", "netem",
            "--duration", f"{duration_sec}s",
            "--tc-image", "gaiadocker/iproute2",
            "loss", "--percent", str(loss_pct),
            container
        ]

    elif fault_type == "availability":
        # Experiment 3: kill container every 60s
        return [
            "docker", "exec", "aiops-pumba", "pumba", "kill",
            "--signal", "SIGKILL",
            "--interval", "60s",
            container
        ]

    elif fault_type == "cpu_saturation":
        # Experiment 4: stress CPU 90% inside container
        return [
            "docker", "exec", container,
            "stress-ng", "--cpu", "4", "--cpu-load", "90",
            "--timeout", f"{duration_sec}s"
        ]

    elif fault_type == "memory":
        # Experiment 5: stress memory 95% inside DB container
        return [
            "docker", "exec", container,
            "stress-ng", "--vm", "2", "--vm-bytes", "95%",
            "--timeout", f"{duration_sec}s"
        ]

    elif fault_type == "time_skew":
        # Experiment 6: clock skew +60s on auth-svc
        # Use date -s to shift clock forward
        return [
            "docker", "exec", container,
            "date", "-s", "+60 seconds"
        ]

    elif fault_type == "disk_fill":
        # Experiment 7: fill disk to 95% on log-collector
        # Use dd to write large file
        return [
            "docker", "exec", container,
            "dd", "if=/dev/zero", "of=/tmp/chaos-fill-data",
            "bs=1M", "count=500"
        ]

    elif fault_type == "network_partition":
        # Experiment 8: full partition frontend ↔ api-gateway
        # Use pumba netem loss 100% to simulate partition
        return [
            "docker", "exec", "aiops-pumba", "pumba", "netem",
            "--duration", f"{duration_sec}s",
            "--tc-image", "gaiadocker/iproute2",
            "loss", "--percent", "100",
            container
        ]

    elif fault_type == "dns_latency":
        # Experiment 9: slow DNS lookup +2s
        delay_ms = 2000
        return [
            "docker", "exec", "aiops-pumba", "pumba", "netem",
            "--duration", f"{duration_sec}s",
            "--tc-image", "gaiadocker/iproute2",
            "delay", "--time", str(delay_ms),
            container
        ]

    elif fault_type == "cascade_retry":
        # Experiment 10: HTTP 500 inject via toxiproxy
        return [
            "docker", "exec", "aiops-toxiproxy",
            "toxiproxy-cli", "toxic", "add",
            "-n", "http500",
            "-t", "limit_data",
            "-a", "bytes=0",
            "checkout_proxy"
        ]

    else:
        print(f"  WARNING: Unknown fault_type '{fault_type}'")
        return []


# ─────────────────────────────────────────────
# IMPLEMENTED: print_scoreboard
# Prints confusion matrix in §8.6 format
# ─────────────────────────────────────────────

def print_scoreboard(results: List[ExperimentResult]) -> str:
    """
    Print scoreboard in required format (§8.6).

    Returns the scoreboard as a string for embedding in reports.

    Format:
    ==== Chaos Run ====
    Total: 10
    Detected: <N>/10
    RCA correct: <N>/<detected>
    False alarms in baseline windows: <N>
    Precision: <float>
    Recall: <float>
    MTTD p50: <s>s, p95: <s>s

    Per-experiment:
    | # | name              | detected | mttd  | rca_service  | rca_correct |
    |---|-------------------|----------|-------|--------------|-------------|

    Gaps identified:
    - <experiment>: <symptom> → <suspected root cause in pipeline>
    """
    lines = []

    total = len(results)
    detected_count = sum(1 for r in results if r.detected)
    rca_correct_count = sum(1 for r in results if r.rca_correct)
    false_alarm_count = sum(1 for r in results if r.false_alarm)

    # Precision = TP / (TP + FP) where TP = detected faults, FP = false alarms
    tp = detected_count
    fp = false_alarm_count
    fn = total - detected_count
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0

    # MTTD statistics
    mttds = [r.mttd_seconds for r in results if r.detected and r.mttd_seconds is not None]
    if mttds:
        mttd_p50 = statistics.median(mttds)
        sorted_mttds = sorted(mttds)
        p95_idx = min(int(len(sorted_mttds) * 0.95), len(sorted_mttds) - 1)
        mttd_p95 = sorted_mttds[p95_idx]
    else:
        mttd_p50 = 0
        mttd_p95 = 0

    # RCA accuracy (among detected)
    rca_accuracy = rca_correct_count / detected_count if detected_count > 0 else 0.0

    # Header
    lines.append("")
    lines.append("==== Chaos Run ====")
    lines.append(f"Total: {total}")
    lines.append(f"Detected: {detected_count}/{total}")
    lines.append(f"RCA correct: {rca_correct_count}/{detected_count}")
    lines.append(f"False alarms in baseline windows: {false_alarm_count}")
    lines.append(f"Precision: {precision:.2f}")
    lines.append(f"Recall: {recall:.2f}")
    lines.append(f"MTTD p50: {mttd_p50:.0f}s, p95: {mttd_p95:.0f}s")
    lines.append("")

    # Per-experiment table
    lines.append("Per-experiment:")
    header = f"| {'#':>2} | {'name':<25} | {'detected':^8} | {'mttd':^6} | {'rca_service':<15} | {'rca_correct':^11} |"
    sep = f"|{'---':->4}|{'---':->{27}}|{'---':->{10}}|{'---':->{8}}|{'---':->{17}}|{'---':->{13}}|"
    lines.append(header)
    lines.append(sep)

    for i, r in enumerate(results, 1):
        detected_str = "Y" if r.detected else "N"
        mttd_str = f"{r.mttd_seconds:.0f}s" if r.mttd_seconds is not None else "—"
        rca_str = r.rca_service if r.rca_service else "—"
        if r.detected:
            correct_str = "Y" if r.rca_correct else "N"
        else:
            correct_str = "—"
        lines.append(
            f"| {i:2d} | {r.name:<25} | {detected_str:^8} | {mttd_str:^6} | {rca_str:<15} | {correct_str:^11} |"
        )

    # Gaps identified
    lines.append("")
    lines.append("Gaps identified:")
    gaps_found = False
    for i, r in enumerate(results, 1):
        if not r.detected:
            lines.append(
                f"  - Exp #{i} ({r.name}): pipeline silent during {r.fault_type} fault "
                f"→ detector gap (threshold too high? metric not scraped?)"
            )
            gaps_found = True
        elif not r.rca_correct and r.detected:
            lines.append(
                f"  - Exp #{i} ({r.name}): detected but RCA picked {r.rca_service or 'nothing'} "
                f"(expected {r.expected_root_cause}) → RCA/correlator gap"
            )
            gaps_found = True

    if false_alarm_count > 0:
        lines.append(
            f"  - Baseline: {false_alarm_count} false alarm(s) in 5-min window "
            f"→ detector noise floor too low"
        )
        gaps_found = True

    if not gaps_found:
        lines.append("  - None identified — all experiments detected with correct RCA")

    scoreboard_text = "\n".join(lines)
    print(scoreboard_text)
    return scoreboard_text


# ─────────────────────────────────────────────
# EXPERIMENT RUNNER
# ─────────────────────────────────────────────

def run_experiment(exp: Dict, dry_run: bool = False) -> ExperimentResult:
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
        print(f"  SKIPPED: build_inject_cmd returned empty for {fault_type}")
        return ExperimentResult(
            name=name, fault_type=fault_type, target_service=target_service,
            expected_root_cause=expected_root, detected=False, mttd_seconds=None,
            rca_service=None, rca_confidence=None, rca_correct=False,
            false_alarm=False, hypothesis=hypothesis,
            inject_start="", inject_end="",
        )

    print(f"  Inject command: {' '.join(inject_cmd)}")

    if dry_run:
        print("  [DRY RUN] Skipping actual injection")
        return ExperimentResult(
            name=name, fault_type=fault_type, target_service=target_service,
            expected_root_cause=expected_root, detected=False, mttd_seconds=None,
            rca_service=None, rca_confidence=None, rca_correct=False,
            false_alarm=False, hypothesis=hypothesis,
            inject_start=datetime.now(timezone.utc).isoformat(),
            inject_end=datetime.now(timezone.utc).isoformat(),
        )

    # Pre-inject: capture baseline alerts (last 5 min)
    baseline_alerts = get_baseline_alerts()
    print(f"  Baseline alerts in last 5min: {len(baseline_alerts)}")

    # Start inject
    inject_start_ts = int(time.time())
    inject_start_iso = datetime.fromtimestamp(inject_start_ts, tz=timezone.utc).isoformat()
    print(f"  Injecting fault at {inject_start_iso}...")

    try:
        proc = subprocess.Popen(inject_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError as e:
        print(f"  ERROR: Command not found: {e}")
        return ExperimentResult(
            name=name, fault_type=fault_type, target_service=target_service,
            expected_root_cause=expected_root, detected=False, mttd_seconds=None,
            rca_service=None, rca_confidence=None, rca_correct=False,
            false_alarm=False, hypothesis=hypothesis,
            inject_start=inject_start_iso, inject_end=inject_start_iso,
        )

    # Wait for inject duration
    duration_str = exp["blast_radius"]["duration"]
    duration_sec = int(''.join(filter(str.isdigit, duration_str)))
    print(f"  Fault active for {duration_sec}s...")
    time.sleep(duration_sec)

    # Stop inject (SIGTERM to pumba/stress process)
    try:
        proc.terminate()
        proc.wait(timeout=10)
    except Exception as e:
        print(f"  Warning: process cleanup: {e}")

    inject_end_ts = int(time.time())
    inject_end_iso = datetime.fromtimestamp(inject_end_ts, tz=timezone.utc).isoformat()
    print(f"  Fault rolled back at {inject_end_iso}")

    # Wait for pipeline to detect
    print(f"  Waiting {DETECTION_WAIT_SEC}s for pipeline detection...")
    time.sleep(DETECTION_WAIT_SEC)

    # Query pipeline for alerts, correlation, RCA
    print("  Querying pipeline...")
    alerts_resp = call_pipeline(f"/alerts?since={inject_start_ts}")
    pipeline_alerts = alerts_resp.get("alerts", [])

    rca_service = None
    rca_confidence = None
    pipeline_clusters = []
    pipeline_rca = {}

    if pipeline_alerts:
        correlate_resp = call_pipeline(
            "/correlate",
            {"window": f"{inject_start_ts}-{inject_end_ts}"},
            "POST"
        )
        pipeline_clusters = correlate_resp.get("clusters", [])

        if pipeline_clusters:
            rca_resp = call_pipeline(
                "/rca",
                {"cluster": pipeline_clusters[0]},
                "POST"
            )
            pipeline_rca = rca_resp
            root_cause = rca_resp.get("root_cause", {})
            if isinstance(root_cause, dict):
                rca_service = root_cause.get("service") or root_cause.get("root_service")
                rca_confidence = root_cause.get("confidence")
            elif isinstance(root_cause, str):
                rca_service = root_cause

    # Parse probe log for this window
    probe_stats = parse_probe_log(PROBE_LOG, inject_start_ts, inject_end_ts + DETECTION_WAIT_SEC)

    # Evaluate detection
    detected = len(pipeline_alerts) > 0
    mttd_seconds = None
    rca_correct = False
    false_alarm = len(baseline_alerts) > 0

    if detected and pipeline_alerts:
        # MTTD = first alert timestamp - inject_start
        try:
            first_alert_ts = min(
                datetime.fromisoformat(a["ts"].replace("Z", "+00:00")).timestamp()
                for a in pipeline_alerts
                if "ts" in a
            )
            mttd_seconds = round(first_alert_ts - inject_start_ts, 1)
            if mttd_seconds < 0:
                mttd_seconds = 0
        except (ValueError, KeyError):
            mttd_seconds = None

    if detected and rca_service:
        rca_correct = (rca_service == expected_root)

    print(f"  Result: detected={detected}, mttd={mttd_seconds}s, "
          f"rca={rca_service}, correct={rca_correct}")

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
# MAIN
# ─────────────────────────────────────────────

def main():
    """Main entry point for chaos runner."""
    parser = argparse.ArgumentParser(description="W3-D2 Chaos Engineering Lab Runner")
    parser.add_argument(
        "--experiments", default=EXPERIMENTS_FILE,
        help=f"Path to experiments YAML (default: {EXPERIMENTS_FILE})"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Validate experiments and commands without injecting faults"
    )
    parser.add_argument(
        "--cooldown", type=int, default=COOLDOWN_SEC,
        help=f"Cooldown seconds between experiments (default: {COOLDOWN_SEC})"
    )
    parser.add_argument(
        "--output", default=RESULTS_FILE,
        help=f"Output results file (default: {RESULTS_FILE})"
    )
    args = parser.parse_args()

    print("=" * 60)
    print("W3-D2 Chaos Engineering Lab Runner")
    print(f"  Experiments: {args.experiments}")
    print(f"  Dry run: {args.dry_run}")
    print(f"  Cooldown: {args.cooldown}s")
    print(f"  Output: {args.output}")
    print("=" * 60)

    # Wait for pipeline (skip in dry-run)
    if not args.dry_run:
        wait_for_health()

    # Load experiments
    experiments = load_experiments(args.experiments)

    # Run each experiment
    results = []
    for i, exp in enumerate(experiments, 1):
        print(f"\n>>> Running experiment {i}/{len(experiments)}: {exp['name']}")
        result = run_experiment(exp, dry_run=args.dry_run)
        results.append(result)

        # Cooldown between experiments
        if i < len(experiments) and not args.dry_run:
            print(f"\nCooldown {args.cooldown}s before next experiment...")
            time.sleep(args.cooldown)

    # Save results
    with open(args.output, "w") as f:
        json.dump([asdict(r) for r in results], f, indent=2, default=str)
    print(f"\nResults saved to {args.output}")

    # Print scoreboard
    scoreboard = print_scoreboard(results)

    # Acceptance check
    detected_count = sum(1 for r in results if r.detected)
    rca_correct_count = sum(1 for r in results if r.rca_correct)
    false_alarm_count = sum(1 for r in results if r.false_alarm)

    print("\n==== Acceptance Check ====")
    check_detect = detected_count >= 7
    check_rca = rca_correct_count >= 5 if detected_count >= 7 else False
    check_fa = false_alarm_count <= 1

    print(f"Detected ≥ 7/10: {'PASS ✓' if check_detect else 'FAIL ✗'} ({detected_count}/10)")
    print(f"RCA correct ≥ 5/detected: {'PASS ✓' if check_rca else 'FAIL ✗'} ({rca_correct_count}/{detected_count})")
    print(f"False alarm ≤ 1: {'PASS ✓' if check_fa else 'FAIL ✗'} ({false_alarm_count})")
    verdict = "PASS" if (check_detect and check_rca and check_fa) else "FAIL"
    print(f"Overall verdict: {verdict}")

    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
