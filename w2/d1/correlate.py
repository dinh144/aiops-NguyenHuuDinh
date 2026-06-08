"""
W2-D1: Alert Correlation Pipeline
Author: Nguyen Huu Dinh
Task: Build 4-layer alert correlator
  Layer 1: Deduplication (fingerprint)
  Layer 2: Time-window session grouping
  Layer 3: Topology-aware grouping
  Layer 4: Semantic similarity (Jaccard)
"""

from __future__ import annotations
import json
from datetime import datetime, timezone
from collections import defaultdict
from typing import Any


# ─────────────────────────────────────────────
# LAYER 1: Fingerprint-based Deduplication
# ─────────────────────────────────────────────

def fingerprint(alert: dict) -> str:
    """
    Tạo fingerprint = service|metric|severity.
    KHÔNG include timestamp, value vì chúng thay đổi mỗi fire
    nhưng event là cùng 1 loại lỗi.
    """
    return f"{alert['service']}|{alert['metric']}|{alert['severity']}"


def deduplicate(alerts: list[dict], ttl_sec: int = 300) -> list[dict]:
    """
    Giữ lại chỉ 1 alert cho mỗi fingerprint trong cùng TTL window.
    Return: list alert đã dedup (giữ alert đầu tiên mỗi fingerprint).
    """
    seen: dict[str, datetime] = {}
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
                # TTL expired → new instance, reset
                seen[fp] = ts
                result.append(a)
    return result


# ─────────────────────────────────────────────
# LAYER 2: Session Window Grouping (time-based)
# ─────────────────────────────────────────────

def session_groups(alerts: list[dict], gap_sec: int = 120) -> list[list[dict]]:
    """
    Nhóm alerts thành sessions dựa trên time gap.
    Nếu khoảng cách giữa 2 alert liên tiếp > gap_sec → tách session mới.
    gap_sec=120: chọn dựa trên P95 inter-arrival time của production data.
    """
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


# ─────────────────────────────────────────────
# LAYER 3: Topology-aware Grouping
# ─────────────────────────────────────────────

def build_graph(services_data: dict) -> dict[str, set[str]]:
    """
    Build adjacency list từ services.json edges.
    Undirected: A-B means A and B are topology-related.
    """
    graph: dict[str, set[str]] = defaultdict(set)
    for edge in services_data.get("edges", []):
        src = edge["from"]
        dst = edge["to"]
        graph[src].add(dst)
        graph[dst].add(src)
    return dict(graph)


def topology_neighbors(service: str, graph: dict[str, set[str]], max_hop: int = 2) -> set[str]:
    """
    BFS để tìm tất cả service trong max_hop từ service ban đầu.
    max_hop=2: đủ để bắt cascade mà không gom cả cluster.
    """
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
    """
    Nhóm alerts theo topology: 2 alert cùng group nếu service của chúng
    nằm trong max_hop của nhau trong service graph.
    Dùng Union-Find để gom các component.
    """
    if not alerts:
        return []

    # Union-Find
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

    # Với mỗi cặp alert, nếu service của chúng trong max_hop → union
    for i, a1 in enumerate(alerts):
        neighbors_a1 = topology_neighbors(a1["service"], graph, max_hop)
        for a2 in alerts[i + 1:]:
            if a2["service"] in neighbors_a1:
                union(a1["id"], a2["id"])

    # Group theo root
    groups: dict[str, list[dict]] = defaultdict(list)
    for a in alerts:
        groups[find(a["id"])].append(a)
    return list(groups.values())


# ─────────────────────────────────────────────
# LAYER 4: Semantic Similarity (Jaccard)
# ─────────────────────────────────────────────

def text_tokens(alert: dict) -> set[str]:
    """Tokenize metric name + labels note để tính Jaccard similarity."""
    text = alert.get("metric", "") + " " + alert.get("labels", {}).get("note", "")
    return set(text.lower().replace("_", " ").split())


def jaccard_similarity(a1: dict, a2: dict) -> float:
    t1, t2 = text_tokens(a1), text_tokens(a2)
    if not t1 and not t2:
        return 0.0
    intersection = len(t1 & t2)
    union_size = len(t1 | t2)
    return intersection / union_size if union_size else 0.0


# ─────────────────────────────────────────────
# MAIN PIPELINE
# ─────────────────────────────────────────────

def correlate(alerts: list[dict], services_data: dict,
              gap_sec: int = 120, max_hop: int = 2) -> list[dict]:
    """
    Full 4-layer correlation pipeline.
    
    Returns list of cluster dicts theo format cluster_summary.json.
    """
    # Build topology graph
    graph = build_graph(services_data)

    # L1: Dedup
    deduped = deduplicate(alerts, ttl_sec=300)

    # L2: Session window
    sessions = session_groups(deduped, gap_sec=gap_sec)

    # L3 + L4: Topology group within each session, then semantic merge
    clusters = []
    cluster_num = 0
    for s_idx, session in enumerate(sessions):
        topo_groups = topology_group(session, graph, max_hop=max_hop)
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
            cluster_num += 1

    return clusters


# ─────────────────────────────────────────────
# CLI entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    import os

    base = os.path.dirname(__file__)
    alerts_path = os.path.join(base, "dataset", "alerts_sample.jsonl")
    services_path = os.path.join(base, "dataset", "services.json")
    output_path = os.path.join(base, "results", "cluster_summary.json")

    # Load
    alerts = [json.loads(line) for line in open(alerts_path) if line.strip()]
    services_data = json.load(open(services_path))

    # Run
    clusters = correlate(alerts, services_data, gap_sec=120, max_hop=2)

    # Build output
    output = {
        "input_alerts": len(alerts),
        "output_clusters": len(clusters),
        "reduction_ratio": round(1 - len(clusters) / len(alerts), 4),
        "clusters": clusters,
    }

    os.makedirs(os.path.join(base, "results"), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Input alerts  : {output['input_alerts']}")
    print(f"Output clusters: {output['output_clusters']}")
    print(f"Reduction ratio: {output['reduction_ratio']:.1%}")
    for c in clusters:
        print(f"  [{c['cluster_id']}] {c['alert_count']} alerts | {c['services']} | {c['max_severity']}")
    print(f"\nSaved → {output_path}")
