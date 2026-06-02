import json
import random
import re
from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig

# 1. Generate Synthetic Nginx Logs (Unstructured & Structured)
ips = ["192.168.1.10", "10.0.0.5", "172.16.0.2", "8.8.8.8"]
urls = ["/api/login", "/api/users", "/home", "/checkout", "/api/logout"]
statuses = [200, 404, 500, 401]

unstructured_logs = []
structured_logs = []

for i in range(100):
    ip = random.choice(ips)
    url = random.choice(urls)
    status = random.choice(statuses)
    bytes_sent = random.randint(100, 5000)
    
    # Unstructured
    u_log = f'{ip} - - [02/Jun/2026:10:00:{i:02d} +0700] "GET {url} HTTP/1.1" {status} {bytes_sent}'
    unstructured_logs.append(u_log)
    
    # Structured JSON
    s_log = json.dumps({
        "ip": ip,
        "time": f"02/Jun/2026:10:00:{i:02d} +0700",
        "method": "GET",
        "url": url,
        "status": status,
        "bytes": bytes_sent
    })
    structured_logs.append(s_log)

# Lưu log ra file (Bonus 1)
with open("nginx_unstructured.log", "w") as f:
    f.write("\n".join(unstructured_logs))
    
with open("nginx_structured.log", "w") as f:
    f.write("\n".join(structured_logs))

print("=== BONUS 1 & 2: Compare Structured vs Unstructured with Drain3 ===")

def parse_with_drain(logs, name):
    config = TemplateMinerConfig()
    config.drain_sim_th = 0.4
    miner = TemplateMiner(config=config)
    for log in logs:
        miner.add_log_message(log)
    
    print(f"\n[{name}] Total lines: {len(logs)}")
    print(f"[{name}] Unique templates: {len(miner.drain.clusters)}")
    for cluster in miner.drain.clusters:
        print(f"  - {cluster.get_template()}")

# Run Drain3 on both
parse_with_drain(unstructured_logs, "Unstructured Nginx")
parse_with_drain(structured_logs, "Structured JSON Nginx")

print("\nNhận xét: JSON log tạo ra rất nhiều template rác hoặc gom nhóm không tốt vì Drain3 coi toàn bộ format JSON như là văn bản và thay thế lung tung. Unstructured Plain Text lại được Drain3 phân tích rất tốt (ẩn IP, timestamp, byte size) do Drain3 tối ưu cho plain text.")


print("\n=== BONUS 3: Regex Parser vs Drain3 ===")

# Regex Parser
regex_pattern = re.compile(r'(?P<ip>\S+) - - \[(?P<time>.*?)\] "(?P<method>\S+) (?P<url>\S+) HTTP/1.1" (?P<status>\d{3}) (?P<bytes>\d+)')

regex_parsed_count = 0
for log in unstructured_logs:
    match = regex_pattern.match(log)
    if match:
        regex_parsed_count += 1

print(f"Regex Parser matched {regex_parsed_count}/{len(unstructured_logs)} lines perfectly.")
print("Ưu điểm Regex: Trích xuất chính xác 100% các field (IP, url, status) nếu biết trước định dạng.")
print("Nhược điểm Regex: Phải viết tay pattern. Nếu format Nginx đổi sang Apache, code sẽ gãy. Drain3 thì tự động thích ứng với mọi format.")
