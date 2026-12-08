"""Integración agnóstica de modelos de lenguaje para TesisMCP."""

from .base import (
    ErrorLLM,
    MensajeLLM,
    ErrorSalidaLLMInvalida,
    AdaptadorProveedorLLM,
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorTiempoAgotadoProveedorLLM,
    ErrorProveedorLLMNoDisponible,
    ResultadoLLM,
    ResultadoTextoLLM,
)
from .desarrollo import AdaptadorProveedorSimuladoDesarrollo
from .fabrica import (
    asegurar_proveedor_llm_disponible,
    obtener_adaptador_llm,
    establecer_sobrescritura_adaptador_pruebas,
)


def __getattr__(nombre):
    # La API web puede crear trabajos IA sin cargar el SDK del proveedor;
    # Gemini solo se necesita al ejecutar el trabajador configurado para ello.
    if nombre == "AdaptadorProveedorGemini":
        from .gemini import AdaptadorProveedorGemini
        return AdaptadorProveedorGemini
    raise AttributeError(f"module {__name__!r} has no attribute {nombre!r}")

__all__ = [
    "ErrorLLM",
    "MensajeLLM",
    "ResultadoLLM",
    "ResultadoTextoLLM",
    "AdaptadorProveedorLLM",
    "ErrorProveedorLLMNoDisponible",
    "ErrorTiempoAgotadoProveedorLLM",
    "ErrorLimiteSolicitudesProveedorLLM",
    "ErrorSalidaLLMInvalida",
    "AdaptadorProveedorSimuladoDesarrollo",
    "AdaptadorProveedorGemini",
    "asegurar_proveedor_llm_disponible",
    "obtener_adaptador_llm",
    "establecer_sobrescritura_adaptador_pruebas",
]
