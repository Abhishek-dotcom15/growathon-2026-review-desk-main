"""Isolated browser test server with a real local model and a controlled cloud outage."""

import argparse
from pathlib import Path
import sys
import threading

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app as web
from feedback.classifier import ProviderError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--database", required=True)
    args = parser.parse_args()
    actual_provider = web.get_provider
    outage = {"delivered": False}

    class OutageFixture:
        meta = {"provider": "gemini", "model": "qa-simulated-outage", "version": "test-1"}

        def preflight(self):
            return None

        def classify(self, review_id, text, repair=None):
            if review_id == "R02" and not outage["delivered"]:
                outage["delivered"] = True
                raise ProviderError("quota_exhausted")
            return actual_provider("local").classify(review_id, text, repair)

    def provider(name, version=None):
        return OutageFixture() if name == "gemini" else actual_provider(name, version=version)

    web.get_provider = provider
    server = uvicorn.Server(uvicorn.Config(web.create_app(args.database), host="127.0.0.1",
                            port=args.port, access_log=False, log_level="warning"))

    def stop_on_disconnect():
        sys.stdin.buffer.read()
        server.should_exit = True

    threading.Thread(target=stop_on_disconnect, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
