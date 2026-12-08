import { useState } from "react";
import { X } from "lucide-react";
import type { RuntimeSettings } from "../types";

interface Props {
  settings: RuntimeSettings;
  voiceMode: "web-speech" | "backend-wav";
  webSpeechSupported: boolean;
  onChangeVoiceMode: (mode: "web-speech" | "backend-wav") => void;
  onSave: (patch: Record<string, unknown>) => Promise<void>;
  onClose: () => void;
}

export function SettingsModal({
  settings,
  voiceMode,
  webSpeechSupported,
  onChangeVoiceMode,
  onSave,
  onClose,
}: Props) {
  const [provider, setProvider] = useState(settings.llm_provider);
  const [openaiKey, setOpenaiKey] = useState("");
  const [openaiModel, setOpenaiModel] = useState(settings.openai_model);
  const [openaiBaseUrl, setOpenaiBaseUrl] = useState(settings.openai_base_url);
  const [geminiKey, setGeminiKey] = useState("");
  const [geminiModel, setGeminiModel] = useState(settings.gemini_model);
  const [ollamaUrl, setOllamaUrl] = useState(settings.ollama_base_url);
  const [ollamaModel, setOllamaModel] = useState(settings.ollama_model);
  const [workspaceRoot, setWorkspaceRoot] = useState(settings.workspace_root);
  const [requireApproval, setRequireApproval] = useState(
    settings.require_approval_for_sensitive
  );
  const [allowShell, setAllowShell] = useState(settings.allow_shell_execution);
  const [saving, setSaving] = useState(false);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const patch: Record<string, unknown> = {
        llm_provider: provider,
        openai_model: openaiModel,
        openai_base_url: openaiBaseUrl,
        gemini_model: geminiModel,
        ollama_base_url: ollamaUrl,
        ollama_model: ollamaModel,
        workspace_root: workspaceRoot,
        require_approval_for_sensitive: requireApproval,
        allow_shell_execution: allowShell,
      };
      if (openaiKey.trim()) patch.openai_api_key = openaiKey.trim();
      if (geminiKey.trim()) patch.gemini_api_key = geminiKey.trim();
      await onSave(patch);
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <form
        className="modal-card"
        onClick={(e) => e.stopPropagation()}
        onSubmit={handleSave}
      >
        <div className="card-row" style={{ alignItems: "center" }}>
          <h3 style={{ margin: 0 }}>JARVIS System Settings</h3>
          <button type="button" className="icon-btn" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="field">
          <label>Active LLM Provider</label>
          <select
            value={provider}
            onChange={(e) =>
              setProvider(e.target.value as RuntimeSettings["llm_provider"])
            }
          >
            <option value="demo">Demo / Offline Multi-Step Planner (No Key Needed)</option>
            <option value="openai">OpenAI (or OpenAI-Compatible API)</option>
            <option value="gemini">Google Gemini API</option>
            <option value="ollama">Ollama (Local LLM)</option>
          </select>
        </div>

        {provider === "openai" && (
          <>
            <div className="field">
              <label>
                OpenAI API Key{" "}
                {settings.openai_key_configured
                  ? `(Configured: ${settings.openai_key_masked})`
                  : "(Not set)"}
              </label>
              <input
                type="password"
                placeholder="sk-... (leave blank to keep existing)"
                value={openaiKey}
                onChange={(e) => setOpenaiKey(e.target.value)}
              />
            </div>
            <div className="field">
              <label>OpenAI Model</label>
              <input
                value={openaiModel}
                onChange={(e) => setOpenaiModel(e.target.value)}
              />
            </div>
            <div className="field">
              <label>OpenAI Base URL</label>
              <input
                value={openaiBaseUrl}
                onChange={(e) => setOpenaiBaseUrl(e.target.value)}
              />
            </div>
          </>
        )}

        {provider === "gemini" && (
          <>
            <div className="field">
              <label>
                Gemini API Key{" "}
                {settings.gemini_key_configured
                  ? `(Configured: ${settings.gemini_key_masked})`
                  : "(Not set)"}
              </label>
              <input
                type="password"
                placeholder="AIza... (leave blank to keep existing)"
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
              />
            </div>
            <div className="field">
              <label>Gemini Model</label>
              <input
                value={geminiModel}
                onChange={(e) => setGeminiModel(e.target.value)}
              />
            </div>
          </>
        )}

        {provider === "ollama" && (
          <>
            <div className="field">
              <label>Ollama Base URL</label>
              <input
                value={ollamaUrl}
                onChange={(e) => setOllamaUrl(e.target.value)}
              />
            </div>
            <div className="field">
              <label>Ollama Model</label>
              <input
                value={ollamaModel}
                onChange={(e) => setOllamaModel(e.target.value)}
              />
            </div>
          </>
        )}

        <div className="field">
          <label>Voice Recognition Engine</label>
          <select
            value={voiceMode}
            onChange={(e) =>
              onChangeVoiceMode(e.target.value as "web-speech" | "backend-wav")
            }
          >
            <option value="web-speech" disabled={!webSpeechSupported}>
              Browser Web Speech API {!webSpeechSupported ? "(Unsupported in this browser)" : "(Recommended)"}
            </option>
            <option value="backend-wav">Backend WAV Upload (Whisper / SpeechRecognition)</option>
          </select>
        </div>

        <div className="field">
          <label>Workspace Root Directory</label>
          <input
            value={workspaceRoot}
            onChange={(e) => setWorkspaceRoot(e.target.value)}
          />
        </div>

        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={requireApproval}
            onChange={(e) => setRequireApproval(e.target.checked)}
          />
          Require user approval before sensitive desktop/shell actions
        </label>

        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={allowShell}
            onChange={(e) => setAllowShell(e.target.checked)}
          />
          Allow shell command tool (still approval-gated)
        </label>

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
          <button type="button" className="icon-btn" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="icon-btn primary" disabled={saving}>
            {saving ? "Saving..." : "Save Configuration"}
          </button>
        </div>
      </form>
    </div>
  );
}
