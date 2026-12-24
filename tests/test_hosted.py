"""Hosted API checks through independent HTTP servers with no shared run storage."""

from contextlib import contextmanager
from copy import deepcopy
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from api.index import handler
from feedback.intake import MAX_BYTES
from feedback.hosted import MODEL


@contextmanager
def instance():
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .03}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def request(base, path, value=None, headers=None):
    if isinstance(value, dict):
        value = json.dumps(value).encode()
    req = Request(base + path, data=value, headers=headers or {})
    try:
        response = urlopen(req, timeout=8)
    except HTTPError as error:
        response = error
    with response:
        body = response.read()
        data = json.loads(body) if "json" in response.headers.get("content-type", "") else body
        return response.status, data, response.headers


class HostedTests(unittest.TestCase):
    def test_cold_instance_replays_exact_sample_and_export(self):
        with instance() as first:
            _, ready, _ = request(first, "/api/hosted/prepare?sample=true", b"")
            self.assertEqual(ready["report"]["coverage"]["pending"], 6)
        with instance() as fresh:
            code, final, _ = request(fresh, "/api/hosted/step", {"document": ready["document"]})
            self.assertEqual(code, 200)
            self.assertEqual(final["report"]["sentiments"], {"positive": 1, "negative": 3, "mixed": 1, "neutral": 1})
            self.assertEqual(final["report"]["complaint_count"], 4)
            self.assertIn("3/6 (50.0%)", final["markdown"])
            self.assertEqual(final["report"]["cards"][0]["counterexample"]["review_id"], "R04")
            # Reopening the same completed version retains timestamp and content.
            _, again, _ = request(fresh, "/api/hosted/step", {"document": final["document"]})
            self.assertEqual(again, final)
            for review in final["report"]["reviews"]:
                for obs in review["observations"]:
                    self.assertEqual(review["text"][obs["start"]:obs["end"]], obs["quote"])

    def test_request_routes_origins_and_absent_server_history(self):
        with instance() as base:
            self.assertEqual(request(base, "/api/index?route=health")[1]["storage"], "browser")
            self.assertIn(b"shop-101", request(base, "/api/index?route=sample.csv")[1])
            self.assertEqual(request(base, "/api/runs")[0], 404)
            _, item, headers = request(base, "/api/hosted/prepare?sample=true", b"")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertIsNone(headers.get("Set-Cookie"))
            self.assertEqual(request(base, "/api/runs/" + item["document"]["id"] + "/report")[0], 404)
            self.assertEqual(request(base, "/api/hosted/preview", b"",
                                     {"Origin": "https://unrelated.invalid"})[0], 403)
            self.assertEqual(request(base, "/api/hosted/step", b"{wrong")[0], 400)
            prefix = b"text,unused\nGood,"
            maximum = prefix + b"x" * (MAX_BYTES - len(prefix))
            self.assertEqual(request(base, "/api/hosted/preview", maximum)[0], 200)
            # The server can reject from Content-Length before the client sends a body.
            # Separate the header exchange so OS socket buffers cannot hide the 413.
            connection = HTTPConnection(urlsplit(base).netloc, timeout=8)
            try:
                connection.putrequest("POST", "/api/hosted/preview")
                connection.putheader("Content-Length", str(MAX_BYTES + 1))
                connection.endheaders()
                with connection.getresponse() as response:
                    self.assertEqual(response.status, 413)
                    self.assertIn("1 MiB", json.load(response)["detail"])
            finally:
                connection.close()

    def test_prepare_discards_source_identifiers_and_unselected_columns(self):
        data = b"review_id,text,other,date\nsensitive-id,Contact owner@example.com or +1 202 555 9642.,private,invalid"
        with instance() as base:
            _, preview, _ = request(base, "/api/hosted/preview", data)
            _, saved, _ = request(base, "/api/hosted/prepare", data)
            for workspace in (preview, saved):
                rendered = json.dumps(workspace)
                for value in ("sensitive-id", "@example.com", "555 9642", "private"):
                    self.assertNotIn(value, rendered)
                self.assertIn("[email]", rendered)
                self.assertIn("[phone]", rendered)
            self.assertIsNone(preview["reviews"][0]["date"])

    def test_correction_rebuilds_counts_and_keeps_previous_revision(self):
        with instance() as base:
            _, ready, _ = request(base, "/api/hosted/prepare?sample=true", b"")
            _, original, _ = request(base, "/api/hosted/step", {"document": ready["document"]})
            delivery = original["report"]["cards"][0]["evidence"][0]
            edit = dict(review_id=delivery["review_id"], observation_index=delivery["index"], category="other",
                        polarity="negative", reason="Escalated by help@example.com", revision=2)
            _, changed, _ = request(base, "/api/hosted/correct", {"document":original["document"], "edit":edit})
            self.assertEqual(changed["report"]["revision"], 3)
            self.assertEqual(changed["report"]["cards"][0]["count"], 2)
            self.assertIn("[email]", changed["report"]["corrections"][0]["reason"])
            self.assertNotIn("help@example.com", json.dumps(changed))
            self.assertEqual(original["report"]["cards"][0]["count"], 3)
            self.assertEqual(request(base, "/api/hosted/correct", {"document":changed["document"],"edit":edit})[0], 400)

    def test_distinct_periods_and_zero_denominator(self):
        with instance() as base:
            doc = request(base, "/api/hosted/prepare?sample=true", b"")[1]["document"]
            doc = request(base, "/api/hosted/step", {"document":doc})[1]["document"]
            periods = dict(start1="2026-12-12", end1="2026-12-13", start2="2026-12-14", end2="2026-12-20")
            code, result, _ = request(base, "/api/hosted/compare", {"document":doc,"periods":periods})
            self.assertEqual(code, 200)
            self.assertEqual([p["analyzed"] for p in result["periods"]], [2,4])
            self.assertEqual(result["categories"][0]["delta_pp"], -75)
            periods.update(start1="2025-01-01", end1="2025-01-03")
            self.assertEqual(request(base, "/api/hosted/compare", {"document":doc,"periods":periods})[0], 400)

    def test_invalid_and_incompatible_checkpoints_rejected(self):
        with instance() as base:
            doc = request(base, "/api/hosted/prepare?sample=true", b"")[1]["document"]
            for tweak in [lambda d: d.update(processed=999), lambda d: d.update(revision=True),
                          lambda d: d.update(version="obsolete"), lambda d: d.update(cloud_key="unused"),
                          lambda d: d["rows"][0].update(bucket="invalid"),
                          lambda d: d["reviews"][0].update(text="This is not the sample."),
                          lambda d: d["reviews"][0].update(text="hello@example.org")]:
                modified = deepcopy(doc)
                tweak(modified)
                self.assertEqual(request(base, "/api/hosted/step", {"document":modified})[0], 400)

    def test_resume_across_two_servers_after_chunk_boundary(self):
        data = ("text\n" + "Delivery was late.\n" * 12).encode()
        with instance() as base:
            doc = request(base, "/api/hosted/prepare", data)[1]["document"]
            partial = request(base, "/api/hosted/step", {"document":doc})[1]
            self.assertEqual(partial["report"]["coverage"]["analyzed"], 8)
            self.assertEqual(partial["report"]["run"]["status"], "paused")
        with instance() as fresh:
            done = request(fresh, "/api/hosted/step", {"document":partial["document"]})[1]
            self.assertEqual(done["report"]["cards"][0]["count"], 12)
            self.assertEqual(done["report"]["run"]["status"], "completed")

    def test_no_eligible_and_unsupported_language(self):
        with instance() as base:
            empty = request(base, "/api/hosted/prepare", b"text\n")[1]["report"]
            self.assertEqual(empty["cards"], [])
            self.assertEqual(empty["run"]["calls"], 0)
            doc = request(base, "/api/hosted/prepare", "text\n日本語です\n".encode())[1]["document"]
            result = request(base, "/api/hosted/step", {"document":doc})[1]["report"]
            self.assertEqual(result["coverage"]["needs_inspection"], 1)
            self.assertTrue(result["coverage"]["partial"])

    def test_committed_reviews_are_validated_without_repeat_inference(self):
        with instance() as base, patch.object(MODEL, "classify", wraps=MODEL.classify) as classify:
            doc = request(base, "/api/hosted/prepare", b"text\n" + b"Delivery was late.\n" * 12)[1]["document"]
            doc = request(base, "/api/hosted/step", {"document":doc})[1]["document"]
            self.assertEqual(classify.call_count, 8)
            doc = request(base, "/api/hosted/step", {"document":doc})[1]["document"]
            self.assertEqual(classify.call_count, 12)
            edit = dict(review_id="R01", observation_index=0, category="other", polarity="negative",
                        reason="Owner reviewed the original.", revision=doc["revision"])
            self.assertEqual(request(base, "/api/hosted/correct", {"document":doc, "edit":edit})[0], 200)
            self.assertEqual(classify.call_count, 12)
            doc["committed"][0]["spans"][0][1] = 9999
            self.assertEqual(request(base, "/api/hosted/step", {"document":doc})[0], 400)
            self.assertEqual(classify.call_count, 12)

    def test_existing_public_document_migrates_without_a_lost_revision(self):
        with instance() as base:
            prepared = request(base,"/api/hosted/prepare?sample=true",b"")[1]
            done = request(base,"/api/hosted/step",{"document":prepared["document"]})[1]
            legacy = {k:v for k,v in done["document"].items() if k != "committed"}
            upgraded = request(base,"/api/hosted/step",{"document":legacy})[1]
            self.assertEqual(upgraded["document"]["revision"], done["document"]["revision"])
            self.assertEqual(upgraded["markdown"], done["markdown"])
            self.assertEqual(len(upgraded["document"]["committed"]), 6)
