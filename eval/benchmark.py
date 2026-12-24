"""Time the maximum-size preview and a ten-review run, three times each."""

from argparse import ArgumentParser
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from eval.run import as_batch, load_records
from feedback.classifier import get_provider
from feedback.runner import analyze_run
from feedback.store import Store


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["local", "gemini", "openai"], default="local")
    args = parser.parse_args()
    provider = get_provider(args.provider)
    records = load_records("holdout.jsonl")
    preview, analysis = [], []
    with TemporaryDirectory() as folder:
        store = Store(Path(folder) / "benchmark.sqlite3")
        for _ in range(3):
            start = perf_counter()
            as_batch(records[:50])
            preview.append(perf_counter() - start)
            batch = as_batch(records[:10])
            run = store.create_run(batch, provider.meta, sample=True)
            start = perf_counter()
            report = analyze_run(store, run, provider)
            if report["run"]["status"] != "completed":
                raise SystemExit(report["run"]["reason"])
            analysis.append(perf_counter() - start)
    result = {"provider": provider.meta, "utc": datetime.now(timezone.utc).isoformat(),
              "python": platform.python_version(), "machine": f"{platform.system()} {platform.machine()}",
              "measurement": "CSV construction + intake for 50 rows, controller + SQLite + report for 10 rows",
              "preview_seconds": preview, "analysis_seconds": analysis,
              "preview_median": median(preview), "analysis_median": median(analysis)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
