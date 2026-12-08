from __future__ import annotations

from typing import Any

from app.db import Database
from app.tools.registry import ToolRegistry, ToolSpec


def register_task_tools(registry: ToolRegistry, db: Database) -> None:
    async def create_task(args: dict[str, Any]) -> dict[str, Any]:
        title = (args.get("title") or "").strip()
        if not title:
            return {"error": "Task title is required"}
        task = db.create_task(
            title=title,
            description=(args.get("description") or "").strip(),
            priority=args.get("priority", "medium"),
            due_at=args.get("due_at"),
            tags=args.get("tags") or [],
        )
        return {"created": task}

    async def list_tasks(args: dict[str, Any]) -> dict[str, Any]:
        status = args.get("status")
        tasks = db.list_tasks(status=status)
        return {"count": len(tasks), "tasks": tasks}

    async def update_task(args: dict[str, Any]) -> dict[str, Any]:
        task_id = args.get("task_id")
        if task_id is None:
            return {"error": "task_id is required"}
        updated = db.update_task(
            int(task_id),
            title=args.get("title"),
            description=args.get("description"),
            status=args.get("status"),
            priority=args.get("priority"),
            due_at=args.get("due_at"),
            tags=args.get("tags"),
        )
        if not updated:
            return {"error": f"Task #{task_id} not found"}
        return {"updated": updated}

    async def delete_task(args: dict[str, Any]) -> dict[str, Any]:
        task_id = args.get("task_id")
        if task_id is None:
            return {"error": "task_id is required"}
        ok = db.delete_task(int(task_id))
        return {"deleted": ok, "task_id": int(task_id)}

    registry.register(
        ToolSpec(
            name="create_task",
            description="Create a new task or reminder in the user's task manager.",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Short task title."},
                    "description": {"type": "string", "description": "Optional details."},
                    "priority": {
                        "type": "string",
                        "enum": ["low", "medium", "high"],
                    },
                    "due_at": {
                        "type": "string",
                        "description": "Optional ISO date/time or natural due date string.",
                    },
                    "tags": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["title"],
            },
            risk_level="safe",
            requires_approval=False,
            handler=create_task,
        )
    )

    registry.register(
        ToolSpec(
            name="list_tasks",
            description="List tasks from the task manager, optionally filtered by status.",
            parameters={
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": ["pending", "in_progress", "completed"],
                    }
                },
            },
            risk_level="safe",
            requires_approval=False,
            handler=list_tasks,
        )
    )

    registry.register(
        ToolSpec(
            name="update_task",
            description="Update a task's status, title, priority, or description.",
            parameters={
                "type": "object",
                "properties": {
                    "task_id": {"type": "integer"},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "status": {
                        "type": "string",
                        "enum": ["pending", "in_progress", "completed"],
                    },
                    "priority": {
                        "type": "string",
                        "enum": ["low", "medium", "high"],
                    },
                },
                "required": ["task_id"],
            },
            risk_level="safe",
            requires_approval=False,
            handler=update_task,
        )
    )

    registry.register(
        ToolSpec(
            name="delete_task",
            description="Delete a task permanently by its task_id.",
            parameters={
                "type": "object",
                "properties": {"task_id": {"type": "integer"}},
                "required": ["task_id"],
            },
            risk_level="moderate",
            requires_approval=True,
            handler=delete_task,
        )
    )
