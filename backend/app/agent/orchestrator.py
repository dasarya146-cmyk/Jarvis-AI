from __future__ import annotations

import json
import time
from typing import Any, Optional

from app.agent.approval import ApprovalManager, EventBroadcaster
from app.config import ConfigManager
from app.db import Database
from app.llm import LLMRouter
from app.models import ChatResponse, ToolStepTrace
from app.tools.registry import ToolRegistry


class JarvisAgent:
    """Multi-step ReAct / Tool-calling orchestrator with contextual memory and approval gates."""

    def __init__(
        self,
        config: ConfigManager,
        db: Database,
        registry: ToolRegistry,
        llm: LLMRouter,
        approvals: ApprovalManager,
    ) -> None:
        self.config = config
        self.db = db
        self.registry = registry
        self.llm = llm
        self.approvals = approvals

    def _build_system_prompt(self, user_message: str) -> str:
        memories = self.db.search_memories(user_message, limit=6)
        if not memories:
            memories = self.db.list_memories(limit=5)
        open_tasks = [
            t for t in self.db.list_tasks() if t["status"] != "completed"
        ][:6]

        mem_block = (
            "\n".join(
                f"- [#{m['id']} | {m['kind']}] {m['content']}" for m in memories
            )
            or "(none stored yet)"
        )
        task_block = (
            "\n".join(
                f"- [#{t['id']} | {t['status']} | {t['priority']}] {t['title']}"
                for t in open_tasks
            )
            or "(no active tasks)"
        )

        return (
            "You are JARVIS, a capable, concise, security-conscious personal AI assistant "
            "and desktop copilot.\n"
            f"Workspace root: {self.config.workspace_root}\n\n"
            "Relevant Contextual Memories:\n"
            f"{mem_block}\n\n"
            "Current Open Tasks:\n"
            f"{task_block}\n\n"
            "Guidelines:\n"
            "- Use tools whenever real data, file search, task updates, memory storage, research, "
            "or desktop actions are needed.\n"
            "- You may chain multiple tool calls across steps to fulfill multi-step requests.\n"
            "- Sensitive actions (launching apps, opening URLs, running shell commands, writing "
            "clipboard, deleting tasks/memories) are gated by user approval. If a tool is denied "
            "by the user, respect the decision and explain gracefully without retrying unless asked.\n"
            "- Keep final answers clear, structured, and grounded in observed tool results."
        )

    async def run_turn(
        self,
        session_id: str,
        user_message: str,
        broadcast: Optional[EventBroadcaster] = None,
    ) -> ChatResponse:
        self.db.ensure_session(session_id)
        self.db.add_message(session_id, "user", user_message)

        history = self.db.get_messages(session_id, limit=16)
        llm_messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._build_system_prompt(user_message)}
        ]
        for msg in history:
            if msg["role"] in ("user", "assistant"):
                llm_messages.append(
                    {"role": msg["role"], "content": msg["content"]}
                )

        max_steps = int(self.config.get("jarvis_max_agent_steps", 8))
        openai_tools = self.registry.to_openai_tools()
        steps_trace: list[ToolStepTrace] = []
        provider_used = "demo"
        final_reply = ""
        step_counter = 0

        for iteration in range(max_steps):
            if broadcast:
                await broadcast(
                    {
                        "type": "agent_thinking",
                        "payload": {
                            "session_id": session_id,
                            "iteration": iteration + 1,
                        },
                    }
                )

            response = await self.llm.complete(llm_messages, openai_tools)
            provider_used = response.provider

            if not response.tool_calls:
                final_reply = response.content or "Done."
                break

            # Record assistant tool-call turn in message thread
            llm_messages.append(
                {
                    "role": "assistant",
                    "content": response.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": json.dumps(tc.arguments),
                            },
                        }
                        for tc in response.tool_calls
                    ],
                }
            )

            for tc in response.tool_calls:
                step_counter += 1
                spec = self.registry.get(tc.name)
                if spec is None:
                    err_res = {"error": f"Unknown tool '{tc.name}'"}
                    trace = ToolStepTrace(
                        step=step_counter,
                        tool_name=tc.name,
                        arguments=tc.arguments,
                        risk_level="safe",
                        requires_approval=False,
                        status="error",
                        result=err_res,
                        duration_ms=0,
                    )
                    steps_trace.append(trace)
                    llm_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tc.name,
                            "content": json.dumps(err_res),
                        }
                    )
                    continue

                if broadcast:
                    await broadcast(
                        {
                            "type": "tool_started",
                            "payload": {
                                "session_id": session_id,
                                "step": step_counter,
                                "tool_name": spec.name,
                                "arguments": tc.arguments,
                                "risk_level": spec.risk_level,
                                "requires_approval": spec.requires_approval,
                            },
                        }
                    )

                require_gate = spec.requires_approval and bool(
                    self.config.get("jarvis_require_approval_for_sensitive", True)
                )
                approval_status = "not_required"

                if require_gate:
                    approved, reason = await self.approvals.request_approval(
                        session_id=session_id,
                        tool_name=spec.name,
                        description=spec.description,
                        risk_level=spec.risk_level,
                        arguments=tc.arguments,
                        broadcast=broadcast,
                    )
                    if not approved:
                        approval_status = (
                            "timeout" if "timed out" in reason.lower() else "rejected"
                        )
                        rejected_payload = {"rejected": True, "reason": reason}
                        trace = ToolStepTrace(
                            step=step_counter,
                            tool_name=spec.name,
                            arguments=tc.arguments,
                            risk_level=spec.risk_level,
                            requires_approval=True,
                            approval_status=approval_status,  # type: ignore[arg-type]
                            status="rejected",
                            result=rejected_payload,
                            duration_ms=0,
                        )
                        steps_trace.append(trace)
                        self.db.add_audit_log(
                            session_id=session_id,
                            tool_name=spec.name,
                            risk_level=spec.risk_level,
                            arguments=tc.arguments,
                            approval_status=approval_status,
                            status="rejected",
                            summary=reason,
                        )
                        if broadcast:
                            await broadcast(
                                {
                                    "type": "tool_finished",
                                    "payload": {
                                        "session_id": session_id,
                                        **trace.model_dump(),
                                    },
                                }
                            )
                        llm_messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "name": spec.name,
                                "content": json.dumps(rejected_payload),
                            }
                        )
                        continue
                    approval_status = "approved"

                started = time.perf_counter()
                try:
                    result = await spec.handler(tc.arguments)
                    step_status = "error" if "error" in result else "completed"
                except Exception as exc:
                    result = {"error": str(exc)}
                    step_status = "error"
                duration_ms = int((time.perf_counter() - started) * 1000)

                trace = ToolStepTrace(
                    step=step_counter,
                    tool_name=spec.name,
                    arguments=tc.arguments,
                    risk_level=spec.risk_level,
                    requires_approval=require_gate,
                    approval_status=approval_status,  # type: ignore[arg-type]
                    status=step_status,  # type: ignore[arg-type]
                    result=result,
                    duration_ms=duration_ms,
                )
                steps_trace.append(trace)
                self.db.add_audit_log(
                    session_id=session_id,
                    tool_name=spec.name,
                    risk_level=spec.risk_level,
                    arguments=tc.arguments,
                    approval_status=approval_status,
                    status=step_status,
                    summary=json.dumps(result)[:300],
                )
                if broadcast:
                    await broadcast(
                        {
                            "type": "tool_finished",
                            "payload": {
                                "session_id": session_id,
                                **trace.model_dump(),
                            },
                        }
                    )
                llm_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": spec.name,
                        "content": json.dumps(result),
                    }
                )
        else:
            final_reply = (
                "Reached the maximum multi-step execution limit for this turn. "
                "Here is what I completed so far."
            )

        self.db.add_message(
            session_id=session_id,
            role="assistant",
            content=final_reply,
            steps=[s.model_dump() for s in steps_trace],
            provider=provider_used,
        )

        reply_obj = ChatResponse(
            session_id=session_id,
            reply=final_reply,
            steps=steps_trace,
            provider_used=provider_used,
        )
        if broadcast:
            await broadcast(
                {
                    "type": "agent_reply",
                    "payload": reply_obj.model_dump(),
                }
            )
        return reply_obj
