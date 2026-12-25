"""Unified async LLM client supporting DeepSeek, Gemini, OpenAI-compatible (SCNet.AI / BYOK), and Demo mode."""

from __future__ import annotations

import asyncio
import os

import httpx
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

Provider = Literal["deepseek", "gemini", "openai_compatible", "demo"]


class LLMConfigError(RuntimeError):
    """Raised when required LLM credentials or endpoint configuration are missing."""


class UnifiedLLMClient:
    """Routes chat completions to DeepSeek, Gemini, or any OpenAI-compatible endpoint with BYOK overrides."""

    def __init__(
        self,
        provider: Provider | None = None,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        raw_provider = (provider or os.getenv("LLM_PROVIDER", "deepseek")).strip().lower()
        if raw_provider not in ("deepseek", "gemini", "openai_compatible", "demo"):
            raise ValueError(f"Unsupported LLM provider: {raw_provider}")
        self.provider: Provider = raw_provider  # type: ignore[assignment]
        self.model = model.strip() if model and model.strip() else None
        self.api_key = api_key.strip() if api_key and api_key.strip() else None
        self.base_url = base_url.strip() if base_url and base_url.strip() else None
        self.last_usage: dict[str, int] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
        self.total_usage: dict[str, int] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }

    def _record_usage(self, prompt_tokens: int, completion_tokens: int, total_tokens: int | None = None) -> None:
        p = max(0, int(prompt_tokens or 0))
        c = max(0, int(completion_tokens or 0))
        t = max(0, int(total_tokens if total_tokens is not None else p + c))
        self.last_usage = {"prompt_tokens": p, "completion_tokens": c, "total_tokens": t}
        self.total_usage["prompt_tokens"] += p
        self.total_usage["completion_tokens"] += c
        self.total_usage["total_tokens"] += t

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int | None = None,
    ) -> str:
        """Generate a response from the configured LLM provider."""
        if self.provider in ("deepseek", "openai_compatible"):
            return await self._generate_openai_compatible(
                system_prompt, user_prompt, temperature, max_tokens=max_tokens
            )
        if self.provider == "gemini":
            return await self._generate_gemini(
                system_prompt, user_prompt, temperature, max_tokens=max_tokens
            )
        raise ValueError(f"Provider '{self.provider}' does not invoke a remote LLM directly.")

    async def _generate_openai_compatible(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int | None = None,
    ) -> str:
        from openai import AsyncOpenAI

        if self.provider == "deepseek":
            api_key = self.api_key or os.getenv("DEEPSEEK_API_KEY", "").strip()
            placeholder = "your_deepseek_api_key_here"
            default_base = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
            default_model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()
            env_hint = "DEEPSEEK_API_KEY"
        else:
            api_key = self.api_key or os.getenv("OPENAI_API_KEY", "").strip()
            placeholder = "your_api_key_here"
            default_base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
            default_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
            env_hint = "OPENAI_API_KEY (or supply api_key in the browser BYOK panel)"

        if not api_key or api_key == placeholder:
            raise LLMConfigError(f"{env_hint} is not configured.")

        base_url = self.base_url or default_base
        model = self.model or default_model

        req_kwargs = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if max_tokens is not None:
            req_kwargs["max_tokens"] = max_tokens
        async with AsyncOpenAI(
            api_key=api_key, base_url=base_url, timeout=45, max_retries=0,
            http_client=httpx.AsyncClient(follow_redirects=False),
        ) as client:
            response = await client.chat.completions.create(**req_kwargs)
        usage = getattr(response, "usage", None)
        if usage is not None:
            self._record_usage(
                getattr(usage, "prompt_tokens", 0) or 0,
                getattr(usage, "completion_tokens", 0) or 0,
                getattr(usage, "total_tokens", None),
            )
        return (response.choices[0].message.content or "").strip()

    async def _generate_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int | None = None,
    ) -> str:
        from google import genai
        from google.genai import types

        api_key = self.api_key or os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key or api_key == "your_gemini_api_key_here":
            raise LLMConfigError("GEMINI_API_KEY is not configured.")

        model = self.model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
        client = genai.Client(api_key=api_key)
        cfg_kwargs = {"system_instruction": system_prompt, "temperature": temperature}
        if max_tokens is not None:
            cfg_kwargs["max_output_tokens"] = max_tokens
        response = await asyncio.wait_for(client.aio.models.generate_content(
            model=model,
            contents=user_prompt,
            config=types.GenerateContentConfig(**cfg_kwargs),
        ), timeout=45)
        meta = getattr(response, "usage_metadata", None)
        if meta is not None:
            self._record_usage(
                getattr(meta, "prompt_token_count", 0) or 0,
                getattr(meta, "candidates_token_count", 0) or 0,
                getattr(meta, "total_token_count", None),
            )
        return (response.text or "").strip()
