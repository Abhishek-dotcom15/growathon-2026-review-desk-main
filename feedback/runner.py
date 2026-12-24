"""A bounded, resumable agent loop. Model calls always run outside DB transactions."""

import re
import time

from feedback.classifier import ProviderError, validate_result
from feedback.store import _now


def _reason(value, fallback):
    # Persist a short code; an arbitrary provider/validation message may contain input data.
    value = str(value)
    return value if re.fullmatch(r"[a-z][a-z0-9_]{0,63}", value) else fallback


def _status(store, run_id, status, reason=None):
    with store.transaction() as db:
        db.execute("""UPDATE runs SET status=?,reason=?,finished_at=?,generation=generation+1 WHERE id=?
                      AND (status IS NOT ? OR reason IS NOT ?)""",
                   (status, reason, _now() if status == "completed" else None, run_id, status, reason))
        if status in ("running", "paused"):
            # Called under the OS lock. A processing row here can only belong to this worker
            # or one that relinquished the lock before a result committed.
            db.execute("UPDATE reviews SET state='pending' WHERE run_id=? AND state='processing'", (run_id,))


def _next_review(store, run_id):
    with store.transaction(False) as db:
        review = db.execute("""SELECT review_id,text,repair_reason FROM reviews
                               WHERE run_id=? AND state IN ('pending','processing') ORDER BY row_no LIMIT 1""",
                            (run_id,)).fetchone()
        return dict(review) if review else None


def _reserve_call(store, run_id, review_id):
    # Reserve before the network request. A crashed request can consume budget but
    # cannot cause the run to exceed its cap or double count a successful result.
    with store.transaction() as db:
        reserved = db.execute("""UPDATE runs SET calls=calls+1,generation=generation+1
                                 WHERE id=? AND calls<budget""", (run_id,)).rowcount
        if reserved:
            db.execute("""UPDATE reviews SET state='processing',attempts=attempts+1
                          WHERE run_id=? AND review_id=?""", (run_id, review_id))
        return bool(reserved)


def _take_retry(store, run_id):
    with store.transaction() as db:
        return bool(db.execute("""UPDATE runs SET retry_used=1,generation=generation+1
                                  WHERE id=? AND retry_used=0 AND calls<budget""", (run_id,)).rowcount)


def _record_usage(db, run_id, provider):
    tokens = getattr(provider, "last_usage", None)
    if type(tokens) is int and tokens >= 0:
        db.execute("UPDATE runs SET tokens=tokens+?,usage_reports=usage_reports+1 WHERE id=?", (tokens, run_id))


def _work(store, run_id, provider, notify):
    while (review := _next_review(store, run_id)) is not None:
        review_id, text = review["review_id"], review["text"]
        if not _reserve_call(store, run_id, review_id):
            _status(store, run_id, "paused", "budget_exhausted")
            return
        notify()
        try:
            payload = provider.classify(review_id, text, repair=review["repair_reason"])
        except ProviderError as exc:
            delay = max(0, getattr(exc, "retry_after", None) or 0.25)
            if exc.transient and delay <= 5 and _take_retry(store, run_id):
                time.sleep(delay)
                continue
            _status(store, run_id, "paused", _reason(exc.code, "provider_error"))
            return

        with store.transaction() as db:
            _record_usage(db, run_id, provider)
            try:
                result = validate_result(review_id, text, payload)
            except ValueError as exc:
                code = _reason(exc, "invalid_model_output")
                if review["repair_reason"] is None:
                    db.execute("""UPDATE reviews SET repair_reason=? WHERE run_id=? AND review_id=?""",
                               (code, run_id, review_id))
                    continue
                result = {"state": "needs_inspection", "sentiment": None, "observations": [], "reason": code}
            store.write_result(db, run_id, review_id, result)
        notify()
    _status(store, run_id, "completed")


def analyze_run(store, run_id, provider, on_progress=None):
    """Run or resume under one native lock; return the immutable final or partial snapshot."""
    def notify():
        if on_progress:
            on_progress(store.state(run_id))

    with store.exclusive(run_id):
        run = store.state(run_id)["run"]
        if any(run[key] != provider.meta[key] for key in ("provider", "model", "version")):
            raise ValueError("provider_version_changed")
        if run["status"] == "completed":
            return store.snapshot(run_id)
        try:
            if _next_review(store, run_id) is None:
                _status(store, run_id, "completed")
            else:
                try:
                    provider.preflight()
                except ProviderError as exc:
                    _status(store, run_id, "paused", _reason(exc.code, "provider_setup"))
                else:
                    _status(store, run_id, "running")
                    _work(store, run_id, provider, notify)
        except BaseException:
            # Browser disconnects, cancellations, and application errors leave resumable work.
            _status(store, run_id, "paused", "interrupted")
            raise
        notify()
        return store.snapshot(run_id)
