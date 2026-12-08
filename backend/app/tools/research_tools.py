from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import quote_plus

import httpx

from app.tools.registry import ToolRegistry, ToolSpec


def _strip_html(raw: str) -> str:
    text = re.sub(r"<script[\s\S]*?</script>", " ", raw, flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def register_research_tools(registry: ToolRegistry) -> None:
    async def web_research(args: dict[str, Any]) -> dict[str, Any]:
        query = (args.get("query") or "").strip()
        if not query:
            return {"error": "query is required"}

        findings: list[dict[str, str]] = []
        errors: list[str] = []

        async with httpx.AsyncClient(
            timeout=10.0,
            follow_redirects=True,
            headers={"User-Agent": "JARVIS-Assistant/1.0"},
        ) as client:
            # 1. DuckDuckGo Instant Answer API
            try:
                ddg_url = (
                    f"https://api.duckduckgo.com/?q={quote_plus(query)}"
                    "&format=json&no_html=1&skip_disambig=1"
                )
                resp = await client.get(ddg_url)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("AbstractText"):
                        findings.append(
                            {
                                "source": data.get("AbstractSource") or "DuckDuckGo",
                                "title": data.get("Heading") or query,
                                "url": data.get("AbstractURL") or "",
                                "summary": data["AbstractText"],
                            }
                        )
                    for topic in (data.get("RelatedTopics") or [])[:4]:
                        if isinstance(topic, dict) and topic.get("Text"):
                            findings.append(
                                {
                                    "source": "DuckDuckGo Related",
                                    "title": topic["Text"][:80],
                                    "url": topic.get("FirstURL") or "",
                                    "summary": topic["Text"],
                                }
                            )
            except Exception as exc:
                errors.append(f"DuckDuckGo lookup failed: {exc}")

            # 2. Wikipedia OpenSearch + Summary fallback
            try:
                wiki_search = (
                    "https://en.wikipedia.org/w/api.php?action=opensearch"
                    f"&search={quote_plus(query)}&limit=3&namespace=0&format=json"
                )
                w_resp = await client.get(wiki_search)
                if w_resp.status_code == 200:
                    payload = w_resp.json()
                    titles = payload[1] if len(payload) > 1 else []
                    urls = payload[3] if len(payload) > 3 else []
                    for idx, title in enumerate(titles[:2]):
                        sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote_plus(title)}"
                        s_resp = await client.get(sum_url)
                        if s_resp.status_code == 200:
                            s_json = s_resp.json()
                            extract = s_json.get("extract")
                            if extract:
                                findings.append(
                                    {
                                        "source": "Wikipedia",
                                        "title": title,
                                        "url": urls[idx] if idx < len(urls) else "",
                                        "summary": extract[:900],
                                    }
                                )
            except Exception as exc:
                errors.append(f"Wikipedia lookup failed: {exc}")

        return {
            "query": query,
            "result_count": len(findings),
            "findings": findings,
            "warnings": errors,
        }

    async def fetch_webpage_text(args: dict[str, Any]) -> dict[str, Any]:
        url = (args.get("url") or "").strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            return {"error": "URL must start with http:// or https://"}
        try:
            async with httpx.AsyncClient(
                timeout=10.0,
                follow_redirects=True,
                headers={"User-Agent": "JARVIS-Assistant/1.0"},
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                text = _strip_html(resp.text)
                return {
                    "url": str(resp.url),
                    "status_code": resp.status_code,
                    "excerpt": text[:4500],
                }
        except Exception as exc:
            return {"error": f"Failed to fetch URL: {exc}"}

    registry.register(
        ToolSpec(
            name="web_research",
            description="Research a topic online using DuckDuckGo and Wikipedia summaries for AI-powered synthesis.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Research topic or question."}
                },
                "required": ["query"],
            },
            risk_level="safe",
            requires_approval=False,
            handler=web_research,
        )
    )

    registry.register(
        ToolSpec(
            name="fetch_webpage_text",
            description="Fetch and extract readable text from an HTTP/HTTPS webpage URL.",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Target http/https URL."}
                },
                "required": ["url"],
            },
            risk_level="safe",
            requires_approval=False,
            handler=fetch_webpage_text,
        )
    )
