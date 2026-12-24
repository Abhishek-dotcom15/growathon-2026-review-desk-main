"""Vercel single-function entrypoint. No disk-backed or shared visitor state."""

import json
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from feedback.hosted import SAMPLE, bundle, intake, operate, prepare
from feedback.intake import MAX_BYTES


ROOT = Path(__file__).resolve().parents[1]
MAX_RESPONSE = 4_000_000
MAX_CHECKPOINT = 3_800_000
SECURITY_POLICY = ("default-src 'self'; script-src 'self'; style-src 'self'; "
                   "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                   "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")


class handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # No request bodies, review text, URLs with query values, or credentials in application logs.
        pass

    def reply(self, code, content, media_type, encoding=None):
        self.send_response(code)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(content)))
        if encoding:
            self.send_header("Content-Encoding", encoding)
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", SECURITY_POLICY)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def reply_json(self, code, data):
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        encoding = None
        if len(body) >= 32768 and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gzip.compress(body, compresslevel=3)
            encoding = "gzip"
        if len(body) > MAX_RESPONSE:
            self.reply_json(413, {"detail": "This report exceeds the hosted size limit. Split the CSV into smaller batches."})
            return
        self.reply(code, body, "application/json; charset=utf-8", encoding)

    def dispatch(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        # Vercel's rewrite supplies the api path; direct requests use PATH_INFO.
        path = "/api/" + query["route"][0].strip("/") if "route" in query else url.path
        if self.command in ("GET", "HEAD"):
            if path == "/api/health":
                self.reply_json(200, {"service": "review-desk", "mode": "stateless", "storage": "browser"})
            elif path == "/api/sample.csv":
                self.reply(200, SAMPLE.read_bytes(), "text/csv; charset=utf-8")
            elif getattr(self.server, "serve_ui", False):
                self.serve_asset(path)
            else:
                self.reply_json(404, {"detail": "Unknown endpoint."})
            return
        origin = self.headers.get("Origin")
        if self.headers.get("Sec-Fetch-Site") == "cross-site" or (
                origin and urlsplit(origin).netloc != self.headers.get("Host")):
            self.reply_json(403, {"detail": "Open this action on the workspace site."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.reply_json(400, {"detail": "Invalid request length."})
            return
        is_checkpoint = path in {"/api/hosted/step", "/api/hosted/correct", "/api/hosted/compare"}
        cap = MAX_CHECKPOINT if is_checkpoint else MAX_BYTES
        if not 0 <= length <= cap:
            self.reply_json(413, {"detail": "Hosted checkpoint exceeds its size limit. Split the original batch."
                             if is_checkpoint else "Request exceeds 1 MiB. Split the batch into smaller files."})
            return
        body = self.rfile.read(length)
        sample = query.get("sample", ["false"])[0] == "true"
        try:
            if path == "/api/hosted/preview":
                data = intake(body, sample)
            elif path == "/api/hosted/prepare":
                data = bundle(prepare(body, sample))
            elif path in {"/api/hosted/step", "/api/hosted/correct", "/api/hosted/compare"}:
                try:
                    payload = json.loads(body)
                except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
                    raise ValueError("Send a valid workspace JSON request.") from None
                data = operate(path.rsplit("/", 1)[-1], payload)
            else:
                self.reply_json(404, {"detail": "Unknown endpoint."})
                return
            self.reply_json(200, data)
        except (ValueError, OverflowError, RecursionError) as error:
            self.reply_json(400, {"detail": str(error)[:180]})

    def serve_asset(self, path):
        # Local hosted-mode emulator only. Vercel serves this build's public
        # directory directly, including byte-range support for the MP4.
        output = (ROOT / "public").resolve()
        asset = (output / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
        if not asset.is_relative_to(output) or not asset.is_file():
            self.reply_json(404, {"detail": "Unknown asset. Run node build-hosted.mjs to generate the hosted UI."})
            return
        self.reply(200, asset.read_bytes(), mimetypes.guess_type(asset)[0] or "application/octet-stream")

    do_GET = dispatch
    do_HEAD = dispatch
    do_POST = dispatch


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Serve the hosted workspace locally.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    server.serve_ui = True
    server.serve_forever()
