from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Optional

from app.models import RiskLevel


@dataclass
class PendingApproval:
    approval_id: str
    session_id: str
    tool_name: str
    description: str
    risk_level: RiskLevel
    arguments: dict[str, Any]
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    event: asyncio.Event = field(default_factory=asyncio.Event)
    approved: Optional[bool] = None
    reason: Optional[str] = None

    def to_public(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "session_id": self.session_id,
            "tool_name": self.tool_name,
            "description": self.description,
            "risk_level": self.risk_level,
            "arguments": self.arguments,
            "created_at": self.created_at,
        }


EventBroadcaster = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


class ApprovalManager:
    """Pauses sensitive tool execution until the user approves or denies via UI/API."""

    def __init__(self, timeout_seconds: float = 120.0) -> None:
        self.timeout_seconds = timeout_seconds
        self._pending: dict[str, PendingApproval] = {}

    def list_pending(self) -> list[dict[str, Any]]:
        return [item.to_public() for item in self._pending.values()]

    async def request_approval(
        self,
        session_id: str,
        tool_name: str,
        description: str,
        risk_level: RiskLevel,
        arguments: dict[str, Any],
        broadcast: Optional[EventBroadcaster] = None,
    ) -> tuple[bool, str]:
        approval_id = f"apr_{uuid.uuid4().hex[:10]}"
        item = PendingApproval(
            approval_id=approval_id,
            session_id=session_id,
            tool_name=tool_name,
            description=description,
            risk_level=risk_level,
            arguments=arguments,
        )
        self._pending[approval_id] = item

        if broadcast:
            await broadcast(
                {
                    "type": "approval_required",
                    "payload": item.to_public(),
                }
            )

        try:
            await asyncio.wait_for(item.event.wait(), timeout=self.timeout_seconds)
            approved = bool(item.approved)
            reason = item.reason or (
                "Approved by user" if approved else "Denied by user"
            )
            return approved, reason
        except asyncio.TimeoutError:
            return False, "Approval request timed out"
        finally:
            self._pending.pop(approval_id, None)
            if broadcast:
                await broadcast(
                    {
                        "type": "approval_resolved",
                        "payload": {
                            "approval_id": approval_id,
                            "session_id": session_id,
                            "approved": bool(item.approved),
                            "reason": item.reason or "",
                        },
                    }
                )

    def resolve(
        self, approval_id: str, approved: bool, reason: Optional[str] = None
    ) -> bool:
        item = self._pending.get(approval_id)
        if not item:
            return False
        item.approved = approved
        item.reason = reason
        item.event.set()
        return True
