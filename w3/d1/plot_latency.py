import json
from pathlib import Path
latencies = []
for line in Path("data/access_log.jsonl").open():
    ev = json.loads(line)
    if "latency_ms" in ev:
        latencies.append(ev["latency_ms"])
latencies.sort()
total = len(latencies)
print(f"p50: {latencies[int(total * 0.50)]}ms")
print(f"p90: {latencies[int(total * 0.90)]}ms")
print(f"p95: {latencies[int(total * 0.95)]}ms")
print(f"p99: {latencies[int(total * 0.99)]}ms")
print(f"p99.9: {latencies[int(total * 0.999)]}ms")
