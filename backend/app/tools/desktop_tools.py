from __future__ import annotations

import asyncio
import os
import platform
import subprocess
import webbrowser
from datetime import datetime
from typing import Any

import psutil

from app.config import ConfigManager
from app.tools.registry import ToolRegistry, ToolSpec

APP_ALIASES_WINDOWS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "terminal": "wt.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "vscode": "code",
    "code": "code",
    "chrome": "chrome",
    "edge": "msedge",
}

APP_ALIASES_MACOS = {
    "notepad": "TextEdit",
    "calculator": "Calculator",
    "calc": "Calculator",
    "explorer": "Finder",
    "terminal": "Terminal",
    "vscode": "Visual Studio Code",
    "code": "Visual Studio Code",
    "chrome": "Google Chrome",
}

APP_ALIASES_LINUX = {
    "notepad": "gedit",
    "calculator": "gnome-calculator",
    "calc": "gnome-calculator",
    "explorer": "xdg-open",
    "terminal": "x-terminal-emulator",
    "vscode": "code",
    "code": "code",
    "chrome": "google-chrome",
}


def register_desktop_tools(registry: ToolRegistry, config: ConfigManager) -> None:
    async def get_system_status(args: dict[str, Any]) -> dict[str, Any]:
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage(str(config.workspace_root))
        cpu = psutil.cpu_percent(interval=0.1)
        battery = psutil.sensors_battery()
        return {
            "local_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "os": f"{platform.system()} {platform.release()}",
            "machine": platform.machine(),
            "cpu_percent": cpu,
            "cpu_cores": psutil.cpu_count(logical=True) or 4,
            "memory_used_gb": round(vm.used / (1024**3), 2),
            "memory_total_gb": round(vm.total / (1024**3), 2),
            "memory_percent": vm.percent,
            "disk_free_gb": round(disk.free / (1024**3), 2),
            "disk_total_gb": round(disk.total / (1024**3), 2),
            "battery_percent": battery.percent if battery else None,
            "workspace_root": str(config.workspace_root),
        }

    async def open_application(args: dict[str, Any]) -> dict[str, Any]:
        app = (args.get("application") or "").strip()
        extra_args = args.get("arguments") or []
        if not app:
            return {"error": "application name is required"}
        sys_name = platform.system().lower()
        try:
            if sys_name == "windows":
                resolved = APP_ALIASES_WINDOWS.get(app.lower(), app)
                if extra_args:
                    subprocess.Popen([resolved, *extra_args], shell=False)
                else:
                    os.startfile(resolved)  # type: ignore[attr-defined]
            elif sys_name == "darwin":
                resolved = APP_ALIASES_MACOS.get(app.lower(), app)
                cmd = ["open", "-a", resolved, *(["--args", *extra_args] if extra_args else [])]
                subprocess.Popen(cmd)
            else:
                resolved = APP_ALIASES_LINUX.get(app.lower(), app)
                subprocess.Popen([resolved, *extra_args])
            return {"launched": resolved, "arguments": extra_args, "platform": sys_name}
        except Exception as exc:
            return {"error": f"Unable to launch '{app}': {exc}"}

    async def open_url(args: dict[str, Any]) -> dict[str, Any]:
        url = (args.get("url") or "").strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            return {"error": "URL must begin with http:// or https://"}
        opened = webbrowser.open(url)
        return {"opened": opened, "url": url}

    async def clipboard_read(args: dict[str, Any]) -> dict[str, Any]:
        sys_name = platform.system().lower()
        if sys_name == "windows":
            cmd = ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"]
        elif sys_name == "darwin":
            cmd = ["pbpaste"]
        else:
            cmd = ["xclip", "-selection", "clipboard", "-o"]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
        except FileNotFoundError as exc:
            return {"error": f"Clipboard utility missing on {sys_name}: {exc}"}
        if proc.returncode != 0:
            return {"error": stderr.decode("utf-8", errors="replace").strip()}
        return {"text": stdout.decode("utf-8", errors="replace")}

    async def clipboard_write(args: dict[str, Any]) -> dict[str, Any]:
        text = args.get("text")
        if text is None:
            return {"error": "text is required"}
        sys_name = platform.system().lower()
        if sys_name == "windows":
            cmd = [
                "powershell",
                "-NoProfile",
                "-Command",
                "Set-Clipboard -Value ([Console]::In.ReadToEnd())",
            ]
        elif sys_name == "darwin":
            cmd = ["pbcopy"]
        else:
            cmd = ["xclip", "-selection", "clipboard"]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await proc.communicate(input=str(text).encode("utf-8"))
        except FileNotFoundError as exc:
            return {"error": f"Clipboard utility missing on {sys_name}: {exc}"}
        if proc.returncode != 0:
            return {"error": stderr.decode("utf-8", errors="replace").strip()}
        return {"copied_chars": len(str(text))}

    async def run_shell_command(args: dict[str, Any]) -> dict[str, Any]:
        if not config.get("jarvis_allow_shell_execution", True):
            return {"error": "Shell execution is disabled in JARVIS settings."}
        command = (args.get("command") or "").strip()
        if not command:
            return {"error": "command is required"}
        cwd = args.get("cwd") or str(config.workspace_root)
        shell_exe = (
            "powershell" if platform.system().lower() == "windows" else "/bin/sh"
        )
        flag = "-Command" if platform.system().lower() == "windows" else "-c"
        proc = await asyncio.create_subprocess_exec(
            shell_exe,
            "-NoProfile" if shell_exe == "powershell" else flag,
            *(["-Command", command] if shell_exe == "powershell" else [command]),
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=20.0)
        except asyncio.TimeoutError:
            proc.kill()
            return {"error": "Command timed out after 20 seconds."}
        return {
            "returncode": proc.returncode,
            "stdout": stdout.decode("utf-8", errors="replace")[:4000],
            "stderr": stderr.decode("utf-8", errors="replace")[:2000],
        }

    registry.register(
        ToolSpec(
            name="get_system_status",
            description="Inspect local machine CPU, RAM, disk, battery, OS, and current local time.",
            parameters={"type": "object", "properties": {}},
            risk_level="safe",
            requires_approval=False,
            handler=get_system_status,
        )
    )

    registry.register(
        ToolSpec(
            name="open_application",
            description="Launch a desktop application (e.g., notepad, calculator, explorer, vscode, chrome).",
            parameters={
                "type": "object",
                "properties": {
                    "application": {
                        "type": "string",
                        "description": "Application alias or executable path.",
                    },
                    "arguments": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional CLI arguments.",
                    },
                },
                "required": ["application"],
            },
            risk_level="sensitive",
            requires_approval=True,
            handler=open_application,
        )
    )

    registry.register(
        ToolSpec(
            name="open_url",
            description="Open a URL in the user's default desktop web browser.",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "http:// or https:// URL."}
                },
                "required": ["url"],
            },
            risk_level="sensitive",
            requires_approval=True,
            handler=open_url,
        )
    )

    registry.register(
        ToolSpec(
            name="clipboard_read",
            description="Read the current text contents of the system clipboard.",
            parameters={"type": "object", "properties": {}},
            risk_level="moderate",
            requires_approval=False,
            handler=clipboard_read,
        )
    )

    registry.register(
        ToolSpec(
            name="clipboard_write",
            description="Write text to the system clipboard.",
            parameters={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to copy."}
                },
                "required": ["text"],
            },
            risk_level="sensitive",
            requires_approval=True,
            handler=clipboard_write,
        )
    )

    registry.register(
        ToolSpec(
            name="run_shell_command",
            description="Execute a local PowerShell/shell command inside the workspace. Always requires user approval.",
            parameters={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run."},
                    "cwd": {"type": "string", "description": "Optional working directory."},
                },
                "required": ["command"],
            },
            risk_level="sensitive",
            requires_approval=True,
            handler=run_shell_command,
        )
    )
