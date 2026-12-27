"""Optional LLM assistance — Phase 4.

Provides an OpenAI-compatible provider for rewriting, expanding, translating
and summarizing the practitioner's report draft. Constraints:

  - The LLM is NEVER the chart calculator; it only transforms draft text.
  - API keys live in .env (or the environment) — never in source code.
  - Output always requires practitioner review before delivery; the app only
    applies it to the editable draft after an explicit click.
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from pathlib import Path

import requests

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
_TIMEOUT = 90

TASK_CODES = ("rewrite", "expand", "translate", "summarize")

_TASK_INSTRUCTIONS = {
    "rewrite": "Rewrite the report for tone and flow. Keep every section, all "
               "chart facts and rule IDs (like R-DM-01), and the disclaimer.",
    "expand": "Expand thin sections with helpful, calm elaboration. Do not "
              "invent chart data; build only on stated findings. Keep rule IDs "
              "and the disclaimer.",
    "translate": "Translate the report into {target_lang}. Keep the structure, "
                 "chart terms (干支 stay in Chinese characters), rule IDs and "
                 "the disclaimer.",
    "summarize": "Write a concise client-friendly summary (about 200-300 "
                 "words) of the report in {target_lang}, ending with the "
                 "disclaimer's core message.",
}

_SYSTEM_PROMPT = (
    "You assist a professional Bazi (Four Pillars) practitioner with report "
    "text. Rules you must follow strictly:\n"
    "1. Never calculate, alter or invent chart data (pillars, elements, ten "
    "gods, dates) — treat every chart fact in the text as fixed.\n"
    "2. Use calm, modern, respectful language. No fatalistic or fear-based "
    "claims, no medical/legal/financial promises, no predictions of death, "
    "illness or disaster.\n"
    "3. Preserve rule IDs like (R-DM-01) and the disclaimer section.\n"
    "4. Return ONLY the revised text, no commentary."
)


class LLMProvider(ABC):
    """Interface for optional LLM assistance."""

    name: str = "base"
    available: bool = False

    @abstractmethod
    def assist(self, task: str, text: str, target_lang: str,
               instructions: str = "") -> str:
        """Run one assistance task; returns the revised text."""


class NullLLMProvider(LLMProvider):
    """Placeholder used when no key is configured."""

    name = "none"
    available = False

    def assist(self, task: str, text: str, target_lang: str,
               instructions: str = "") -> str:
        raise RuntimeError("No LLM provider configured — set OPENAI_API_KEY "
                           "in .env (see .env.example).")


class OpenAICompatibleProvider(LLMProvider):
    """Chat-completions client for OpenAI or any compatible endpoint."""

    available = True

    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL,
                 model: str = DEFAULT_MODEL):
        self._api_key = api_key
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or DEFAULT_MODEL
        self.name = f"openai-compatible:{self.model}"

    def assist(self, task: str, text: str, target_lang: str,
               instructions: str = "") -> str:
        if task not in TASK_CODES:
            raise ValueError(f"unknown task {task!r}")
        prompt = _TASK_INSTRUCTIONS[task].format(target_lang=target_lang)
        if instructions.strip():
            prompt += f"\nAdditional practitioner instructions: {instructions.strip()}"
        try:
            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}",
                         "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "temperature": 0.4,
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user",
                         "content": f"{prompt}\n\n--- REPORT TEXT ---\n{text}"},
                    ],
                },
                timeout=_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise RuntimeError(f"LLM request failed: {exc}") from exc
        if resp.status_code != 200:
            snippet = resp.text[:300]
            raise RuntimeError(f"LLM API error {resp.status_code}: {snippet}")
        try:
            return resp.json()["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, json.JSONDecodeError) as exc:
            raise RuntimeError("LLM returned an unexpected response shape") from exc


def _load_env_file(path: Path) -> None:
    """Minimal .env loader (KEY=value lines) — avoids an extra dependency."""
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip().strip("'\"")
            if key and value and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


def load_provider(env_path: str | Path | None = None) -> LLMProvider:
    """Build the configured provider from .env / environment variables."""
    _load_env_file(Path(env_path) if env_path
                   else Path(__file__).resolve().parent / ".env")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return NullLLMProvider()
    return OpenAICompatibleProvider(
        api_key=api_key,
        base_url=os.environ.get("OPENAI_BASE_URL", "").strip() or DEFAULT_BASE_URL,
        model=os.environ.get("OPENAI_MODEL", "").strip() or DEFAULT_MODEL,
    )
