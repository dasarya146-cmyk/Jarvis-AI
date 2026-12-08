from __future__ import annotations

from typing import Any

from app.db import Database
from app.tools.registry import ToolRegistry, ToolSpec


def register_memory_tools(registry: ToolRegistry, db: Database) -> None:
    async def remember_fact(args: dict[str, Any]) -> dict[str, Any]:
        content = (args.get("content") or "").strip()
        if not content:
            return {"error": "content is required"}
        mem = db.add_memory(
            content=content,
            kind=args.get("kind", "fact"),
            keywords=args.get("keywords") or [],
            importance=int(args.get("importance", 3)),
        )
        return {"stored": mem}

    async def recall_memory(args: dict[str, Any]) -> dict[str, Any]:
        query = (args.get("query") or "").strip()
        limit = min(int(args.get("limit", 8)), 25)
        memories = db.search_memories(query=query, limit=limit)
        return {"count": len(memories), "memories": memories}

    async def forget_memory(args: dict[str, Any]) -> dict[str, Any]:
        memory_id = args.get("memory_id")
        if memory_id is None:
            return {"error": "memory_id is required"}
        ok = db.delete_memory(int(memory_id))
        return {"deleted": ok, "memory_id": int(memory_id)}

    registry.register(
        ToolSpec(
            name="remember_fact",
            description="Store an important user preference, fact, project detail, or note in long-term contextual memory.",
            parameters={
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "Memory text to save."},
                    "kind": {
                        "type": "string",
                        "enum": ["preference", "fact", "project", "workflow", "note"],
                    },
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "importance": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 5,
                    },
                },
                "required": ["content"],
            },
            risk_level="safe",
            requires_approval=False,
            handler=remember_fact,
        )
    )

    registry.register(
        ToolSpec(
            name="recall_memory",
            description="Search long-term contextual memory for relevant preferences, facts, or notes.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search keywords or topic."},
                    "limit": {"type": "integer", "description": "Max memories to return."},
                },
                "required": ["query"],
            },
            risk_level="safe",
            requires_approval=False,
            handler=recall_memory,
        )
    )

    registry.register(
        ToolSpec(
            name="forget_memory",
            description="Delete a specific contextual memory entry by its ID.",
            parameters={
                "type": "object",
                "properties": {"memory_id": {"type": "integer"}},
                "required": ["memory_id"],
            },
            risk_level="moderate",
            requires_approval=True,
            handler=forget_memory,
        )
    )
