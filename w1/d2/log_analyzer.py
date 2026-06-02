import sys
import os
import re
import pandas as pd
from datetime import datetime, timedelta
from collections import Counter
from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig

def extract_timestamp_bgl(line):
    # e.g., - 1117838570.000000 2005.06.03 R02-M1-N0-C:J12-U11 2005-06-03-15.42.50.363779 ...
    parts = line.split()
    if len(parts) > 5:
        ts_str = parts[4]
        try:
            return datetime.strptime(ts_str, "%Y-%m-%d-%H.%M.%S.%f")
        except ValueError:
            pass
    return None

def extract_timestamp_hdfs(line):
    # e.g., 081109 203518 143 INFO dfs.DataNode$DataXceiver: ...
    try:
        ts_str = line[:13]
        return datetime.strptime(ts_str, "%y%m%d %H%M%S")
    except ValueError:
        pass
    return None

def extract_timestamp(line):
    # Try BGL first, then HDFS
    ts = extract_timestamp_bgl(line)
    if ts is not None:
        return ts
    ts = extract_timestamp_hdfs(line)
    if ts is not None:
        return ts
    return None

def main(logfile):
    if not os.path.exists(logfile):
        print(f"Error: File {logfile} not found.")
        sys.exit(1)

    print(f"Analyzing {logfile} ...")
    
    config = TemplateMinerConfig()
    config.drain_sim_th = 0.5
    miner = TemplateMiner(config=config)
    
    parsed_logs = []
    total_lines = 0
    
    with open(logfile, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            total_lines += 1
            line = line.strip()
            if not line:
                continue
                
            ts = extract_timestamp(line)
            # Remove the prefix for Drain to parse the actual message better if we want, 
            # but Drain is robust enough to parse with the prefix.
            # HDFS: skip first 5-6 tokens. BGL: skip first 9 tokens.
            # But let's just feed the whole line for simplicity.
            
            result = miner.add_log_message(line)
            template_id = result["cluster_id"]
            template_str = result["template_mined"]
            
            parsed_logs.append({
                "timestamp": ts,
                "template_id": template_id,
                "template": template_str
            })

    unique_templates = miner.drain.clusters
    print("=" * 50)
    print(f"Tổng số dòng: {total_lines}")
    print(f"Số template unique: {len(unique_templates)}")
    
    # Top 5 templates
    print("\n--- Top-5 Templates ---")
    counter = Counter(log["template"] for log in parsed_logs)
    for tmpl, count in counter.most_common(5):
        pct = (count / total_lines) * 100
        print(f"[{count:5d} - {pct:5.2f}%] {tmpl}")
        
    # Time series analysis
    # Filter out logs without valid timestamps
    timed_logs = [log for log in parsed_logs if log["timestamp"] is not None]
    if not timed_logs:
        print("\nCould not parse timestamps. Skipping time-based analysis.")
        return

    df = pd.DataFrame(timed_logs)
    # Sort by timestamp
    df = df.sort_values("timestamp")
    
    latest_time = df["timestamp"].max()
    one_hour_ago = latest_time - timedelta(hours=1)
    
    before_1h = df[df["timestamp"] < one_hour_ago]
    last_1h = df[df["timestamp"] >= one_hour_ago]
    
    print("\n--- New Templates (trong 1 giờ gần nhất) ---")
    templates_before = set(before_1h["template"].unique())
    templates_recent = set(last_1h["template"].unique())
    
    new_templates = templates_recent - templates_before
    if new_templates:
        for tmpl in new_templates:
            print(f"- {tmpl}")
    else:
        print("Không có template mới xuất hiện.")
        
    print("\n--- Template Tăng Đột Biến (trong 1 giờ gần nhất) ---")
    if len(before_1h) == 0:
        print("Không đủ dữ liệu trước 1 giờ để so sánh.")
        return
        
    # Tính count average per hour trước đó
    time_span_before = (one_hour_ago - df["timestamp"].min()).total_seconds() / 3600.0
    if time_span_before <= 0:
        time_span_before = 1.0 # fallback
        
    counts_before = before_1h["template"].value_counts()
    avg_per_hour = counts_before / time_span_before
    
    counts_recent = last_1h["template"].value_counts()
    
    spiked = False
    for tmpl, recent_count in counts_recent.items():
        avg_cnt = avg_per_hour.get(tmpl, 0)
        # Nếu lớn hơn gấp 3 lần trung bình, và ít nhất > 5 lần
        if recent_count > 5 and recent_count > avg_cnt * 3:
            print(f"- Spike: [{recent_count} times] (avg {avg_cnt:.1f}/h): {tmpl}")
            spiked = True
            
    if not spiked:
        print("Không có template nào tăng đột biến.")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python log_analyzer.py <logfile>")
        sys.exit(1)
    main(sys.argv[1])
