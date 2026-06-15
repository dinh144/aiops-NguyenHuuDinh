from playwright.sync_api import sync_playwright
import time

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_viewport_size({"width": 1920, "height": 1080})
        
        # Screenshot Prometheus Alerts
        print("Navigating to Prometheus Alerts...")
        page.goto("http://localhost:9090/alerts")
        time.sleep(3)
        page.screenshot(path="bonus_prometheus_alerts.png")
        print("Saved bonus_prometheus_alerts.png")
        
        # Screenshot Prometheus Graph
        print("Navigating to Prometheus Graph...")
        # Point the graph to the end of the data generation window: 2026-06-07 23:59
        page.goto("http://localhost:9090/graph?g0.expr=rate(http_requests_total%5B1h%5D)&g0.tab=0&g0.stacked=0&g0.show_exemplars=0&g0.range_input=1w&g0.end_input=2026-06-08%2000%3A00%3A00")
        time.sleep(3)
        page.screenshot(path="bonus_prometheus_graph.png")
        print("Saved bonus_prometheus_graph.png")

        # Screenshot Grafana
        print("Navigating to Grafana Dashboard...")
        page.goto("http://localhost:3000/d/ffp7iz9x7ftvkb/slo-dashboard")
        time.sleep(5)
        page.screenshot(path="bonus_grafana.png")
        print("Saved bonus_grafana.png")
        
        browser.close()

if __name__ == "__main__":
    main()
