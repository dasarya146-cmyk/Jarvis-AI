# JARVIS — Personal AI Agent & Desktop Assistant

A personalized AI assistant capable of understanding voice commands, interacting with desktop applications, managing tasks and contextual memory, searching files, performing research, and executing approval-gated multi-step workflows.

## Architecture

- **Backend (`backend/`)**: Python + FastAPI + SQLite + WebSocket live event bus
  - **Multi-Provider LLM Router**: Built-in **Demo Offline Planner** (zero API key required), **OpenAI**, **Google Gemini**, and **Ollama (local)**.
  - **Multi-Step Agent Orchestrator**: Plans tool chains, injects contextual memory + open tasks into prompts, and streams live step execution over `/ws`.
  - **Human-in-the-Loop Approval Gates**: Sensitive tools (`open_application`, `open_url`, `run_shell_command`, `clipboard_write`, `delete_task`, `forget_memory`) pause execution and wait for explicit Approve/Deny in the UI.
  - **Voice Pipeline**: Browser Web Speech API (`SpeechRecognition` + `speechSynthesis`) with automatic backend WAV upload fallback (`/api/voice/transcribe` via OpenAI Whisper or `SpeechRecognition`).
- **Frontend (`frontend/`)**: React + TypeScript + Vite HUD
  - Live voice orb & microphone toggle
  - Real-time multi-step tool execution trace
  - Interactive approval banner for sensitive actions
  - Context sidebar tabs: **Tasks**, **Memory**, **Files**, and **Audit Log**
  - Runtime **Settings** modal to switch providers, API keys, and safety policies

## Quick Start (Windows PowerShell)

1. Copy `.env.example` to `.env` (optional — Demo mode works immediately without keys).
2. Run the one-click launcher:
   ```powershell
   .\start.ps1
   ```
   Or start manually in two terminals:
   ```powershell
   # Terminal 1 (Backend)
   cd d:\Jarvis\backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

   # Terminal 2 (Frontend)
   cd d:\Jarvis\frontend
   npm run dev
   ```
3. Open `http://localhost:5173` in Chrome or Edge.

## Running Tests

```powershell
d:\Jarvis\backend\.venv\Scripts\python.exe -m pytest d:\Jarvis\backend\tests -v
```
