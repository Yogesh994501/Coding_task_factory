"""Structured LLM client with strict Pydantic validation and zero-leakage context isolation."""

from __future__ import annotations

import json
import re
from typing import TypeVar

import httpx
from openai import OpenAI
from pydantic import BaseModel, ValidationError

from factory.config import FactorySettings

T = TypeVar("T", bound=BaseModel)


class LLMInvocationError(RuntimeError):
    """Raised when the configured LLM provider fails or returns invalid structured JSON."""


def _extract_json_block(raw_text: str) -> str:
    """Extract a JSON object from raw model output (handling markdown fences)."""
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, flags=re.DOTALL)
    if fence:
        return fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


class StructuredLLMClient:
    """Calls NVIDIA NIM / OpenAI / Gemini / Anthropic-compatible endpoints with Pydantic parsing."""

    def __init__(self, settings: FactorySettings):
        self.settings = settings
        if not settings.api_key:
            raise LLMInvocationError(
                f"No API key configured for provider {settings.provider!r}. "
                "Set NVIDIA_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY, or GEMINI_API_KEY."
            )
        self._openai_client: OpenAI | None = None
        if settings.provider != "anthropic":
            kwargs = {
                "api_key": settings.api_key,
                "timeout": 120.0,
                "max_retries": 2,
            }
            if settings.base_url:
                kwargs["base_url"] = settings.base_url
            self._openai_client = OpenAI(**kwargs)

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.2,
        max_tokens: int = 8192,
        repair_attempts: int = 2,
    ) -> T:
        """Invoke the LLM and validate its output against a strict Pydantic schema."""
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        augmented_system = (
            f"{system_prompt}\n\n"
            "CRITICAL OUTPUT CONTRACT:\n"
            "Return ONLY a valid JSON DATA INSTANCE (NOT the JSON Schema itself!) that validates against this schema:\n"
            f"{schema_json}"
        )

        messages: list[dict[str, str]] = [
            {"role": "system", "content": augmented_system},
            {"role": "user", "content": user_prompt},
        ]

        last_error = ""
        for attempt in range(repair_attempts + 1):
            import sys, time
            t0 = time.perf_counter()
            print(f"[llm] calling {self.settings.model} -> {response_model.__name__} (attempt {attempt+1})", file=sys.stderr, flush=True)
            raw = self._chat(messages=messages, temperature=temperature, max_tokens=max_tokens)
            print(f"[llm] received {len(raw)} chars in {time.perf_counter()-t0:.1f}s", file=sys.stderr, flush=True)
            extracted = _extract_json_block(raw)
            try:
                return response_model.model_validate_json(extracted)
            except ValidationError as exc:
                last_error = str(exc)
                print(f"[llm] schema error on attempt {attempt+1}: {last_error[:220]}", file=sys.stderr, flush=True)
            except Exception as exc:
                last_error = str(exc)
                print(f"[llm] parse error on attempt {attempt+1}: {last_error[:220]}", file=sys.stderr, flush=True)

            if attempt < repair_attempts:
                messages.append({"role": "assistant", "content": raw[:4000]})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your previous JSON failed Pydantic schema validation:\n"
                            f"{last_error}\n\n"
                            "Fix all schema errors, keep string fields concise, and return ONLY a complete valid JSON object."
                        ),
                    }
                )

        raise LLMInvocationError(
            f"Failed to parse {response_model.__name__} after {repair_attempts + 1} attempts: {last_error}"
        )

    def _chat(
        self,
        *,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> str:
        if self.settings.provider == "anthropic":
            headers = {
                "x-api-key": self.settings.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            system_text = "\n".join(m["content"] for m in messages if m["role"] == "system")
            conv = [m for m in messages if m["role"] != "system"]
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers=headers,
                json={
                    "model": self.settings.model,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "system": system_text,
                    "messages": conv,
                },
                timeout=180.0,
            )
            resp.raise_for_status()
            data = resp.json()
            return "".join(
                block.get("text", "") for block in data.get("content", []) if block.get("type") == "text"
            )

        assert self._openai_client is not None
        import time

        create_kwargs: dict = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if self.settings.provider == "nvidia" and "nemotron" in self.settings.model.lower():
            create_kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}

        stream = self._openai_client.chat.completions.create(**create_kwargs)
        chunks: list[str] = []
        deadline = time.perf_counter() + 360.0
        for chunk in stream:
            if time.perf_counter() > deadline:
                break
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta and getattr(delta, "content", None):
                chunks.append(delta.content)
        return "".join(chunks)
