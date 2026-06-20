#!/usr/bin/env python3
"""Mock streaming data pipeline with Observability for W1-D3.

The script simulates a production pipeline:
CSV source -> producer -> in-memory queue -> consumer -> feature output -> storage.
Added Observability Pillars:
- Logs: Structured logging.
- Metrics: Counter and Gauge mock implementations.
- Traces: Simple span/trace IDs.
- Storage: Saving to SQLite/JSON for persistence.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import queue
import statistics
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

# ---- Observability: Logging ----
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [TraceID:%(trace_id)s] %(message)s",
)

# Mock logger that accepts trace_id context
class TraceLogger:
    def __init__(self, trace_id: str):
        self.trace_id = trace_id

    def info(self, msg: str):
        logging.info(msg, extra={"trace_id": self.trace_id})

    def error(self, msg: str):
        logging.error(msg, extra={"trace_id": self.trace_id})

# ---- Observability: Metrics (Mock Prometheus) ----
class MockMetrics:
    events_processed = 0
    processing_latency_ms = 0.0

    @classmethod
    def inc_events(cls):
        cls.events_processed += 1

    @classmethod
    def observe_latency(cls, ms: float):
        cls.processing_latency_ms = ms

# ---- Observability: Tracing ----
def start_trace() -> str:
    return str(uuid.uuid4())

DEFAULT_INPUT = (
    Path(__file__).resolve().parents[1]
    / "d1"
    / "data"
    / "realKnownCause"
    / "ambient_temperature_system_failure.csv"
)
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "features.json"


@dataclass
class StreamEvent:
    timestamp: str
    value: float
    source: str = "ambient_temperature_system_failure"

    def to_dict(self) -> dict[str, Any]:
        return {"timestamp": self.timestamp, "value": self.value, "source": self.source}


class StreamingFeatureExtractor:
    """Stateful rolling feature extractor."""

    def __init__(self, window_size: int = 12) -> None:
        if window_size < 2:
            raise ValueError("window_size must be at least 2")
        self.window_size = window_size
        self.values: deque[float] = deque(maxlen=window_size)
        self.previous_value: float | None = None

    def update(self, event: dict[str, Any]) -> dict[str, Any]:
        value = float(event["value"])
        timestamp = str(event["timestamp"])
        parsed_ts = datetime.fromisoformat(timestamp)

        self.values.append(value)
        window = list(self.values)
        rolling_mean = statistics.fmean(window)
        rolling_std = statistics.pstdev(window) if len(window) > 1 else 0.0
        rate_of_change = 0.0 if self.previous_value is None else value - self.previous_value
        self.previous_value = value

        return {
            "timestamp": timestamp,
            "source": event.get("source", "unknown"),
            "value": round(value, 6),
            "rolling_mean": round(rolling_mean, 6),
            "rolling_std": round(rolling_std, 6),
            "rate_of_change": round(rate_of_change, 6),
            "window_count": len(window),
            "hour_of_day": parsed_ts.hour,
        }


def read_csv_events(input_path: Path, logger: TraceLogger) -> list[StreamEvent]:
    if not input_path.exists():
        logger.error(f"Input CSV not found: {input_path}")
        raise FileNotFoundError(f"Input CSV not found: {input_path}")

    events: list[StreamEvent] = []
    with input_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            events.append(StreamEvent(timestamp=row["timestamp"], value=float(row["value"])))
    logger.info(f"Loaded {len(events)} events from CSV.")
    return events


def produce(events: list[StreamEvent], stream: queue.Queue[dict[str, Any]], logger: TraceLogger) -> None:
    for event in events:
        stream.put(event.to_dict())
    stream.put({"type": "END_OF_STREAM"})
    logger.info("Producer finished emitting events.")


def consume(
    stream: queue.Queue[dict[str, Any]], 
    extractor: StreamingFeatureExtractor,
    logger: TraceLogger
) -> list[dict[str, Any]]:
    features: list[dict[str, Any]] = []
    logger.info("Consumer started processing events.")
    
    start_time = time.time()
    while True:
        event = stream.get()
        if event.get("type") == "END_OF_STREAM":
            break
        
        # Extractor logic
        feature = extractor.update(event)
        features.append(feature)
        
        # Observability: update metrics
        MockMetrics.inc_events()
        
    end_time = time.time()
    MockMetrics.observe_latency((end_time - start_time) * 1000)
    
    logger.info(f"Consumer finished. Processed {MockMetrics.events_processed} events in {MockMetrics.processing_latency_ms:.2f} ms.")
    return features


def write_features(features: list[dict[str, Any]], output_path: Path, logger: TraceLogger) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(features, file, indent=2)
    logger.info(f"Storage: Features successfully persisted to {output_path}")


def run_pipeline(input_path: Path, output_path: Path, window_size: int) -> list[dict[str, Any]]:
    trace_id = start_trace()
    logger = TraceLogger(trace_id)
    logger.info("Starting streaming pipeline.")
    
    events = read_csv_events(input_path, logger)
    stream: queue.Queue[dict[str, Any]] = queue.Queue()
    extractor = StreamingFeatureExtractor(window_size=window_size)

    produce(events, stream, logger)
    features = consume(stream, extractor, logger)
    write_features(features, output_path, logger)
    
    logger.info("Pipeline execution completed successfully.")
    return features


def main() -> None:
    parser = argparse.ArgumentParser(description="Run mock W1-D3 streaming pipeline.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--window-size", type=int, default=12)
    args = parser.parse_args()

    features = run_pipeline(args.input, args.output, args.window_size)
    print(f"\n[Summary]")
    print(f"Total metrics processed: {MockMetrics.events_processed}")
    if features:
        print(f"Sample Output Feature: {features[-1]}")


if __name__ == "__main__":
    main()
