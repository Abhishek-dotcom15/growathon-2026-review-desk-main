import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from feedback.classifier import get_provider
from feedback.intake import prepare_batch
from feedback.report import compare_periods, render_markdown
from feedback.runner import analyze_run
from feedback.store import Store

ROOT = Path(__file__).resolve().parents[1]


class IntakeTests(unittest.TestCase):
    def test_unicode_csv_and_data_minimization(self):
        source = ('\ufeffreview_id,text,unused\r\nsecret-id,"Hi,\r\ncontact me at test@example.org '
                  'or +91 98765 43210",secret-column\r\n')
        batch = prepare_batch(source.encode())
        serialized = json.dumps(batch)
        for private in ("secret-id", "test@example.org", "98765", "secret-column"):
            self.assertNotIn(private, serialized)
        self.assertEqual(batch["reviews"][0]["text"], "Hi,\ncontact me at [email] or [phone]")

    def test_id_rules_before_redaction(self):
        batch = prepare_batch(b"review_id,text\nx,a@abc.com\nx,a@abc.com\nx,b@abc.com\ny,a@abc.com\n,a@abc.com\n,a@abc.com")
        self.assertEqual([r["bucket"] for r in batch["rows"]],
                         ["accepted", "duplicate", "conflict", "accepted", "accepted", "accepted"])
        self.assertEqual([r["review_id"] for r in batch["reviews"]], ["R01", "R02", "R03", "R04"])

    def test_formats_and_hard_limits(self):
        for bad in [b"text\n\xff", b"description\na", b'text\n"unterminated', b"text\na,b",
                    b"text,text\na,b", b"text\n\0", b"x" * 1048577, b"text\n" + b"ok\n" * 51]:
            with self.subTest(example=bad[:15]), self.assertRaises(ValueError):
                prepare_batch(bad)
        self.assertEqual(len(prepare_batch(b"text\n")["reviews"]), 0)
        data = prepare_batch(b"text,date\n" + b"a" * 2001 + b",\n,\ngood,2026-02-30\n")
        self.assertEqual([r["reason"] for r in data["rows"]],
                         ["text_over_2000", "empty_text", "invalid_date_excluded_from_trends"])
        self.assertIsNone(data["reviews"][0]["date"])
        large_cell = prepare_batch(b"text\n" + b"x" * 150000 + b"\nvalid review")
        self.assertEqual([r["bucket"] for r in large_cell["rows"]], ["invalid", "accepted"])


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "test.sqlite3")
        self.provider = get_provider("local")

    def analyze(self, csv):
        run_id = self.store.create_run(prepare_batch(csv), self.provider.meta, sample=True)
        return analyze_run(self.store, run_id, self.provider)

    def test_original_sample_and_citations(self):
        sample = (ROOT / "data/sample.csv").read_bytes()
        r = self.analyze(sample)
        self.assertEqual(r["sentiments"], {"positive": 1, "negative": 3, "mixed": 1, "neutral": 1})
        self.assertEqual((r["intake"]["total"], r["coverage"]["analyzed"], r["complaint_count"]), (8, 6, 4))
        self.assertEqual([(c["category"], c["count"]) for c in r["cards"]], [("delivery", 3), ("checkout", 1), ("packaging", 1)])
        self.assertEqual(r["cards"][0]["counterexample"]["review_id"], "R04")
        for review in r["reviews"]:
            for o in review["observations"]:
                self.assertEqual(review["text"][o["start"]:o["end"]], o["quote"])
        self.assertIn("3/6 (50.0%)", render_markdown(r))
        extended = self.analyze(sample.rstrip() + b'\nnew,"The packing was excellent, but my promised refund is a week late.",2026-12-22\n')
        self.assertEqual(extended["reviews"][-1]["sentiment"], "mixed")
        self.assertEqual({o["category"] for o in extended["reviews"][-1]["observations"]}, {"packaging", "returns_refunds"})
        self.assertEqual(extended["coverage"]["analyzed"], 7)

    def test_comparison_uses_period_denominators(self):
        r = self.analyze((ROOT / "data/sample.csv").read_bytes())
        result = compare_periods(r, "2026-12-12", "2026-12-13", "2026-12-14", "2026-12-20")
        self.assertEqual([p["analyzed"] for p in result["periods"]], [2, 4])
        delivery = next(c for c in result["categories"] if c["category"] == "delivery")
        self.assertEqual((delivery["first_rate"], delivery["second_rate"], delivery["delta_pp"]), (100, 25, -75))
        self.assertTrue(all(p["small_sample"] for p in result["periods"]))
        for limits in [("bad", "b", "c", "d"), ("2026-12-12", "2026-12-14", "2026-12-14", "2026-12-19"),
                       ("2025-01-01", "2025-01-03", "2026-12-12", "2026-12-19")]:
            with self.assertRaises(ValueError):
                compare_periods(r, *limits)

    def test_empty_export_has_no_actionable_claims(self):
        r = self.analyze(b"text\n")
        self.assertEqual(r["cards"], [])
        self.assertEqual(r["run"]["calls"], 0)
        self.assertNotIn("nan", render_markdown(r).lower())
        self.assertNotIn("## Sentiment", render_markdown(r))

    def test_export_and_correction_history(self):
        r = self.analyze((ROOT / "data/sample.csv").read_bytes())
        run_id, old = r["run"]["id"], r["revision"]
        before = render_markdown(r)
        index = next(i for i, o in enumerate(r["reviews"][0]["observations"]) if o["category"] == "delivery")
        change = self.store.correct(run_id, "R01", index, "support", "negative", "<check> [note](bad)", old)
        self.assertNotEqual(r["cards"][0]["count"], change["cards"][0]["count"])
        after = render_markdown(change)
        self.assertIn("&lt;check&gt;", after)
        self.assertNotIn("[note](bad)", after)
        self.assertEqual(render_markdown(self.store.get_snapshot(run_id, old)), before)


if __name__ == "__main__":
    unittest.main()
