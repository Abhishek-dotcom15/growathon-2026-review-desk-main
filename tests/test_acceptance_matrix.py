"""Independent accounting oracles, boundary cases, and real HTTP lifecycle checks."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import io
import json
from pathlib import Path
import random
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import create_app
from feedback.classifier import get_provider, validate_result
from feedback.intake import MAX_BYTES, prepare_batch
from feedback.report import build_report, compare_periods, render_markdown
from feedback.store import Store
from feedback.taxonomy import CATEGORIES

ROOT = Path(__file__).resolve().parents[1]


def csv_bytes(records):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["review_id", "text", "date"])
    writer.writerows(records)
    return stream.getvalue().encode("utf8")


class BatchContract(unittest.TestCase):
    def test_maximum_upload_and_first_over_limit_bytes(self):
        prefix = b"text,unused\nGood,"
        payload = prefix + b"x" * (MAX_BYTES - len(prefix))
        self.assertEqual(prepare_batch(payload)["reviews"][0]["text"], "Good")
        with self.assertRaisesRegex(ValueError, "1 MiB"):
            prepare_batch(payload + b"x")

    def test_limit_is_unicode_characters_and_logical_csv_rows(self):
        rows = [(str(i), "📦" * 2000, "") for i in range(49)]
        rows.append(("last", 'A "quoted",\nmultiline review', "2024-02-29"))
        batch = prepare_batch(csv_bytes(rows))
        self.assertEqual(len(batch["reviews"]), 50)
        self.assertEqual(batch["reviews"][-1]["row_no"], 50)
        self.assertEqual(batch["reviews"][-1]["date"], "2024-02-29")
        oversized = prepare_batch(csv_bytes([("x", "📦" * 2001, ""), rows[-1]]))
        self.assertEqual([r["bucket"] for r in oversized["rows"]], ["invalid", "accepted"])
        with self.assertRaisesRegex(ValueError, "50 data rows"):
            prepare_batch(csv_bytes(rows + [("extra", "short", "")]))

    def test_randomized_intake_with_independent_first_valid_row_oracle(self):
        for seed in range(40):
            rng = random.Random(seed)
            items = [(rng.choice(["", "a", "b", "c", "d"]), rng.choice(["", "  ", "Good", "Slow", "Good\nshop"]), "")
                     for _ in range(50)]
            first = {}
            expected = []
            for source, text, _ in items:
                text = text.strip()
                if not text:
                    expected.append("invalid")
                elif source and source in first:
                    expected.append("duplicate" if first[source] == text else "conflict")
                else:
                    expected.append("accepted")
                    if source:
                        first[source] = text
            batch = prepare_batch(csv_bytes(items))
            with self.subTest(seed=seed):
                self.assertEqual([r["bucket"] for r in batch["rows"]], expected)
                self.assertEqual(len(batch["reviews"]), expected.count("accepted"))
                self.assertEqual(len({r["source_key"] for r in batch["reviews"]}), len(batch["reviews"]))


class ReportOracle(unittest.TestCase):
    def test_randomized_distinct_counts_ranking_and_evidence(self):
        categories = list(CATEGORIES)
        for seed in range(60):
            rng = random.Random(seed)
            reviews, rows = [], []
            neg, pos, blockers = defaultdict(set), defaultdict(set), defaultdict(set)
            sentiments = Counter()
            for idx in range(rng.randint(1, 50)):
                rid = f"R{idx+1:02}"
                text = "One opinion. Another view."
                state = rng.choice(["analyzed", "analyzed", "analyzed", "pending", "needs_inspection"])
                observations = []
                polarities = set()
                if state == "analyzed":
                    for _ in range(rng.randrange(6)):
                        cat = rng.choice(categories)
                        polarity = rng.choice(["negative", "positive"])
                        blocked = polarity == "negative" and rng.choice([True, False])
                        polarities.add(polarity)
                        (neg if polarity == "negative" else pos)[cat].add(rid)
                        if blocked:
                            blockers[cat].add(rid)
                        quote = rng.choice(["One opinion.", "Another view."])
                        start = text.index(quote)
                        observations.append(dict(category=cat, polarity=polarity, blocked=blocked,
                                                 quote=quote, start=start, end=start + len(quote)))
                    sentiment = "mixed" if len(polarities) == 2 else next(iter(polarities), "neutral")
                    sentiments[sentiment] += 1
                else:
                    sentiment = None
                rows.append(dict(row_no=idx + 1, review_id=rid, bucket="accepted", reason=None))
                reviews.append(dict(review_id=rid, row_no=idx + 1, text=text, observations=observations,
                                    state=state, sentiment=sentiment, reason=None))
            report = build_report(dict(run={}, reviews=reviews, rows=rows))
            with self.subTest(seed=seed):
                expected_order = sorted(neg, key=lambda c: (-len(neg[c]), -len(blockers[c]), c))
                self.assertEqual([c["category"] for c in report["cards"]], expected_order)
                self.assertEqual(report["complaint_count"], len(set().union(*neg.values())))
                self.assertEqual(report["praise_count"], len(set().union(*pos.values())))
                self.assertEqual(report["coverage"]["analyzed"], sum(sentiments.values()))
                self.assertEqual(dict(sentiments), {k:v for k,v in report["sentiments"].items() if v})
                for card in report["cards"]:
                    key = card["category"]
                    self.assertEqual(set(card["ids"]), neg[key])
                    self.assertEqual(card["blockers"], len(blockers[key]))
                    self.assertTrue(card["owner"] and card["action"] and card["baseline"] and card["measure"])
                    self.assertEqual(bool(card["counterexample"]), bool(pos[key]))
                    self.assertEqual(len({o["review_id"] for o in card["evidence"]}), min(2, len(neg[key])))

    def test_no_overclaim_for_withheld_or_unfinished_reviews(self):
        reviews = [dict(review_id="R01", row_no=1, state="needs_inspection", sentiment=None,
                        observations=[], date="2026-12-01", reason="ambiguous", text="Hmm.")]
        state = dict(reviews=reviews, rows=[dict(row_no=1,bucket="accepted",reason=None)],
                     run=dict(id="test",created_at="today",provider="fixture",model="fixed",version="1"))
        report = build_report(state)
        self.assertTrue(report["coverage"]["partial"])
        self.assertEqual(report["cards"], [])
        md = render_markdown(report)
        self.assertIn("0/1 eligible", md)
        self.assertNotIn("%", md)
        with self.assertRaisesRegex(ValueError, "dated, analyzed"):
            compare_periods(report,"2026-12-01","2026-12-01","2026-12-02","2026-12-02")

    def test_each_labeled_dataset_quote_matches_and_no_demo_training_overlap(self):
        import re
        def normalize(text):
            return re.sub(r"[^\w]+", " ", text.casefold()).strip()
        with (ROOT / "feedback/training.tsv").open(encoding="utf8",newline="") as f:
            known = {normalize(r["example"]) for r in csv.DictReader(f, delimiter="\t")}
        for review in prepare_batch((ROOT / "data/sample.csv").read_bytes())["reviews"]:
            known.add(normalize(review["text"]))
        for dataset in ("holdout", "field-check"):
            data = [json.loads(line) for line in (ROOT / "eval" / (dataset + ".jsonl")).read_text(encoding="utf8").splitlines()]
            self.assertEqual(Counter(r["language"] for r in data), {"en":40,"es":16})
            self.assertEqual(len({r["id"] for r in data}), len(data))
            for review in data:
                with self.subTest(dataset=dataset, review=review["id"]):
                    text = normalize(review["text"])
                    self.assertNotIn(text, known)
                    known.add(text)
                    for o in review["observations"]:
                        self.assertIn(o["quote"], review["text"])
                        self.assertIn(o["category"], CATEGORIES)


class ApplicationLifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "reviews.sqlite3"
        self.client = TestClient(create_app(self.db), base_url="http://localhost")
        self.addCleanup(self.client.close)

    def finish(self, base):
        for _ in range(250):
            status = self.client.get(base + "/progress").json()
            if not status["active"]:
                self.assertIsNone(status["error"])
                return self.client.get(base + "/report").json()
            time.sleep(.02)
        self.fail("Analysis did not finish")

    def test_duplicate_starts_and_conflicting_edits_are_atomic(self):
        local = get_provider("local")
        ready, release = threading.Event(), threading.Event()
        calls = []
        class Controlled:
            meta = local.meta
            preflight = local.preflight
            def classify(self, review_id, text, repair=None):
                calls.append(review_id)
                ready.set()
                if not release.wait(5):
                    raise TimeoutError("test gate")
                return local.classify(review_id,text,repair)

        with patch("app.get_provider", return_value=Controlled()):
            run = self.client.post("/api/runs?sample=true").json()["id"]
            base = "/api/runs/" + run
            self.assertTrue(self.client.post(base + "/analyze").json()["started"])
            try:
                self.assertTrue(ready.wait(4))
                with ThreadPoolExecutor(max_workers=4) as pool:
                    starts = list(pool.map(lambda _: self.client.post(base + "/analyze").json()["started"], range(8)))
                self.assertEqual(starts,[False] * 8)
                self.assertEqual(self.client.delete(base).status_code,409)
                partial = self.client.get(base + "/report").json()
                self.assertTrue(partial["coverage"]["partial"])
            finally:
                release.set()
            report = self.finish(base)
        self.assertEqual(len(set(calls)), 6)
        self.assertEqual(len(calls),6)
        self.assertEqual(self.client.get(base+"/report",params={"revision":partial["revision"]}).json(),partial)
        o = report["cards"][0]["evidence"][0]
        data = dict(review_id=o["review_id"], observation_index=o["index"], category="other",
                    polarity="negative", reason="Operator verified wording", revision=report["revision"])
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: self.client.post(base+"/correct",json=data), range(2)))
        self.assertEqual(sum(x.status_code == 200 for x in responses),1)
        latest = self.client.get(base+"/report").json()
        self.assertEqual(len(latest["corrections"]),1)
        self.assertEqual(self.client.get(base+"/export",params={"revision":report["revision"]}).text,
                         render_markdown(report))

    def test_customer_identifiers_absent_from_durable_records_and_export(self):
        body = csv_bytes([("private-source-abc", "Delivery was late. Contact +91 99876 54321 or customer@example.org.", "not-a-date")])
        base = "/api/runs/" + self.client.post("/api/runs?provider=local", content=body).json()["id"]
        self.client.post(base+"/analyze")
        report = self.finish(base)
        self.assertEqual(report["rows"][0]["reason"], "invalid_date_excluded_from_trends")
        for artifact in [json.dumps(report), self.client.get(base+"/export").text, self.db.read_bytes().decode("latin1")]:
            for forbidden in ["private-source-abc", "99876", "customer@example.org"]:
                self.assertNotIn(forbidden, artifact)
        self.assertIn("[phone]", report["reviews"][0]["text"])

    def test_empty_praise_neutral_abstain_through_public_http_contract(self):
        for text, result, analyzed in [("", None, 0), ("Delivery was excellent.","positive",1),
                                        ("I ordered the blue mug.","neutral",1),("商品が届きませんでした。",None,0)]:
            with self.subTest(text=text):
                base = "/api/runs/" + self.client.post("/api/runs",content=csv_bytes([("x",text,"")])).json()["id"]
                self.client.post(base+"/analyze")
                r = self.finish(base)
                self.assertEqual(r["coverage"]["analyzed"],analyzed)
                self.assertEqual(r["cards"],[])
                if result:
                    self.assertEqual(r["sentiments"][result],1)
                if not text:
                    self.assertEqual(r["run"]["calls"],0)

    def test_invalid_provider_and_empty_auth_leave_no_orphan_session(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY":""}):
            for provider in ["unknown","openai"]:
                response = self.client.post(f"/api/runs?sample=true&provider={provider}")
                self.assertEqual(response.status_code,400)
        self.assertEqual(self.client.get("/api/runs").json(),[])
