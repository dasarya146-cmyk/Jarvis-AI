import { useState } from "react";
import {
  Brain,
  CheckSquare,
  FolderSearch,
  Plus,
  ScrollText,
  Trash2,
} from "lucide-react";
import type { AuditLog, FileMatch, MemoryItem, TaskItem } from "../types";

interface Props {
  tasks: TaskItem[];
  memories: MemoryItem[];
  auditLogs: AuditLog[];
  onCreateTask: (title: string, priority: "low" | "medium" | "high") => Promise<void>;
  onToggleTask: (task: TaskItem) => Promise<void>;
  onDeleteTask: (id: number) => Promise<void>;
  onCreateMemory: (content: string, kind: MemoryItem["kind"]) => Promise<void>;
  onDeleteMemory: (id: number) => Promise<void>;
  onSearchFiles: (query: string, contentQuery: string) => Promise<FileMatch[]>;
}

export function SidePanel({
  tasks,
  memories,
  auditLogs,
  onCreateTask,
  onToggleTask,
  onDeleteTask,
  onCreateMemory,
  onDeleteMemory,
  onSearchFiles,
}: Props) {
  const [tab, setTab] = useState<"tasks" | "memory" | "files" | "audit">("tasks");

  const [newTaskTitle, setNewTaskTitle] = useState("");
  const [newTaskPriority, setNewTaskPriority] = useState<"low" | "medium" | "high">("medium");

  const [newMemContent, setNewMemContent] = useState("");
  const [newMemKind, setNewMemKind] = useState<MemoryItem["kind"]>("preference");

  const [fileQuery, setFileQuery] = useState("*.py");
  const [contentQuery, setContentQuery] = useState("");
  const [fileMatches, setFileMatches] = useState<FileMatch[]>([]);
  const [searchingFiles, setSearchingFiles] = useState(false);

  const submitTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTaskTitle.trim()) return;
    await onCreateTask(newTaskTitle.trim(), newTaskPriority);
    setNewTaskTitle("");
  };

  const submitMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMemContent.trim()) return;
    await onCreateMemory(newMemContent.trim(), newMemKind);
    setNewMemContent("");
  };

  const submitFileSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    setSearchingFiles(true);
    try {
      const matches = await onSearchFiles(fileQuery || "*", contentQuery);
      setFileMatches(matches);
    } finally {
      setSearchingFiles(false);
    }
  };

  return (
    <aside className="side-panel">
      <div className="side-tabs">
        <button
          className={`side-tab ${tab === "tasks" ? "active" : ""}`}
          onClick={() => setTab("tasks")}
        >
          <CheckSquare size={14} /> Tasks ({tasks.filter((t) => t.status !== "completed").length})
        </button>
        <button
          className={`side-tab ${tab === "memory" ? "active" : ""}`}
          onClick={() => setTab("memory")}
        >
          <Brain size={14} /> Memory ({memories.length})
        </button>
        <button
          className={`side-tab ${tab === "files" ? "active" : ""}`}
          onClick={() => setTab("files")}
        >
          <FolderSearch size={14} /> Files
        </button>
        <button
          className={`side-tab ${tab === "audit" ? "active" : ""}`}
          onClick={() => setTab("audit")}
        >
          <ScrollText size={14} /> Audit
        </button>
      </div>

      <div className="side-body">
        {tab === "tasks" && (
          <>
            <form className="inline-form" onSubmit={submitTask}>
              <input
                placeholder="Add a task..."
                value={newTaskTitle}
                onChange={(e) => setNewTaskTitle(e.target.value)}
              />
              <select
                value={newTaskPriority}
                onChange={(e) =>
                  setNewTaskPriority(e.target.value as "low" | "medium" | "high")
                }
              >
                <option value="low">Low</option>
                <option value="medium">Med</option>
                <option value="high">High</option>
              </select>
              <button className="icon-btn primary" type="submit">
                <Plus size={14} />
              </button>
            </form>
            {tasks.length === 0 && (
              <div className="muted">No tasks yet. Ask JARVIS to create one or add above.</div>
            )}
            {tasks.map((t) => (
              <div key={t.id} className="card-item">
                <div className="card-row">
                  <label className="checkbox-row" style={{ cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={t.status === "completed"}
                      onChange={() => onToggleTask(t)}
                    />
                    <span
                      style={{
                        textDecoration:
                          t.status === "completed" ? "line-through" : "none",
                        opacity: t.status === "completed" ? 0.6 : 1,
                      }}
                    >
                      #{t.id} {t.title}
                    </span>
                  </label>
                  <button
                    className="icon-btn"
                    style={{ padding: "4px 6px" }}
                    onClick={() => onDeleteTask(t.id)}
                    title="Delete task"
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
                <div className="muted">
                  Priority: <strong>{t.priority}</strong> · Status: {t.status}
                </div>
              </div>
            ))}
          </>
        )}

        {tab === "memory" && (
          <>
            <form className="inline-form" onSubmit={submitMemory}>
              <input
                placeholder="Store contextual memory..."
                value={newMemContent}
                onChange={(e) => setNewMemContent(e.target.value)}
              />
              <select
                value={newMemKind}
                onChange={(e) => setNewMemKind(e.target.value as MemoryItem["kind"])}
              >
                <option value="preference">Pref</option>
                <option value="fact">Fact</option>
                <option value="project">Project</option>
                <option value="note">Note</option>
              </select>
              <button className="icon-btn primary" type="submit">
                <Plus size={14} />
              </button>
            </form>
            {memories.length === 0 && (
              <div className="muted">
                No contextual memories stored yet. Tell JARVIS &quot;Remember that...&quot;.
              </div>
            )}
            {memories.map((m) => (
              <div key={m.id} className="card-item">
                <div className="card-row">
                  <span className="badge completed">{m.kind}</span>
                  <button
                    className="icon-btn"
                    style={{ padding: "4px 6px" }}
                    onClick={() => onDeleteMemory(m.id)}
                    title="Delete memory"
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
                <div style={{ fontSize: "0.84rem" }}>{m.content}</div>
              </div>
            ))}
          </>
        )}

        {tab === "files" && (
          <>
            <form
              onSubmit={submitFileSearch}
              style={{ display: "flex", flexDirection: "column", gap: 8 }}
            >
              <div className="inline-form">
                <input
                  placeholder="Filename glob (e.g. *.py)"
                  value={fileQuery}
                  onChange={(e) => setFileQuery(e.target.value)}
                />
                <button className="icon-btn primary" type="submit">
                  {searchingFiles ? "..." : "Search"}
                </button>
              </div>
              <input
                style={{
                  background: "var(--bg-2)",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  padding: "8px 10px",
                  fontSize: "0.82rem",
                }}
                placeholder="Optional text grep inside files..."
                value={contentQuery}
                onChange={(e) => setContentQuery(e.target.value)}
              />
            </form>
            {fileMatches.map((f) => (
              <div key={f.path} className="card-item">
                <div style={{ fontSize: "0.82rem", fontWeight: 600 }}>
                  {f.relative_path}
                </div>
                <div className="muted">{f.size_bytes} bytes</div>
                {f.snippet && (
                  <div
                    className="muted"
                    style={{
                      fontFamily: "monospace",
                      background: "rgba(5,8,17,0.7)",
                      padding: 6,
                      borderRadius: 6,
                    }}
                  >
                    {f.snippet}
                  </div>
                )}
              </div>
            ))}
          </>
        )}

        {tab === "audit" && (
          <>
            {auditLogs.length === 0 && (
              <div className="muted">No tool executions logged yet.</div>
            )}
            {auditLogs.map((log) => (
              <div key={log.id} className="card-item">
                <div className="card-row">
                  <strong style={{ fontSize: "0.82rem" }}>{log.tool_name}</strong>
                  <span
                    className={`badge ${
                      log.status === "completed" ? "completed" : "rejected"
                    }`}
                  >
                    {log.approval_status !== "not_required"
                      ? `${log.status} (${log.approval_status})`
                      : log.status}
                  </span>
                </div>
                <div className="muted" style={{ fontFamily: "monospace" }}>
                  {JSON.stringify(log.arguments)}
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </aside>
  );
}
