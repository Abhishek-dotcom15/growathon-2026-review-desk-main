"""Exercise the same operator decisions across the desktop and public runtimes."""

import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from feedback.classifier import get_provider
from feedback.hosted import operate, prepare
from feedback.intake import prepare_batch
from feedback.report import compare_periods, render_markdown
from feedback.runner import analyze_run
from feedback.store import Store


def review_csv(rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("review_id", "text", "date"))
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def edit_fields(report, review_id, index, category, polarity, reason):
    return dict(review_id=review_id, observation_index=index, category=category,
                polarity=polarity, reason=reason, revision=report["revision"])


def correct_desktop(store, report, edit):
    return store.correct(report["run"]["id"], edit["review_id"], edit["observation_index"],
                         edit["category"], edit["polarity"], edit["reason"], edit["revision"])


class ReportWorkflows(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Store(Path(directory.name) / "reports.db")
        self.provider = get_provider("local")

    def desktop(self, data):
        run_id = self.store.create_run(prepare_batch(data), self.provider.meta)
        return analyze_run(self.store, run_id, self.provider)

    def test_counts_evidence_actions_and_trends_follow_the_same_correction(self):
        day1, day2 = "2026-12-01", "2026-12-02"
        periods = dict(start1=day1, end1=day1, start2=day2, end2=day2)
        original_row = ("a", "Delivery was late. Delivery was slow.", day1)
        data = review_csv([original_row, ("b", "The box was crushed, but delivery was excellent.", day1),
                           ("c", "Checkout was easy.", day2), ("d", "I ordered the blue mug.", day2),
                           ("e", "El embalaje estaba aplastado, pero el agente fue amable.", day2),
                           ("f", "商品が届かない。", day1), original_row, ("a", "Revised source row.", day1),
                           ("g", "", day2)])
        hosted = operate("step", {"document": prepare(data)})
        desktop = self.desktop(data)
        self.assertEqual(hosted["report"]["coverage"]["needs_inspection"], 1)
        for report in (desktop, hosted["report"]):
            self.assertEqual(report["intake"], dict(total=9, accepted=6, duplicate=1, conflict=1, invalid=1))
            self.assertEqual(report["sentiments"], dict(positive=1, negative=1, mixed=2, neutral=1))
            self.assertEqual(report["complaint_count"], 3)
            packaging, delivery = report["cards"]
            self.assertEqual((packaging["category"], packaging["ids"]), ("packaging", ["R02", "R05"]))
            self.assertEqual((delivery["ids"], delivery["counterexample"]["review_id"]), (["R01"], "R02"))
            self.assertEqual(len(report["reviews"][0]["observations"]), 2)
            self.assertEqual(delivery["count"], 1)
            original = compare_periods(report, day1, day1, day2, day2)
            self.assertTrue(original["coverage_changed"])
            self.assertEqual([(p["analyzed"], p["eligible"]) for p in original["periods"]], [(2, 3), (3, 3)])
            issue = next(c for c in original["categories"] if c["category"] == "packaging")
            self.assertEqual((issue["first_rate"], issue["second_rate"], issue["delta_pp"]), (50, 33.3, -16.7))

        # Exercise a polarity edit that changes the highest-ranked investigation.
        # The cited source words must remain identical in the new revision.
        arguments = ("R02", 0, "packaging", "positive", "Operator reviewed the original description.")
        changed_desktop = correct_desktop(self.store, desktop, edit_fields(desktop, *arguments))
        changed_hosted = operate("correct", {"document": hosted["document"],
                                             "edit": edit_fields(hosted["report"], *arguments)})
        updated_periods = operate("compare", {"document": changed_hosted["document"], "periods": periods})
        self.assertEqual(updated_periods, compare_periods(changed_desktop, day1, day1, day2, day2))
        issue = next(c for c in updated_periods["categories"] if c["category"] == "packaging")
        self.assertEqual((issue["first_rate"], issue["second_rate"], issue["delta_pp"]), (0, 33.3, 33.3))
        for report in (changed_desktop, changed_hosted["report"]):
            self.assertEqual(report["sentiments"], dict(positive=2, negative=1, mixed=1, neutral=1))
            self.assertEqual(report["complaint_count"], 2)
            self.assertEqual(report["praise_count"], 3)
            self.assertEqual([card["category"] for card in report["cards"]], ["delivery", "packaging"])
            packaging = report["cards"][1]
            self.assertEqual((packaging["ids"], packaging["baseline"]), (["R05"], "1/5 (20.0%)"))
            self.assertEqual(packaging["counterexample"]["quote"], "The box was crushed")
            self.assertEqual(packaging["evidence"][0]["quote"], "El embalaje estaba aplastado")
            markdown = render_markdown(report)
            for field in ("owner", "action", "measure", "baseline"):
                self.assertIn(packaging[field], markdown)
            self.assertIn("Supporting reviews · R05", markdown)
            self.assertIn("## Human corrections", markdown)
        self.assertEqual(hosted, operate("step", {"document": hosted["document"]}))
        self.assertEqual(desktop, self.store.get_snapshot(desktop["run"]["id"], desktop["revision"]))

    def test_maximum_raw_review_replays_after_privacy_masking_expands_it(self):
        raw = ("Delivery was late. " + "a@b.co " * 280).ljust(1999, "x") + "."
        self.assertEqual(len(raw), 2000)
        data = review_csv([("one", raw, ""), ("two", raw + "!", "")])
        doc = prepare(data)
        desktop = self.desktop(data)
        hosted = operate("step", {"document": doc})
        replay = operate("step", {"document": hosted["document"]})
        self.assertEqual(hosted, replay)
        for report in (desktop, hosted["report"]):
            self.assertEqual(report["rows"][1]["reason"], "text_over_2000")
            self.assertEqual(report["coverage"]["analyzed"], 1)
            self.assertGreater(len(report["reviews"][0]["text"]), 2000)
            self.assertNotIn("a@b.co", json.dumps(report))
            self.assertEqual(report["cards"][0]["evidence"][0]["quote"], "Delivery was late")
        doc["reviews"][0]["text"] = "a" * 2001
        with self.assertRaisesRegex(ValueError, "saved workspace"):
            operate("step", {"document": doc})

    def test_long_redacted_correction_survives_reopen_and_second_edit(self):
        data = review_csv([("a", "Delivery was late.", "")])
        desktop = self.desktop(data)
        hosted = operate("step", {"document": prepare(data)})
        raw = ("Contact a@b.co " + "x" * 485)
        self.assertEqual(len(raw), 500)
        arguments = ("R01", 0, "other", "negative", raw)
        updated = correct_desktop(self.store, desktop, edit_fields(desktop, *arguments))
        revised = operate("correct", {"document": hosted["document"], "edit": edit_fields(hosted["report"], *arguments)})
        stored_reason = raw.replace("a@b.co", "[email]")
        for report in (updated, revised["report"]):
            self.assertEqual(report["corrections"][0]["reason"], stored_reason)
            self.assertNotIn("a@b.co", render_markdown(report))
        self.assertEqual(revised, operate("step", {"document": revised["document"]}))
        self.assertEqual(updated, self.store.get_snapshot(updated["run"]["id"], updated["revision"]))
        too_long = ("R01", 0, "delivery", "negative", raw + "x")
        with self.assertRaises(ValueError):
            correct_desktop(self.store, updated, edit_fields(updated, *too_long))
        with self.assertRaises(ValueError):
            operate("correct", {"document": revised["document"], "edit": edit_fields(revised["report"], *too_long)})
        args = ("R01", 0, "delivery", "negative", "Confirmed delivery classification.")
        final = operate("correct", {"document": revised["document"], "edit": edit_fields(revised["report"], *args)})
        restored = correct_desktop(self.store, updated, edit_fields(updated, *args))
        for report in (restored, final["report"]):
            self.assertEqual(report["corrections"][0]["reason"], stored_reason)
            self.assertEqual(report["cards"][0]["category"], "delivery")
