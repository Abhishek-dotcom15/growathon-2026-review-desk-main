"""Local browser interface for Review Desk. Run with python app.py."""

import argparse
import os
import threading
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from feedback.classifier import ProviderError, get_provider
from feedback.intake import prepare_batch
from feedback.report import compare_periods, render_markdown
from feedback.runner import analyze_run
from feedback.store import Store


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "web"
MAX_UPLOAD = 1024 * 1024
PROVIDERS = {"local", "gemini", "openai"}


class Correction(BaseModel):
    review_id: str = Field(max_length=20)
    observation_index: int = Field(ge=0)
    category: str
    polarity: str
    reason: str = Field(min_length=1, max_length=500)
    revision: int = Field(ge=1)


class Periods(BaseModel):
    start1: str
    end1: str
    start2: str
    end2: str
    revision: int = Field(ge=1)


def create_app(db_path=None):
    app = FastAPI(title="Review Desk", docs_url=None, redoc_url=None, openapi_url=None)
    path = Path(db_path or os.getenv("FEEDBACK_DB") or ROOT / ".local" / "reviews.sqlite3")
    path.parent.mkdir(parents=True, exist_ok=True)
    store = Store(path)
    workers = set()
    worker_errors = {}
    lock = threading.Lock()

    @app.middleware("http")
    async def local_browser(request: Request, call_next):
        # Reject DNS rebinding and cross-origin browser writes, even simple form posts.
        if request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
            return JSONResponse({"detail": "Use the local workspace address."}, status_code=403)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            fetch_site = request.headers.get("sec-fetch-site")
            if fetch_site == "cross-site" or (origin and origin != f"{request.url.scheme}://{request.url.netloc}"):
                return JSONResponse({"detail": "Open this action from your local workspace."}, status_code=403)
            referer = request.headers.get("referer")
            if referer and urlsplit(referer).netloc != request.url.netloc:
                return JSONResponse({"detail": "Open this action from your local workspace."}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "The requested record is unavailable."}, status_code=404)

    @app.exception_handler(ProviderError)
    async def provider_error(request, exc):
        return JSONResponse({"detail": exc.code}, status_code=400)

    @app.get("/")
    def home():
        return FileResponse(ASSETS / "index.html")

    app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")

    @app.get("/api/sample.csv")
    def sample_file():
        return FileResponse(ROOT / "data" / "sample.csv", media_type="text/csv", filename="sample.csv")

    async def batch_from(request, sample):
        if sample:
            return prepare_batch((ROOT / "data" / "sample.csv").read_bytes())
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_UPLOAD:
                raise HTTPException(413, "CSV exceeds 1 MiB. Split the batch into smaller files.")
            data.extend(chunk)
        return prepare_batch(bytes(data))

    @app.post("/api/preview")
    async def preview(request: Request, sample: bool = False):
        batch = await batch_from(request, sample)
        return {"rows": batch["rows"], "reviews": [
            {k: r.get(k) for k in ("review_id", "row_no", "text", "date")}
            for r in batch["reviews"]
        ]}

    @app.get("/api/runs")
    def list_runs():
        return store.list_runs()

    @app.post("/api/runs")
    async def create_run(request: Request, provider: str = "local", sample: bool = False):
        if provider not in PROVIDERS:
            raise HTTPException(400, "Unknown analysis model.")
        batch = await batch_from(request, sample)
        model = get_provider(provider)
        if batch["reviews"]:
            model.preflight()
        run_id = store.create_run(batch, model.meta, sample=sample)
        return {"id": run_id}

    @app.post("/api/runs/{run_id}/analyze")
    def start(run_id: str):
        run = store.state(run_id)["run"]
        with lock:
            if run_id in workers:
                return {"started": False}
            if run["status"] == "completed":
                return {"started": False}
            model = get_provider(run["provider"], version=run["version"])
            workers.add(run_id)
            worker_errors.pop(run_id, None)

        def work():
            try:
                analyze_run(store, run_id, model)
            except (ValueError, ProviderError) as exc:
                with lock:
                    worker_errors[run_id] = exc.code if isinstance(exc, ProviderError) else str(exc)
            except Exception:
                with lock:
                    worker_errors[run_id] = "Analysis stopped unexpectedly. Open the saved run to resume."
            finally:
                with lock:
                    workers.discard(run_id)

        threading.Thread(target=work, name="feedback-analysis", daemon=True).start()
        return {"started": True}

    @app.get("/api/runs/{run_id}/progress")
    def progress(run_id: str):
        with lock:
            active = run_id in workers
            error = worker_errors.get(run_id)
        state = store.state(run_id)
        counts = Counter(r["state"] for r in state["reviews"])
        return {"run": state["run"], "states": counts, "eligible": len(state["reviews"]),
                "active": active, "error": error}

    def get_report(run_id, revision=None):
        return store.snapshot(run_id) if revision is None else store.get_snapshot(run_id, revision)

    @app.get("/api/runs/{run_id}/report")
    def report(run_id: str, revision: int | None = None):
        return get_report(run_id, revision)

    @app.get("/api/runs/{run_id}/export")
    def export_report(run_id: str, revision: int | None = None):
        report = get_report(run_id, revision)
        filename = f"review-desk-{report['run']['id'][:10]}-r{report['revision']}.md"
        return Response(render_markdown(report), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    @app.get("/api/runs/{run_id}/revisions")
    def revisions(run_id: str):
        return store.revisions(run_id)

    @app.post("/api/runs/{run_id}/correct")
    def correct(run_id: str, edit: Correction):
        return store.correct(run_id, edit.review_id, edit.observation_index, edit.category,
                             edit.polarity, edit.reason, expected_revision=edit.revision)

    @app.post("/api/runs/{run_id}/compare")
    def compare(run_id: str, periods: Periods):
        return compare_periods(get_report(run_id, periods.revision), periods.start1,
                               periods.end1, periods.start2, periods.end2)

    @app.delete("/api/runs/{run_id}")
    def delete(run_id: str):
        with lock:
            if run_id in workers:
                raise HTTPException(409, "Wait for this analysis to finish before deleting it.")
            store.delete_run(run_id)
            worker_errors.pop(run_id, None)
        return {"deleted": True}

    return app


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="Open the local Review Desk workspace.")
    parser.add_argument("--port", type=int, default=8764)
    args = parser.parse_args()
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, access_log=False)
