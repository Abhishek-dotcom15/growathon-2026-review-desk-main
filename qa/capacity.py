"""Run a full-size synthetic batch on the desktop controller and a hosted endpoint."""

import argparse
import csv
from datetime import datetime, timezone
import gzip
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from feedback.classifier import get_provider
from feedback.intake import prepare_batch
from feedback.runner import analyze_run
from feedback.store import Store


def fixture():
    with (ROOT / "data/sample.csv").open(encoding="utf8", newline="") as source:
        seeds = list(csv.DictReader(source))[:6]
    content = io.StringIO(newline="")
    writer = csv.writer(content)
    writer.writerow(("review_id", "text", "date"))
    filler = "The catalog lists navy, ivory and gray fabric swatches. "
    for index in range(50):
        seed = seeds[index % len(seeds)]
        prefix = f"{seed['text']} Order note {index + 1}. "
        text = (prefix + filler * 40)[:1999] + "."
        assert len(text) == 2000
        writer.writerow((f"capacity-{index + 1}", text, seed["date"]))
    return content.getvalue().encode("utf8")


def post(origin, route, body, content_type):
    req = Request(origin.rstrip("/") + "/api/hosted/" + route, data=body,
                  headers={"Content-Type": content_type, "Accept-Encoding": "gzip"})
    with urlopen(req, timeout=60) as response:
        raw = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", help="A hosted emulator or the signed-out production site")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    csv_bytes = fixture()
    with TemporaryDirectory() as folder:
        provider = get_provider("local")
        store = Store(Path(folder) / "bench.sqlite3")
        started = perf_counter()
        intake = prepare_batch(csv_bytes)
        assert len(intake["reviews"]) == 50 and all(len(r["text"]) == 2000 for r in intake["reviews"])
        run_id = store.create_run(intake, provider.meta)
        local = analyze_run(store, run_id, provider)
        desktop_seconds = perf_counter() - started

    started = perf_counter()
    result = post(args.origin, "prepare", csv_bytes, "text/csv")
    prior = result["document"]["processed"]
    assert prior == 0
    steps = []
    while prior < 50:
        mark = perf_counter()
        body = json.dumps({"document": result["document"]}, separators=(",", ":")).encode()
        result = post(args.origin, "step", body, "application/json")
        steps.append(round(perf_counter() - mark, 3))
        processed = result["document"]["processed"]
        assert prior < processed <= 50
        prior = processed
    wall = perf_counter() - started
    public = result["report"]
    for key in ("sentiments", "coverage", "complaint_count", "praise_count", "cards"):
        assert local[key] == public[key], key
    assert local["run"]["version"] == public["run"]["version"]
    assert public["run"]["status"] == "completed" and public["coverage"]["analyzed"] == 50
    for public_row, local_row in zip(public["reviews"], local["reviews"], strict=True):
        for key in ("review_id", "state", "sentiment", "observations"):
            assert public_row[key] == local_row[key], (public_row["review_id"], key)
    evidence = dict(measured_at=datetime.now(timezone.utc).isoformat(), origin=args.origin,
                    model=public["run"]["model"], version=public["run"]["version"], bytes_csv=len(csv_bytes),
                    rows=50, chars_per_review=2000, public_seconds=round(wall, 3),
                    desktop_seconds=round(desktop_seconds, 3), requests=1 + len(steps), step_seconds=steps,
                    coverage=public["coverage"], categories={c["category"]: c["count"] for c in public["cards"]},
                    sentiments=public["sentiments"], complaint_reviews=public["complaint_count"],
                    praise_reviews=public["praise_count"])
    output = json.dumps(evidence, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf8")
    print(output, end="")


if __name__ == "__main__":
    main()
