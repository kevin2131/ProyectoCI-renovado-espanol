"""Adaptador local para OpenAI Codex CLI. No representa este chat de ChatGPT."""

import json
import shutil
from pathlib import Path

from .base import EventoEjecucionAgente


def _argumento_json(value):
    # JSON strings/arrays/objects son también valores TOML válidos.
    return json.dumps(value, ensure_ascii=False)


def _esquema_respuesta_codex(schema):
    """Restrict the model-facing schema; Django validates the original contract."""
    if isinstance(schema, list):
        return [_esquema_respuesta_codex(elemento) for elemento in schema]
    if not isinstance(schema, dict):
        return schema
    permitido = {"$ref", "type", "description", "enum", "const", "items", "anyOf", "properties", "$defs"}
    resultado = {}
    for clave, valor in schema.items():
        if clave not in permitido:
            continue
        if clave in {"properties", "$defs"}:
            resultado[clave] = {nombre: _esquema_respuesta_codex(child) for nombre, child in valor.items()}
        else:
            resultado[clave] = _esquema_respuesta_codex(valor)
    if resultado.get("type") == "object" or "properties" in resultado:
        properties = resultado.get("properties", {})
        resultado["required"] = list(properties)
        resultado["additionalProperties"] = False
    return resultado


class AdaptadorCliCodex:
    runtime_code = "CODEX_CLI"

    def resolve_executable(self, configured_path: str = "") -> str:
        if configured_path and Path(configured_path).is_file():
            return configured_path
        return shutil.which("codex") or ""

    def preparar_esquema_salida(self, schema: dict) -> dict:
        return _esquema_respuesta_codex(schema)

    def configure_mcp(self, workspace: Path, server_overrides: dict) -> Path:
        ruta = workspace / "codex-mcp.json"
        safe_servers = {nombre: {**server, "env": {}} for nombre, server in server_overrides.items() if isinstance(server, dict)}
        ruta.write_text(json.dumps(safe_servers, ensure_ascii=False), encoding="utf-8")
        ruta.chmod(0o600)
        return ruta

    def construir_comando(self, executable, schema_path, *, model="", effort="medium", mcp_config_path=None):
        args = [
            executable, "exec", "--ignore-user-config", "--skip-git-repo-check", "--ephemeral", "--json",
            "--sandbox", "read-only", "--output-schema", str(schema_path),
            "--output-last-message", str(schema_path.parent / "codex-final-output.json"),
        ]
        if model:
            args.extend(["--model", model])
        # Con --ignore-user-config se excluyen MCP globales, pero se conserva la
# autenticación de CODEX_HOME. Se añade solo el MCP limitado a este trabajo.
        servers = {}
        if mcp_config_path and mcp_config_path.exists():
            servers = json.loads(mcp_config_path.read_text(encoding="utf-8"))
        for nombre, server in servers.items():
            if not isinstance(server, dict) or server.get("disabled") or server.get("enabled") is False or not server.get("command"):
                continue
            prefix = f"mcp_servers.{nombre}."
            valores = {
                "command": server["command"],
                "args": server.get("args", []),
                "cwd": server.get("cwd", ""),
                "env_vars": ["TESISMCP_MCP_TOKEN", "DATABASE_URL", "DJANGO_SETTINGS_MODULE", "DJANGO_DEBUG", "TESISMCP_API_BASE_URL", "TESISMCP_MCP_HTTP"],
                "enabled": True,
                "enabled_tools": server.get("enabledTools", []),
                "default_tools_approval_mode": "prompt",
                "required": True,
            }
            for clave, valor in valores.items():
                args.extend(["--config", prefix + clave + "=" + _argumento_json(valor)])
# Solo las herramientas de consulta enumeradas de forma explícita se ejecutan
# sin confirmación interactiva en este subproceso sin interfaz.
            for nombre_herramienta in server.get("enabledTools", []):
                args.extend([
                    "--config",
                    f"{prefix}tools.{nombre_herramienta}.approval_mode=" + _argumento_json("approve"),
                ])
        # Codex CLI lee el esfuerzo desde config; al no conocer el modelo elegido,
        # se limita a los valores admitidos por su configuración actual.
        if effort in {"low", "medium", "high"}:
            args.extend(["--config", f"model_reasoning_effort={_argumento_json(effort)}"])
        args.append("-")
        return args

    def construir_entrada(self, prompt: str) -> str:
        return prompt

    def environment_overrides(self, mcp_config_path: Path) -> dict[str, str]:
        return {}

    def analizar_evento(self, raw_line: str) -> EventoEjecucionAgente | None:
        try:
            evento = json.loads(raw_line)
        except (json.JSONDecodeError, TypeError):
            return None
        tipo_evento = evento.get("type")
        if tipo_evento == "thread.started":
            return EventoEjecucionAgente("metadata", {"conversation_id": evento.get("thread_id")})
        if tipo_evento == "item.completed":
            elemento = evento.get("item") or {}
            if elemento.get("type") in {"mcp_tool_call", "tool_call"}:
                nombre = elemento.get("tool") or elemento.get("name")
                if not nombre:
                    return None
                carga_util = {"tool_name": nombre}
                if elemento.get("status") is not None:
                    carga_util["status"] = elemento["status"]
                if elemento.get("type") == "mcp_tool_call":
                    resultado = elemento.get("result")
                    carga_util["server"] = elemento.get("server")
                    argumentos = elemento.get("arguments")
                    if isinstance(argumentos, str):
                        try:
                            argumentos = json.loads(argumentos)
                        except (json.JSONDecodeError, TypeError):
                            argumentos = {}
                    carga_util["project_id"] = argumentos.get("project_id") if isinstance(argumentos, dict) else None
                    carga_util["success"] = (
                        elemento.get("status") == "completed"
                        and elemento.get("error") is None
                        and isinstance(resultado, dict)
                        and not resultado.get("is_error", resultado.get("isError", False))
                    )
                return EventoEjecucionAgente("tool_activity", carga_util)
            if elemento.get("type") == "agent_message":
                return EventoEjecucionAgente("progress", {"message": "Codex terminó de redactar la salida"})
        if tipo_evento == "turn.completed":
            return EventoEjecucionAgente("turn_completed", {"usage": evento.get("usage") or {}})
        if tipo_evento in {"turn.failed", "error"}:
            return EventoEjecucionAgente("runtime_error", {"message": "Codex CLI informó un error"})
        return None

    def finalizar_resultado(self, workspace: Path, result: dict, output_text: str) -> dict:
        ruta = workspace / "codex-final-output.json"
        try:
            estructurado = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            estructurado = None
        result = dict(result)
        result.update(status="SUCCESS", structured_output=estructurado)
        return result

    def permission_denied(self, stderr_text: str) -> bool:
        lowered = stderr_text.lower()
        return "mcp" in lowered and any(palabra in lowered for palabra in ("denied", "disabled", "not allowed"))
