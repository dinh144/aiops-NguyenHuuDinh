import json
import matplotlib.pyplot as plt
from pathlib import Path

latencies = []
for line in Path("data/access_log.jsonl").open():
    ev = json.loads(line)
    if "latency_ms" in ev:
        latencies.append(ev["latency_ms"])

latencies.sort()

plt.figure(figsize=(10, 6))
# Filter out extreme outliers just for the histogram, say up to 1000ms
plt.hist([l for l in latencies if l < 1000], bins=50, color='skyblue', edgecolor='black')
plt.title("API Latency Distribution (7 Days)")
plt.xlabel("Latency (ms)")
plt.ylabel("Frequency (number of requests)")

# Add percentile lines based on our previous calculation
plt.axvline(x=45, color='green', linestyle=':', label='p50 (45ms)')
plt.axvline(x=156, color='red', linestyle='--', label='p99 (156ms)')
plt.axvline(x=500, color='orange', linestyle='-', label='Cut-off Threshold (500ms)')

plt.legend()
plt.grid(axis='y', alpha=0.75)
plt.tight_layout()
plt.savefig("latency_distribution.png")
print("Plot saved as latency_distribution.png")
