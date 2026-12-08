export type RiskLevel = "safe" | "moderate" | "sensitive";

export interface ToolStepTrace {
  step: number;
  tool_name: string;
  arguments: Record<string, unknown>;
  risk_level: RiskLevel;
  requires_approval: boolean;
  approval_status: "not_required" | "approved" | "rejected" | "timeout";
  status: "running" | "completed" | "rejected" | "error";
  result: unknown;
  duration_ms: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  steps?: ToolStepTrace[];
  provider?: string;
  created_at?: string;
}

export interface PendingApproval {
  approval_id: string;
  session_id: string;
  tool_name: string;
  description: string;
  risk_level: RiskLevel;
  arguments: Record<string, unknown>;
  created_at: string;
}

export interface TaskItem {
  id: number;
  title: string;
  description: string;
  status: "pending" | "in_progress" | "completed";
  priority: "low" | "medium" | "high";
  due_at?: string | null;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface MemoryItem {
  id: number;
  kind: "preference" | "fact" | "project" | "workflow" | "note";
  content: string;
  keywords: string[];
  importance: number;
  created_at: string;
}

export interface FileMatch {
  path: string;
  relative_path: string;
  size_bytes: number;
  snippet?: string | null;
}

export interface SystemStatus {
  local_time: string;
  os: string;
  machine: string;
  cpu_percent: number;
  memory_used_gb: number;
  memory_total_gb: number;
  memory_percent: number;
  disk_free_gb: number;
  disk_total_gb: number;
  battery_percent?: number | null;
  workspace_root: string;
}

export interface RuntimeSettings {
  app_name: string;
  llm_provider: "demo" | "openai" | "gemini" | "ollama";
  openai_model: string;
  openai_base_url: string;
  openai_key_configured: boolean;
  openai_key_masked: string;
  gemini_model: string;
  gemini_key_configured: boolean;
  gemini_key_masked: string;
  ollama_base_url: string;
  ollama_model: string;
  workspace_root: string;
  require_approval_for_sensitive: boolean;
  allow_shell_execution: boolean;
  max_agent_steps: number;
}

export interface AuditLog {
  id: number;
  session_id: string;
  tool_name: string;
  risk_level: RiskLevel;
  arguments: Record<string, unknown>;
  approval_status: string;
  status: string;
  summary: string;
  created_at: string;
}
