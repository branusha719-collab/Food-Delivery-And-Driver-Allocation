"""Provider-independent GenAI client with env-only Gemini config & deterministic fallback."""
import json
import logging
import os
from dataclasses import dataclass
from typing import Callable

import httpx

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
MAX_RESPONSE_CHARS = 16000
MAX_OUTPUT_TOKENS = 1024


@dataclass(frozen=True)
class GenAIResult:
    structured: dict
    provider_used: str  # "gemini" | "deterministic_fallback"
    model_name: str
    fallback_reason: str | None = None


class GenAIClient:
    """
    Calls Gemini when GENAI_PROVIDER=gemini and GEMINI_API_KEY is configured in env.
    Falls back cleanly to `fallback_fn` on missing credentials, timeouts, HTTP errors,
    or malformed JSON responses. Never logs prompts, keys, or private DB fields.
    """

    def __init__(self, http_client: httpx.Client | None = None):
        self._http_client = http_client

    @staticmethod
    def _config_from_env() -> tuple[str, str, str, float]:
        provider = os.getenv("GENAI_PROVIDER", "fallback").strip().lower()
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        try:
            timeout = float(os.getenv("GENAI_TIMEOUT_SEC", "10.0"))
        except ValueError:
            timeout = 10.0
        timeout = max(0.5, min(timeout, 60.0))
        return provider, api_key, model, timeout

    def generate_structured(
        self,
        system_instruction: str,
        user_payload: dict,
        required_keys: tuple[str, ...],
        fallback_fn: Callable[[], dict],
    ) -> GenAIResult:
        provider, api_key, model, timeout = self._config_from_env()

        if provider != "gemini":
            return GenAIResult(
                structured=fallback_fn(),
                provider_used="deterministic_fallback",
                model_name="deterministic-template-v1",
                fallback_reason="provider_configured_as_fallback",
            )

        if not api_key:
            logger.info("GENAI_PROVIDER=gemini but GEMINI_API_KEY is unset; using deterministic fallback.")
            return GenAIResult(
                structured=fallback_fn(),
                provider_used="deterministic_fallback",
                model_name="deterministic-template-v1",
                fallback_reason="missing_api_key",
            )

        url = f"{GEMINI_BASE_URL}/{model}:generateContent"
        request_body = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": json.dumps(user_payload, ensure_ascii=False)}],
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": MAX_OUTPUT_TOKENS,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }

        try:
            if self._http_client is not None:
                response = self._http_client.post(
                    url, json=request_body, headers=headers, timeout=timeout
                )
            else:
                with httpx.Client(timeout=timeout) as client:
                    response = client.post(url, json=request_body, headers=headers)

            if response.status_code != 200:
                logger.warning("Gemini API returned HTTP %s; using deterministic fallback.", response.status_code)
                return GenAIResult(
                    structured=fallback_fn(),
                    provider_used="deterministic_fallback",
                    model_name="deterministic-template-v1",
                    fallback_reason=f"http_status_{response.status_code}",
                )

            data = response.json()
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            if not isinstance(text, str) or not text.strip():
                logger.warning("Gemini response was empty; using deterministic fallback.")
                return GenAIResult(
                    structured=fallback_fn(),
                    provider_used="deterministic_fallback",
                    model_name="deterministic-template-v1",
                    fallback_reason="malformed_response",
                )
            if len(text) > MAX_RESPONSE_CHARS:
                logger.warning("Gemini response exceeded size cap (%d chars); using fallback.", len(text))
                return GenAIResult(
                    structured=fallback_fn(),
                    provider_used="deterministic_fallback",
                    model_name="deterministic-template-v1",
                    fallback_reason="oversized_response",
                )
            try:
                parsed = json.loads(text)
            except (json.JSONDecodeError, TypeError):
                logger.warning("Gemini response was not valid JSON; using deterministic fallback.")
                return GenAIResult(
                    structured=fallback_fn(),
                    provider_used="deterministic_fallback",
                    model_name="deterministic-template-v1",
                    fallback_reason="malformed_response",
                )

            if not isinstance(parsed, dict) or not all(k in parsed for k in required_keys):
                logger.warning("Gemini response missing required keys; using deterministic fallback.")
                return GenAIResult(
                    structured=fallback_fn(),
                    provider_used="deterministic_fallback",
                    model_name="deterministic-template-v1",
                    fallback_reason="malformed_response",
                )

            # Reject empty string / non-list malformed field values
            for k in required_keys:
                val = parsed.get(k)
                if k in ("summary", "explanation", "answer"):
                    if not isinstance(val, str) or not val.strip():
                        return GenAIResult(
                            structured=fallback_fn(),
                            provider_used="deterministic_fallback",
                            model_name="deterministic-template-v1",
                            fallback_reason="malformed_response",
                        )
                elif k in ("recommendations", "keyFactors"):
                    if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
                        return GenAIResult(
                            structured=fallback_fn(),
                            provider_used="deterministic_fallback",
                            model_name="deterministic-template-v1",
                            fallback_reason="malformed_response",
                        )

            return GenAIResult(
                structured=parsed,
                provider_used="gemini",
                model_name=model,
                fallback_reason=None,
            )

        except httpx.TimeoutException:
            logger.warning("Gemini API timed out after %.1fs; using deterministic fallback.", timeout)
            return GenAIResult(
                structured=fallback_fn(),
                provider_used="deterministic_fallback",
                model_name="deterministic-template-v1",
                fallback_reason="timeout",
            )
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            logger.warning("Gemini API call/parse error; using deterministic fallback.")
            return GenAIResult(
                structured=fallback_fn(),
                provider_used="deterministic_fallback",
                model_name="deterministic-template-v1",
                fallback_reason="api_or_parse_error",
            )
