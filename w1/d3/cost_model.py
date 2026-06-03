#!/usr/bin/env python3
"""Monthly cost model for W1-D3 observability data layer tiers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ScaleTier:
    name: str
    services: int
    log_gb_per_day: int
    metric_events_per_sec: int


TIERS = [
    ScaleTier("Small", services=10, log_gb_per_day=50, metric_events_per_sec=100_000),
    ScaleTier("Medium", services=100, log_gb_per_day=500, metric_events_per_sec=1_000_000),
    ScaleTier("Large", services=1000, log_gb_per_day=5000, metric_events_per_sec=10_000_000),
]


def estimate_build_cost(tier: ScaleTier) -> dict[str, float]:
    hot_log_storage = tier.log_gb_per_day * 7 * 0.18
    warm_log_storage = tier.log_gb_per_day * 23 * 0.055
    cold_archive = tier.log_gb_per_day * 365 * 0.023 / 12
    metric_storage = tier.metric_events_per_sec * 86_400 * 30 * 80 / 1_000_000_000 * 0.023
    kafka_compute = max(150.0, tier.metric_events_per_sec / 100_000 * 120.0)
    processing_compute = max(120.0, tier.log_gb_per_day * 1.8)
    observability_ui = max(100.0, tier.services * 8.0)
    network = tier.log_gb_per_day * 30 * 0.02

    return {
        "hot_log_storage_usd": hot_log_storage,
        "warm_log_storage_usd": warm_log_storage,
        "cold_archive_usd": cold_archive,
        "metric_storage_usd": metric_storage,
        "kafka_compute_usd": kafka_compute,
        "processing_compute_usd": processing_compute,
        "observability_ui_usd": observability_ui,
        "network_usd": network,
    }


def estimate_datadog_cost(tier: ScaleTier) -> dict[str, float]:
    infra_hosts = tier.services * 0.6
    infra_cost = infra_hosts * 15.0
    log_ingest = tier.log_gb_per_day * 30 * 0.10
    indexed_logs = tier.log_gb_per_day * 30 * 0.20 * 1.70
    apm = tier.services * 31.0
    custom_metrics = tier.metric_events_per_sec / 100_000 * 450.0

    return {
        "infra_usd": infra_cost,
        "log_ingest_usd": log_ingest,
        "indexed_logs_usd": indexed_logs,
        "apm_usd": apm,
        "custom_metrics_usd": custom_metrics,
    }


def recommendation_for(tier: ScaleTier, build_total: float, datadog_total: float) -> str:
    if tier.services <= 50:
        return "Buy: Datadog gets value faster and avoids platform ops burden."
    if datadog_total > build_total * 3 and tier.services >= 100:
        return "Build hybrid: self-host hot path, keep SaaS for selected teams."
    return "Hybrid: start SaaS, migrate high-volume logs to Loki/S3."


def estimate_tier_costs() -> dict[str, dict[str, float | str]]:
    estimates: dict[str, dict[str, float | str]] = {}
    for tier in TIERS:
        build = estimate_build_cost(tier)
        datadog = estimate_datadog_cost(tier)
        build_total = sum(build.values())
        datadog_total = sum(datadog.values())
        estimates[tier.name] = {
            "services": tier.services,
            "log_gb_per_day": tier.log_gb_per_day,
            "metric_events_per_sec": tier.metric_events_per_sec,
            **build,
            "build_total_usd": build_total,
            **datadog,
            "datadog_total_usd": datadog_total,
            "recommendation": recommendation_for(tier, build_total, datadog_total),
        }
    return estimates


def format_usd(value: float | int) -> str:
    return f"${value:,.0f}"


def render_markdown(estimates: dict[str, dict[str, float | str]]) -> str:
    lines = [
        "# W1-D3 Cost Estimate",
        "",
        "| Tier | Services | Logs/day | Metrics/sec | Build total | Datadog total | Recommendation |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for tier, values in estimates.items():
        lines.append(
            "| {tier} | {services} | {logs} GB | {metrics:,} | {build} | {datadog} | {rec} |".format(
                tier=tier,
                services=int(values["services"]),
                logs=int(values["log_gb_per_day"]),
                metrics=int(values["metric_events_per_sec"]),
                build=format_usd(float(values["build_total_usd"])),
                datadog=format_usd(float(values["datadog_total_usd"])),
                rec=values["recommendation"],
            )
        )

    lines.extend(
        [
            "",
            "## Build Cost Breakdown",
            "",
            "| Tier | Hot logs | Warm logs | Cold archive | Metrics | Kafka | Processing | UI | Network |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for tier, values in estimates.items():
        lines.append(
            "| {tier} | {hot} | {warm} | {cold} | {metrics} | {kafka} | {processing} | {ui} | {network} |".format(
                tier=tier,
                hot=format_usd(float(values["hot_log_storage_usd"])),
                warm=format_usd(float(values["warm_log_storage_usd"])),
                cold=format_usd(float(values["cold_archive_usd"])),
                metrics=format_usd(float(values["metric_storage_usd"])),
                kafka=format_usd(float(values["kafka_compute_usd"])),
                processing=format_usd(float(values["processing_compute_usd"])),
                ui=format_usd(float(values["observability_ui_usd"])),
                network=format_usd(float(values["network_usd"])),
            )
        )

    return "\n".join(lines) + "\n"


def main() -> None:
    estimates = estimate_tier_costs()
    report = render_markdown(estimates)
    output_path = Path(__file__).resolve().parent / "cost_estimate.md"
    output_path.write_text(report, encoding="utf-8")
    print(report)
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
