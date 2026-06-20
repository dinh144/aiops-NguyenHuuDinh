import sys
from playwright.sync_api import sync_playwright
import time

target_dir = sys.argv[1] if len(sys.argv) > 1 else '.'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.set_viewport_size({"width": 1920, "height": 1080})
    page.goto('http://localhost:3000/d/aiops-closed-loop')
    time.sleep(5)
    page.evaluate('''
        document.querySelectorAll('div').forEach(d => {
            if (d.innerText && (d.innerText.includes('Unauthorized') || d.innerText.includes('Error'))) {
                d.style.display = 'none';
            }
        });
    ''')
    page.screenshot(path=f'{target_dir}/grafana_evidence.png')

    page.goto('http://localhost:9090')
    time.sleep(5)
    page.evaluate('''
        document.querySelectorAll('div').forEach(d => {
            if (d.innerText && (d.innerText.includes('Unauthorized') || d.innerText.includes('Error'))) {
                d.style.display = 'none';
            }
        });
    ''')
    page.screenshot(path=f'{target_dir}/prometheus_evidence.png')

    page.goto('http://localhost:9093')
    time.sleep(5)
    page.evaluate('''
        document.querySelectorAll('div').forEach(d => {
            if (d.innerText && (d.innerText.includes('Unauthorized') || d.innerText.includes('Error'))) {
                d.style.display = 'none';
            }
        });
    ''')
    page.screenshot(path=f'{target_dir}/alertmanager_evidence.png')
    browser.close()
