import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  Bot,
  Mic,
  MicOff,
  Send,
  Settings,
  Square,
  Volume2,
  VolumeX,
  Wifi,
  WifiOff,
} from "lucide-react";
import { api } from "./api";
import { ApprovalBanner } from "./components/ApprovalBanner";
import { HudCore } from "./components/HudCore";
import { SettingsModal } from "./components/SettingsModal";
import { SidePanel } from "./components/SidePanel";
import { TelemetryPanel } from "./components/TelemetryPanel";
import { WaveformPanel } from "./components/WaveformPanel";
import { useVoice } from "./hooks/useVoice";
import type {
  AuditLog,
  ChatMessage,
  MemoryItem,
  PendingApproval,
  RuntimeSettings,
  SystemStatus,
  TaskItem,
  ToolStepTrace,
} from "./types";

const QUICK_PROMPTS = [
  "Check system status",
  "Create a high priority task to review JARVIS architecture",
  "Remember that I prefer Python FastAPI and dark HUD interfaces",
  "Search files for *.py",
  "Research Model Context Protocol",
  "Open calculator",
];

function renderFormattedText(text: string) {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return <code key={idx}>{part.slice(1, -1)}</code>;
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

export function App() {
  const [sessionId] = useState(
    () => `jarvis_${Math.random().toString(36).slice(2, 10)}`
  );
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [liveStatus, setLiveStatus] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [mobileView, setMobileView] = useState<"core" | "chat" | "data">("core");

  const [approvals, setApprovals] = useState<PendingApproval[]>([]);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [sysStatus, setSysStatus] = useState<SystemStatus | null>(null);
  const [settings, setSettings] = useState<RuntimeSettings | null>(null);
  const [showSettings, setShowSettings] = useState(false);

  const scrollRef = useRef<HTMLDivElement | null>(null);
  const speakRef = useRef<(text: string) => void>(() => {});

  const refreshSidebar = useCallback(async () => {
    try {
      const [tRes, mRes, aRes, sRes, cfgRes] = await Promise.all([
        api.listTasks(),
        api.listMemories(),
        api.listAudit(),
        api.systemStatus(),
        api.getSettings(),
      ]);
      setTasks(tRes.tasks);
      setMemories(mRes.memories);
      setAuditLogs(aRes.logs);
      setSysStatus(sRes);
      setSettings(cfgRes);
    } catch {
      // backend may still be starting
    }
  }, []);

  const sendMessage = useCallback(
    async (text: string, fromVoice = false) => {
      const trimmed = text.trim();
      if (!trimmed || busy) return null;
      setInput("");
      setBusy(true);
      setLiveStatus("JARVIS is planning...");

      const userMsg: ChatMessage = {
        id: `u_${Date.now()}`,
        role: "user",
        content: trimmed,
      };
      setMessages((prev) => [...prev, userMsg]);

      try {
        const res = await api.chat(trimmed, sessionId, fromVoice);
        const assistantMsg: ChatMessage = {
          id: `a_${Date.now()}`,
          role: "assistant",
          content: res.reply,
          steps: res.steps,
          provider: res.provider_used,
          created_at: res.timestamp,
        };
        setMessages((prev) => [...prev, assistantMsg]);
        void refreshSidebar();
        return res.reply;
      } catch (err) {
        setMessages((prev) => [
          ...prev,
          {
            id: `e_${Date.now()}`,
            role: "assistant",
            content: `Error communicating with JARVIS backend: ${err}`,
          },
        ]);
        return null;
      } finally {
        setBusy(false);
        setLiveStatus(null);
      }
    },
    [busy, refreshSidebar, sessionId]
  );

  const {
    listening,
    speaking,
    interimText,
    ttsEnabled,
    setTtsEnabled,
    voiceMode,
    setVoiceMode,
    webSpeechSupported,
    voiceNotice,
    toggleListening,
    speak,
    stopSpeaking,
  } = useVoice(
    useCallback(
      (spokenText: string) => {
        void sendMessage(spokenText, true).then((reply) => {
          if (reply) speakRef.current(reply);
        });
      },
      [sendMessage]
    )
  );

  useEffect(() => {
    speakRef.current = speak;
  }, [speak]);

  useEffect(() => {
    const apiBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "");
    const wsUrl = apiBase
      ? `${apiBase.replace(/^http/, "ws")}/ws`
      : `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/ws`;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | undefined;

    const connect = () => {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        reconnectTimer = window.setTimeout(connect, 2500);
      };
      ws.onmessage = (ev) => {
        try {
          const event = JSON.parse(ev.data);
          if (event.type === "connected") {
            setApprovals(event.payload?.pending_approvals || []);
          } else if (event.type === "agent_thinking") {
            setLiveStatus(`Reasoning step ${event.payload?.iteration || 1}...`);
          } else if (event.type === "tool_started") {
            setLiveStatus(`Executing ${event.payload?.tool_name}...`);
          } else if (event.type === "approval_required") {
            const apr = event.payload as PendingApproval;
            setApprovals((prev) =>
              prev.some((x) => x.approval_id === apr.approval_id) ? prev : [...prev, apr]
            );
            setLiveStatus(`Approval required: ${apr.tool_name}`);
          } else if (event.type === "approval_resolved") {
            setApprovals((prev) =>
              prev.filter((x) => x.approval_id !== event.payload?.approval_id)
            );
          } else if (event.type === "tool_finished") {
            const tr = event.payload as ToolStepTrace;
            setLiveStatus(`Completed ${tr.tool_name} (${tr.status})`);
          }
        } catch {
          // ignore malformed event
        }
      };
    };

    connect();
    return () => {
      window.clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, []);

  useEffect(() => {
    void refreshSidebar();
    const timer = window.setInterval(refreshSidebar, 15000);
    return () => window.clearInterval(timer);
  }, [refreshSidebar]);

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, approvals, liveStatus]);

  const handleApprovalDecision = async (approvalId: string, approved: boolean) => {
    await api.decideApproval(approvalId, approved);
    setApprovals((prev) => prev.filter((a) => a.approval_id !== approvalId));
  };

  return (
    <div className="hud-shell">
      <div className="corner-reticle tl" />
      <div className="corner-reticle tr" />
      <div className="corner-reticle bl" />
      <div className="corner-reticle br" />

      {/* Top Centered JARVIS Banner */}
      <header className="hud-header">
        <div className="header-circuit left">
          <span className={`hud-pill ${wsConnected ? "online" : "offline"}`}>
            {wsConnected ? <Wifi size={12} /> : <WifiOff size={12} />}
            {wsConnected ? "HUD LIVE" : "SYNCING"}
          </span>
          <span className="hud-pill">
            <Bot size={12} />
            {(settings?.llm_provider || "demo").toUpperCase()}
          </span>
          <div className="circuit-line" />
        </div>

        <div className="jarvis-title-box">
          <div className="jarvis-title">JARVIS</div>
        </div>

        <div className="header-circuit right">
          <div className="circuit-line" />
          {speaking && (
            <button
              className="icon-btn danger"
              onClick={stopSpeaking}
              title="Stop JARVIS Speaking"
            >
              <Square size={13} /> Stop
            </button>
          )}
          <button
            className="icon-btn"
            onClick={() => setTtsEnabled(!ttsEnabled)}
            title="Toggle Speech Synthesis"
          >
            {ttsEnabled ? <Volume2 size={14} /> : <VolumeX size={14} />}
            {ttsEnabled ? "Voice On" : "Muted"}
          </button>
          <button
            className="icon-btn primary"
            onClick={() => setShowSettings(true)}
            disabled={!settings}
          >
            <Settings size={14} /> Settings
          </button>
        </div>
      </header>

      {/* Mobile Portrait Switcher (Android / Narrow screens) */}
      <nav className="mobile-nav">
        <button
          className={`icon-btn ${mobileView === "core" ? "primary" : ""}`}
          onClick={() => setMobileView("core")}
          style={{ justifyContent: "center" }}
        >
          CORE HUD
        </button>
        <button
          className={`icon-btn ${mobileView === "chat" ? "primary" : ""}`}
          onClick={() => setMobileView("chat")}
          style={{ justifyContent: "center" }}
        >
          STREAM ({messages.length})
        </button>
        <button
          className={`icon-btn ${mobileView === "data" ? "primary" : ""}`}
          onClick={() => setMobileView("data")}
          style={{ justifyContent: "center" }}
        >
          TASKS / MEM
        </button>
      </nav>

      {/* Main 3-Column Blueprint Grid */}
      <main className="hud-grid">
        {/* LEFT COLUMN: Waveform + Live Command Stream & Approvals */}
        <section
          className={`hud-col ${
            mobileView === "chat" || mobileView === "core" ? "" : "mobile-hidden"
          }`}
        >
          <WaveformPanel active={busy} listening={listening} />

          <div
            className={`hud-frame stream-frame ${
              mobileView === "core" ? "mobile-hidden" : ""
            }`}
          >
            <div className="hud-frame-top">
              <span className="hud-tag">COMMAND &amp; EXECUTION STREAM</span>
              <span className="hud-subtag">{messages.length} EVENTS</span>
            </div>

            <ApprovalBanner approvals={approvals} onDecision={handleApprovalDecision} />

            <div className="messages-scroll" ref={scrollRef}>
              {messages.length === 0 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div className="muted">
                    System initialized. Select a quick command or speak to JARVIS:
                  </div>
                  <div className="quick-chips">
                    {QUICK_PROMPTS.map((q) => (
                      <button
                        key={q}
                        className="chip"
                        onClick={() => void sendMessage(q, false)}
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {messages.map((m) => (
                <div key={m.id} className={`msg-row ${m.role}`}>
                  {m.steps && m.steps.length > 0 && (
                    <div className="steps-box">
                      {m.steps.map((s) => (
                        <div key={s.step} className="step-item">
                          <span>
                            #{s.step} <strong>{s.tool_name}</strong> ({s.duration_ms}ms)
                          </span>
                          <span className={`badge ${s.status}`}>{s.status}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="msg-bubble">{renderFormattedText(m.content)}</div>
                  <div className="msg-meta">
                    {m.role === "user" ? "YOU" : `JARVIS · ${m.provider || "demo"}`}
                  </div>
                </div>
              ))}

              {liveStatus && (
                <div className="live-status">
                  <Activity size={14} />
                  <span>{liveStatus}</span>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* CENTER COLUMN: Arc Reactor Core + Command Bar + 4-Toggle Strip + Glowing Mic */}
        <section
          className={`hud-col hud-col-center ${
            mobileView === "core" ? "" : "mobile-hidden"
          }`}
        >
          <HudCore
            listening={listening}
            busy={busy}
            approvalPending={approvals.length > 0}
            onMicClick={toggleListening}
          />

          <div className="center-controls">
            {interimText && (
              <div className="hud-subtag" style={{ color: "var(--teal)" }}>
                Listening: {interimText}
              </div>
            )}
            {voiceNotice && (
              <div className="hud-subtag" style={{ color: "var(--amber)" }}>
                {voiceNotice}
              </div>
            )}
            {mobileView === "core" && messages.length > 0 && (
              <div
                className="hud-frame"
                style={{ width: "100%", padding: "8px 12px", fontSize: "0.82rem" }}
              >
                <div className="hud-subtag" style={{ marginBottom: 4 }}>
                  LATEST RESPONSE ·{" "}
                  <button
                    type="button"
                    className="icon-btn"
                    style={{ padding: "2px 6px", fontSize: "0.68rem" }}
                    onClick={() => setMobileView("chat")}
                  >
                    Open Full Stream ({messages.length})
                  </button>
                </div>
                <div style={{ maxHeight: 90, overflowY: "auto" }}>
                  {renderFormattedText(messages[messages.length - 1].content)}
                </div>
              </div>
            )}

            <form
              className="composer-hud"
              onSubmit={(e) => {
                e.preventDefault();
                void sendMessage(input, false).then((reply) => {
                  if (reply && ttsEnabled) {
                    speakRef.current(reply);
                  }
                });
              }}
            >
              <input
                placeholder="Type or speak a command to JARVIS..."
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={busy}
              />
              <button
                type="submit"
                className="icon-btn primary"
                disabled={busy || !input.trim()}
                style={{ padding: "10px 14px" }}
              >
                <Send size={15} />
              </button>
            </form>

            {/* 4-Toggle Control Strip matching reference HUD */}
            <div className="hud-frame toggle-strip">
              <button
                type="button"
                className={`hud-toggle-btn ${listening ? "on" : ""}`}
                onClick={toggleListening}
              >
                <span>MIC</span>
                <span className="toggle-knob" />
              </button>
              <button
                type="button"
                className={`hud-toggle-btn ${
                  settings?.llm_provider !== "demo" ? "on" : ""
                }`}
                onClick={() => setShowSettings(true)}
                title="Configure AI Provider"
              >
                <span>AI</span>
                <span className="toggle-knob" />
              </button>
              <button
                type="button"
                className={`hud-toggle-btn ${wsConnected ? "on" : ""}`}
                onClick={() => void refreshSidebar()}
              >
                <span>LINK</span>
                <span className="toggle-knob" />
              </button>
              <button
                type="button"
                className={`hud-toggle-btn ${ttsEnabled ? "on" : ""}`}
                onClick={() => setTtsEnabled(!ttsEnabled)}
              >
                <span>TTS</span>
                <span className="toggle-knob" />
              </button>
            </div>

            <div className="mic-orb-row">
              <button
                type="button"
                className={`mic-orb ${listening ? "listening" : ""}`}
                onClick={toggleListening}
                title={listening ? "Stop listening" : "Activate voice command"}
              >
                {listening ? <MicOff size={24} /> : <Mic size={24} />}
              </button>
              {speaking && (
                <button
                  type="button"
                  className="icon-btn danger"
                  onClick={stopSpeaking}
                  style={{ padding: "10px 14px", borderRadius: 999 }}
                >
                  <Square size={15} /> Stop Speaking
                </button>
              )}
            </div>
          </div>
        </section>

        {/* RIGHT COLUMN: System Diagnostics + Tasks/Memory/Files/Audit Console */}
        <section
          className={`hud-col ${
            mobileView === "data" || mobileView === "core" ? "" : "mobile-hidden"
          }`}
        >
          <TelemetryPanel status={sysStatus} />

          <div
            className={`hud-frame side-panel ${
              mobileView === "core" ? "mobile-hidden" : ""
            }`}
            style={{ display: "flex", flexDirection: "column" }}
          >
            <SidePanel
              tasks={tasks}
              memories={memories}
              auditLogs={auditLogs}
              onCreateTask={async (title, priority) => {
                await api.createTask({ title, priority });
                await refreshSidebar();
              }}
              onToggleTask={async (t) => {
                await api.updateTask(t.id, {
                  status: t.status === "completed" ? "pending" : "completed",
                });
                await refreshSidebar();
              }}
              onDeleteTask={async (id) => {
                await api.deleteTask(id);
                await refreshSidebar();
              }}
              onCreateMemory={async (content, kind) => {
                await api.createMemory({ content, kind });
                await refreshSidebar();
              }}
              onDeleteMemory={async (id) => {
                await api.deleteMemory(id);
                await refreshSidebar();
              }}
              onSearchFiles={async (q, cq) => {
                const res = await api.searchFiles(q, cq);
                return res.matches;
              }}
            />
          </div>
        </section>
      </main>

      {showSettings && settings && (
        <SettingsModal
          settings={settings}
          voiceMode={voiceMode}
          webSpeechSupported={webSpeechSupported}
          onChangeVoiceMode={setVoiceMode}
          onSave={async (patch) => {
            const updated = await api.updateSettings(patch);
            setSettings(updated);
          }}
          onClose={() => setShowSettings(false)}
        />
      )}
    </div>
  );
}

export default App;
