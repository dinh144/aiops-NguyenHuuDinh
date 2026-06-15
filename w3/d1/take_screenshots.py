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
        # A simple query that shows something from the replay
        page.goto("http://localhost:9090/graph?g0.expr=rate(http_requests_total[5m])&g0.tab=0&g0.stacked=0&g0.show_exemplars=0&g0.range_input=1h")
        time.sleep(3)
        page.screenshot(path="bonus_prometheus_graph.png")
        print("Saved bonus_prometheus_graph.png")
        
        browser.close()

if __name__ == "__main__":
    main()
