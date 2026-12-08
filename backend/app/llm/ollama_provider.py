from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from app.llm.types import LLMResponse, ToolCall


class OllamaProvider:
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        ollama_msgs = []
        for m in messages:
            if m["role"] == "tool":
                ollama_msgs.append(
                    {
                        "role": "tool",
                        "content": m.get("content", ""),
                    }
                )
            else:
                entry: dict[str, Any] = {
                    "role": m["role"],
                    "content": m.get("content", ""),
                }
                if m.get("tool_calls"):
                    entry["tool_calls"] = [
                        {
                            "function": {
                                "name": tc["function"]["name"],
                                "arguments": json.loads(tc["function"]["arguments"])
                                if isinstance(tc["function"]["arguments"], str)
                                else tc["function"]["arguments"],
                            }
                        }
                        for tc in m["tool_calls"]
                    ]
                ollama_msgs.append(entry)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": ollama_msgs,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()

        msg = data.get("message", {})
        tool_calls: list[ToolCall] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {})
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            tool_calls.append(
                ToolCall(
                    id=f"oll_{uuid.uuid4().hex[:8]}",
                    name=fn.get("name", ""),
                    arguments=args,
                )
            )

        return LLMResponse(
            content=(msg.get("content") or "").strip(),
            tool_calls=tool_calls,
            provider=f"ollama:{self.model}",
            raw=data,
        )
