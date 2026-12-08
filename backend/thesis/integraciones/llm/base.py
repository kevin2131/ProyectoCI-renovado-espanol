"""Definición agnóstica de la interfaz interna de proveedores LLM."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class ErrorLLM(Exception):
    """Excepción base para fallas en el adaptador de proveedor LLM."""
    code = "PROVIDER_ERROR"

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        if code:
            self.code = code


class ErrorProveedorLLMNoDisponible(ErrorLLM):
    code = "PROVIDER_UNAVAILABLE"


class ErrorTiempoAgotadoProveedorLLM(ErrorLLM):
    code = "PROVIDER_TIMEOUT"


class ErrorLimiteSolicitudesProveedorLLM(ErrorLLM):
    code = "PROVIDER_RATE_LIMITED"


class ErrorSalidaLLMInvalida(ErrorLLM):
    code = "OUTPUT_INVALID"


@dataclass(frozen=True)
class MensajeLLM:
    role: str  # "system", "user", "assistant"
    content: str


@dataclass(frozen=True)
class ResultadoLLM:
    content_json: dict[str, Any]
    raw_text: str
    provider: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ResultadoTextoLLM:
    text: str
    provider: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)


class AdaptadorProveedorLLM(ABC):
    """Interfaz interna obligatoria para cualquier proveedor de IA en TesisMCP."""

    @abstractmethod
    def generar_estructurado(
        self,
        messages: list[MensajeLLM],
        output_schema: dict[str, Any],
        model_config: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> ResultadoLLM:
        """Genera una salida estructurada validada preliminarmente."""
        pass

    @abstractmethod
    def generar_texto(
        self,
        messages: list[MensajeLLM],
        model_config: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> ResultadoTextoLLM:
        """Genera prosa académica libre (Markdown) sin forzar esquema JSON."""
        pass
