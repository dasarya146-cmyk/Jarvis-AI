from __future__ import annotations

from app.config import ConfigManager
from app.db import Database
from app.tools.desktop_tools import register_desktop_tools
from app.tools.file_search import register_file_tools
from app.tools.memory_tools import register_memory_tools
from app.tools.registry import ToolRegistry
from app.tools.research_tools import register_research_tools
from app.tools.tasks_tools import register_task_tools


def build_tool_registry(config: ConfigManager, db: Database) -> ToolRegistry:
    registry = ToolRegistry()
    register_file_tools(registry, config)
    register_task_tools(registry, db)
    register_memory_tools(registry, db)
    register_research_tools(registry)
    register_desktop_tools(registry, config)
    return registry
