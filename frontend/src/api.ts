import type {
  AuditLog,
  FileMatch,
  MemoryItem,
  PendingApproval,
  RuntimeSettings,
  SystemStatus,
  TaskItem,
  ToolStepTrace,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") || "";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<{ status: string; provider: string; tools_count: number }>("/api/health"),

  chat: (message: string, sessionId: string, voiceInput = false) =>
    req<{
      session_id: string;
      reply: string;
      steps: ToolStepTrace[];
      provider_used: string;
      timestamp: string;
    }>("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        session_id: sessionId,
        voice_input: voiceInput,
      }),
    }),

  getMessages: (sessionId: string) =>
    req<{ session_id: string; messages: any[] }>(
      `/api/sessions/${encodeURIComponent(sessionId)}/messages`
    ),

  listApprovals: () => req<{ pending: PendingApproval[] }>("/api/approvals"),

  decideApproval: (approvalId: string, approved: boolean, reason?: string) =>
    req<{ approval_id: string; approved: boolean }>(
      `/api/approvals/${encodeURIComponent(approvalId)}`,
      {
        method: "POST",
        body: JSON.stringify({ approved, reason }),
      }
    ),

  listTasks: () => req<{ tasks: TaskItem[] }>("/api/tasks"),

  createTask: (payload: {
    title: string;
    description?: string;
    priority?: "low" | "medium" | "high";
  }) =>
    req<{ task: TaskItem }>("/api/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateTask: (id: number, patch: Partial<TaskItem>) =>
    req<{ task: TaskItem }>(`/api/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  deleteTask: (id: number) =>
    req<{ deleted: boolean }>(`/api/tasks/${id}`, { method: "DELETE" }),

  listMemories: (query?: string) =>
    req<{ memories: MemoryItem[] }>(
      query ? `/api/memories?query=${encodeURIComponent(query)}` : "/api/memories"
    ),

  createMemory: (payload: {
    content: string;
    kind: MemoryItem["kind"];
    importance?: number;
  }) =>
    req<{ memory: MemoryItem }>("/api/memories", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteMemory: (id: number) =>
    req<{ deleted: boolean }>(`/api/memories/${id}`, { method: "DELETE" }),

  searchFiles: (query: string, contentQuery = "") =>
    req<{ root: string; count: number; truncated: boolean; matches: FileMatch[] }>(
      `/api/files/search?query=${encodeURIComponent(query)}&content_query=${encodeURIComponent(
        contentQuery
      )}`
    ),

  systemStatus: () => req<SystemStatus>("/api/system/status"),

  getSettings: () => req<RuntimeSettings>("/api/settings"),

  updateSettings: (patch: Record<string, unknown>) =>
    req<RuntimeSettings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(patch),
    }),

  listAudit: () => req<{ logs: AuditLog[] }>("/api/audit"),

  transcribeAudio: async (blob: Blob, filename = "voice.wav") => {
    const fd = new FormData();
    fd.append("file", blob, filename);
    const res = await fetch(`${API_BASE}/api/voice/transcribe`, {
      method: "POST",
      body: fd,
    });
    return res.json() as Promise<{ text: string; engine: string; error?: string; warning?: string }>;
  },
};
