# Design Document: Observability Pipeline (W1-D3)

## Architecture Overview

This project implements a mock streaming observability pipeline that ingests, processes, and extracts features from time-series metrics. The goal is to simulate a production data layer for AIOps models.

The system is designed with a **Producer-Consumer** architecture over an in-memory queue.

### Core Components

1.  **Data Source**: Reads raw streaming events (CSV or JSONL).
2.  **Producer**: Pushes raw events into the message stream (Queue).
3.  **Stream Buffer**: An in-memory queue acting as a stand-in for Kafka or RabbitMQ.
4.  **Consumer**: Pulls events from the stream and routes them.
5.  **Streaming Feature Extractor**: Maintains a rolling window to compute stateful features:
    *   Rolling Mean
    *   Rolling Standard Deviation
    *   Rate of Change
6.  **Storage / Sink**: Persists the structured feature outputs to JSON format for downstream ML models.

## Observability Pillars

To ensure the pipeline itself is observable (meta-observability), we have integrated the core pillars of observability into the application logic:

1.  **Metrics (Prometheus style)**:
    *   `events_processed` (Counter): Tracks the total volume of data moving through the pipeline.
    *   `processing_latency_ms` (Gauge): Measures the end-to-end processing time of the consumer.
2.  **Logs**:
    *   Structured Python logging is implemented.
    *   Log lines contain context such as severity (`INFO`, `ERROR`) and `TraceID`.
3.  **Traces**:
    *   A simulated `TraceID` is generated at the start of a pipeline run.
    *   This ID is passed via a context-aware `TraceLogger` down to the producer, consumer, and storage functions, allowing full trace tracking of a single pipeline execution.
4.  **Storage**:
    *   Features and outputs are robustly dumped into local JSON storage to persist the state.

## Streaming vs. Batching

*   Currently, the system mimics real-time streaming by iterating over a queue event-by-event.
*   The `StreamingFeatureExtractor` uses a fixed `deque(maxlen=window_size)` to ensure memory remains bounded ($O(w)$ where $w$ is window size), which is a critical design choice for production streaming where data volume is theoretically infinite.

## Future Improvements

*   **Real Message Broker**: Replace the in-memory Python `queue.Queue` with Apache Kafka or Redis Streams.
*   **Persistent Storage**: Replace local JSON dumps with a time-series database (e.g., InfluxDB, Prometheus, or VictoriaMetrics) or a data lake (e.g., ClickHouse).
*   **OpenTelemetry Integration**: Standardize the custom logs, metrics, and traces using the OpenTelemetry Python SDK.
