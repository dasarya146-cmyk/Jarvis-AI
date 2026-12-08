from __future__ import annotations

import fnmatch
import os
from pathlib import Path
from typing import Any

from app.config import ConfigManager
from app.tools.registry import ToolRegistry, ToolSpec

IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    ".vite",
    ".jarvis_data",
}


def register_file_tools(registry: ToolRegistry, config: ConfigManager) -> None:
    def _resolve_root(raw_root: str | None) -> Path:
        if not raw_root:
            return config.workspace_root
        candidate = Path(raw_root).expanduser().resolve()
        return candidate if candidate.exists() else config.workspace_root

    async def search_files(args: dict[str, Any]) -> dict[str, Any]:
        query = (args.get("query") or "*").strip()
        content_query = (args.get("content_query") or "").strip()
        root = _resolve_root(args.get("directory"))
        max_results = min(int(args.get("max_results", 25)), 60)

        matches: list[dict[str, Any]] = []
        pattern = query if any(ch in query for ch in "*?[]") else f"*{query}*"

        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
            for filename in filenames:
                full_path = Path(dirpath) / filename
                rel_path = str(full_path.relative_to(root))
                if not (
                    fnmatch.fnmatch(filename.lower(), pattern.lower())
                    or fnmatch.fnmatch(rel_path.lower(), pattern.lower())
                ):
                    continue

                snippet = None
                if content_query:
                    try:
                        if full_path.stat().st_size > 512_000:
                            continue
                        text = full_path.read_text(encoding="utf-8", errors="ignore")
                        idx = text.lower().find(content_query.lower())
                        if idx == -1:
                            continue
                        start = max(0, idx - 60)
                        end = min(len(text), idx + len(content_query) + 100)
                        snippet = text[start:end].replace("\n", " ").strip()
                    except OSError:
                        continue

                try:
                    size = full_path.stat().st_size
                except OSError:
                    size = 0

                matches.append(
                    {
                        "path": str(full_path),
                        "relative_path": rel_path,
                        "size_bytes": size,
                        "snippet": snippet,
                    }
                )
                if len(matches) >= max_results:
                    return {
                        "root": str(root),
                        "count": len(matches),
                        "truncated": True,
                        "matches": matches,
                    }

        return {
            "root": str(root),
            "count": len(matches),
            "truncated": False,
            "matches": matches,
        }

    async def read_file_snippet(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = args.get("path", "")
        if not raw_path:
            return {"error": "path is required"}
        p = Path(raw_path).expanduser()
        if not p.is_absolute():
            p = config.workspace_root / p
        p = p.resolve()
        if not p.exists() or not p.is_file():
            return {"error": f"File not found: {p}"}
        max_chars = min(int(args.get("max_chars", 4000)), 12000)
        text = p.read_text(encoding="utf-8", errors="replace")
        return {
            "path": str(p),
            "total_chars": len(text),
            "truncated": len(text) > max_chars,
            "content": text[:max_chars],
        }

    registry.register(
        ToolSpec(
            name="search_files",
            description="Search files by filename pattern and/or text content inside the workspace or specified directory.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Filename or glob pattern, e.g. '*.py' or 'readme'.",
                    },
                    "content_query": {
                        "type": "string",
                        "description": "Optional text to grep inside matching files.",
                    },
                    "directory": {
                        "type": "string",
                        "description": "Optional directory path to search inside.",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of files to return (default 25).",
                    },
                },
                "required": ["query"],
            },
            risk_level="safe",
            requires_approval=False,
            handler=search_files,
        )
    )

    registry.register(
        ToolSpec(
            name="read_file_snippet",
            description="Read the text contents of a local file (truncated safely for preview).",
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Absolute or workspace-relative file path.",
                    },
                    "max_chars": {
                        "type": "integer",
                        "description": "Maximum characters to read (default 4000).",
                    },
                },
                "required": ["path"],
            },
            risk_level="safe",
            requires_approval=False,
            handler=read_file_snippet,
        )
    )
