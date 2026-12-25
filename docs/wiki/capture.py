"""Capture the wiki screenshots from the local lab stack (throwaway lab logins only).

    pip install playwright   # uses the installed Google Chrome
    python docs/wiki/capture.py
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent / "img"
GRAFANA = "http://localhost:3002"
LANGFUSE = "http://localhost:3003"
PROMETHEUS = "http://localhost:9090"


def shot(page, url, name, height=900, wait=7000):
    page.set_viewport_size({"width": 1500, "height": height})
    page.goto(url)
    page.wait_for_timeout(wait)
    page.screenshot(path=OUT / f"{name}.png")
    print(name)


def main():
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page()

        page.goto(f"{GRAFANA}/login")
        page.fill("input[name=user]", "admin")
        page.fill("input[name=password]", "slo-lab")
        page.click("button[type=submit]")
        page.wait_for_timeout(3000)

        shot(page, f"{GRAFANA}/d/invoice-slo?from=now-30m&to=now&kiosk", "slo-dashboard", 1100)
        shot(page, f"{GRAFANA}/d/llm-cost-latency?from=now-2d&to=now&kiosk", "llm-dashboard", 1100)
        shot(page, f"{GRAFANA}/d/invoice-prom-overview?from=now-30m&to=now&kiosk", "prometheus-overview", 1100)
        shot(page, f"{GRAFANA}/d/invoice-app-usecases?from=now-30m&to=now&kiosk", "app-usecases", 1100)
        shot(page, f"{GRAFANA}/alerting/list?view=list", "alerts", 900)
        shot(page, f"{PROMETHEUS}/targets", "prometheus-targets", 800, 3000)

        page.goto(f"{LANGFUSE}/auth/sign-in")
        page.wait_for_timeout(3000)
        page.fill("input[name=email]", "lab@example.com")
        page.fill("input[type=password]", "llm-lab-password")
        page.keyboard.press("Enter")
        page.wait_for_timeout(5000)

        traces = f"{LANGFUSE}/project/invoice-lab/traces"
        shot(page, traces, "langfuse-traces")
        for name, level in (("langfuse-trace-ok", "DEFAULT"), ("langfuse-trace-error", "ERROR")):
            trace = page.request.get(
                f"{LANGFUSE}/api/public/observations?type=GENERATION&limit=100",
                headers={"Authorization": "Basic cGstbGYtbGFiOnNrLWxmLWxhYg=="},  # pk-lf-lab:sk-lf-lab
            ).json()["data"]
            trace_id = next(o["traceId"] for o in trace if o["level"] == level)
            shot(page, f"{traces}/{trace_id}", name)

        browser.close()


if __name__ == "__main__":
    main()
