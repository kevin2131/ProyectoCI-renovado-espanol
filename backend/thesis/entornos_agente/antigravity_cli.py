"""Adaptador del protocolo headless de Antigravity CLI."""

import json
import shutil
from pathlib import Path
from typing import Any

from .base import EventoEjecucionAgente


class AdaptadorCliAntigravity:
    runtime_code = "ANTIGRAVITY_CLI"

    def resolve_executable(self, configured_path: str = "") -> str:
        if configured_path and Path(configured_path).is_file():
            return configured_path
        discovered = shutil.which("agy")
        if discovered:
            return discovered
        fallback = Path.home() / ".local" / "bin" / "agy"
        return str(fallback) if fallback.is_file() else ""

    def construir_comando(
        self, executable: str, schema_path: Path, *, model: str = "", effort: str = "medium",
        mcp_config_path: Path | None = None,
    ) -> list[str]:
        args = [
            executable, "--input-format", "stream-json", "--output-format", "stream-json",
            "--json-schema", str(schema_path), "--print-timeout", "15m", "--effort", effort,
        ]
        if model:
            args.extend(["--model", model])
        return args

    def construir_entrada(self, prompt: str) -> str:
        return json.dumps({"event": "user", "message": {"content": prompt}}, ensure_ascii=False) + "\n"

    def environment_overrides(self, mcp_config_path: Path) -> dict[str, str]:
        return {}

    def finalizar_resultado(self, workspace: Path, result: dict, output_text: str) -> dict:
        return result

    def configure_mcp(self, workspace: Path, server_overrides: dict) -> Path:
        agents_dir = workspace / ".agents"
        agents_dir.mkdir(mode=0o700, exist_ok=True)
        ruta_configuracion = agents_dir / "mcp_config.json"
        ruta_configuracion.write_text(json.dumps({"mcpServers": server_overrides}), encoding="utf-8")
        ruta_configuracion.chmod(0o600)
        return ruta_configuracion

    def analizar_evento(self, raw_line: str) -> EventoEjecucionAgente | None:
        try:
            evento: dict[str, Any] = json.loads(raw_line)
        except (json.JSONDecodeError, TypeError):
            return None
        if evento.get("event") == "step_update":
            paso = evento.get("step_update") or {}
            nombre_herramienta = paso.get("tool_name") or (paso.get("tool_info") or {}).get("name")
            if isinstance(nombre_herramienta, str):
                return EventoEjecucionAgente("tool_activity", {"tool_name": nombre_herramienta})
            return EventoEjecucionAgente("progress", {"message": "El agente está procesando la tarea"})
        if evento.get("event") == "result":
            resultado = evento.get("result") or {}
            return EventoEjecucionAgente("result", {
                "status": resultado.get("status"),
                "structured_output": resultado.get("structured_output"),
                "conversation_id": resultado.get("conversation_id"),
                "usage": resultado.get("usage") or {},
            })
        return None

    def permission_denied(self, stderr_text: str) -> bool:
        return "soft-denied" in stderr_text.lower()
