from __future__ import annotations

import json
import re
import uuid
from typing import Any

from app.llm.types import LLMResponse, ToolCall


class DemoProvider:
    """
    Intelligent offline multi-step planner & responder.
    Allows full testing of JARVIS voice/chat, tool calling, memory, tasks,
    research, file search, and approval gates without external API keys.
    """

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        last_user = ""
        last_user_idx = -1
        for idx, m in enumerate(messages):
            if m.get("role") == "user":
                last_user = m.get("content", "")
                last_user_idx = idx

        # Collect tool outputs already executed in this turn
        turn_tool_results: list[tuple[str, dict[str, Any]]] = []
        for m in messages[last_user_idx + 1 :]:
            if m.get("role") == "tool":
                try:
                    parsed = json.loads(m.get("content", "{}"))
                except Exception:
                    parsed = {"raw": m.get("content", "")}
                turn_tool_results.append((m.get("name", "tool"), parsed))

        executed_names = [name for name, _ in turn_tool_results]

        # If we already ran tools in this turn, check if a chained follow-up applies
        if turn_tool_results:
            return self._after_tools(last_user, turn_tool_results, executed_names)

        text = last_user.strip()
        lower = text.lower()

        planned_calls: list[ToolCall] = []

        # 1. Memory store
        mem_match = re.search(
            r"(?:remember(?:\s+that)?|save\s+(?:to\s+)?memory|note\s+that)\s+(.+)",
            text,
            re.IGNORECASE,
        )
        if mem_match:
            content = mem_match.group(1).strip().rstrip(".")
            kind = "preference" if any(w in lower for w in ["prefer", "like", "favorite", "always"]) else "fact"
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="remember_fact",
                    arguments={"content": content, "kind": kind, "importance": 4},
                )
            )

        # 2. Memory recall
        elif any(
            kw in lower
            for kw in ["what do you remember", "recall", "my preferences", "what did i tell you"]
        ):
            query = re.sub(
                r"(what do you remember about|what do you remember|recall|what did i tell you about)",
                "",
                lower,
            ).strip() or "preference"
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="recall_memory",
                    arguments={"query": query, "limit": 8},
                )
            )

        # 3. Create task (supports chaining with research!)
        task_match = re.search(
            r"(?:add|create|make|schedule)\s+(?:a\s+)?(?:(?:low|medium|high|urgent)\s+priority\s+)?(?:task|todo|reminder)\s*(?:to|:)?\s*(.+)",
            text,
            re.IGNORECASE,
        )
        if task_match:
            title = task_match.group(1).strip().rstrip(".")
            priority = "high" if any(w in lower for w in ["urgent", "high", "asap", "important"]) else "medium"
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="create_task",
                    arguments={"title": title, "priority": priority},
                )
            )

        # 4. List tasks
        if any(
            kw in lower
            for kw in ["list tasks", "show tasks", "my tasks", "what are my tasks", "todo list", "show my todos"]
        ):
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="list_tasks",
                    arguments={},
                )
            )

        # 5. Complete task
        done_match = re.search(r"(?:complete|finish|mark\s+done)\s+task\s*#?(\d+)", lower)
        if done_match:
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="update_task",
                    arguments={"task_id": int(done_match.group(1)), "status": "completed"},
                )
            )

        # 6. Delete task (approval gated)
        del_match = re.search(r"(?:delete|remove)\s+task\s*#?(\d+)", lower)
        if del_match:
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="delete_task",
                    arguments={"task_id": int(del_match.group(1))},
                )
            )

        # 7. File search
        file_match = re.search(
            r"(?:search|find|locate)\s+(?:the\s+)?files?\s*(?:for|named|matching|with)?\s*([^\.,]+)",
            text,
            re.IGNORECASE,
        )
        if file_match:
            q = file_match.group(1).strip().strip("\"'")
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="search_files",
                    arguments={"query": f"*{q}*" if "*" not in q else q},
                )
            )

        # 8. System status
        if any(
            kw in lower
            for kw in ["system status", "cpu", "ram", "memory usage", "disk space", "battery", "what time"]
        ):
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="get_system_status",
                    arguments={},
                )
            )

        # 9. Web research
        res_match = re.search(
            r"(?:research|look up|search the web for|find info on|tell me about)\s+(.+?)(?:\s+and\s+(?:add|create|save).*)?$",
            text,
            re.IGNORECASE,
        )
        if res_match and not file_match:
            topic = res_match.group(1).strip().rstrip(".")
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="web_research",
                    arguments={"query": topic},
                )
            )

        # 10. Open URL (approval gated)
        url_match = re.search(r"(https?://\S+)", text)
        if url_match and any(w in lower for w in ["open", "visit", "launch", "browse"]):
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="open_url",
                    arguments={"url": url_match.group(1).rstrip(".,)")},
                )
            )

        # 11. Open desktop application (approval gated)
        app_match = re.search(
            r"(?:open|launch|start)\s+(notepad|calculator|calc|paint|explorer|terminal|powershell|vscode|code|chrome|edge)",
            lower,
        )
        if app_match:
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="open_application",
                    arguments={"application": app_match.group(1)},
                )
            )

        # 12. Shell command (approval gated)
        cmd_match = re.search(
            r"(?:run command|execute command|run shell|run powershell)\s*[:\-]?\s*(.+)",
            text,
            re.IGNORECASE,
        )
        if cmd_match:
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="run_shell_command",
                    arguments={"command": cmd_match.group(1).strip()},
                )
            )

        # 13. Clipboard read/write
        if "read clipboard" in lower or "what is in my clipboard" in lower:
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="clipboard_read",
                    arguments={},
                )
            )
        clip_write = re.search(r"copy\s+['\"](.+?)['\"]\s+to\s+clipboard", text, re.IGNORECASE)
        if clip_write:
            planned_calls.append(
                ToolCall(
                    id=f"demo_{uuid.uuid4().hex[:8]}",
                    name="clipboard_write",
                    arguments={"text": clip_write.group(1)},
                )
            )

        if planned_calls:
            return LLMResponse(
                content="",
                tool_calls=planned_calls,
                provider="demo:offline-planner",
            )

        # Conversational fallback
        return LLMResponse(
            content=(
                "I'm **JARVIS** running in **Built-in Demo Mode** (no external LLM key required). "
                "I can still execute real tools right now! Try asking me to:\n"
                "- **Check system status** (`Check system status and RAM usage`)\n"
                "- **Manage tasks** (`Create a high priority task to build JARVIS plugins` or `List my tasks`)\n"
                "- **Use contextual memory** (`Remember that I prefer dark mode and Python FastAPI`)\n"
                "- **Search files** (`Search files for *.py`)\n"
                "- **Research topics** (`Research Model Context Protocol`)\n"
                "- **Approval-gated desktop actions** (`Open calculator` or `Run command: Get-Date`)\n\n"
                "You can also switch to **OpenAI**, **Google Gemini**, or **Ollama** anytime in **Settings**."
            ),
            provider="demo:offline-planner",
        )

    def _after_tools(
        self,
        user_text: str,
        results: list[tuple[str, dict[str, Any]]],
        executed_names: list[str],
    ) -> LLMResponse:
        lower = user_text.lower()

        # Multi-step demo workflow: if user asked to research X AND save/remember/create task
        if (
            "web_research" in executed_names
            and ("remember" in lower or "save" in lower)
            and "remember_fact" not in executed_names
        ):
            res_data = next(r for n, r in results if n == "web_research")
            findings = res_data.get("findings") or []
            if findings:
                summary = f"Research on {res_data.get('query')}: {findings[0].get('summary', '')[:280]}"
                return LLMResponse(
                    content="",
                    tool_calls=[
                        ToolCall(
                            id=f"demo_{uuid.uuid4().hex[:8]}",
                            name="remember_fact",
                            arguments={"content": summary, "kind": "note", "importance": 3},
                        )
                    ],
                    provider="demo:offline-planner",
                )

        # Synthesize human-friendly summary of all executed tool results
        lines: list[str] = []
        for name, data in results:
            if data.get("rejected"):
                lines.append(
                    f"- **{name}**: Action was **denied** by user ({data.get('reason', 'no reason given')})."
                )
            elif "error" in data:
                lines.append(f"- **{name}** error: `{data['error']}`")
            elif name == "get_system_status":
                lines.append(
                    f"- **System Status** ({data.get('local_time')}): "
                    f"CPU `{data.get('cpu_percent')}%`, "
                    f"RAM `{data.get('memory_used_gb')}/{data.get('memory_total_gb')} GB` ({data.get('memory_percent')}%), "
                    f"Disk Free `{data.get('disk_free_gb')} GB`."
                )
            elif name == "create_task":
                t = data.get("created", {})
                lines.append(
                    f"- **Task Created** (#{t.get('id')}): *{t.get('title')}* [`{t.get('priority')}`]"
                )
            elif name == "list_tasks":
                tasks = data.get("tasks", [])
                if not tasks:
                    lines.append("- **Tasks**: No tasks found.")
                else:
                    summary = ", ".join(
                        f"#{t['id']} {t['title']} ({t['status']})" for t in tasks[:8]
                    )
                    lines.append(f"- **Tasks ({len(tasks)})**: {summary}")
            elif name == "update_task":
                t = data.get("updated", {})
                lines.append(
                    f"- **Task Updated** (#{t.get('id')}): *{t.get('title')}* → `{t.get('status')}`"
                )
            elif name == "delete_task":
                lines.append(
                    f"- **Task #{data.get('task_id')}** deleted: `{data.get('deleted')}`"
                )
            elif name == "remember_fact":
                m = data.get("stored", {})
                lines.append(
                    f"- **Saved to Memory** (#{m.get('id')}, `{m.get('kind')}`): {m.get('content')}"
                )
            elif name == "recall_memory":
                mems = data.get("memories", [])
                if not mems:
                    lines.append("- **Memory Recall**: No matching memories found.")
                else:
                    mem_list = "; ".join(f"[#{m['id']}] {m['content']}" for m in mems[:5])
                    lines.append(f"- **Recalled Memories ({len(mems)})**: {mem_list}")
            elif name == "search_files":
                matches = data.get("matches", [])
                if not matches:
                    lines.append(f"- **File Search**: No matching files found in `{data.get('root')}`.")
                else:
                    preview = ", ".join(f"`{m['relative_path']}`" for m in matches[:8])
                    lines.append(f"- **Found {len(matches)} file(s)**: {preview}")
            elif name == "web_research":
                findings = data.get("findings", [])
                if not findings:
                    lines.append(
                        f"- **Web Research**: No instant summaries returned for `{data.get('query')}`."
                    )
                else:
                    top = findings[0]
                    lines.append(
                        f"- **Research ({top.get('source')}) — {top.get('title')}**: {top.get('summary')}"
                    )
            elif name == "open_application":
                lines.append(f"- **Launched Application**: `{data.get('launched')}`")
            elif name == "open_url":
                lines.append(f"- **Opened URL**: {data.get('url')}")
            elif name == "run_shell_command":
                out = (data.get("stdout") or data.get("stderr") or "").strip()
                lines.append(
                    f"- **Command Executed** (exit `{data.get('returncode')}`):\n```\n{out[:1200]}\n```"
                )
            elif name == "clipboard_read":
                lines.append(f"- **Clipboard Contents**: `{data.get('text', '')[:300]}`")
            elif name == "clipboard_write":
                lines.append(f"- **Clipboard Updated**: copied {data.get('copied_chars')} characters.")
            else:
                lines.append(f"- **{name}**: `{json.dumps(data)[:300]}`")

        return LLMResponse(
            content="\n".join(lines),
            provider="demo:offline-planner",
        )
