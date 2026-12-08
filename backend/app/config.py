from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderType = Literal["demo", "openai", "gemini", "ollama"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    jarvis_app_name: str = "JARVIS"
    jarvis_workspace_root: str = str(Path(__file__).resolve().parents[2])
    jarvis_data_dir: str = str(Path(__file__).resolve().parents[2] / ".jarvis_data")

    jarvis_llm_provider: ProviderType = "demo"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"

    jarvis_speech_engine: str = "auto"
    jarvis_allow_shell_execution: bool = True
    jarvis_max_agent_steps: int = 8
    jarvis_require_approval_for_sensitive: bool = True


class RuntimeConfigUpdate(BaseModel):
    llm_provider: Optional[ProviderType] = None
    openai_api_key: Optional[str] = None
    openai_model: Optional[str] = None
    openai_base_url: Optional[str] = None
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    workspace_root: Optional[str] = None
    require_approval_for_sensitive: Optional[bool] = None
    allow_shell_execution: Optional[bool] = None
    max_agent_steps: Optional[int] = Field(default=None, ge=1, le=20)


class ConfigManager:
    """Loads env settings and overlays persisted runtime overrides."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.base = settings or Settings()
        self.data_dir = Path(self.base.jarvis_data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.override_path = self.data_dir / "runtime_config.json"
        self._overrides: dict = self._load_overrides()

    def _load_overrides(self) -> dict:
        if self.override_path.exists():
            try:
                return json.loads(self.override_path.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_overrides(self) -> None:
        self.override_path.write_text(
            json.dumps(self._overrides, indent=2),
            encoding="utf-8",
        )

    def get(self, key: str, default=None):
        if key in self._overrides and self._overrides[key] is not None:
            return self._overrides[key]
        return getattr(self.base, key, default)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jarvis.db"

    @property
    def workspace_root(self) -> Path:
        return Path(self.get("jarvis_workspace_root")).expanduser().resolve()

    def update(self, patch: RuntimeConfigUpdate) -> dict:
        mapping = {
            "llm_provider": "jarvis_llm_provider",
            "openai_api_key": "openai_api_key",
            "openai_model": "openai_model",
            "openai_base_url": "openai_base_url",
            "gemini_api_key": "gemini_api_key",
            "gemini_model": "gemini_model",
            "ollama_base_url": "ollama_base_url",
            "ollama_model": "ollama_model",
            "workspace_root": "jarvis_workspace_root",
            "require_approval_for_sensitive": "jarvis_require_approval_for_sensitive",
            "allow_shell_execution": "jarvis_allow_shell_execution",
            "max_agent_steps": "jarvis_max_agent_steps",
        }
        data = patch.model_dump(exclude_none=True)
        for field_name, value in data.items():
            target_key = mapping.get(field_name, field_name)
            self._overrides[target_key] = value
        self._save_overrides()
        return self.public_view()

    def public_view(self) -> dict:
        def mask(val: str) -> str:
            if not val:
                return ""
            if len(val) <= 8:
                return "****"
            return f"{val[:4]}...{val[-4:]}"

        return {
            "app_name": self.get("jarvis_app_name"),
            "llm_provider": self.get("jarvis_llm_provider"),
            "openai_model": self.get("openai_model"),
            "openai_base_url": self.get("openai_base_url"),
            "openai_key_configured": bool(self.get("openai_api_key")),
            "openai_key_masked": mask(self.get("openai_api_key", "")),
            "gemini_model": self.get("gemini_model"),
            "gemini_key_configured": bool(self.get("gemini_api_key")),
            "gemini_key_masked": mask(self.get("gemini_api_key", "")),
            "ollama_base_url": self.get("ollama_base_url"),
            "ollama_model": self.get("ollama_model"),
            "workspace_root": str(self.workspace_root),
            "require_approval_for_sensitive": self.get(
                "jarvis_require_approval_for_sensitive"
            ),
            "allow_shell_execution": self.get("jarvis_allow_shell_execution"),
            "max_agent_steps": self.get("jarvis_max_agent_steps"),
        }
