"""Stateless hosted operations. A browser owns the replay inputs and report revisions."""

from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
import re
from uuid import uuid4

from .classifier import get_provider, validate_result
from .intake import MAX_ROWS, MAX_TEXT, fits_redacted_limit, prepare_batch, redact
from .report import build_report, compare_periods, render_markdown
from .taxonomy import CATEGORIES


SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample.csv"
MODEL = get_provider("local")
STEP = 8
MAX_EDITS = 64
INTAKE_REASONS = {
    "accepted": {None, "invalid_date_excluded_from_trends"},
    "duplicate": {"repeated_id_and_text"},
    "conflict": {"same_id_changed_text"},
    "invalid": {"empty_text", "text_over_2000"},
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def require(predicate, message="Invalid saved workspace data."):
    if not predicate:
        raise ValueError(message)


def checked_int(value, lower, upper):
    require(type(value) is int and lower <= value <= upper)
    return value


def stamp(value):
    require(isinstance(value, str) and len(value) <= 40)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("Invalid saved timestamp.") from None
    require(parsed.tzinfo is not None)
    return value


def intake(data, sample=False):
    batch = prepare_batch(SAMPLE.read_bytes() if sample else data)
    return {"rows": batch["rows"], "reviews": [
        {key: r[key] for key in ("row_no", "review_id", "text", "date")} for r in batch["reviews"]
    ]}


def prepare(data, sample=False):
    at = now()
    return {"id": uuid4().hex, "sample": sample, "created_at": at, "updated_at": at,
            "version": MODEL.meta["version"], "processed": 0, "revision": 1,
            "changes": [], "committed": [], **intake(data, sample)}


def saved_model(doc):
    version = doc["version"]
    require(isinstance(version, str))
    return MODEL if version == MODEL.meta["version"] else get_provider("local", version=version)


def validate_document(doc):
    require(isinstance(doc, dict))
    fields = {"id", "sample", "created_at", "updated_at", "version", "processed", "revision",
              "changes", "rows", "reviews"}
    require(doc.keys() == fields or doc.keys() == fields | {"committed"})
    require(isinstance(doc["id"], str) and re.fullmatch("[0-9a-f]{32}", doc["id"]))
    require(type(doc["sample"]) is bool)
    saved_model(doc)
    stamp(doc["created_at"])
    stamp(doc["updated_at"])
    rows, reviews, changes = doc["rows"], doc["reviews"], doc["changes"]
    require(isinstance(rows, list) and len(rows) <= MAX_ROWS and isinstance(reviews, list))
    require(isinstance(changes, list) and len(changes) <= MAX_EDITS)
    n = checked_int(doc["processed"], 0, len(reviews))
    checked_int(doc["revision"], 1, MAX_ROWS + MAX_EDITS + 2)
    require(n == len(reviews) or n % STEP == 0)
    require(doc["revision"] == 1 + (n + STEP - 1) // STEP + len(changes))
    accepted = []
    for index, row in enumerate(rows, 1):
        require(isinstance(row, dict) and row.keys() == {"row_no", "review_id", "bucket", "reason"})
        checked_int(row["row_no"], index, index)
        bucket, reason, ref = row["bucket"], row["reason"], row["review_id"]
        require(isinstance(bucket, str) and bucket in INTAKE_REASONS)
        require(reason is None or isinstance(reason, str))
        require(reason in INTAKE_REASONS[bucket])
        if bucket == "accepted":
            require(ref == f"R{len(accepted)+1:02}")
            accepted.append((index, ref))
        elif bucket == "invalid":
            require(ref is None)
        else:
            require(any(ref == seen for _, seen in accepted))
    require(len(reviews) == len(accepted))
    for r, (row_no, ref) in zip(reviews, accepted):
        require(isinstance(r, dict) and r.keys() == {"review_id", "row_no", "text", "date"})
        checked_int(r["row_no"], row_no, row_no)
        require(r["review_id"] == ref)
        text, when = r["text"], r["date"]
        require(isinstance(text, str) and bool(text.strip()) and fits_redacted_limit(text, MAX_TEXT)
                and text == redact(text))
        if when is not None:
            require(isinstance(when, str) and len(when) == 10)
            require(date.fromisoformat(when).isoformat() == when)
    if doc["sample"]:
        require({"rows": rows, "reviews": reviews} == intake(b"", True))
    previous_revision = 1
    for change in changes:
        validate_change(change, n, stored=True)
        require(previous_revision < change["revision"] <= doc["revision"])
        previous_revision = change["revision"]
    if "committed" in doc:
        require(isinstance(doc["committed"], list) and len(doc["committed"]) == n)
        for review, checkpoint in zip(reviews, doc["committed"]):
            restore_result(review, checkpoint)
    return doc


def validate_change(change, processed, stored=False):
    fields = {"review_id", "observation_index", "category", "polarity", "reason"}
    if stored:
        fields.update(("revision", "created_at"))
    require(isinstance(change, dict) and change.keys() == fields, "Invalid correction.")
    ref = change["review_id"]
    require(isinstance(ref, str) and ref in {f"R{i:02}" for i in range(1, processed + 1)},
            "Select an analyzed review.")
    checked_int(change["observation_index"], 0, MAX_TEXT)
    require(isinstance(change["category"], str) and change["category"] in CATEGORIES)
    require(change["polarity"] in ("positive", "negative"))
    reason = change["reason"]
    require(isinstance(reason, str) and bool(reason.strip()) and
            (fits_redacted_limit(reason, 500) if stored else len(reason) <= 500),
            "Enter a correction reason of 1–500 characters.")
    if stored:
        checked_int(change["revision"], 2, MAX_ROWS + MAX_EDITS + 2)
        stamp(change["created_at"])
        require(reason == redact(reason))


def classify_review(review, model):
    ref, text = review["review_id"], review["text"]
    repair = None
    for attempt in (1, 2):
        try:
            result = validate_result(ref, text, model.classify(ref, text, repair))
            return {**review, **result, "attempts": attempt}
        except ValueError as error:
            repair = str(error)
    return {**review, "state": "needs_inspection", "observations": [], "language": "und",
            "reason": "failed_evidence_validation", "sentiment": None, "attempts": 2}


def save_result(result, compact=True):
    # The shared validator assigns duplicate quotes to the same first occurrence.
    # Store that source span once per identical judgment.
    spans = [(o["start"], o["end"], o["category"], o["polarity"], o["blocked"])
             for o in result["observations"]]
    if compact:
        spans = list(dict.fromkeys(spans))
    return {"outcome": "abstain" if result["state"] == "needs_inspection" else
            "opinions" if result["observations"] else "neutral",
            "reason_code": result["reason"], "language": result["language"], "attempts": result["attempts"],
            "spans": [list(span) for span in spans]}


def restore_result(review, checkpoint):
    """Validate browser-owned evidence and derive labels again without another inference."""
    require(isinstance(checkpoint, dict) and checkpoint.keys() ==
            {"outcome", "reason_code", "language", "attempts", "spans"})
    attempts = checked_int(checkpoint["attempts"], 1, 2)
    spans, text = checkpoint["spans"], review["text"]
    require(isinstance(spans, list) and len(spans) <= len(text))
    if checkpoint["reason_code"] == "failed_evidence_validation":
        require(checkpoint["outcome"] == "abstain" and checkpoint["language"] == "und" and not spans and attempts == 2)
        return {**review, "state": "needs_inspection", "observations": [], "language": "und",
                "reason": "failed_evidence_validation", "sentiment": None, "attempts": attempts}
    observations = []
    for span in spans:
        require(isinstance(span, list) and len(span) == 5)
        start = checked_int(span[0], 0, len(text) - 1)
        end = checked_int(span[1], start + 1, len(text))
        observations.append(dict(quote=text[start:end], category=span[2], polarity=span[3], blocked=span[4]))
    payload = {key: checkpoint[key] for key in ("outcome", "reason_code", "language")}
    payload.update(review_id=review["review_id"], observations=observations)
    validated = validate_result(review["review_id"], text, payload)
    require(all(o["start"] == span[0] and o["end"] == span[1]
                for o, span in zip(validated["observations"], spans)))
    return {**review, **validated, "attempts": attempts}


def materialize(doc):
    """Derive counts from validated source spans and an auditable sequence of edits."""
    reviews = []
    for i, r in enumerate(doc["reviews"]):
        if i < doc["processed"]:
            reviews.append(restore_result(r, doc["committed"][i]))
        else:
            reviews.append({**r, "state": "pending", "observations": [], "reason": None,
                            "sentiment": None, "language": None, "attempts": 0})
    audit = []
    by_id = {r["review_id"]: r for r in reviews}
    for change in doc["changes"]:
        r = by_id[change["review_id"]]
        index = change["observation_index"]
        require(index < len(r["observations"]), "The selected observation is unavailable.")
        original = dict(r["observations"][index])
        revised = {**original, "category": change["category"], "polarity": change["polarity"],
                   "blocked": original["blocked"] and change["polarity"] == "negative"}
        require(revised != original, "Choose a different category or polarity.")
        r["observations"][index] = revised
        polarities = {o["polarity"] for o in r["observations"]}
        r["sentiment"] = "mixed" if len(polarities) == 2 else next(iter(polarities))
        audit.append({**change, "original": original, "corrected": revised})
    finished = doc["processed"] == len(reviews)
    run = dict(saved_model(doc).meta, id=doc["id"], created_at=doc["created_at"], sample=doc["sample"],
               status="completed" if finished else "paused" if doc["processed"] else "ready",
               reason=None, calls=sum(r["attempts"] for r in reviews), budget=2 * len(reviews) + 1,
               tokens=0, usage_reports=0)
    report = build_report(dict(run=run, rows=doc["rows"], reviews=reviews, corrections=audit))
    report.update(revision=doc["revision"], snapshot_at=doc["updated_at"])
    return report


def bundle(doc):
    report = materialize(doc)
    return {"document": doc, "report": report, "markdown": render_markdown(report)}


def operate(action, payload):
    require(isinstance(payload, dict))
    doc = deepcopy(validate_document(payload.get("document")))
    model = saved_model(doc)
    if "committed" not in doc:
        # Upgrade a workspace created by the first public release once.
        doc["committed"] = [save_result(classify_review(review, model), compact=False)
                            for review in doc["reviews"][:doc["processed"]]]
    if action == "compare":
        periods = payload.get("periods")
        require(isinstance(periods, dict))
        return compare_periods(materialize(doc), *(periods.get(k) for k in ("start1", "end1", "start2", "end2")))
    if action == "step":
        if doc["processed"] == len(doc["reviews"]):
            return bundle(doc)
        end = min(len(doc["reviews"]), doc["processed"] + STEP)
        for review in doc["reviews"][doc["processed"]:end]:
            doc["committed"].append(save_result(classify_review(review, model)))
        doc["processed"] = end
    elif action == "correct":
        require(len(doc["changes"]) < MAX_EDITS, "This hosted run reached its 64-correction limit.")
        edit = payload.get("edit")
        require(isinstance(edit, dict))
        require(edit.get("revision") == doc["revision"], "This revision changed. Open the latest report.")
        change = {k: v for k, v in edit.items() if k != "revision"}
        validate_change(change, doc["processed"])
        change["reason"] = redact(change["reason"].strip())
        change.update(revision=doc["revision"] + 1, created_at=now())
        doc["changes"].append(change)
    else:
        raise ValueError("Unknown operation.")
    doc.update(revision=doc["revision"] + 1, updated_at=now())
    return bundle(doc)
