"""Adaptador de OpenCode CLI con permisos limitados al MCP de TesisMCP."""

import json
import shutil
from pathlib import Path

from .base import EventoEjecucionAgente


class AdaptadorCliOpenCode:
    runtime_code = "OPENCODE_CLI"

    def resolve_executable(self, configured_path: str = "") -> str:
        if configured_path and Path(configured_path).is_file():
            return configured_path
        return shutil.which("opencode") or ""

    def configure_mcp(self, workspace: Path, server_overrides: dict) -> Path:
        ruta = workspace / "opencode-mcp.json"
        safe_servers = {nombre: {**server, "env": {}} for nombre, server in server_overrides.items() if isinstance(server, dict)}
        ruta.write_text(json.dumps(safe_servers, ensure_ascii=False), encoding="utf-8")
        ruta.chmod(0o600)
        return ruta

    def construir_comando(self, executable, schema_path, *, model="", effort="medium", mcp_config_path=None):
        args = [executable, "run", "--format", "json"]
        if model:
            args.extend(["--model", model])
        args.extend(["--agent", "tesismcp", "--title", "TesisMCP BYOA", "__TESISMCP_PROMPT__"])
        return args

    def construir_entrada(self, prompt: str) -> str:
# El comando `run` de OpenCode recibe la instrucción como argumento posicional. El conector
        # sustituye el marcador antes de iniciar el proceso.
        return prompt

    def environment_overrides(self, mcp_config_path: Path) -> dict[str, str]:
        servers = json.loads(mcp_config_path.read_text(encoding="utf-8")) if mcp_config_path.exists() else {}
        mcp = {}
        allowed_tools = {}
        for nombre, server in servers.items():
            if not isinstance(server, dict) or server.get("disabled") or server.get("enabled") is False or not server.get("command"):
                continue
            mcp[nombre] = {
                "type": "local",
                "command": [server["command"], *server.get("args", [])],
                "cwd": server.get("cwd"),
                "environment": {
                    "TESISMCP_MCP_TOKEN": "{env:TESISMCP_MCP_TOKEN}",
                    "DATABASE_URL": "{env:DATABASE_URL}",
                    "DJANGO_SETTINGS_MODULE": "{env:DJANGO_SETTINGS_MODULE}",
                    "DJANGO_DEBUG": "{env:DJANGO_DEBUG}",
                    "TESISMCP_API_BASE_URL": "{env:TESISMCP_API_BASE_URL}",
                    "TESISMCP_MCP_HTTP": "{env:TESISMCP_MCP_HTTP}",
                },
                "enabled": True,
                "timeout": 600000,
            }
            allowed_tools.update({f"{nombre}_{nombre_herramienta}": True for nombre_herramienta in server.get("enabledTools", [])})
        # Custom config se fusiona con la del usuario. La regla catch-all bloquea
        # otros tools de MCP y las herramientas de edición/shell, dejando habilitado
        # solo el namespace del servidor temporal.
        contenido = {
            "$schema": "https://opencode.ai/config.json",
            "mcp": mcp,
            "tools": {"*": False, **allowed_tools},
            "permission": {"*": "deny", "tesismcp-byoa_*": "allow"},
            "agent": {"tesismcp": {
                "mode": "primary",
                "tools": {"*": False, **allowed_tools},
                "permission": {"*": "deny", "tesismcp-byoa_*": "allow"},
            }},
        }
        return {
            "OPENCODE_CONFIG_CONTENT": json.dumps(contenido, ensure_ascii=False),
            "OPENCODE_DISABLE_CLAUDE_CODE": "1",
            "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
            "OPENCODE_DISABLE_EXTERNAL_SKILLS": "1",
        }

    def analizar_evento(self, raw_line: str) -> EventoEjecucionAgente | None:
        try:
            evento = json.loads(raw_line)
        except (json.JSONDecodeError, TypeError):
            return None
        tipo = evento.get("type")
        session_id = evento.get("sessionID") or evento.get("sessionId")
        if tipo == "text":
            parte = evento.get("part") or {}
            texto = parte.get("text")
            if isinstance(texto, str):
                return EventoEjecucionAgente("output_text", {"text": texto, "conversation_id": session_id})
        if tipo in {"tool_use", "tool_call"}:
            parte = evento.get("part") or evento
            nombre = parte.get("tool") or parte.get("name")
            if isinstance(nombre, str):
                return EventoEjecucionAgente("tool_activity", {"tool_name": nombre, "conversation_id": session_id})
        if tipo in {"step_start", "step_finish"}:
            return EventoEjecucionAgente("progress", {"message": "OpenCode está procesando la tarea", "conversation_id": session_id})
        if tipo == "error":
            mensaje = json.dumps(evento.get("error") or evento, ensure_ascii=False).lower()
            if "mcp" in mensaje and any(palabra in mensaje for palabra in ("denied", "permission", "not allowed")):
                return EventoEjecucionAgente("permission_denied", {"message": "OpenCode bloqueó una herramienta MCP"})
            return EventoEjecucionAgente("runtime_error", {"message": "OpenCode CLI informó un error"})
        return None

    def finalizar_resultado(self, workspace: Path, result: dict, output_text: str) -> dict:
        try:
            estructurado = json.loads(output_text.strip())
        except (json.JSONDecodeError, TypeError):
            estructurado = None
        result = dict(result)
        result.update(status="SUCCESS", structured_output=estructurado)
        return result

    def permission_denied(self, stderr_text: str) -> bool:
        lowered = stderr_text.lower()
        return "mcp" in lowered and any(palabra in lowered for palabra in ("denied", "disabled", "not allowed"))
