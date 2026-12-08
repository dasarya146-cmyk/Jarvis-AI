from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

TaskStatus = Literal["pending", "in_progress", "completed"]
TaskPriority = Literal["low", "medium", "high"]
MemoryKind = Literal["preference", "fact", "project", "workflow", "note"]
RiskLevel = Literal["safe", "moderate", "sensitive"]


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    priority: TaskPriority = "medium"
    due_at: Optional[str] = None
    tags: list[str] = Field(default_factory=list)


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = None
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    due_at: Optional[str] = None
    tags: Optional[list[str]] = None


class TaskOut(BaseModel):
    id: int
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    due_at: Optional[str]
    tags: list[str]
    created_at: str
    updated_at: str


class MemoryCreate(BaseModel):
    kind: MemoryKind = "fact"
    content: str = Field(..., min_length=1, max_length=2000)
    keywords: list[str] = Field(default_factory=list)
    importance: int = Field(default=3, ge=1, le=5)


class MemoryOut(BaseModel):
    id: int
    kind: MemoryKind
    content: str
    keywords: list[str]
    importance: int
    created_at: str


class ToolStepTrace(BaseModel):
    step: int
    tool_name: str
    arguments: dict[str, Any]
    risk_level: RiskLevel
    requires_approval: bool
    approval_status: Literal["not_required", "approved", "rejected", "timeout"] = (
        "not_required"
    )
    status: Literal["running", "completed", "rejected", "error"]
    result: Any = None
    duration_ms: int = 0


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    session_id: Optional[str] = None
    voice_input: bool = False


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    steps: list[ToolStepTrace] = Field(default_factory=list)
    provider_used: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ApprovalDecision(BaseModel):
    approved: bool
    reason: Optional[str] = None


class PendingApprovalOut(BaseModel):
    approval_id: str
    session_id: str
    tool_name: str
    description: str
    risk_level: RiskLevel
    arguments: dict[str, Any]
    created_at: str
