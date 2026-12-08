from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import ConfigManager, Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path):
    settings = Settings(
        jarvis_workspace_root=str(Path(__file__).resolve().parents[2]),
        jarvis_data_dir=str(tmp_path / "jarvis_data"),
        jarvis_llm_provider="demo",
    )
    app = create_app(ConfigManager(settings))
    with TestClient(app) as tc:
        yield tc, app


def test_health_and_settings(client):
    tc, _ = client
    res = tc.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "online"
    assert body["tools_count"] >= 10

    upd = tc.put("/api/settings", json={"max_agent_steps": 6})
    assert upd.status_code == 200
    assert upd.json()["max_agent_steps"] == 6


def test_tasks_and_memories_crud(client):
    tc, _ = client
    t = tc.post("/api/tasks", json={"title": "Test JARVIS task", "priority": "high"})
    assert t.status_code == 200
    task_id = t.json()["task"]["id"]

    tasks = tc.get("/api/tasks").json()["tasks"]
    assert any(item["id"] == task_id for item in tasks)

    m = tc.post(
        "/api/memories",
        json={"content": "User prefers FastAPI and React", "kind": "preference"},
    )
    assert m.status_code == 200
    recalled = tc.get("/api/memories?query=FastAPI").json()["memories"]
    assert len(recalled) >= 1


def test_agent_task_memory_and_file_search(client):
    tc, _ = client
    r1 = tc.post(
        "/api/chat",
        json={"message": "Remember that my favorite language is Python", "session_id": "s1"},
    )
    assert r1.status_code == 200
    data1 = r1.json()
    assert any(s["tool_name"] == "remember_fact" for s in data1["steps"])

    r2 = tc.post(
        "/api/chat",
        json={"message": "Create a high priority task to ship JARVIS v1", "session_id": "s1"},
    )
    assert r2.status_code == 200
    assert any(s["tool_name"] == "create_task" for s in r2.json()["steps"])

    r3 = tc.post(
        "/api/chat",
        json={"message": "Search files for *.py", "session_id": "s1"},
    )
    assert r3.status_code == 200
    assert any(s["tool_name"] == "search_files" for s in r3.json()["steps"])


@pytest.mark.asyncio
async def test_approval_gate_deny_and_approve(tmp_path: Path):
    settings = Settings(
        jarvis_workspace_root=str(Path(__file__).resolve().parents[2]),
        jarvis_data_dir=str(tmp_path / "jarvis_apr"),
        jarvis_llm_provider="demo",
    )
    app = create_app(ConfigManager(settings))
    agent = app.state.agent
    approvals = app.state.approvals

    # 1. Test Deny
    turn_task = asyncio.create_task(
        agent.run_turn("apr_sess", "Run command: echo hello_jarvis")
    )
    await asyncio.sleep(0.05)
    pending = approvals.list_pending()
    assert len(pending) == 1
    assert pending[0]["tool_name"] == "run_shell_command"
    assert approvals.resolve(pending[0]["approval_id"], False, "Not now")
    res_denied = await turn_task
    assert res_denied.steps[0].status == "rejected"
    assert res_denied.steps[0].approval_status == "rejected"

    # 2. Test Approve
    turn_task_2 = asyncio.create_task(
        agent.run_turn("apr_sess", "Run command: echo hello_jarvis")
    )
    await asyncio.sleep(0.05)
    pending_2 = approvals.list_pending()
    assert len(pending_2) == 1
    assert approvals.resolve(pending_2[0]["approval_id"], True)
    res_approved = await turn_task_2
    assert res_approved.steps[0].status == "completed"
    assert res_approved.steps[0].approval_status == "approved"
    assert "hello_jarvis" in res_approved.steps[0].result["stdout"]


def test_voice_status_and_empty_transcribe(client):
    tc, _ = client
    st = tc.get("/api/voice/status")
    assert st.status_code == 200
    data = st.json()
    assert data["speech_recognition_installed"] is True
    assert "gemini_audio_ready" in data

    tr = tc.post(
        "/api/voice/transcribe",
        files={"file": ("empty.wav", b"1234", "audio/wav")},
    )
    assert tr.status_code == 200
    assert tr.json()["text"] == ""

