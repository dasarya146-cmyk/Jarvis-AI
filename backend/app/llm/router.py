from __future__ import annotations

from typing import Any

from app.config import ConfigManager
from app.llm.demo_provider import DemoProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from app.llm.types import LLMResponse


class LLMRouter:
    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self.demo = DemoProvider()

    def _build_active_provider(self):
        provider_name = self.config.get("jarvis_llm_provider", "demo")
        if provider_name == "openai":
            key = self.config.get("openai_api_key", "")
            if key:
                return OpenAIProvider(
                    api_key=key,
                    model=self.config.get("openai_model", "gpt-4o-mini"),
                    base_url=self.config.get(
                        "openai_base_url", "https://api.openai.com/v1"
                    ),
                )
        elif provider_name == "gemini":
            key = self.config.get("gemini_api_key", "")
            if key:
                return GeminiProvider(
                    api_key=key,
                    model=self.config.get("gemini_model", "gemini-2.5-flash"),
                )
        elif provider_name == "ollama":
            return OllamaProvider(
                base_url=self.config.get(
                    "ollama_base_url", "http://localhost:11434"
                ),
                model=self.config.get("ollama_model", "llama3.1"),
            )
        return self.demo

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        provider = self._build_active_provider()
        try:
            return await provider.complete(messages, tools)
        except Exception as exc:
            if provider is self.demo:
                raise
            # Fallback to DemoProvider with a clear notice so JARVIS stays responsive
            err_detail = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            fallback = await self.demo.complete(messages, tools)
            if not fallback.tool_calls:
                fallback.content = (
                    f"> **Provider fallback notice**: `{self.config.get('jarvis_llm_provider')}` "
                    f"failed (`{err_detail}`). Responded using Demo planner.\n\n{fallback.content}"
                )
            fallback.provider = f"fallback({fallback.provider})"
            return fallback
