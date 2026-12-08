"""Contrato mínimo que cada runtime BYOA implementa."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class EventoEjecucionAgente:
    """Evento normalizado emitido durante la ejecución de un runtime."""

    kind: str
    payload: dict[str, Any] | None = None


class AdaptadorEntornoAgente(Protocol):
    runtime_code: str

    def resolve_executable(self, configured_path: str = "") -> str: ...

    def construir_comando(
        self, executable: str, schema_path: Path, *, model: str = "", effort: str = "medium",
        mcp_config_path: Path | None = None,
    ) -> list[str]: ...

    def configure_mcp(self, workspace: Path, server_overrides: dict) -> Path: ...

    def analizar_evento(self, raw_line: str) -> EventoEjecucionAgente | None: ...

    def construir_entrada(self, prompt: str) -> str: ...

    def environment_overrides(self, mcp_config_path: Path) -> dict[str, str]: ...

    def finalizar_resultado(self, workspace: Path, result: dict, output_text: str) -> dict: ...

    def permission_denied(self, stderr_text: str) -> bool: ...
