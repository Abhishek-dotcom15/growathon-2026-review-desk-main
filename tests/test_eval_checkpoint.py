import tempfile
import unittest
from pathlib import Path

from eval.run import bind_checkpoint, evaluate_set
from feedback.classifier import ProviderError
from feedback.store import Store


class FixtureProvider:
    meta = {"provider": "test", "model": "fixed", "version": "1"}
    last_usage = None

    def __init__(self):
        self.calls = []
        self.fail = False

    def preflight(self):
        pass

    def classify(self, review_id, text, repair=None):
        self.calls.append(review_id)
        if self.fail and review_id == "R02":
            raise ProviderError("quota_exhausted")
        return {"review_id": review_id, "language": "en", "outcome": "neutral",
                "observations": [], "reason_code": None}


class CheckpointTests(unittest.TestCase):
    def test_frozen_identity_required_to_resume(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "check.sqlite3")
            bind_checkpoint(store, {"model": "x", "gold": "v1"})
            bind_checkpoint(store, {"gold": "v1", "model": "x"})
            with self.assertRaisesRegex(ValueError, "changed"):
                bind_checkpoint(store, {"model": "x", "gold": "v2"})

    def test_only_unfinished_reviews_run_after_a_pause(self):
        gold = [{"id": str(i), "text": "I purchased a bowl " + str(i),
                 "observations": [], "sentiment": "neutral"} for i in range(3)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "check.sqlite3"
            store = Store(path)
            provider = FixtureProvider()
            provider.fail = True
            with self.assertRaisesRegex(SystemExit, "1/3"):
                evaluate_set(gold, provider, store)
            provider.fail = False
            result = evaluate_set(gold, provider, Store(path))
            self.assertEqual(result["analyzed"], 3)
            self.assertEqual(provider.calls, ["R01", "R02", "R02", "R03"])
            self.assertEqual(evaluate_set(gold, provider, store), result)
            self.assertEqual(len(provider.calls), 4)


if __name__ == "__main__":
    unittest.main()
