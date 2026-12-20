from __future__ import annotations

import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from repopilot import llm
from repopilot.llm import GeminiProvider, parse_llm_response


class _FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> _FakeResponse:  # noqa: PYI034
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


class TestLLMResilience(unittest.TestCase):
    def test_parse_fenced_json_with_prose(self) -> None:
        response = parse_llm_response(
            'Here you go:\n```json\n{"overview": "fenced"}\n```\nHope that helps.'
        )
        self.assertEqual(response.overview, "fenced")

    def test_parse_fence_without_language(self) -> None:
        response = parse_llm_response('```\n{"overview": "plain fence"}\n```')
        self.assertEqual(response.overview, "plain fence")

    def test_parse_non_object_json_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_llm_response('["not", "an", "object"]')

    def test_parse_normalizes_lists_and_blank_text(self) -> None:
        response = parse_llm_response(
            json.dumps(
                {
                    "overview": "   ",
                    "how_to_run": "python main.py",
                    "entry_points": [1, None, {"bad": True}, "main.py"],
                    "caveats": [],
                }
            )
        )
        self.assertEqual(response.overview, llm.DEFAULT_UNKNOWN_TEXT)
        self.assertEqual(response.how_to_run, ["python main.py"])
        self.assertEqual(response.entry_points, ["1", "main.py"])
        self.assertEqual(response.caveats, [])

    def test_rate_limit_sleeps_when_needed(self) -> None:
        provider = GeminiProvider(api_key="test", rate_limit_sleep=4.0)
        provider._last_request_time = 98.0
        with patch("repopilot.llm.time.sleep") as sleep:
            with patch("repopilot.llm.time.monotonic", return_value=100.0):
                provider._respect_rate_limit()
        sleep.assert_called_once_with(2.0)
        self.assertEqual(provider._last_request_time, 100.0)

    def test_rate_limit_first_call_does_not_sleep(self) -> None:
        provider = GeminiProvider(api_key="test", rate_limit_sleep=4.0)
        with patch("repopilot.llm.time.sleep") as sleep:
            with patch("repopilot.llm.time.monotonic", return_value=50.0):
                provider._respect_rate_limit()
        sleep.assert_not_called()
        self.assertEqual(provider._last_request_time, 50.0)

    def test_generate_retries_retryable_http_error(self) -> None:
        provider = GeminiProvider(api_key="test", rate_limit_sleep=0.0)
        payload = json.dumps({"candidates": [{"content": {"parts": [{"text": "hello"}]}}]}).encode(
            "utf-8"
        )
        error = urllib.error.HTTPError(provider.url, 503, "Unavailable", {}, io.BytesIO(b""))
        with patch(
            "repopilot.llm.urllib.request.urlopen",
            side_effect=[error, _FakeResponse(payload)],
        ) as urlopen:
            with patch("repopilot.llm.time.sleep") as sleep:
                result = provider.generate("prompt")
        self.assertEqual(result, "hello")
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(llm.BASE_RETRY_DELAY)

    def test_generate_does_not_retry_client_error(self) -> None:
        provider = GeminiProvider(api_key="test", rate_limit_sleep=0.0)
        error = urllib.error.HTTPError(provider.url, 400, "Bad Request", {}, io.BytesIO(b""))
        with patch("repopilot.llm.urllib.request.urlopen", side_effect=error) as urlopen:
            with patch("repopilot.llm.time.sleep") as sleep:
                with self.assertRaises(RuntimeError):
                    provider.generate("prompt")
        self.assertEqual(urlopen.call_count, 1)
        sleep.assert_not_called()

    def test_generate_unexpected_payload_shape(self) -> None:
        provider = GeminiProvider(api_key="test", rate_limit_sleep=0.0)
        with patch(
            "repopilot.llm.urllib.request.urlopen",
            return_value=_FakeResponse(b'{"candidates": []}'),
        ):
            with self.assertRaisesRegex(RuntimeError, "Unexpected response format"):
                provider.generate("prompt")

    def test_generate_invalid_json_payload(self) -> None:
        provider = GeminiProvider(api_key="test", rate_limit_sleep=0.0)
        with patch(
            "repopilot.llm.urllib.request.urlopen",
            return_value=_FakeResponse(b"not json"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Unexpected response format"):
                provider.generate("prompt")


if __name__ == "__main__":
    unittest.main()
