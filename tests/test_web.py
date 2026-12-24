"""Exercise the same HTTP entry points used by the local browser workspace."""

import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import create_app


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.client = TestClient(create_app(Path(self.directory.name) / "reviews.db"),
                                 base_url="http://127.0.0.1")

    def tearDown(self):
        self.client.close()
        self.directory.cleanup()

    def test_sample_analysis_revisions_comparison_and_deletion(self):
        page = self.client.get("/")
        self.assertIn("Review workspace", page.text)
        self.assertIn("frame-ancestors 'none'", page.headers["Content-Security-Policy"])
        preview = self.client.post("/api/preview?sample=true").json()
        self.assertEqual(len(preview["reviews"]), 6)
        self.assertEqual(len(preview["rows"]), 8)
        run_id = self.client.post("/api/runs?sample=true&provider=local").json()["id"]
        base = "/api/runs/" + run_id
        self.assertEqual(self.client.post(base + "/analyze").status_code, 200)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            progress = self.client.get(base + "/progress").json()
            if not progress["active"]:
                break
            time.sleep(.03)
        self.assertFalse(progress["active"])
        self.assertIsNone(progress["error"])
        report = self.client.get(base + "/report").json()
        self.assertEqual(report["coverage"]["analyzed"], 6)
        self.assertEqual(report["cards"][0]["category"], "delivery")
        self.assertEqual(report["cards"][0]["count"], 3)
        version = report["revision"]
        dates = sorted({r["date"] for r in report["reviews"] if r["date"]})
        early, late = dates[0], dates[-1]
        compare = self.client.post(base + "/compare", json=dict(
            start1=early, end1=early, start2=late, end2=late, revision=version))
        self.assertEqual(compare.status_code, 200)
        self.assertEqual(len(compare.json()["periods"]), 2)
        observation = report["cards"][0]["evidence"][0]
        edits = dict(review_id=observation["review_id"], observation_index=observation["index"],
                     category="other", polarity="negative", reason="Operator reassigned this example.", revision=version)
        revised = self.client.post(base + "/correct", json=edits)
        self.assertEqual(revised.status_code, 200)
        self.assertGreater(revised.json()["revision"], version)
        self.assertEqual(self.client.post(base + "/correct", json=edits).status_code, 400)
        self.assertEqual(self.client.get(base + "/report", params={"revision": version}).json(), report)
        download = self.client.get(base + "/export", params={"revision": version})
        self.assertIn("attachment", download.headers["Content-Disposition"])
        self.assertIn("3/6", download.text)
        self.assertTrue(self.client.delete(base).json()["deleted"])
        self.assertEqual(self.client.get("/api/runs").json(), [])

    def test_preview_respects_privacy_limits_and_browser_origin(self):
        data = b"review_id,text,unused\nsecret-1,Contact alex@example.org,private name"
        preview = self.client.post("/api/preview", content=data)
        self.assertEqual(preview.status_code, 200)
        self.assertIn("[email]", preview.text)
        for private in ("secret-1", "alex@example.org", "private name"):
            self.assertNotIn(private, preview.text)
        self.assertEqual(self.client.post("/api/preview", content=b"x" * (1024 * 1024 + 1)).status_code, 413)
        self.assertEqual(self.client.post("/api/preview", content=b"missing\ncell").status_code, 400)
        self.assertEqual(self.client.post("/api/runs?sample=true", headers={"Origin": "https://unrelated.invalid"}).status_code, 403)
        self.assertEqual(self.client.get("/", headers={"Host": "unrelated.invalid"}).status_code, 403)
        self.assertEqual(self.client.post("/api/runs?sample=true", headers={"Sec-Fetch-Site":"cross-site"}).status_code, 403)
        self.assertEqual(self.client.get("/api/runs").json(), [])


if __name__ == "__main__":
    unittest.main()
