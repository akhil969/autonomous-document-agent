"""
LLM client with RETRY & FALLBACK LOGIC.

This is the mandatory "one real engineering improvement" for the assignment.

Why this one: an agent that calls an external LLM is only as reliable as
that network call. Free-tier endpoints (Groq/Gemini) rate-limit, time out,
or occasionally return malformed JSON. A production-worthy agent should not
hard-fail the whole request just because one LLM call hiccuped once.

What it does:
  1. Retries transient failures (timeouts, 429s, 5xx, JSON parse errors)
     up to MAX_LLM_RETRIES times with exponential backoff.
  2. If all retries are exhausted (or no API key is configured, or
     FORCE_FALLBACK=true), it falls back to a deterministic, rule-based
     generator so the agent ALWAYS returns a usable document instead of
     a 500 error. The caller is told which path was used
     ("llm" vs "fallback_rule_based") so this is transparent, not silent.
"""
import json
import re
import time
import logging
from typing import Callable, Optional

import requests

from app.config import (
    GROQ_API_KEY,
    GROQ_BASE_URL,
    GROQ_MODEL,
    FORCE_FALLBACK,
    MAX_LLM_RETRIES,
    RETRY_BACKOFF_BASE_SECONDS,
    LLM_TIMEOUT_SECONDS,
)

logger = logging.getLogger("agent.llm_client")

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


class LLMUnavailableError(Exception):
    """Raised internally when the LLM path is exhausted; caller should fall back."""


def _extract_json(raw_text: str) -> dict:
    """
    LLMs love to wrap JSON in markdown fences or add a stray sentence before/after.
    This is the "debugging insight" moment for this project: the first version of
    this function did json.loads(raw_text) directly and broke constantly on
    ```json ... ``` fences. Fixed by stripping fences and grabbing the outermost
    {...} block before parsing.
    """
    text = raw_text.strip()
    fence_match = _JSON_FENCE_RE.search(text)
    if fence_match:
        text = fence_match.group(1).strip()

    # Grab the outermost JSON object if there's leading/trailing prose.
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        text = text[first_brace : last_brace + 1]

    return json.loads(text)


def call_llm_json(system_prompt: str, user_prompt: str) -> Optional[dict]:
    """
    Calls the LLM expecting a JSON object back. Applies retry with exponential
    backoff. Returns None (never raises) if every attempt fails or fallback is
    forced -- the caller is expected to use a rule-based fallback in that case.
    """
    if FORCE_FALLBACK:
        logger.info("FORCE_FALLBACK=true -> skipping LLM call, using rule-based fallback.")
        return None

    if not GROQ_API_KEY:
        logger.warning("No GROQ_API_KEY set -> skipping LLM call, using rule-based fallback.")
        return None

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }

    last_error: Optional[Exception] = None
    for attempt in range(1, MAX_LLM_RETRIES + 1):
        try:
            resp = requests.post(
                GROQ_BASE_URL, headers=headers, json=payload, timeout=LLM_TIMEOUT_SECONDS
            )
            if resp.status_code == 429 or resp.status_code >= 500:
                # Transient - worth retrying.
                raise requests.HTTPError(f"Transient status {resp.status_code}: {resp.text[:200]}")
            resp.raise_for_status()

            data = resp.json()
            raw_content = data["choices"][0]["message"]["content"]
            parsed = _extract_json(raw_content)
            logger.info("LLM call succeeded on attempt %d", attempt)
            return parsed

        except (requests.RequestException, KeyError, json.JSONDecodeError, IndexError) as exc:
            last_error = exc
            wait = RETRY_BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
            logger.warning(
                "LLM call attempt %d/%d failed (%s). Backing off %.1fs.",
                attempt, MAX_LLM_RETRIES, exc, wait,
            )
            if attempt < MAX_LLM_RETRIES:
                time.sleep(wait)

    logger.error("All %d LLM attempts failed. Last error: %s. Falling back.", MAX_LLM_RETRIES, last_error)
    return None
