"""Run the real InvoiceProcessor against a fake OpenAI endpoint to produce traces.

Latency, token counts and failures are invented; the tracing code is the real one.
"""

import json
import os
import random
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

# model -> (min seconds, max seconds, failure ratio)
MODELS = {"gpt-4o": (1.0, 4.0, 0.05), "gpt-4o-mini": (0.3, 1.5, 0.15)}

INVOICE = {
    "invoice_details": {"invoice_number": "LAB-1", "date": "2026-01-01"},
    "vendor": {"name": "Example Vendor"},
    "customer": {"name": "Example Customer"},
    "items": [{"description": "Item", "quantity": 1, "unit_price": 100, "subtotal": 100, "total": 115}],
    "invoice_summary": {"subtotal": 100, "tax": 15, "total": 115},
}


class FakeOpenAI(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        low, high, failure_ratio = MODELS[request["model"]]
        time.sleep(random.uniform(low, high))

        if random.random() < failure_ratio:
            # 400 is not retried by the client, so each failure is one failed trace.
            return self._reply(400, {"error": {"message": "injected failure", "type": "lab"}})

        prompt_tokens, completion_tokens = random.randint(800, 2500), random.randint(150, 600)
        self._reply(200, {
            "id": "chatcmpl-lab",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": request["model"],
            "choices": [{
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": json.dumps(INVOICE)},
            }],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        })

    def _reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOpenAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ["OPENAI_BASE_URL"] = os.environ["OPENAI_API_BASE"] = (
        f"http://127.0.0.1:{server.server_port}/v1"
    )

    from core.langfuse_observability import flush_langfuse
    from invoice_processor import InvoiceProcessor

    # Tracing never fails a request, so check Langfuse up front.
    health = f"{os.environ['LANGFUSE_HOST']}/api/public/health"
    for attempt in range(60):
        try:
            urllib.request.urlopen(health, timeout=2)
            break
        except OSError:
            if attempt == 59:
                raise SystemExit(f"Langfuse is not reachable at {health}")
            time.sleep(2)

    # The fake OpenAI endpoint never looks at the picture, so a blank one is enough.
    image_path = os.path.join(tempfile.gettempdir(), "blank-invoice.png")
    Image.new("RGB", (100, 100), "white").save(image_path)

    requests = int(os.getenv("DEMO_REQUESTS", "40"))
    failures = 0
    for number in range(requests):
        os.environ["INVOICE_MODEL"] = random.choice(list(MODELS))
        try:
            InvoiceProcessor().process_invoice(
                image_path,
                user_id=f"lab-user-{number % 3}",
                session_id="llm-lab",
            )
        except Exception as exc:
            failures += 1
            print(f"request {number}: {type(exc).__name__}")

    flush_langfuse()
    print(f"sent {requests} requests, {failures} failed")


if __name__ == "__main__":
    main()
