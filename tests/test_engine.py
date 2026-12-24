"""Durability, bounded recovery, concurrency and revision tests using fixed provider responses."""

import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from feedback.classifier import ProviderError
from feedback.intake import prepare_batch
from feedback.runner import analyze_run
from feedback.store import Store


class Scripted:
    meta = {"provider": "fixture", "model": "script", "version": "v1"}

    def __init__(self, script=(), preflight_error=None):
        self.script = list(script)
        self.calls = []
        self.preflight_error = preflight_error
        self.last_usage = 12

    def preflight(self):
        if self.preflight_error:
            raise self.preflight_error

    def classify(self, review_id, text, repair=None):
        self.calls.append((review_id, repair))
        entry = self.script.pop(0) if self.script else "negative"
        if isinstance(entry, Exception):
            raise entry
        if entry == "abstain":
            return {"review_id": review_id, "outcome": "abstain", "observations": [], "reason_code": "ambiguous"}
        quote = "invented words" if entry == "invalid" else text
        return {"review_id": review_id, "outcome": "opinions", "reason_code": None,
                "observations": [{"category": "product", "polarity": "negative", "quote": quote, "blocked": True}]}


class TestRunLifecycle(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "runs.sqlite"
        self.store = Store(self.path)

    def create(self, texts=("I could not use the mug.",), provider=None):
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(["text"])
        writer.writerows([[text] for text in texts])
        return self.store.create_run(prepare_batch(stream.getvalue().encode()), (provider or Scripted()).meta)

    def test_outage_resume_in_new_store_and_preserve_partial_revision(self):
        run = self.create(["Could not use cup."] * 6)
        down = ProviderError("network_unavailable", transient=True)
        provider = Scripted(["negative", "negative", down, down])
        with patch("feedback.runner.time.sleep"):
            partial = analyze_run(self.store, run, provider)
        state = self.store.state(run)
        self.assertEqual([r["state"] for r in state["reviews"]], ["analyzed"] * 2 + ["pending"] * 4)
        self.assertEqual((state["run"]["status"], state["run"]["calls"]), ("paused", 4))
        old = self.store.get_snapshot(run, partial["revision"])
        recovered = Store(self.path)
        full = analyze_run(recovered, run, provider)
        self.assertEqual(recovered.state(run)["run"]["calls"], 8)
        self.assertEqual(len([r for r in recovered.state(run)["reviews"] if r["observations"]]), 6)
        self.assertEqual([r for r, _ in provider.calls], ["R01","R02","R03","R03","R03","R04","R05","R06"])
        self.assertEqual(old, recovered.get_snapshot(run, partial["revision"]))
        self.assertGreater(full["revision"], partial["revision"])
        self.assertEqual(full, analyze_run(recovered, run, provider))

    def test_repair_and_quarantine_one_row_then_continue(self):
        run = self.create(["My mug broke.", "I cannot use it.", "Perhaps."])
        p = Scripted(["invalid", "invalid", "invalid", "negative", "abstain"])
        analyze_run(self.store, run, p)
        state = self.store.state(run)
        self.assertEqual([r["state"] for r in state["reviews"]], ["needs_inspection","analyzed","needs_inspection"])
        self.assertEqual([r["reason"] for r in state["reviews"]], ["quote_not_found", None, "ambiguous"])
        self.assertEqual([r for _, r in p.calls], [None,"quote_not_found",None,"quote_not_found",None])
        self.assertEqual(state["run"]["tokens"], 60)

    def test_preflight_and_zero_eligible(self):
        missing = Scripted(preflight_error=ProviderError("missing_api_key"))
        run = self.create()
        analyze_run(self.store, run, missing)
        self.assertEqual(self.store.state(run)["run"]["reason"], "missing_api_key")
        self.assertEqual(self.store.state(run)["run"]["calls"], 0)
        empty = self.create([])
        analyze_run(self.store, empty, missing)
        self.assertEqual(self.store.state(empty)["run"]["status"], "completed")
        self.assertEqual(missing.calls, [])

    def test_call_cap_persists_even_if_repeatedly_resumed(self):
        run = self.create()
        provider = Scripted([ProviderError("quota_exhausted")] * 4)
        for _ in range(5):
            analyze_run(self.store, run, provider)
        state = self.store.state(run)
        self.assertEqual(len(provider.calls), 3)
        self.assertEqual(state["run"]["reason"], "budget_exhausted")
        self.assertEqual(state["reviews"][0]["state"], "pending")

    def test_repaired_response_can_resume_after_outage(self):
        run = self.create(["This broke.", "It also broke."])
        p = Scripted(["invalid", ProviderError("quota_exhausted"), "negative", "negative"])
        analyze_run(self.store, run, p)
        analyze_run(Store(self.path), run, p)
        self.assertEqual(p.calls[:3], [("R01",None), ("R01","quote_not_found"), ("R01","quote_not_found")])

    def test_exclusive_claim_and_recover_interrupted_worker(self):
        run = self.create(["Broken.", "Damaged."])
        p = Scripted()

        def on_progress(state):
            if state["reviews"][0]["state"] == "processing":
                with self.assertRaisesRegex(ValueError, "run_busy"):
                    analyze_run(Store(self.path), run, p)
                raise RuntimeError("window closed")

        with self.assertRaisesRegex(RuntimeError, "window closed"):
            analyze_run(self.store, run, p, on_progress)
        self.assertEqual(self.store.state(run)["run"]["reason"], "interrupted")
        self.assertEqual(self.store.state(run)["reviews"][0]["state"], "pending")
        analyze_run(self.store, run, p)
        self.assertEqual(len(p.calls), 2)

    def test_reject_changed_model_on_resume(self):
        run = self.create()
        provider = Scripted()
        provider.meta = dict(provider.meta, version="v2")
        with self.assertRaisesRegex(ValueError, "provider_version_changed"):
            analyze_run(self.store, run, provider)
        self.assertEqual(provider.calls, [])

    def test_correction_audit_is_atomic_versioned_and_redacted(self):
        run = self.create()
        old = analyze_run(self.store, run, Scripted())
        fixed = self.store.correct(run, "R01", 0, "other", "positive", "Contact a@example.com", old["revision"])
        state = self.store.state(run)
        change = state["corrections"][0]
        self.assertEqual((change["revision"], change["original"]["category"], change["corrected"]["category"]),
                         (fixed["revision"], "product", "other"))
        self.assertEqual(change["reason"], "Contact [email]")
        self.assertFalse(state["reviews"][0]["observations"][0]["blocked"])
        self.assertEqual(state["reviews"][0]["sentiment"], "positive")
        self.assertEqual(self.store.get_snapshot(run, old["revision"]), old)
        self.assertEqual(self.store.snapshot(run), fixed)
        with self.assertRaisesRegex(ValueError, "revision_changed"):
            self.store.correct(run, "R01", 0, "delivery", "negative", "Stale page", old["revision"])
        with self.assertRaises(ValueError):
            self.store.correct(run, "R01", 0, "nonexistent", "positive", "Invalid label")
        self.assertEqual(self.store.revisions(run), [fixed["revision"], old["revision"]])

    def test_delete_only_selected_run(self):
        first, second = self.create(), self.create()
        analyze_run(self.store, first, Scripted())
        self.store.delete_run(first)
        self.assertEqual([r["id"] for r in self.store.list_runs()], [second])
        self.assertEqual(self.store.revisions(first), [])
        with self.assertRaisesRegex(ValueError, "run_not_found"):
            self.store.state(first)
        with self.store.transaction(False) as db:
            for table in ("intake","reviews","observations","corrections","snapshots"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table} WHERE run_id=?", (first,)).fetchone()[0], 0)
