#!/usr/bin/env python3
"""
W2-D2: RCA Pipeline — Graph Traversal + Temporal Causality + Incident Retrieval + kNN Classifier
Author: Nguyen Huu Dinh
Usage: python correlate.py
Output: results/rca_output.json
"""

from __future__ import annotations
import json
import os
from collections import defaultdict
from datetime import datetime
from typing import Any
import numpy as np
import networkx as nx


# ─────────────────────────────────────────────
# LOAD DATA
# ─────────────────────────────────────────────

def load_datasets(base_dir: str):
    """Load all datasets and enrich clusters with full alert objects."""
    with open(os.path.join(base_dir, 'dataset', 'cluster_summary.json')) as f:
        cluster_data = json.load(f)
    with open(os.path.join(base_dir, 'dataset', 'services.json')) as f:
        services_data = json.load(f)
    with open(os.path.join(base_dir, 'dataset', 'incidents_history.json')) as f:
        incidents_data = json.load(f)
    alerts = []
    with open(os.path.join(base_dir, 'dataset', 'alerts_sample.jsonl')) as f:
        for line in f:
            if line.strip():
                alerts.append(json.loads(line))

    # Enrich clusters with full alert objects
    alert_by_id = {a['id']: a for a in alerts}
    for cluster in cluster_data['clusters']:
        cluster['alerts'] = [alert_by_id[aid] for aid in cluster['alert_ids'] if aid in alert_by_id]

    return cluster_data['clusters'], services_data, incidents_data['incidents'], alerts


# ─────────────────────────────────────────────
# GRAPH BUILDING
# ─────────────────────────────────────────────

def build_graph(services_data: dict) -> nx.DiGraph:
    """Build directed service graph from services.json edges."""
    G = nx.DiGraph()
    for svc in services_data['services']:
        G.add_node(svc['name'], **svc)
    for edge in services_data['edges']:
        G.add_edge(edge['from'], edge['to'])
    return G


# ─────────────────────────────────────────────
# L1: GRAPH TRAVERSAL SCORING
# ─────────────────────────────────────────────

def graph_traversal_score(cluster: dict, G: nx.DiGraph, G_rev: nx.DiGraph, pagerank: dict) -> list:
    """
    Score candidate root causes using graph traversal:
    - Upstream depth: how far upstream from alerting services (smaller = more root)
    - Overlap: how many alerting services can reach this candidate
    - PageRank: upstream centrality from reverse graph
    - Alert severity weight: crit > warn
    """
    alert_services = set(cluster['services'])
    alert_severities = {a['service']: a['severity'] for a in cluster['alerts']}
    sev_weight = {'crit': 2.0, 'warn': 1.0}
    candidates = {}

    for svc in alert_services:
        if svc not in G:
            continue
        weight = sev_weight.get(alert_severities.get(svc, 'warn'), 1.0)
        try:
            # Upstream nodes (reverse graph = downstream in original)
            upstream = nx.single_source_shortest_path_length(G_rev, svc, cutoff=3)
            for candidate, dist in upstream.items():
                if candidate not in candidates:
                    candidates[candidate] = {'overlap': 0, 'min_depth': 999, 'weighted_overlap': 0.0}
                candidates[candidate]['overlap'] += 1
                candidates[candidate]['weighted_overlap'] += weight
                candidates[candidate]['min_depth'] = min(candidates[candidate]['min_depth'], dist)
        except nx.NetworkXNoPath:
            pass

    # Score: overlap * pagerank / (depth + 1)
    scores = {}
    for candidate, meta in candidates.items():
        pr = pagerank.get(candidate, 0.0)
        depth = meta['min_depth']
        overlap = meta['overlap']
        w_overlap = meta['weighted_overlap']
        score = (w_overlap * pr) / (depth + 1)
        scores[candidate] = {
            'score': round(score, 4),
            'pagerank': round(pr, 4),
            'depth': depth,
            'overlap': overlap,
            'weighted_overlap': round(w_overlap, 2)
        }

    ranked = sorted(scores.items(), key=lambda x: -x[1]['score'])
    return ranked[:5]


# ─────────────────────────────────────────────
# L2: TEMPORAL CAUSALITY — Cross-correlation lag
# ─────────────────────────────────────────────

def parse_ts(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace('Z', '+00:00'))


def temporal_causality_score(cluster: dict, alerts: list, G: nx.DiGraph) -> list:
    """
    Score candidates using cross-correlation lag on alert timestamps.
    Service with consistently negative lag (leads others) is more likely root cause.
    """
    alert_services = set(cluster['services'])
    svc_times = defaultdict(list)
    for a in cluster['alerts']:
        svc_times[a['service']].append(parse_ts(a['ts']).timestamp())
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


# ─────────────────────────────────────────────
# L3: INCIDENT RETRIEVAL — Keyword similarity
# ─────────────────────────────────────────────

def jaccard_similarity(set_a: set, set_b: set) -> float:
    if not set_a and not set_b:
        return 0.0
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a & set_b)
    union = len(set_a | set_b)
    return inter / union


def incident_similarity(cluster: dict, incident: dict) -> float:
    """Compute similarity between cluster and historical incident."""
    cluster_services = set(cluster['services'])
    incident_services = set(incident['services_involved'])
    svc_sim = jaccard_similarity(cluster_services, incident_services)

    cluster_text = ' '.join([a['metric'] for a in cluster['alerts']] + list(cluster_services)).lower()
    incident_text = (incident['summary'] + ' ' + incident['root_cause_class']).lower()
    cluster_words = set(cluster_text.split())
    incident_words = set(incident_text.split())
    kw_sim = jaccard_similarity(cluster_words, incident_words)

    cluster_sev = cluster['max_severity']
    sev_match = 1.0 if cluster_sev == incident['severity'] else 0.0

    # Weights: services 0.6, keywords 0.3, severity 0.1
    total_sim = 0.6 * svc_sim + 0.3 * kw_sim + 0.1 * sev_match
    return total_sim


# ─────────────────────────────────────────────
# L4: kNN CLASSIFIER
# ─────────────────────────────────────────────

def classify_root_cause(cluster: dict, graph_top: list, temp_top: list, top_incidents: list) -> dict:
    """
    Combine graph + temporal + incident retrieval for final prediction.
    Prefer incident retrieval if confident (sim >= 0.3), else graph-based.
    """
    graph_candidate = graph_top[0][0] if graph_top else None
    graph_score = graph_top[0][1]['score'] if graph_top else 0
    temp_candidate = temp_top[0][0] if temp_top else None
    temp_score = temp_top[0][1] if temp_top else 0

    inc_candidate = None
    inc_class = None
    inc_actions = None
    inc_confidence = 0.0

    if top_incidents:
        best_inc, best_sim = top_incidents[0]
        if best_sim >= 0.1:
            inc_candidate = best_inc['root_cause_service']
            inc_class = best_inc['root_cause_class']
            inc_actions = [a.strip() for a in best_inc['remediation'].split('.') if a.strip()]
            inc_confidence = best_sim

    # Decision logic: prefer incident retrieval if confident, else graph
    if inc_candidate and inc_confidence >= 0.3:
        root_cause = inc_candidate
        root_class = inc_class
        actions = inc_actions
        confidence = round(0.7 * inc_confidence + 0.3 * graph_score, 3)
        method = 'graph+retrieval'
        similar_ids = [i[0]['id'] for i in top_incidents[:2]]
    else:
        root_cause = graph_candidate
        class_map = {
            'payment-svc': 'connection_pool_exhaustion',
            'payments-db': 'lock_contention',
            'checkout-svc': 'downstream_cascade',
            'edge-lb': 'config_push',
            'catalog-svc': 'bad_deploy',
            'catalog-db': 'slow_query',
            'recommender-svc': 'batch_overlap',
            'cart-redis': 'eviction',
            'notification-svc': 'queue_backup',
        }
        root_class = class_map.get(root_cause, 'unknown')
        actions = ['Investigate ' + root_cause, 'Check recent deploy']
        confidence = round(graph_score, 3)
        method = 'graph-only'
        similar_ids = [i[0]['id'] for i in top_incidents[:2]]

    return {
        'cluster_id': cluster['cluster_id'],
        'graph_top3': [[svc, meta['score']] for svc, meta in graph_top[:3]],
        'temporal_top3': [[svc, score] for svc, score in temp_top[:3]],
        'root_cause': root_cause,
        'class': root_class,
        'confidence': confidence,
        'actions': actions,
        'reasoning': f'Graph top: {graph_candidate} ({graph_score:.3f}), Temporal top: {temp_candidate} ({temp_score:.3f}), Retrieval: {inc_candidate} ({inc_confidence:.3f}) -> {method}',
        'similar_incidents': similar_ids,
        'method': method
    }


# ─────────────────────────────────────────────
# MAIN PIPELINE
# ─────────────────────────────────────────────

def correlate(clusters: list, services_data: dict, incidents: list, alerts: list) -> dict:
    """Full 4-layer RCA pipeline."""
    G = build_graph(services_data)
    G_rev = G.reverse()
    pagerank = nx.pagerank(G_rev, alpha=0.85)

    all_results = []
    for cluster in clusters:
        g_top = graph_traversal_score(cluster, G, G_rev, pagerank)
        t_top = temporal_causality_score(cluster, alerts, G)

        # Score incidents for this cluster
        scored = [(inc, incident_similarity(cluster, inc)) for inc in incidents]
        scored.sort(key=lambda x: -x[1])

        res = classify_root_cause(cluster, g_top, t_top, scored)
        all_results.append(res)

    return {
        'clusters_analyzed': len(all_results),
        'results': all_results
    }


# ─────────────────────────────────────────────
# CLI ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == '__main__':
    base = os.path.dirname(__file__)
    clusters, services_data, incidents, alerts = load_datasets(base)

    # Run pipeline
    output = correlate(clusters, services_data, incidents, alerts)

    # Save
    os.makedirs(os.path.join(base, 'results'), exist_ok=True)
    output_path = os.path.join(base, 'results', 'rca_output.json')
    with open(output_path, 'w') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f'Input clusters : {output["clusters_analyzed"]}')
    for c in output['results']:
        print(f'  [{c["cluster_id"]}] root={c["root_cause"]} class={c["class"]} confidence={c["confidence"]} method={c["method"]}')
        print(f'    Graph top3: {c["graph_top3"]}')
        print(f'    Temporal top3: {c["temporal_top3"]}')
        print(f'    Similar incidents: {c["similar_incidents"]}')
    print(f'\nSaved → {output_path}')