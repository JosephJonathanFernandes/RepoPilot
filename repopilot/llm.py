"""LLM integration — optional explanatory layer on top of deterministic evidence."""

from __future__ import annotations

import dataclasses
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Protocol

from repopilot.models import ExplanationResponse, RepositoryEvidence

# The free Gemini tier is limited to 15 requests per minute; a small delay
# between consecutive calls keeps us safely under that ceiling during benchmarks.
GEMINI_RATE_LIMIT_SLEEP = 4.0
MAX_RETRIES = 5
BASE_RETRY_DELAY = 2.0
RETRYABLE_HTTP_STATUS = {429, 500, 502, 503, 504}
DEFAULT_UNKNOWN_TEXT = "Not determined from available repository evidence."


class LLMProvider(Protocol):
    def generate(self, prompt: str) -> str: ...


class GeminiProvider:
    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        rate_limit_sleep: float = GEMINI_RATE_LIMIT_SLEEP,
    ):
        self.api_key = api_key
        self.model = model
        self.rate_limit_sleep = rate_limit_sleep
        self._last_request_time: float | None = None
        self.url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            f"?key={self.api_key}"
        )

    def _respect_rate_limit(self) -> None:
        if self._last_request_time is not None and self.rate_limit_sleep > 0:
            elapsed = time.monotonic() - self._last_request_time
            remaining = self.rate_limit_sleep - elapsed
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_time = time.monotonic()

    def generate(self, prompt: str) -> str:
        self._respect_rate_limit()

        data = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "response_mime_type": "application/json",
            },
        }

        request = urllib.request.Request(
            self.url,
            data=json.dumps(data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        last_error: Exception | None = None
        for attempt in range(MAX_RETRIES):
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    result = json.loads(response.read().decode("utf-8"))
                try:
                    text = result["candidates"][0]["content"]["parts"][0]["text"]
                except (KeyError, IndexError, TypeError) as exc:
                    raise RuntimeError("Unexpected response format from Gemini API") from exc
                return str(text)
            except urllib.error.HTTPError as exc:  # noqa: PERF203 - retry loop
                last_error = exc
                if exc.code in RETRYABLE_HTTP_STATUS and attempt < MAX_RETRIES - 1:
                    time.sleep(BASE_RETRY_DELAY * (2**attempt))
                    continue
                raise RuntimeError(f"Failed to communicate with Gemini API: {exc}") from exc
            except urllib.error.URLError as exc:
                last_error = exc
                if attempt < MAX_RETRIES - 1:
                    time.sleep(BASE_RETRY_DELAY * (2**attempt))
                    continue
                raise RuntimeError(f"Failed to communicate with Gemini API: {exc}") from exc
            except (json.JSONDecodeError, ValueError) as exc:
                raise RuntimeError("Unexpected response format from Gemini API") from exc

        raise RuntimeError(
            f"Failed to communicate with Gemini API after {MAX_RETRIES} attempts: {last_error}"
        )


class DataclassEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            return dataclasses.asdict(obj)
        return super().default(obj)


def build_prompt(evidence: RepositoryEvidence) -> str:
    evidence_json = json.dumps(evidence, cls=DataclassEncoder, indent=2)

    return f"""You are RepoPilot, a technical repository analysis assistant.

You have been provided with deterministic, structured evidence extracted from a codebase.
Your job is to explain the repository, connect the evidence, and communicate uncertainty.

EVIDENCE PACK:
```json
{evidence_json}
```

CRITICAL RULES:
1. Do not invent facts. If the evidence does not establish something, say: "{DEFAULT_UNKNOWN_TEXT}" Do not guess.
2. Distinguish evidence from interpretation. State what the evidence is, then what it implies.
3. Preserve uncertainty. Do not use definitive language if the confidence is not HIGH. Use terms like "appears to", "suggests", or "likely".
4. Do not fabricate run commands. Only explain commands contained in the RunInstructions.
5. Do not fabricate dependencies. Only mention dependencies present in RepositoryFacts.
6. Provide source traceability where practical. Mention the files or patterns that lead to your conclusions. Do NOT invent line numbers or file paths.
7. Identify important files based on evidence (e.g. they are entry points or configuration manifests).
8. Suggest potential contribution areas based purely on the structure (e.g. "Add support for additional languages", "Improve architecture detection", "Add tests for X"). Do not invent project plans. Label them as "potential areas".

FORMAT:
Respond ONLY with a valid JSON object following this exact schema:
{{
  "overview": "A concise overview of what this repository appears to be.",
  "architecture": "Explanation of the repository architecture.",
  "how_to_run": ["Step 1", "Step 2"],
  "entry_points": ["Explanation of entry point 1", "Explanation of entry point 2"],
  "important_files": ["File 1: reason", "File 2: reason"],
  "dependencies": ["Dependency 1", "Dependency 2"],
  "getting_started": "A short guide on getting started.",
  "contribution_areas": ["Potential area 1", "Potential area 2"],
  "caveats": ["Caveat 1", "Caveat 2"]
}}
"""


def _strip_code_fence(response_text: str) -> str:
    stripped = response_text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", stripped, re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced.group(1).strip()
    return stripped


def _as_text(value: Any, default: str = DEFAULT_UNKNOWN_TEXT) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def _as_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, (str, int, float))]
    return []


def parse_llm_response(response_text: str) -> ExplanationResponse:
    cleaned = _strip_code_fence(response_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Failed to parse structured LLM response: {exc}\nResponse was: {response_text}"
        ) from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"Failed to parse structured LLM response: expected JSON object\n"
            f"Response was: {response_text}"
        )

    return ExplanationResponse(
        overview=_as_text(data.get("overview")),
        architecture=_as_text(data.get("architecture")),
        how_to_run=_as_list(data.get("how_to_run")),
        entry_points=_as_list(data.get("entry_points")),
        important_files=_as_list(data.get("important_files")),
        dependencies=_as_list(data.get("dependencies")),
        getting_started=_as_text(data.get("getting_started")),
        contribution_areas=_as_list(data.get("contribution_areas")),
        caveats=_as_list(data.get("caveats")),
    )


def generate_explanation(
    evidence: RepositoryEvidence, provider: LLMProvider
) -> ExplanationResponse:
    prompt = build_prompt(evidence)
    response_text = provider.generate(prompt)
    return parse_llm_response(response_text)
