# %% [markdown]
# # W1-D2 Assignment: Log Mining + Parsing + Anomaly từ Log
# Phase 1: Parse Log với Drain3
# Phase 2: Anomaly Detection trên Log
# Phase 3: Embedding + Cross-signal

# %%
import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from collections import Counter
from datetime import datetime
from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# --- PHASE 1 ---
# %%
LOG_FILE = "BGL_2k.log"
print(f"Loading {LOG_FILE}...")

def extract_timestamp_bgl(line):
    parts = line.split()
    if len(parts) > 5:
        ts_str = parts[4]
        try:
            return datetime.strptime(ts_str, "%Y-%m-%d-%H.%M.%S.%f")
        except ValueError:
            pass
    return None

lines = []
with open(LOG_FILE, 'r', encoding='utf-8') as f:
    for line in f:
        line = line.strip()
        if line:
            lines.append(line)
            
total_lines = len(lines)
print(f"Tổng số dòng: {total_lines}")

# %% [markdown]
# ### Tune drain_sim_th

# %%
sim_ths = [0.3, 0.5, 0.7]
for th in sim_ths:
    config = TemplateMinerConfig()
    config.drain_sim_th = th
    miner = TemplateMiner(config=config)
    for line in lines:
        miner.add_log_message(line)
    print(f"sim_th = {th} -> {len(miner.drain.clusters)} templates")

# Chọn 0.5
BEST_SIM_TH = 0.5

# %% [markdown]
# ### Parse toàn bộ log với Drain3 và Export Top 10

# %%
config = TemplateMinerConfig()
config.drain_sim_th = BEST_SIM_TH
miner = TemplateMiner(config=config)

parsed_logs = []
for line in lines:
    ts = extract_timestamp_bgl(line)
    res = miner.add_log_message(line)
    parsed_logs.append({
        "timestamp": ts,
        "template_id": res["cluster_id"],
        "template": res["template_mined"]
    })

templates = miner.drain.clusters
print(f"Số templates unique: {len(templates)}")

counter = Counter(log["template"] for log in parsed_logs)
top_10 = counter.most_common(10)

os.makedirs("results", exist_ok=True)
with open("results/top_templates.csv", "w", encoding="utf-8") as f:
    f.write("template_id,template,count\n")
    for tmpl, count in top_10:
        # Find template id
        tid = next(item["template_id"] for item in parsed_logs if item["template"] == tmpl)
        f.write(f'"{tid}","{tmpl}",{count}\n')
        
print("Saved top 10 templates to results/top_templates.csv")

# --- PHASE 2 ---
# %% [markdown]
# ### Anomaly Detection (Time Series)

# %%
# Convert to DataFrame
df = pd.DataFrame(parsed_logs)
df = df.dropna(subset=["timestamp"]).copy()
df = df.sort_values("timestamp")

# Template count per window
# BGL might have a wide range of times, let's group by 1 Hour instead of 5 min for 2k sample.
ts_counts = df.groupby([pd.Grouper(key='timestamp', freq='1H'), 'template_id']).size().unstack(fill_value=0)

if len(ts_counts) > 5: # Need enough data points
    model = IsolationForest(contamination=0.05, random_state=42)
    predictions = model.fit_predict(ts_counts)
    
    ts_counts['anomaly'] = predictions
    anomalies = ts_counts[ts_counts['anomaly'] == -1]
    
    print("Các khung giờ có anomaly:")
    print(anomalies.index)
    
    # Plot example for Top 1 template
    top_1_id = df['template_id'].value_counts().index[0]
    
    plt.figure(figsize=(12, 4))
    plt.plot(ts_counts.index, ts_counts[top_1_id], label=f"Template {top_1_id} Count")
    plt.scatter(anomalies.index, ts_counts.loc[anomalies.index, top_1_id], color='red', label="Anomaly")
    plt.title(f"Anomaly Detection on Template {top_1_id}")
    plt.legend()
    plt.savefig("results/anomaly_plot.png")
    print("Saved plot to results/anomaly_plot.png")
else:
    print("Not enough time windows for robust anomaly detection.")


# --- PHASE 3 ---
# %% [markdown]
# ### Embedding + Cross-signal

# %%
unique_templates = [t.get_template() for t in miner.drain.clusters]

vectorizer = TfidfVectorizer()
tfidf_matrix = vectorizer.fit_transform(unique_templates)
sim_matrix = cosine_similarity(tfidf_matrix)

print("TF-IDF Similarity Matrix shape:", sim_matrix.shape)

# Inject "lạ" log
strange_log = "- 1117838570.000000 2005.06.03 R02-M1-N0-C:J12-U11 2005-06-03-15.42.50.363779 SYSTEM PANIC Alien invasion detected on port 9999"
res = miner.add_log_message(strange_log)

print(f"Inject log lạ: cluster_id={res['cluster_id']}, type={res['change_type']}, template={res['template_mined']}")

