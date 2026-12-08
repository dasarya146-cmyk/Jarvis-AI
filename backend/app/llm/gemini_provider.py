from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

import httpx

from app.llm.types import LLMResponse, ToolCall


def _sanitize_schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Keep JSON Schema compatible with Gemini functionDeclarations."""
    allowed_keys = {
        "type",
        "description",
        "properties",
        "required",
        "items",
        "enum",
    }
    cleaned: dict[str, Any] = {}
    for k, v in schema.items():
        if k not in allowed_keys:
            continue
        if k == "properties" and isinstance(v, dict):
            cleaned[k] = {
                prop_name: _sanitize_schema_for_gemini(prop_val)
                for prop_name, prop_val in v.items()
            }
        elif k == "items" and isinstance(v, dict):
            cleaned[k] = _sanitize_schema_for_gemini(v)
        else:
            cleaned[k] = v
    return cleaned


class GeminiProvider:
    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured.")

        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []
        tool_call_id_to_name: dict[str, str] = {}

        for msg in messages:
            role = msg["role"]
            if role == "system":
                system_parts.append(msg.get("content", ""))
            elif role == "user":
                contents.append(
                    {"role": "user", "parts": [{"text": msg.get("content", "")}]}
                )
            elif role == "assistant":
                parts: list[dict[str, Any]] = []
                if msg.get("content"):
                    parts.append({"text": msg["content"]})
                for tc in msg.get("tool_calls") or []:
                    fn = tc["function"]
                    tool_call_id_to_name[tc["id"]] = fn["name"]
                    raw_args = fn.get("arguments", "{}")
                    args_obj = (
                        json.loads(raw_args)
                        if isinstance(raw_args, str)
                        else raw_args
                    )
                    parts.append(
                        {"functionCall": {"name": fn["name"], "args": args_obj}}
                    )
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                name = msg.get("name") or tool_call_id_to_name.get(
                    msg.get("tool_call_id", ""), "tool"
                )
                try:
                    resp_obj = json.loads(msg.get("content", "{}"))
                except Exception:
                    resp_obj = {"output": msg.get("content", "")}
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": name,
                                    "response": {"result": resp_obj},
                                }
                            }
                        ],
                    }
                )

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": 0.3},
        }
        if system_parts:
            payload["systemInstruction"] = {
                "parts": [{"text": "\n\n".join(system_parts)}]
            }
        if tools:
            payload["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t["function"]["name"],
                            "description": t["function"]["description"],
                            "parameters": _sanitize_schema_for_gemini(
                                t["function"]["parameters"]
                            ),
                        }
                        for t in tools
                    ]
                }
            ]

        candidate_models = [self.model]
        for fallback_m in (
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.5-flash",
            "gemini-2.5-flash",
            "gemini-flash-latest",
        ):
            if fallback_m not in candidate_models:
                candidate_models.append(fallback_m)

        last_exc: Exception | None = None
        data: dict[str, Any] | None = None
        used_model = self.model

        async with httpx.AsyncClient(timeout=60.0) as client:
            for model_name in candidate_models:
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model_name}:generateContent"
                )
                for attempt in range(2):
                    try:
                        resp = await client.post(
                            url,
                            headers={
                                "Content-Type": "application/json",
                                "X-goog-api-key": self.api_key,
                            },
                            json=payload,
                        )
                        if resp.status_code in (429, 500, 502, 503, 504):
                            last_exc = httpx.HTTPStatusError(
                                f"HTTP {resp.status_code} ({model_name}): {resp.text[:200]}",
                                request=resp.request,
                                response=resp,
                            )
                            if attempt == 0:
                                await asyncio.sleep(1.0)
                                continue
                            break
                        if resp.status_code == 404:
                            last_exc = httpx.HTTPStatusError(
                                f"HTTP 404 ({model_name}): {resp.text[:200]}",
                                request=resp.request,
                                response=resp,
                            )
                            break
                        resp.raise_for_status()
                        data = resp.json()
                        used_model = model_name
                        break
                    except httpx.TimeoutException as exc:
                        last_exc = exc
                        if attempt == 0:
                            await asyncio.sleep(0.8)
                            continue
                if data is not None:
                    break

        if data is None:
            raise last_exc or RuntimeError("Gemini request failed.")

        candidates = data.get("candidates") or []
        if not candidates:
            return LLMResponse(
                content="No response returned by Gemini.",
                provider=f"gemini:{used_model}",
                raw=data,
            )

        parts = candidates[0].get("content", {}).get("parts", [])
        text_chunks: list[str] = []
        tool_calls: list[ToolCall] = []
        for part in parts:
            if "text" in part:
                text_chunks.append(part["text"])
            elif "functionCall" in part:
                fc = part["functionCall"]
                tool_calls.append(
                    ToolCall(
                        id=f"gem_{uuid.uuid4().hex[:8]}",
                        name=fc.get("name", ""),
                        arguments=fc.get("args") or {},
                    )
                )

        return LLMResponse(
            content="\n".join(text_chunks).strip(),
            tool_calls=tool_calls,
            provider=f"gemini:{used_model}",
            raw=data,
        )
