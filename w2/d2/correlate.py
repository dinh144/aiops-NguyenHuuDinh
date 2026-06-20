#!/usr/bin/env python3
"""
W2-D2: RCA Pipeline — Graph Traversal + Temporal Causality + Incident Retrieval
+ kNN Classifier + Bonus (Decision Tree, TF-IDF, LLM-ready)

Author: Nguyen Huu Dinh
Usage:  python correlate.py
Output: results/rca_output.json

Pipeline layers:
  L1: Graph traversal scoring (reverse PageRank + out-degree)
  L2: Temporal causality scoring (first-alert-wins + cross-lag)
  L3: Incident retrieval — keyword similarity (Jaccard)
  L3b: Incident retrieval — TF-IDF + cosine similarity  (Bonus 2)
  L4: kNN classifier from top-1 similar incident
  L4b: Decision Tree classifier on 30 incidents   (Bonus 1)
  L5: LLM enrichment stub (Bonus 3 — Groq/OpenAI ready)
"""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from datetime import datetime
from typing import Any

import networkx as nx
import numpy as np

# ──────────────────────────────────────────────────────────────────
# LOAD DATA
# ──────────────────────────────────────────────────────────────────

def load_datasets(base_dir: str):
    """Load all datasets and enrich clusters with full alert objects."""
    with open(os.path.join(base_dir, "dataset", "cluster_summary.json")) as f:
        cluster_data = json.load(f)
    with open(os.path.join(base_dir, "dataset", "services.json")) as f:
        services_data = json.load(f)
    with open(os.path.join(base_dir, "dataset", "incidents_history.json")) as f:
        incidents_data = json.load(f)

    alerts: list[dict] = []
    with open(os.path.join(base_dir, "dataset", "alerts_sample.jsonl")) as f:
        for line in f:
            if line.strip():
                alerts.append(json.loads(line))

    # Enrich clusters with full alert objects
    alert_by_id = {a["id"]: a for a in alerts}
    for cluster in cluster_data["clusters"]:
        cluster["alerts"] = [
            alert_by_id[aid] for aid in cluster["alert_ids"] if aid in alert_by_id
        ]

    return cluster_data["clusters"], services_data, incidents_data["incidents"], alerts


# ──────────────────────────────────────────────────────────────────
# GRAPH BUILDING
# ──────────────────────────────────────────────────────────────────

def build_graph(services_data: dict) -> nx.DiGraph:
    """Build directed service graph from services.json edges.

    Convention: edge A → B means "A calls B".
    When B breaks, A also breaks → fault propagates *against* edge direction.
    """
    G = nx.DiGraph()
    for svc in services_data["services"]:
        G.add_node(svc["name"], **svc)
    for store in services_data.get("stores", []):
        G.add_node(store["name"], **store)
    for edge in services_data["edges"]:
        G.add_edge(edge["from"], edge["to"], type=edge.get("type", "http"))
    return G


# ──────────────────────────────────────────────────────────────────
# L1: GRAPH TRAVERSAL SCORING
# ──────────────────────────────────────────────────────────────────

def graph_traversal_score(
    cluster: dict,
    G: nx.DiGraph,
) -> list[tuple[str, float]]:
    """Score candidate root causes using graph structure.

    Key insight from §2.2:
      Edge A → B means "A calls B". When B breaks, A breaks too.
      Fault propagates AGAINST edge direction.
      The "deepest" service (doesn't call anyone in the alerting set)
      is the most likely culprit.

    Algorithm:
    1. Extract subgraph of alerting services only.
    2. In the subgraph, out_degree=0 means "terminal / deepest" = culprit.
    3. PageRank on the *original* subgraph ranks "who is called by many"
       = service that many others depend on = likely root cause.
    4. Combine: low out_degree + high in_degree = strong candidate.

    Returns sorted list of (service, score).
    """
    alert_services = set(cluster["services"])

    # Subgraph: only services that are alerting AND in the graph
    sub_nodes = [s for s in alert_services if s in G]
    if not sub_nodes:
        return []

    subgraph = G.subgraph(sub_nodes).copy()

    # PageRank on ORIGINAL subgraph: edge A→B means "A calls B",
    # so PageRank naturally gives high score to nodes with many in-edges
    # = nodes that are called/depended upon by many = likely root.
    if len(subgraph) < 2:
        pr_scores = {n: 1.0 for n in subgraph}
    else:
        pr_scores = nx.pagerank(subgraph, alpha=0.85)

    # Degree analysis in subgraph
    out_deg = dict(subgraph.out_degree())
    in_deg = dict(subgraph.in_degree())
    max_out = max(out_deg.values()) if out_deg else 1

    scores = {}
    for svc in sub_nodes:
        pr = pr_scores.get(svc, 0)
        od = out_deg.get(svc, 0)
        ind = in_deg.get(svc, 0)

        # Terminal bonus: out_degree=0 in subgraph → service at the "deepest"
        # position, doesn't call any other alerting service → strong root candidate
        if od == 0:
            terminal_boost = 1.5
        else:
            # Penalize services that call many others (they are callers/victims)
            terminal_boost = 1.0 - 0.5 * (od / max(max_out, 1))

        # In-degree bonus: being called by many alerting services
        in_boost = 1.0 + 0.3 * ind

        scores[svc] = round(pr * terminal_boost * in_boost, 4)

    ranked = sorted(scores.items(), key=lambda x: -x[1])
    return ranked


def compute_graph_metrics(G: nx.DiGraph, cluster_services: list[str]) -> dict:
    """Compute additional graph metrics for analysis.

    Returns betweenness centrality and community detection results.
    """
    sub_nodes = [s for s in cluster_services if s in G]
    subgraph = G.subgraph(sub_nodes).copy()

    # Betweenness centrality — find chokepoints
    betweenness = nx.betweenness_centrality(subgraph)

    # Community detection on undirected version
    undirected = subgraph.to_undirected()
    try:
        communities = list(nx.community.louvain_communities(undirected, seed=42))
    except Exception:
        communities = [set(sub_nodes)]

    return {
        "betweenness": {k: round(v, 4) for k, v in betweenness.items()},
        "communities": [sorted(c) for c in communities],
    }


# ──────────────────────────────────────────────────────────────────
# L2: TEMPORAL CAUSALITY — first-alert-wins + cross-lag
# ──────────────────────────────────────────────────────────────────

def parse_ts(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00"))


def temporal_causality_score(
    cluster: dict,
) -> list[tuple[str, float]]:
    """Score candidates using alert timestamps.

    Two signals:
    1. *First alert time*: service whose earliest alert came first is
       more likely the root cause.
    2. *Cross-correlation lag*: service that consistently leads others.

    Returns sorted list of (service, score) in [0, 1].
    """
    svc_first_ts: dict[str, float] = {}
    svc_times: dict[str, list[float]] = defaultdict(list)

    for a in cluster["alerts"]:
        ts = parse_ts(a["ts"]).timestamp()
        svc_times[a["service"]].append(ts)
        if a["service"] not in svc_first_ts or ts < svc_first_ts[a["service"]]:
            svc_first_ts[a["service"]] = ts

    if not svc_first_ts:
        return []

    for svc in svc_times:
        svc_times[svc].sort()

    # --- Signal 1: first-alert rank → linear [0, 1] ---
    sorted_by_first = sorted(svc_first_ts.items(), key=lambda x: x[1])
    ts_min = sorted_by_first[0][1]
    ts_max = sorted_by_first[-1][1] if len(sorted_by_first) > 1 else ts_min + 1
    ts_range = max(ts_max - ts_min, 1.0)

    first_score = {}
    for svc, ts in sorted_by_first:
        first_score[svc] = 1.0 - (ts - ts_min) / ts_range

    # --- Signal 2: cross-correlation leads ---
    lead_count: dict[str, int] = defaultdict(int)
    svc_list = list(svc_times.keys())
    for i, svc_a in enumerate(svc_list):
        for svc_b in svc_list[i + 1 :]:
            diffs = []
            for ta in svc_times[svc_a]:
                tb_closest = min(svc_times[svc_b], key=lambda x: abs(x - ta))
                diffs.append(tb_closest - ta)
            median_lag = float(np.median(diffs))
            if median_lag > 0:
                lead_count[svc_a] += 1
            elif median_lag < 0:
                lead_count[svc_b] += 1

    max_leads = max(lead_count.values()) if lead_count else 1
    lead_score = {svc: cnt / max_leads for svc, cnt in lead_count.items()}

    # --- Combine 0.5 × first + 0.5 × lead ---
    combined: dict[str, float] = {}
    for svc in svc_first_ts:
        combined[svc] = round(
            0.5 * first_score.get(svc, 0) + 0.5 * lead_score.get(svc, 0), 4
        )

    ranked = sorted(combined.items(), key=lambda x: -x[1])
    return ranked


# ──────────────────────────────────────────────────────────────────
# L3: INCIDENT RETRIEVAL — Keyword Jaccard similarity
# ──────────────────────────────────────────────────────────────────

def jaccard_similarity(set_a: set, set_b: set) -> float:
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def incident_similarity_keyword(cluster: dict, incident: dict) -> float:
    """Keyword-based similarity (Jaccard) between cluster and incident.

    Signals:
    1. Service overlap (Jaccard) — weight 0.40
    2. Metric keyword overlap — weight 0.35
    3. Severity match — weight 0.10
    4. Root cause class keyword match — weight 0.15
    """
    cluster_services = set(cluster["services"])
    incident_services = set(incident["services_involved"])
    svc_sim = jaccard_similarity(cluster_services, incident_services)

    # Metric keywords: split on underscores and dots for finer matching
    cluster_metrics = " ".join(a["metric"] for a in cluster["alerts"]).lower()
    cluster_metric_tokens = set(re.split(r"[_\s]+", cluster_metrics))

    incident_text = (
        incident["summary"] + " " + incident["root_cause_class"] + " "
        + incident.get("remediation", "")
    ).lower()
    incident_tokens = set(re.split(r"[_\s.,;()]+", incident_text))

    kw_sim = jaccard_similarity(cluster_metric_tokens, incident_tokens)

    # Severity match
    cluster_sev = cluster["max_severity"]
    sev_match = 1.0 if cluster_sev == incident["severity"] else 0.0

    # Root cause class keyword match: do any metric tokens appear in root_cause_class?
    rc_class_tokens = set(incident["root_cause_class"].lower().split("_"))
    rc_overlap = len(cluster_metric_tokens & rc_class_tokens) / max(len(rc_class_tokens), 1)

    return 0.40 * svc_sim + 0.35 * kw_sim + 0.10 * sev_match + 0.15 * rc_overlap


def retrieve_similar_keyword(
    cluster: dict, incidents: list[dict], top_k: int = 3
) -> list[tuple[dict, float]]:
    """Retrieve top-K similar incidents using keyword Jaccard."""
    scored = [(inc, incident_similarity_keyword(cluster, inc)) for inc in incidents]
    scored.sort(key=lambda x: -x[1])
    return scored[:top_k]


# ──────────────────────────────────────────────────────────────────
# L3b: INCIDENT RETRIEVAL — TF-IDF + cosine (Bonus 2)
# ──────────────────────────────────────────────────────────────────

def retrieve_similar_tfidf(
    cluster: dict, incidents: list[dict], top_k: int = 3
) -> list[tuple[dict, float]]:
    """Retrieve top-K similar incidents using TF-IDF + cosine similarity.

    Builds a document for each incident (summary + services) and for the
    current cluster (metrics + services), then computes cosine similarity.
    """
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity as cos_sim

    def build_doc(d: dict, is_cluster: bool = False) -> str:
        if is_cluster:
            parts = list(d["services"])
            parts += [a["metric"] for a in d["alerts"]]
            parts.append(d.get("max_severity", ""))
            return " ".join(parts).lower()
        else:
            parts = d["services_involved"]
            parts_str = " ".join(parts)
            return f"{parts_str} {d['summary']} {d['root_cause_class']}".lower()

    corpus = [build_doc(inc) for inc in incidents]
    query_doc = build_doc(cluster, is_cluster=True)

    vectorizer = TfidfVectorizer(stop_words="english", max_features=500)
    tfidf_matrix = vectorizer.fit_transform(corpus + [query_doc])

    query_vec = tfidf_matrix[-1]
    incident_vecs = tfidf_matrix[:-1]

    similarities = cos_sim(query_vec, incident_vecs).flatten()

    indices = np.argsort(-similarities)[:top_k]
    results = [(incidents[i], float(similarities[i])) for i in indices]
    return results


# ──────────────────────────────────────────────────────────────────
# L4: kNN CLASSIFIER — from top-1 similar incident
# ──────────────────────────────────────────────────────────────────

def classify_knn(top_incidents: list[tuple[dict, float]]) -> dict | None:
    """kNN-style classifier: use top-1 similar incident for label."""
    if not top_incidents:
        return None
    best_inc, best_sim = top_incidents[0]
    if best_sim < 0.05:
        return None
    return {
        "root_cause_service": best_inc["root_cause_service"],
        "root_cause_class": best_inc["root_cause_class"],
        "actions": [a.strip() for a in best_inc["remediation"].split(". ") if a.strip()],
        "confidence": round(best_sim, 4),
        "source_incident": best_inc["id"],
    }


# ──────────────────────────────────────────────────────────────────
# L4b: DECISION TREE CLASSIFIER (Bonus 1)
# ──────────────────────────────────────────────────────────────────

def train_decision_tree(incidents: list[dict], all_services: list[str]):
    """Train sklearn DecisionTreeClassifier on 30 historical incidents.

    Features:
    - services_set: binary vector (is each service involved?)
    - severity_max: ordinal (low=0, medium=1, high=2, critical=3)
    - num_services: count of services involved

    Label: root_cause_class
    """
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.preprocessing import LabelEncoder

    sev_map = {"low": 0, "medium": 1, "high": 2, "critical": 3}

    # Build features
    X = []
    y = []
    for inc in incidents:
        svc_vector = [1 if s in inc["services_involved"] else 0 for s in all_services]
        sev = sev_map.get(inc["severity"], 1)
        num_svc = len(inc["services_involved"])
        X.append(svc_vector + [sev, num_svc])
        y.append(inc["root_cause_class"])

    X = np.array(X)
    le = LabelEncoder()
    y_enc = le.fit_transform(y)

    clf = DecisionTreeClassifier(max_depth=5, random_state=42)
    clf.fit(X, y_enc)

    return clf, le, all_services, sev_map


def predict_decision_tree(
    clf, le, all_services: list[str], sev_map: dict, cluster: dict
) -> dict:
    """Predict root_cause_class for a cluster using trained Decision Tree."""
    svc_vector = [1 if s in cluster["services"] else 0 for s in all_services]
    sev = sev_map.get(cluster["max_severity"], 1)
    num_svc = len(cluster["services"])
    features = np.array([svc_vector + [sev, num_svc]])

    pred_idx = clf.predict(features)[0]
    pred_class = le.inverse_transform([pred_idx])[0]

    proba = clf.predict_proba(features)[0]
    confidence = float(max(proba))

    return {
        "root_cause_class": pred_class,
        "confidence": round(confidence, 4),
        "method": "decision_tree",
    }


def evaluate_decision_tree(incidents: list[dict], all_services: list[str]) -> dict:
    """Evaluate Decision Tree with leave-one-out cross-validation.

    Returns accuracy and comparison info for FINDINGS.md.
    """
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.preprocessing import LabelEncoder

    sev_map = {"low": 0, "medium": 1, "high": 2, "critical": 3}

    X = []
    y = []
    for inc in incidents:
        svc_vector = [1 if s in inc["services_involved"] else 0 for s in all_services]
        sev = sev_map.get(inc["severity"], 1)
        num_svc = len(inc["services_involved"])
        X.append(svc_vector + [sev, num_svc])
        y.append(inc["root_cause_class"])

    X = np.array(X)
    le = LabelEncoder()
    y_enc = le.fit_transform(y)

    # LOO-CV
    correct = 0
    total = len(X)
    for i in range(total):
        X_train = np.concatenate([X[:i], X[i + 1 :]])
        y_train = np.concatenate([y_enc[:i], y_enc[i + 1 :]])
        X_test = X[i : i + 1]
        y_test = y_enc[i]

        clf = DecisionTreeClassifier(max_depth=5, random_state=42)
        clf.fit(X_train, y_train)
        pred = clf.predict(X_test)[0]
        if pred == y_test:
            correct += 1

    # kNN top-1 baseline (Jaccard similarity)
    knn_correct = 0
    for i, inc_target in enumerate(incidents):
        others = incidents[:i] + incidents[i + 1 :]
        cluster_proxy = {
            "services": inc_target["services_involved"],
            "alerts": [{"metric": inc_target["root_cause_class"]}],
            "max_severity": inc_target["severity"],
        }
        scored = [
            (other, incident_similarity_keyword(cluster_proxy, other))
            for other in others
        ]
        scored.sort(key=lambda x: -x[1])
        if scored and scored[0][0]["root_cause_class"] == inc_target["root_cause_class"]:
            knn_correct += 1

    return {
        "dt_accuracy": round(correct / total, 4),
        "dt_correct": correct,
        "dt_total": total,
        "knn_accuracy": round(knn_correct / total, 4),
        "knn_correct": knn_correct,
    }


# ──────────────────────────────────────────────────────────────────
# L5: LLM ENRICHMENT STUB (Bonus 3 — API-ready, no key required)
# ──────────────────────────────────────────────────────────────────

LLM_PROMPT_TEMPLATE = """You are an SRE expert performing Root Cause Analysis.

## Current Incident
Cluster ID: {cluster_id}
Services alerting: {services}
Alert details:
{alert_details}

## Graph Analysis
Top candidates (graph traversal): {graph_top}
Temporal leader: {temporal_top}

## Similar Past Incidents
{similar_incidents}

## Task
1. Identify the most likely root cause service and failure class.
2. Explain your reasoning in 2-3 sentences.
3. Suggest 2-3 specific remediation actions.

Respond in JSON:
{{
  "root_cause": "<service>",
  "class": "<failure_class>",
  "confidence": <0.0-1.0>,
  "reasoning": "<explanation>",
  "actions": ["<action1>", "<action2>"]
}}
"""


def build_llm_prompt(cluster: dict, graph_top: list, temp_top: list,
                     top_incidents: list) -> str:
    """Build structured prompt for LLM enrichment."""
    alert_details = "\n".join(
        f"  - [{a['severity']}] {a['service']}/{a['metric']} = {a['value']} "
        f"(threshold: {a['threshold']}) at {a['ts']}"
        for a in cluster["alerts"]
    )
    similar_text = "\n".join(
        f"  - {inc['id']}: {inc['summary']} "
        f"(root_cause={inc['root_cause_service']}, class={inc['root_cause_class']}, sim={sim:.3f})"
        for inc, sim in top_incidents[:3]
    )
    return LLM_PROMPT_TEMPLATE.format(
        cluster_id=cluster["cluster_id"],
        services=", ".join(cluster["services"]),
        alert_details=alert_details,
        graph_top=", ".join(f"{s}({sc:.3f})" for s, sc in graph_top[:3]),
        temporal_top=", ".join(f"{s}({sc:.3f})" for s, sc in temp_top[:3]),
        similar_incidents=similar_text or "None found.",
    )


def call_llm(prompt: str, api_key: str | None = None) -> dict | None:
    """Call LLM API for RCA enrichment. Returns None if no API key.

    Supports: GROQ_API_KEY, OPENAI_API_KEY environment variables.
    This is a stub — returns None when no API key is available,
    letting the pipeline fall back to graph+retrieval.
    """
    groq_key = api_key or os.environ.get("GROQ_API_KEY")
    openai_key = os.environ.get("OPENAI_API_KEY")

    if groq_key:
        try:
            import requests

            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {groq_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                    "max_tokens": 500,
                },
                timeout=30,
            )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"]
                # Extract JSON from response
                match = re.search(r"\{.*\}", content, re.DOTALL)
                if match:
                    return json.loads(match.group())
        except Exception as e:
            print(f"  LLM call failed: {e}")

    if openai_key:
        try:
            import requests

            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {openai_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                    "max_tokens": 500,
                },
                timeout=30,
            )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"]
                match = re.search(r"\{.*\}", content, re.DOTALL)
                if match:
                    return json.loads(match.group())
        except Exception as e:
            print(f"  LLM call failed: {e}")

    return None  # No API key → fallback


def validate_llm_response(llm_result: dict, cluster_services: list[str]) -> bool:
    """Hallucination guard: validate LLM output against known services."""
    required_keys = {"root_cause", "class", "confidence", "actions"}
    if not required_keys.issubset(llm_result.keys()):
        return False
    if llm_result["root_cause"] not in cluster_services:
        # LLM hallucinated a service not in the cluster — reject
        return False
    if not isinstance(llm_result["confidence"], (int, float)):
        return False
    if not (0.0 <= llm_result["confidence"] <= 1.0):
        return False
    return True


# ──────────────────────────────────────────────────────────────────
# FINAL COMBINED CLASSIFIER
# ──────────────────────────────────────────────────────────────────

def classify_combined(
    cluster: dict,
    graph_top: list[tuple[str, float]],
    temp_top: list[tuple[str, float]],
    top_incidents_kw: list[tuple[dict, float]],
    top_incidents_tfidf: list[tuple[dict, float]],
    dt_prediction: dict | None = None,
    llm_result: dict | None = None,
) -> dict:
    """Combine all scoring layers into final RCA prediction.

    Priority:
    1. LLM result (if valid) → method = "graph+llm"
    2. Graph+Temporal+Retrieval fusion → method = "graph+retrieval"
    3. Graph-only fallback → method = "graph-only-fallback"
    """
    # --- Compute combined graph+temporal score ---
    # final_score = 0.6 × graph_norm + 0.4 × temporal_score
    graph_scores = {svc: sc for svc, sc in graph_top}
    temp_scores = {svc: sc for svc, sc in temp_top}
    all_svcs = set(graph_scores.keys()) | set(temp_scores.keys())

    max_graph = max(graph_scores.values()) if graph_scores else 1.0
    combined_scores = {}
    for svc in all_svcs:
        g_norm = graph_scores.get(svc, 0) / max(max_graph, 1e-6)
        t_score = temp_scores.get(svc, 0)
        combined_scores[svc] = round(0.6 * g_norm + 0.4 * t_score, 4)

    combined_ranked = sorted(combined_scores.items(), key=lambda x: -x[1])
    combined_top3 = combined_ranked[:3]

    # --- 1. Try LLM result first ---
    if llm_result and validate_llm_response(llm_result, cluster["services"]):
        return {
            "cluster_id": cluster["cluster_id"],
            "graph_top3": [[s, sc] for s, sc in combined_top3],
            "root_cause": llm_result["root_cause"],
            "class": llm_result["class"],
            "confidence": round(llm_result["confidence"], 2),
            "actions": llm_result["actions"],
            "reasoning": llm_result.get("reasoning", "LLM-generated"),
            "similar_incidents": [inc["id"] for inc, _ in top_incidents_kw[:2]],
            "method": "graph+llm",
        }

    # --- 2. Graph + Temporal + Retrieval fusion ---
    # Prefer keyword retrieval (typically higher absolute scores than TF-IDF)
    top_incidents = top_incidents_kw if top_incidents_kw else top_incidents_tfidf
    knn_result = classify_knn(top_incidents)

    if knn_result and knn_result["confidence"] >= 0.10:
        # Retrieval is confident — use it for class + actions
        root_svc = combined_top3[0][0] if combined_top3 else knn_result["root_cause_service"]
        root_class = knn_result["root_cause_class"]
        actions = knn_result["actions"]
        confidence = round(
            0.5 * combined_scores.get(root_svc, 0) + 0.5 * knn_result["confidence"],
            2,
        )
        method = "graph+retrieval"
        similar_ids = [inc["id"] for inc, _ in top_incidents[:2]]

        reasoning = (
            f"Combined graph+temporal top: {root_svc} "
            f"(score={combined_scores.get(root_svc, 0):.3f}). "
            f"Retrieval matched {knn_result['source_incident']} "
            f"(sim={knn_result['confidence']:.3f}, "
            f"class={root_class})."
        )

        # Cross-validate with decision tree if available
        if dt_prediction:
            reasoning += (
                f" Decision tree predicts: {dt_prediction['root_cause_class']} "
                f"(conf={dt_prediction['confidence']:.2f})."
            )
            if dt_prediction["root_cause_class"] == root_class:
                confidence = min(confidence + 0.05, 1.0)
                reasoning += " DT agrees → confidence boosted."
    else:
        # --- 3. Fallback: graph-only ---
        root_svc = combined_top3[0][0] if combined_top3 else "unknown"
        class_map = {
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
        root_class = class_map.get(root_svc, "unknown")
        actions = [f"Investigate {root_svc}", "Check recent deploy"]
        confidence = round(combined_scores.get(root_svc, 0), 2)
        method = "graph-only-fallback"
        similar_ids = [inc["id"] for inc, _ in top_incidents_kw[:2]]
        reasoning = (
            f"Fallback: combined graph+temporal top = {root_svc} "
            f"(score={confidence}). "
            f"Retrieval not confident enough."
        )

    return {
        "cluster_id": cluster["cluster_id"],
        "graph_top3": [[s, sc] for s, sc in combined_top3],
        "root_cause": root_svc,
        "class": root_class,
        "confidence": confidence,
        "actions": actions,
        "reasoning": reasoning,
        "similar_incidents": similar_ids,
        "method": method,
    }


# ──────────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ──────────────────────────────────────────────────────────────────

def run_pipeline(
    clusters: list,
    services_data: dict,
    incidents: list,
    alerts: list,
    enable_tfidf: bool = True,
    enable_dt: bool = True,
    enable_llm: bool = False,
) -> dict:
    """Full multi-layer RCA pipeline.

    Returns dict with clusters_analyzed, results, and bonus_comparison.
    """
    G = build_graph(services_data)

    # Get all service names for Decision Tree features
    all_services = sorted(
        set(s["name"] for s in services_data["services"])
        | set(s["name"] for s in services_data.get("stores", []))
    )

    # --- Bonus 1: Train Decision Tree ---
    dt_model = None
    dt_eval = None
    if enable_dt:
        dt_model = train_decision_tree(incidents, all_services)
        dt_eval = evaluate_decision_tree(incidents, all_services)

    all_results = []
    bonus_comparison = {}

    for cluster in clusters:
        # L1: Graph traversal
        g_top = graph_traversal_score(cluster, G)

        # L2: Temporal causality
        t_top = temporal_causality_score(cluster)

        # L3: Keyword retrieval
        top_kw = retrieve_similar_keyword(cluster, incidents, top_k=5)

        # L3b: TF-IDF retrieval (Bonus 2)
        top_tfidf = []
        if enable_tfidf:
            top_tfidf = retrieve_similar_tfidf(cluster, incidents, top_k=5)

        # L4b: Decision Tree prediction (Bonus 1)
        dt_pred = None
        if dt_model:
            clf, le, svc_names, sev_map = dt_model
            dt_pred = predict_decision_tree(clf, le, svc_names, sev_map, cluster)

        # L5: LLM enrichment (Bonus 3)
        llm_result = None
        llm_prompt = build_llm_prompt(cluster, g_top, t_top, top_kw)
        if enable_llm:
            llm_result = call_llm(llm_prompt)

        # Combine all layers
        result = classify_combined(
            cluster, g_top, t_top, top_kw, top_tfidf, dt_pred, llm_result
        )
        all_results.append(result)

        # --- Bonus comparisons ---
        bonus_comparison[cluster["cluster_id"]] = {
            "graph_only_top1": g_top[0] if g_top else None,
            "temporal_only_top1": t_top[0] if t_top else None,
            "keyword_retrieval_top3": [
                (inc["id"], round(sim, 4)) for inc, sim in top_kw[:3]
            ],
        }
        if enable_tfidf:
            bonus_comparison[cluster["cluster_id"]]["tfidf_retrieval_top3"] = [
                (inc["id"], round(sim, 4)) for inc, sim in top_tfidf[:3]
            ]
        if dt_pred:
            bonus_comparison[cluster["cluster_id"]]["decision_tree"] = dt_pred
        if dt_eval:
            bonus_comparison[cluster["cluster_id"]]["dt_vs_knn"] = dt_eval

        # Graph metrics
        gm = compute_graph_metrics(G, cluster["services"])
        bonus_comparison[cluster["cluster_id"]]["graph_metrics"] = gm

        # LLM prompt (saved for reference)
        bonus_comparison[cluster["cluster_id"]]["llm_prompt"] = llm_prompt
        if llm_result:
            bonus_comparison[cluster["cluster_id"]]["llm_result"] = llm_result

    return {
        "clusters_analyzed": len(all_results),
        "results": all_results,
        "bonus_comparison": bonus_comparison,
    }


# ──────────────────────────────────────────────────────────────────
# CLI ENTRY POINT
# ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    base = os.path.dirname(os.path.abspath(__file__))
    clusters, services_data, incidents, alerts = load_datasets(base)

    # Run full pipeline with all bonus paths
    output = run_pipeline(
        clusters,
        services_data,
        incidents,
        alerts,
        enable_tfidf=True,
        enable_dt=True,
        enable_llm=False,  # Set True if GROQ_API_KEY or OPENAI_API_KEY is set
    )

    # Save main output (without bonus_comparison for clean schema)
    os.makedirs(os.path.join(base, "results"), exist_ok=True)
    main_output = {
        "clusters_analyzed": output["clusters_analyzed"],
        "results": output["results"],
    }
    output_path = os.path.join(base, "results", "rca_output.json")
    with open(output_path, "w") as f:
        json.dump(main_output, f, indent=2, ensure_ascii=False)

    # Save bonus comparison
    bonus_path = os.path.join(base, "results", "bonus_comparison.json")
    # Remove LLM prompt from saved output (too long)
    bonus_clean = {}
    for cid, data in output["bonus_comparison"].items():
        bonus_clean[cid] = {k: v for k, v in data.items() if k != "llm_prompt"}
    with open(bonus_path, "w") as f:
        json.dump(bonus_clean, f, indent=2, ensure_ascii=False)

    # Print summary
    print("=" * 60)
    print("RCA Pipeline — W2-D2")
    print("=" * 60)
    print(f"Input clusters : {output['clusters_analyzed']}")
    for c in output["results"]:
        print(f"\n  [{c['cluster_id']}]")
        print(f"    Root cause : {c['root_cause']}")
        print(f"    Class      : {c['class']}")
        print(f"    Confidence : {c['confidence']}")
        print(f"    Method     : {c['method']}")
        print(f"    Graph top3 : {c['graph_top3']}")
        print(f"    Actions    : {c['actions']}")
        print(f"    Similar    : {c['similar_incidents']}")
        print(f"    Reasoning  : {c['reasoning']}")

    # Print bonus comparison
    for cid, bonus in output["bonus_comparison"].items():
        print(f"\n  --- Bonus comparison [{cid}] ---")
        if "dt_vs_knn" in bonus:
            dt_eval = bonus["dt_vs_knn"]
            print(
                f"    Decision Tree LOO-CV accuracy: {dt_eval['dt_accuracy']:.2%} "
                f"({dt_eval['dt_correct']}/{dt_eval['dt_total']})"
            )
            print(
                f"    kNN top-1 LOO-CV accuracy:     {dt_eval['knn_accuracy']:.2%} "
                f"({dt_eval['knn_correct']}/{dt_eval['dt_total']})"
            )
        if "tfidf_retrieval_top3" in bonus:
            print(f"    TF-IDF top3: {bonus['tfidf_retrieval_top3']}")
        if "keyword_retrieval_top3" in bonus:
            print(f"    Keyword top3: {bonus['keyword_retrieval_top3']}")
        if "decision_tree" in bonus:
            dt = bonus["decision_tree"]
            print(f"    DT prediction: {dt['root_cause_class']} (conf={dt['confidence']:.2f})")
        if "graph_metrics" in bonus:
            gm = bonus["graph_metrics"]
            print(f"    Betweenness:  {gm['betweenness']}")
            print(f"    Communities:  {gm['communities']}")

    print(f"\nSaved → {output_path}")
    print(f"Saved → {bonus_path}")