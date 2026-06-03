#!/usr/bin/env python3
"""Mock streaming data pipeline for W1-D3.

The script simulates an observability pipeline:
CSV source -> producer -> in-memory queue -> consumer -> feature output.
"""

from __future__ import annotations

import argparse
import csv
import json
import queue
import statistics
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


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
    """Stateful rolling feature extractor, similar to a small stream processor."""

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


def read_csv_events(input_path: Path) -> list[StreamEvent]:
    if not input_path.exists():
        raise FileNotFoundError(f"Input CSV not found: {input_path}")

    events: list[StreamEvent] = []
    with input_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            events.append(StreamEvent(timestamp=row["timestamp"], value=float(row["value"])))
    return events


def produce(events: list[StreamEvent], stream: queue.Queue[dict[str, Any]]) -> None:
    for event in events:
        stream.put(event.to_dict())
    stream.put({"type": "END_OF_STREAM"})


def consume(
    stream: queue.Queue[dict[str, Any]], extractor: StreamingFeatureExtractor
) -> list[dict[str, Any]]:
    features: list[dict[str, Any]] = []
    while True:
        event = stream.get()
        if event.get("type") == "END_OF_STREAM":
            break
        features.append(extractor.update(event))
    return features


def write_features(features: list[dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(features, file, indent=2)


def run_pipeline(input_path: Path, output_path: Path, window_size: int) -> list[dict[str, Any]]:
    events = read_csv_events(input_path)
    stream: queue.Queue[dict[str, Any]] = queue.Queue()
    extractor = StreamingFeatureExtractor(window_size=window_size)

    produce(events, stream)
    features = consume(stream, extractor)
    write_features(features, output_path)
    return features


def main() -> None:
    parser = argparse.ArgumentParser(description="Run mock W1-D3 streaming pipeline.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--window-size", type=int, default=12)
    args = parser.parse_args()

    features = run_pipeline(args.input, args.output, args.window_size)
    print(f"Input: {args.input}")
    print(f"Output: {args.output}")
    print(f"Events processed: {len(features)}")
    if features:
        print(f"First feature: {features[0]}")
        print(f"Last feature: {features[-1]}")


if __name__ == "__main__":
    main()
