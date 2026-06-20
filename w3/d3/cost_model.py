#!/usr/bin/env python3
"""
AIOps Platform Cost Model — Break-even Analysis

Implements the is_worth_it() function to evaluate whether deploying
an AIOps platform is financially justified given incident frequency,
downtime costs, and expected MTTR reduction.

Reference: ITIC 2024 Hourly Cost of Downtime Survey, Gartner 2014 baseline.

Author: Nguyễn Hữu Dinh
Assignment: W3-D3 — Outage Reproduction, Postmortem, ADR, Cost Model
"""

from __future__ import annotations
import json


def is_worth_it(
    num_services: int,
    incidents_per_month: int,
    avg_incident_duration_hours: float,
    downtime_cost_per_hour: float,
    expected_mttr_reduction_pct: float = 0.4,
    aiops_monthly_cost: float = 15_000,
) -> dict:
    """
    Evaluate whether deploying an AIOps platform is worth the investment.

    The model computes monthly value from MTTR reduction, compares against
    the monthly cost of the AIOps platform, and returns ROI metrics.

    Args:
        num_services: Number of services being monitored. Used as a
            complexity multiplier — more services → higher correlation
            value from AIOps (log scale factor).
        incidents_per_month: Average number of incidents per month.
        avg_incident_duration_hours: Average duration of each incident in hours.
        downtime_cost_per_hour: Business cost per hour of downtime (USD).
        expected_mttr_reduction_pct: Expected MTTR reduction from AIOps
            platform (0.0 to 1.0). Default 0.4 = 40% reduction.
        aiops_monthly_cost: Total monthly cost of the AIOps platform
            including infrastructure, licensing, and engineer time.

    Returns:
        dict with keys:
            - monthly_value (float): Monthly value from reduced downtime.
            - monthly_cost (float): Monthly cost of AIOps platform.
            - roi (float): Return on investment ratio (value / cost).
            - payback_months (float): Months until platform pays for itself,
                or float('inf') if it never does.
            - verdict (str): "worth_it" | "marginal" | "not_worth_it"

    Verdict rules:
        roi > 1.5 → worth_it
        1.0 < roi ≤ 1.5 → marginal
        roi ≤ 1.0 → not_worth_it
    """
    # ── Value calculation ──────────────────────────────────────────────
    # Monthly downtime hours = incidents × avg duration
    monthly_downtime_hours = incidents_per_month * avg_incident_duration_hours

    # Monthly value = hours saved × cost per hour of downtime
    # hours saved = downtime hours × reduction percentage
    monthly_value = (
        monthly_downtime_hours
        * expected_mttr_reduction_pct
        * downtime_cost_per_hour
    )

    # ── Cost calculation ───────────────────────────────────────────────
    # Scale cost slightly with number of services (more services →
    # more metric ingestion, more storage, more compute for correlation).
    # Using a log-scale factor so it doesn't blow up linearly.
    import math
    service_cost_factor = 1.0 + 0.1 * math.log2(max(num_services, 1))
    monthly_cost = aiops_monthly_cost * service_cost_factor

    # ── ROI calculation ────────────────────────────────────────────────
    if monthly_cost > 0:
        roi = monthly_value / monthly_cost
    else:
        roi = float("inf") if monthly_value > 0 else 0.0

    # ── Payback period ─────────────────────────────────────────────────
    # If monthly net value is positive, payback = setup_cost / net_value
    # Assume setup cost ≈ 3 months of operational cost (migration,
    # integration, training)
    setup_cost = monthly_cost * 3
    net_monthly_value = monthly_value - monthly_cost
    if net_monthly_value > 0:
        payback_months = setup_cost / net_monthly_value
    else:
        payback_months = float("inf")

    # ── Verdict ────────────────────────────────────────────────────────
    if roi > 1.5:
        verdict = "worth_it"
    elif roi > 1.0:
        verdict = "marginal"
    else:
        verdict = "not_worth_it"

    return {
        "monthly_value": round(monthly_value, 2),
        "monthly_cost": round(monthly_cost, 2),
        "roi": round(roi, 4),
        "payback_months": round(payback_months, 2) if payback_months != float("inf") else float("inf"),
        "verdict": verdict,
    }


def print_scenario(label: str, result: dict) -> None:
    """Pretty-print a cost model scenario result."""
    print(f"\n{'='*60}")
    print(f"  Scenario: {label}")
    print(f"{'='*60}")
    print(f"  Monthly value:  ${result['monthly_value']:>12,.2f}")
    print(f"  Monthly cost:   ${result['monthly_cost']:>12,.2f}")
    print(f"  ROI:            {result['roi']:>12.2f}x")
    if result["payback_months"] == float("inf"):
        print(f"  Payback:        {'never':>12}")
    else:
        print(f"  Payback:        {result['payback_months']:>10.1f} months")
    print(f"  Verdict:        {result['verdict']:>12}")
    print(f"{'='*60}")


if __name__ == "__main__":
    # ── Scenario 1: Small mid-tier e-commerce ──────────────────────────
    # 20 services, 2 incidents/month, 1h each, $10k/hour downtime
    # AIOps cost $15k/month — typical small-team setup
    result1 = is_worth_it(
        num_services=20,
        incidents_per_month=2,
        avg_incident_duration_hours=1,
        downtime_cost_per_hour=10_000,
        aiops_monthly_cost=15_000,
    )
    print_scenario("Small e-commerce — 20 services, low incident rate", result1)

    # ── Scenario 2: Large enterprise platform ──────────────────────────
    # 100 services, 5 incidents/month, 2h each, $20k/hour downtime
    # AIOps cost $25k/month — enterprise-grade with dedicated SRE
    result2 = is_worth_it(
        num_services=100,
        incidents_per_month=5,
        avg_incident_duration_hours=2,
        downtime_cost_per_hour=20_000,
        aiops_monthly_cost=25_000,
    )
    print_scenario("Large enterprise — 100 services, moderate incidents", result2)

    # ── Scenario 3: Custom — Vietnamese fintech startup ────────────────
    # Industry: Fintech / digital payments
    # Justification for $50k/hour downtime cost:
    #   - Vietnamese fintech processing ~2000 tx/min at avg $15/tx = $30k/min revenue
    #   - Regulatory penalty for payment system downtime (SBV circular)
    #   - Customer trust erosion → churn rate increase 5-10% post-outage
    #   - $50k/hour is conservative for a mid-scale payment processor
    #     (cf. ITIC 2024: financial services median = $100k+/hour)
    result3 = is_worth_it(
        num_services=50,
        incidents_per_month=3,
        avg_incident_duration_hours=1.5,
        downtime_cost_per_hour=50_000,
        expected_mttr_reduction_pct=0.5,  # Higher because payment systems have clear SLI
        aiops_monthly_cost=20_000,
    )
    print_scenario("Vietnamese fintech — 50 services, payment-critical", result3)

    # ── Summary table ──────────────────────────────────────────────────
    print("\n\n┌─────────────────────────────────────┬──────────┬──────────┬─────────────┐")
    print("│ Scenario                            │   ROI    │ Payback  │   Verdict   │")
    print("├─────────────────────────────────────┼──────────┼──────────┼─────────────┤")
    for label, r in [
        ("Small e-commerce (20 svc)", result1),
        ("Large enterprise (100 svc)", result2),
        ("Vietnamese fintech (50 svc)", result3),
    ]:
        pb = f"{r['payback_months']:.1f}mo" if r["payback_months"] != float("inf") else "never"
        print(f"│ {label:<35} │ {r['roi']:>6.2f}x │ {pb:>8} │ {r['verdict']:>11} │")
    print("└─────────────────────────────────────┴──────────┴──────────┴─────────────┘")
