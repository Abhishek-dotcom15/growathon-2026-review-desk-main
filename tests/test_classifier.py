import copy
import io
import json
import os
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from feedback.classifier import ProviderError, get_provider, validate_result


def classify_local(text):
    return validate_result("R01", text, get_provider("local").classify("R01", text))


class EvidenceValidationTests(unittest.TestCase):
    def setUp(self):
        self.text = "La caja era bonita pero la entrega llegó tarde."
        self.payload = {"review_id": "R01", "language": "es", "outcome": "opinions",
                        "reason_code": None, "observations": [
                            {"category": "packaging", "polarity": "positive",
                             "quote": "La caja era bonita", "blocked": False},
                            {"category": "delivery", "polarity": "negative",
                             "quote": "la entrega llegó tarde", "blocked": False}]}

    def test_native_unicode_offsets_and_sentiment(self):
        result = validate_result("R01", self.text, self.payload)
        self.assertEqual((result["sentiment"], result["language"]), ("mixed", "es"))
        for item in result["observations"]:
            self.assertEqual(self.text[item["start"]:item["end"]], item["quote"])

    def test_repeated_substring_selects_first_occurrence(self):
        payload = copy.deepcopy(self.payload)
        payload["observations"] = payload["observations"][:1]
        self.assertEqual(validate_result("R01", self.text * 2, payload)["observations"][0]["start"], 0)

    def test_invalid_evidence_throws_without_partial_result(self):
        for field, value in (("quote", "a paraphrase"), ("quote", " "),
                             ("category", {"unexpected": True}), ("category", "staffing"),
                             ("polarity", "mixed"), ("blocked", "false"), ("unexpected", True)):
            with self.subTest(field=field, value=value):
                payload = copy.deepcopy(self.payload)
                payload["observations"][1][field] = value
                with self.assertRaises(ValueError):
                    validate_result("R01", self.text, payload)
        payload = copy.deepcopy(self.payload)
        payload["observations"][0]["blocked"] = True
        with self.assertRaisesRegex(ValueError, "invalid_blocker"):
            validate_result("R01", self.text, payload)

    def test_invalid_outcomes_and_review_identity(self):
        for field, value in (("observations", []), ("outcome", "neutral"), ("review_id", "R02"),
                             ("language", "und"), ("reason_code", "freeform"), ("extra", 7)):
            payload = {**self.payload, field: value}
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_result("R01", self.text, payload)

    def test_abstention_and_neutral_are_distinct(self):
        neutral = {"review_id": "R01", "outcome": "neutral", "observations": [], "reason_code": None}
        self.assertEqual(validate_result("R01", "facts", neutral)["sentiment"], "neutral")
        abstained = {**neutral, "outcome": "abstain", "reason_code": "unsupported_language"}
        analysis = validate_result("R01", "∑", abstained)
        self.assertEqual((analysis["state"], analysis["sentiment"]), ("needs_inspection", None))


class ProviderTests(unittest.TestCase):
    def test_local_known_sample_and_unseen_aspects(self):
        for text, expected in [
            ("The mug feels sturdy, but delivery took nine days and was too slow.",
             {("product", "positive"), ("delivery", "negative")}),
            ("The packing was excellent, but my promised refund is a week late.",
             {("packaging", "positive"), ("returns_refunds", "negative")}),
            ("El embalaje estaba aplastado, pero el agente fue amable.",
             {("packaging", "negative"), ("support", "positive")}),
            ("No issues with delivery.", {("delivery", "positive")}),
        ]:
            with self.subTest(text=text):
                observations = classify_local(text)["observations"]
                self.assertEqual({(i["category"], i["polarity"]) for i in observations}, expected)
        self.assertTrue(any(o["blocked"] for o in classify_local("My cart froze and I couldn't place my order.")["observations"]))

    def test_local_abstains_or_returns_facts(self):
        self.assertEqual(classify_local("I ordered the blue mug.")["sentiment"], "neutral")
        self.assertEqual(classify_local("Compré tres vasos.")["sentiment"], "neutral")
        self.assertEqual(classify_local("La livraison était lente.")["reason"], "unsupported_language")
        self.assertEqual(classify_local("配送が遅かったです。")["reason"], "unsupported_language")
        self.assertEqual(classify_local("Yeah right, great service.")["reason"], "ambiguous")

    def test_missing_key_is_visible(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}), self.assertRaises(ProviderError) as error:
            get_provider("gemini").preflight()
        self.assertEqual(error.exception.code, "missing_api_key")

    def test_cloud_protocols_and_safe_payload(self):
        value = {"review_id": "R01", "language": "en", "outcome": "neutral",
                 "reason_code": None, "observations": []}
        for name in ("gemini", "openai"):
            if name == "gemini":
                response = {"candidates": [{"content": {"parts": [{"text": json.dumps(value)}]}}],
                            "usageMetadata": {"totalTokenCount": 300}}
            else:
                response = {"choices": [{"message": {"content": json.dumps(value)}}],
                            "usage": {"total_tokens": 300}}
            with self.subTest(name=name), patch.dict(os.environ, {name.upper() + "_API_KEY": "fake-key"}):
                with patch("feedback.classifier._post_json", return_value=response) as request:
                    provider = get_provider(name)
                    self.assertEqual(provider.classify("R01", "I placed the order.", "wrong_review_id"), value)
                    self.assertEqual(provider.last_usage, 300)
                    url, headers, body = request.call_args.args
                    self.assertNotIn("fake-key", url + json.dumps(body))
                    self.assertIn("I placed the order.", json.dumps(body))
                    self.assertNotIn("tools", body)
                    self.assertIn("fake-key", str(headers))
                    if name == "gemini":
                        schema = body["generationConfig"]["responseJsonSchema"]
                    else:
                        schema = body["response_format"]["json_schema"]["schema"]
                        self.assertTrue(body["response_format"]["json_schema"]["strict"])
                    self.assertEqual(schema["properties"]["outcome"]["enum"], ["opinions", "neutral", "abstain"])
                    self.assertFalse(schema["additionalProperties"])

    def test_provider_preserves_unavailable_and_invalid_output_paths(self):
        error = HTTPError("https://example.com", 503, "offline", {}, io.BytesIO(b""))
        opener = Mock()
        opener.open.side_effect = error
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake"}), patch(
                "feedback.classifier.build_opener", return_value=opener), self.assertRaises(ProviderError) as caught:
            get_provider("gemini").classify("R01", "Review")
        self.assertTrue(caught.exception.transient)
        self.assertEqual(caught.exception.code, "provider_unavailable")
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake"}), patch(
                "feedback.classifier._post_json", return_value={"candidates": []}):
            self.assertIsNone(get_provider("gemini").classify("R01", "Review"))


if __name__ == "__main__":
    unittest.main()
