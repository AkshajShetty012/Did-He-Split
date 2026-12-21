"""LLM client wrapper using plain HTTP requests (no extra SDK installs needed)."""

import json
import re
from typing import Any, Optional

import requests

import config


def _extract_json_block(text: str) -> Optional[Any]:
    """Extract the first JSON object or array from an LLM text response."""
    if not text:
        return None
    text = text.strip()
    # Strip markdown code fences if present
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Fallback: locate first { ... } or [ ... ]
    for start_ch, end_ch in (("{", "}"), ("[", "]")):
        start = text.find(start_ch)
        end = text.rfind(end_ch)
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    return None


def call_llm_json(prompt: str, timeout: int = 45) -> Optional[Any]:
    """Send a prompt to the configured LLM and parse a JSON response.

    Returns None if no LLM provider is configured or the request fails,
    so callers can gracefully fall back to simple rule-based parsing.
    """
    provider = config.detect_llm_provider()
    if provider == "fallback":
        return None

    raw_text = None
    try:
        if provider == "gemini":
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{config.GEMINI_MODEL}:generateContent"
            )
            headers = {"x-goog-api-key": config.GEMINI_API_KEY}
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0,
                    "responseMimeType": "application/json",
                },
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]

        elif provider in ("openai", "groq"):
            if provider == "groq":
                url = "https://api.groq.com/openai/v1/chat/completions"
                api_key = config.GROQ_API_KEY
                model = config.GROQ_MODEL
            else:
                url = "https://api.openai.com/v1/chat/completions"
                api_key = config.OPENAI_API_KEY
                model = config.OPENAI_MODEL
            headers = {"Authorization": f"Bearer {api_key}"}
            payload = {
                "model": model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": "Return only valid JSON."},
                    {"role": "user", "content": prompt},
                ],
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["choices"][0]["message"]["content"]

        elif provider == "ollama":
            url = f"{config.OLLAMA_HOST.rstrip('/')}/api/generate"
            payload = {
                "model": config.OLLAMA_MODEL,
                "prompt": prompt,
                "format": "json",
                "stream": False,
            }
            resp = requests.post(url, json=payload, timeout=timeout)
            resp.raise_for_status()
            raw_text = resp.json().get("response", "")

    except Exception as exc:
        print(f"[LLM WARNING] {provider} call failed: {exc}")
        return None

    return _extract_json_block(raw_text)
