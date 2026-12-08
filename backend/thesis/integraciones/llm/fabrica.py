"""Fábrica para resolver el adaptador LLM activo en el entorno."""

import os
from django.conf import settings
from .base import AdaptadorProveedorLLM, ErrorProveedorLLMNoDisponible
from .desarrollo import AdaptadorProveedorSimuladoDesarrollo

_TEST_ADAPTER_OVERRIDE: AdaptadorProveedorLLM | None = None


def establecer_sobrescritura_adaptador_pruebas(adapter: AdaptadorProveedorLLM | None) -> None:
    """Permite fijar un adaptador en memoria para pruebas automatizadas."""
    global _TEST_ADAPTER_OVERRIDE
    _TEST_ADAPTER_OVERRIDE = adapter


def asegurar_proveedor_llm_disponible(usuario=None) -> None:
    """Valida que exista proveedor servidor o credencial personal sin importar SDKs pesados."""
    if _TEST_ADAPTER_OVERRIDE is not None:
        return
    if usuario is not None:
        from thesis.servicios.credenciales_llm import obtener_config_llm_usuario
        if obtener_config_llm_usuario(usuario) is not None:
            return
    nombre = getattr(settings, "TESISMCP_LLM_PROVIDER", "DISABLED")
    if nombre == "DEVELOPMENT_MOCK":
        if not settings.DEBUG:
            raise ErrorProveedorLLMNoDisponible(
                "DEVELOPMENT_MOCK solo está permitido en modo DEBUG; configure un proveedor real en el servidor"
            )
        return
    if nombre == "GEMINI":
        if not os.environ.get("GEMINI_API_KEY"):
            raise ErrorProveedorLLMNoDisponible(
                "El proveedor Gemini está configurado pero falta la variable de entorno GEMINI_API_KEY en el servidor"
            )
        return
    if nombre == "DISABLED":
        raise ErrorProveedorLLMNoDisponible(
            "No hay API key de IA configurada. Ingresa tu API key personal o habilita un proveedor en el servidor."
        )
    raise ErrorProveedorLLMNoDisponible(f"Proveedor LLM desconocido o no configurado: '{nombre}'")


def obtener_adaptador_llm(
    provider_name: str | None = None,
    *,
    api_key: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> AdaptadorProveedorLLM:
    """Devuelve la instancia del adaptador LLM desacoplado según configuración."""
    if _TEST_ADAPTER_OVERRIDE is not None:
        return _TEST_ADAPTER_OVERRIDE

    nombre = provider_name or getattr(settings, "TESISMCP_LLM_PROVIDER", "DISABLED")

    if nombre == "DEVELOPMENT_MOCK":
        if not settings.DEBUG:
            raise ErrorProveedorLLMNoDisponible(
                "DEVELOPMENT_MOCK solo está permitido en modo DEBUG; configure un proveedor real en el servidor"
            )
        return AdaptadorProveedorSimuladoDesarrollo()

    if nombre == "GEMINI":
        clave_api = (api_key or "").strip() or os.environ.get("GEMINI_API_KEY")
        if not clave_api:
            raise ErrorProveedorLLMNoDisponible(
                "El proveedor Gemini está configurado pero falta GEMINI_API_KEY"
            )
        modelo_efectivo = (
            (model or "").strip()
            or getattr(settings, "TESISMCP_GEMINI_MODEL", None)
            or os.environ.get("TESISMCP_GEMINI_MODEL", "gemini-3.8-flash")
        )
        from .gemini import AdaptadorProveedorGemini
        return AdaptadorProveedorGemini(api_key=clave_api, model=modelo_efectivo)

    if nombre in {"OPENAI", "OPENROUTER", "GROQ", "OPENAI_COMPATIBLE"}:
        from .http_proveedores import AdaptadorProveedorOpenAICompatible
        return AdaptadorProveedorOpenAICompatible(
            api_key=(api_key or "").strip(),
            model=(model or "gpt-4o-mini").strip(),
            base_url=base_url,
            provider=nombre,
        )

    if nombre == "ANTHROPIC":
        from .http_proveedores import AdaptadorProveedorAnthropic
        return AdaptadorProveedorAnthropic(
            api_key=(api_key or "").strip(),
            model=(model or "claude-3-5-haiku-latest").strip(),
            provider=nombre,
        )

    if nombre == "DISABLED":
        raise ErrorProveedorLLMNoDisponible(
            "El servicio de generación IA se encuentra deshabilitado por política del sistema"
        )

    raise ErrorProveedorLLMNoDisponible(f"Proveedor LLM desconocido o no configurado: '{nombre}'")
