from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.agent import ApprovalManager, JarvisAgent
from app.config import ConfigManager, RuntimeConfigUpdate
from app.db import Database
from app.llm import LLMRouter
from app.models import (
    ApprovalDecision,
    ChatRequest,
    MemoryCreate,
    TaskCreate,
    TaskUpdate,
)
from app.tools import build_tool_registry
from app.voice import VoiceService


class WebSocketHub:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._clients.add(ws)

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(ws)

    async def broadcast(self, event: dict[str, Any]) -> None:
        async with self._lock:
            clients = list(self._clients)
        stale: list[WebSocket] = []
        payload = json.dumps(event)
        for ws in clients:
            try:
                await ws.send_text(payload)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._clients.discard(ws)


def create_app(config_manager: ConfigManager | None = None) -> FastAPI:
    config = config_manager or ConfigManager()
    db = Database(config.db_path)
    registry = build_tool_registry(config, db)
    llm = LLMRouter(config)
    approvals = ApprovalManager()
    agent = JarvisAgent(
        config=config,
        db=db,
        registry=registry,
        llm=llm,
        approvals=approvals,
    )
    voice = VoiceService(config)
    hub = WebSocketHub()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        db.close()

    app = FastAPI(
        title="JARVIS — Personal AI Agent & Desktop Assistant",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Expose state for tests or extensions
    app.state.config = config
    app.state.db = db
    app.state.registry = registry
    app.state.agent = agent
    app.state.approvals = approvals
    app.state.hub = hub

    @app.get("/api/health")
    async def health():
        return {
            "status": "online",
            "app": "JARVIS",
            "provider": config.get("jarvis_llm_provider"),
            "tools_count": len(registry.all()),
            "pending_approvals": len(approvals.list_pending()),
        }

    # --- Settings ---
    @app.get("/api/settings")
    async def get_settings():
        return config.public_view()

    @app.put("/api/settings")
    async def update_settings(patch: RuntimeConfigUpdate):
        return config.update(patch)

    # --- Tools & Audit ---
    @app.get("/api/tools")
    async def list_tools():
        return {"tools": registry.catalog_summary()}

    @app.get("/api/audit")
    async def list_audit(limit: int = 40):
        return {"logs": db.list_audit_logs(limit=limit)}

    # --- Sessions & Chat ---
    @app.get("/api/sessions")
    async def list_sessions():
        return {"sessions": db.list_sessions()}

    @app.get("/api/sessions/{session_id}/messages")
    async def get_session_messages(session_id: str):
        return {"session_id": session_id, "messages": db.get_messages(session_id)}

    @app.post("/api/chat")
    async def chat(req: ChatRequest):
        session_id = req.session_id or f"session_{uuid.uuid4().hex[:8]}"
        result = await agent.run_turn(
            session_id=session_id,
            user_message=req.message,
            broadcast=hub.broadcast,
        )
        return result

    # --- Approvals ---
    @app.get("/api/approvals")
    async def list_approvals():
        return {"pending": approvals.list_pending()}

    @app.post("/api/approvals/{approval_id}")
    async def decide_approval(approval_id: str, decision: ApprovalDecision):
        ok = approvals.resolve(
            approval_id=approval_id,
            approved=decision.approved,
            reason=decision.reason,
        )
        if not ok:
            raise HTTPException(
                status_code=404, detail="Approval request not found or already resolved."
            )
        return {"approval_id": approval_id, "approved": decision.approved}

    # --- Tasks ---
    @app.get("/api/tasks")
    async def list_tasks(status: str | None = None):
        return {"tasks": db.list_tasks(status=status)}

    @app.post("/api/tasks")
    async def create_task(payload: TaskCreate):
        return {
            "task": db.create_task(
                title=payload.title,
                description=payload.description,
                priority=payload.priority,
                due_at=payload.due_at,
                tags=payload.tags,
            )
        }

    @app.patch("/api/tasks/{task_id}")
    async def update_task(task_id: int, payload: TaskUpdate):
        updated = db.update_task(task_id, **payload.model_dump(exclude_unset=True))
        if not updated:
            raise HTTPException(status_code=404, detail="Task not found")
        return {"task": updated}

    @app.delete("/api/tasks/{task_id}")
    async def delete_task(task_id: int):
        ok = db.delete_task(task_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Task not found")
        return {"deleted": True}

    # --- Contextual Memory ---
    @app.get("/api/memories")
    async def list_memories(query: str | None = None):
        items = (
            db.search_memories(query, limit=20)
            if query
            else db.list_memories(limit=60)
        )
        return {"memories": items}

    @app.post("/api/memories")
    async def create_memory(payload: MemoryCreate):
        mem = db.add_memory(
            content=payload.content,
            kind=payload.kind,
            keywords=payload.keywords,
            importance=payload.importance,
        )
        return {"memory": mem}

    @app.delete("/api/memories/{memory_id}")
    async def delete_memory(memory_id: int):
        ok = db.delete_memory(memory_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Memory not found")
        return {"deleted": True}

    # --- File Search Direct Endpoint (for Files HUD Tab) ---
    @app.get("/api/files/search")
    async def search_files_endpoint(query: str = "*", content_query: str = ""):
        tool = registry.get("search_files")
        if not tool:
            raise HTTPException(status_code=500, detail="search_files tool unavailable")
        return await tool.handler({"query": query, "content_query": content_query})

    # --- System Status Direct Endpoint ---
    @app.get("/api/system/status")
    async def system_status():
        tool = registry.get("get_system_status")
        if not tool:
            raise HTTPException(status_code=500, detail="system status tool unavailable")
        return await tool.handler({})

    # --- Voice ---
    @app.get("/api/voice/status")
    async def voice_status():
        return voice.capabilities()

    @app.post("/api/voice/transcribe")
    async def voice_transcribe(file: UploadFile = File(...)):
        data = await file.read()
        return await voice.transcribe_bytes(data, filename=file.filename or "audio.wav")

    # --- WebSocket for real-time agent events, voice commands & approvals ---
    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket):
        await hub.connect(ws)
        try:
            await ws.send_text(
                json.dumps(
                    {
                        "type": "connected",
                        "payload": {"pending_approvals": approvals.list_pending()},
                    }
                )
            )
            while True:
                raw = await ws.receive_text()
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                mtype = msg.get("type")
                if mtype == "approval_decision":
                    approvals.resolve(
                        approval_id=msg.get("approval_id", ""),
                        approved=bool(msg.get("approved", False)),
                        reason=msg.get("reason"),
                    )
                elif mtype == "chat":
                    session_id = msg.get("session_id") or f"session_{uuid.uuid4().hex[:8]}"
                    user_text = (msg.get("message") or "").strip()
                    if user_text:
                        asyncio.create_task(
                            agent.run_turn(
                                session_id=session_id,
                                user_message=user_text,
                                broadcast=hub.broadcast,
                            )
                        )
        except WebSocketDisconnect:
            await hub.disconnect(ws)

    return app


app = create_app()
