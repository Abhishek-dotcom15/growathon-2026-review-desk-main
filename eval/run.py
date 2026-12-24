"""Run the same intake, controller and evidence validation used by the browser."""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import tempfile
import time

from feedback.classifier import get_provider
from feedback.intake import prepare_batch
from feedback.runner import analyze_run
from feedback.store import Store
from feedback.taxonomy import CATEGORIES

HERE = Path(__file__).resolve().parent
LABELS = ("positive", "negative", "mixed", "neutral")


def as_batch(records):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["review_id", "text"])
    writer.writerows((r["id"], r["text"]) for r in records)
    return prepare_batch(buf.getvalue().encode("utf-8"))


def scores(tp, fp, fn):
    return {"tp": tp, "fp": fp, "fn": fn, "support": tp + fn,
            "precision": round(tp / (tp + fp), 4) if tp + fp else 0,
            "recall": round(tp / (tp + fn), 4) if tp + fn else 0,
            "f1": round(2 * tp / (2 * tp + fp + fn), 4) if 2 * tp + fp + fn else 0}


def label_scores(actual, predicted, possible):
    totals = {}
    for key in possible:
        tp = sum(key in a and key in p for a, p in zip(actual, predicted))
        fp = sum(key not in a and key in p for a, p in zip(actual, predicted))
        fn = sum(key in a and key not in p for a, p in zip(actual, predicted))
        totals[key] = scores(tp, fp, fn)
    return totals


def bind_checkpoint(store, identity):
    """A checkpoint belongs to one frozen gold set and one provider version."""
    with store.transaction() as db:
        db.execute("CREATE TABLE IF NOT EXISTS eval_identity (id INTEGER PRIMARY KEY, signature TEXT NOT NULL)")
        record = db.execute("SELECT signature FROM eval_identity WHERE id=1").fetchone()
        signature = json.dumps(identity, sort_keys=True)
        if record is None:
            if db.execute("SELECT 1 FROM runs LIMIT 1").fetchone():
                raise ValueError("Choose a new evaluation checkpoint; this database already contains other runs.")
            db.execute("INSERT INTO eval_identity VALUES(1,?)", (signature,))
        elif record[0] != signature:
            raise ValueError("The model, version or frozen datasets changed. Choose a new --checkpoint path.")


class PacedProvider:
    """Keep request starts apart, including a repair or transport retry."""
    def __init__(self, provider, min_interval):
        self.provider = provider
        self.meta = provider.meta
        self.interval = min_interval
        self.next_start = 0

    def preflight(self):
        self.provider.preflight()

    @property
    def last_usage(self):
        return self.provider.last_usage

    def classify(self, review_id, text, repair=None):
        wait = self.next_start - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.next_start = time.monotonic() + self.interval
        return self.provider.classify(review_id, text, repair=repair)


def evaluate_set(gold, provider, store):
    batch = as_batch(gold)
    matching = [r for r in store.list_runs() if r["fingerprint"] == batch["fingerprint"]
                and all(r[k] == provider.meta[k] for k in ("provider", "model", "version"))]
    run_id = matching[0]["id"] if matching else store.create_run(batch, provider.meta, sample=True)
    report = analyze_run(store, run_id, provider)
    if report["run"]["status"] != "completed":
        run = report["run"]
        finished = sum(r["state"] == "analyzed" for r in report["reviews"])
        raise SystemExit(f"Evaluation paused ({run['reason']}). {finished}/{len(gold)} analyzed "
                         "in this partition. Incomplete runs do not produce benchmark scores.")
    states = [r["state"] for r in report["reviews"]]
    predicted = [r.get("sentiment") or "abstain" for r in report["reviews"]]
    expected = [r["sentiment"] for r in gold]
    actual_cats, pred_cats, errors = [], [], []
    block_actual, block_pred = [], []
    for record, review, label in zip(gold, report["reviews"], predicted):
        negative = lambda obs: {o["category"] for o in obs if o["polarity"] == "negative"}
        a, b = negative(record["observations"]), negative(review["observations"])
        actual_cats.append(a)
        pred_cats.append(b)
        block_actual.append({o["category"] for o in record["observations"] if o["blocked"]})
        block_pred.append({o["category"] for o in review["observations"] if o["blocked"]})
        if record["sentiment"] != label or a != b or block_actual[-1] != block_pred[-1]:
            errors.append(dict(id=record["id"], text=record["text"], expected=record["sentiment"],
                               predicted=label, expected_complaints=sorted(a), predicted_complaints=sorted(b),
                               expected_blockers=sorted(block_actual[-1]), predicted_blockers=sorted(block_pred[-1]),
                               evidence=review["observations"], state=review["state"], reason=review["reason"]))
    sentiments = label_scores([{x} for x in expected], [{x} for x in predicted], LABELS)
    categories = label_scores(actual_cats, pred_cats, CATEGORIES)
    def micro(details):
        return scores(*(sum(row[k] for row in details.values()) for k in ("tp", "fp", "fn")))
    analyzed = states.count("analyzed")
    return dict(size=len(gold), analyzed=analyzed, coverage=round(analyzed / len(gold), 4),
                needs_inspection=states.count("needs_inspection"), states=dict(Counter(states)),
                run_status=report["run"]["status"], run_reason=report["run"]["reason"],
                attempts=report["run"]["calls"], tokens=report["run"].get("tokens", 0),
                sentiment_macro_f1=round(sum(v["f1"] for v in sentiments.values()) / len(LABELS), 4),
                sentiments=sentiments, complaint_micro=micro(categories), categories=categories,
                blocker_micro=micro(label_scores(block_actual, block_pred, CATEGORIES)), errors=errors)


def load_records(name):
    return [json.loads(line) for line in (HERE / name).read_text(encoding="utf8").splitlines() if line]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["local", "gemini", "openai"], default="local")
    parser.add_argument("--dataset", choices=["holdout", "field-check"], default="holdout",
                        help="Choose the original labels or the separately authored bilingual verification set.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", action="store_true",
                        help="Compare the offline scores and individual decisions with the saved output.")
    parser.add_argument("--checkpoint", type=Path, help="SQLite checkpoint. Cloud runs default to .local/eval-<provider>.sqlite3.")
    parser.add_argument("--min-interval", type=float, help="Minimum seconds between cloud requests (default 6.5).")
    opts = parser.parse_args()
    if opts.verify and opts.provider != "local":
        parser.error("--verify checks deterministic local results")
    provider = get_provider(opts.provider)
    provider.preflight()
    interval = opts.min_interval if opts.min_interval is not None else (0 if opts.provider == "local" else 6.5)
    if not math.isfinite(interval) or interval < 0:
        parser.error("--min-interval must be a finite nonnegative number")
    provider = PacedProvider(provider, interval)
    gold_file = opts.dataset + ".jsonl"
    gold = load_records(gold_file)
    data = {"provider": provider.meta, "measured_at": datetime.now(timezone.utc).isoformat(),
            "holdout_sha256": hashlib.sha256((HERE / gold_file).read_bytes()).hexdigest(),
            "challenge_sha256": hashlib.sha256((HERE / "challenge.jsonl").read_bytes()).hexdigest()}
    dataset_suffix = "" if opts.dataset == "holdout" else "-" + opts.dataset
    checkpoint = opts.checkpoint
    if checkpoint is None and opts.provider != "local":
        checkpoint = HERE.parent / ".local" / f"eval-{opts.provider}{dataset_suffix}.sqlite3"
    with tempfile.TemporaryDirectory() as folder:
        store = Store(checkpoint or Path(folder) / "eval.sqlite3")
        if checkpoint:
            print(f"Resumable checkpoint: {checkpoint}", flush=True)
        bind_checkpoint(store, {key: data[key] for key in ("provider", "holdout_sha256", "challenge_sha256")})
        for language in ("en", "es"):
            result = evaluate_set([r for r in gold if r["language"] == language], provider, store)
            data[language] = result
            print(f"{language}: {result['analyzed']}/{result['size']} analyzed; "
                  f"sentiment macro-F1 {result['sentiment_macro_f1']}; "
                  f"complaint micro-F1 {result['complaint_micro']['f1']}; {result['run_status']}", flush=True)
        result = evaluate_set(load_records("challenge.jsonl"), provider, store)
        data["challenge"] = {key: result[key] for key in ("size", "states", "errors")}
    output = opts.output or HERE / f"results-{opts.provider}{dataset_suffix}.json"
    if opts.verify:
        recorded = json.loads(output.read_text(encoding="utf8"))
        for result in (recorded, data):
            result.pop("measured_at", None)
        if recorded != data:
            raise SystemExit(f"Offline predictions or scores differ from {output}")
        print(f"Verified {output}")
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=output.parent,
                                     suffix=".tmp", delete=False) as file:
        temporary = Path(file.name)
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")
    temporary.replace(output)
    print(f"Saved {output}")


if __name__ == "__main__":
    main()
