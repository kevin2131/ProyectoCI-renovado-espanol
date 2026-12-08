"""Adaptador oficial de Google Gemini usando el SDK google-genai."""

import json
import logging
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from .base import (
    MensajeLLM,
    ErrorSalidaLLMInvalida,
    AdaptadorProveedorLLM,
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorTiempoAgotadoProveedorLLM,
    ErrorProveedorLLMNoDisponible,
    ResultadoLLM,
    ResultadoTextoLLM,
)

logger = logging.getLogger(__name__)


class AdaptadorProveedorGemini(AdaptadorProveedorLLM):
    """Adaptador de proveedor LLM para Google Gemini utilizando google-genai."""

    def __init__(self, api_key: str, model: str = "gemini-3.8-flash"):
        if not api_key or not api_key.strip():
            raise ErrorProveedorLLMNoDisponible(
                "Falta la clave API de Gemini en el servidor; no se puede inicializar el proveedor"
            )
        if not model or not model.strip():
            raise ErrorProveedorLLMNoDisponible(
                "Falta TESISMCP_GEMINI_MODEL en la configuración del servidor"
            )
        self._api_clave = api_key.strip()
        self.model = model.strip()

    def _invocar_gemini(
        self,
        messages: list[MensajeLLM],
        *,
        max_output_tokens: int,
        output_schema: dict[str, Any] | None,
        model_config: dict[str, Any] | None,
        timeout: float,
    ) -> tuple[str, str, dict[str, Any]]:
        if model_config and "model" in model_config:
            raise ErrorProveedorLLMNoDisponible(
                "Gemini no acepta selección de modelo en model_config; configure TESISMCP_GEMINI_MODEL en el servidor"
            )
        effective_model = self.model

        system_parts: list[str] = []
        contents: list[types.Content] = []

        for msg in messages:
            if msg.role == "system":
                system_parts.append(msg.content)
            elif msg.role in {"user", "human"}:
                contents.append(
                    types.Content(
                        role="user",
                        parts=[types.Part.from_text(text=msg.content)],
                    )
                )
            elif msg.role in {"assistant", "model"}:
                contents.append(
                    types.Content(
                        role="model",
                        parts=[types.Part.from_text(text=msg.content)],
                    )
                )
            else:
                raise ErrorSalidaLLMInvalida(
                    f"Rol de mensaje no compatible con Gemini: {msg.role!r}"
                )

        system_instruction = "\n\n".join(system_parts) if system_parts else None

        config_kwargs: dict[str, Any] = {
            "system_instruction": system_instruction,
            "max_output_tokens": max_output_tokens,
        }
        if output_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = output_schema
        configuracion = types.GenerateContentConfig(**config_kwargs)

        timeout_ms = int(max(timeout, 1.0) * 1000)

        try:
            client = genai.Client(
                api_key=self._api_clave,
                http_options=types.HttpOptions(timeout=timeout_ms),
            )
            respuesta = client.models.generate_content(
                model=effective_model,
                contents=contents,
                config=configuracion,
            )
        except (httpx.TimeoutException, TimeoutError) as exc:
            raise ErrorTiempoAgotadoProveedorLLM(
                f"Tiempo de espera agotado al consultar Gemini ({timeout}s)"
            ) from exc
        except errors.ClientError as exc:
            codigo = getattr(exc, "code", None)
            msg_str = str(exc).upper()
            if codigo == 429 or "RESOURCE_EXHAUSTED" in msg_str:
                raise ErrorLimiteSolicitudesProveedorLLM("Límite de tasa de Gemini alcanzado (HTTP 429)") from exc
            if codigo in {401, 403}:
                raise ErrorProveedorLLMNoDisponible(
                    "Credenciales o permisos de Gemini inválidos en el servidor (HTTP 401/403)"
                ) from exc
            if codigo == 400:
                raise ErrorSalidaLLMInvalida(
                    "La solicitud o esquema estructurado fue rechazado por Gemini (HTTP 400)"
                ) from exc
            if codigo in {408, 504}:
                raise ErrorTiempoAgotadoProveedorLLM(
                    f"Tiempo de espera agotado en la API de Gemini (HTTP {codigo})"
                ) from exc
            raise ErrorProveedorLLMNoDisponible(f"Error de cliente en Gemini (HTTP {codigo})") from exc
        except errors.ServerError as exc:
            codigo = getattr(exc, "code", 500)
            if codigo in {408, 504}:
                raise ErrorTiempoAgotadoProveedorLLM(
                    f"Tiempo de espera agotado en servidor de Gemini (HTTP {codigo})"
                ) from exc
            raise ErrorProveedorLLMNoDisponible(
                f"El servicio de Gemini no está disponible temporalmente (HTTP {codigo})"
            ) from exc
        except errors.APIError as exc:
            codigo = getattr(exc, "code", None)
            if codigo in {408, 504}:
                raise ErrorTiempoAgotadoProveedorLLM(f"Tiempo de espera agotado en API Gemini (HTTP {codigo})") from exc
            raise ErrorProveedorLLMNoDisponible(f"Falla de API en Gemini (HTTP {codigo})") from exc
        except Exception as exc:
            logger.error(
                "Falla inesperada de transporte al consultar Gemini (tipo=%s)",
                type(exc).__name__,
            )
            raise ErrorProveedorLLMNoDisponible("Falla de transporte inesperada al consultar Gemini") from exc

        texto_original = getattr(respuesta, "text", None) or ""
        usage: dict[str, Any] = {}
        if hasattr(respuesta, "usage_metadata") and respuesta.usage_metadata:
            meta = respuesta.usage_metadata
            if getattr(meta, "prompt_token_count", None) is not None:
                usage["prompt_token_count"] = meta.prompt_token_count
            if getattr(meta, "candidates_token_count", None) is not None:
                usage["candidates_token_count"] = meta.candidates_token_count
            if getattr(meta, "total_token_count", None) is not None:
                usage["total_token_count"] = meta.total_token_count

        return texto_original, effective_model, usage

    def generar_estructurado(
        self,
        messages: list[MensajeLLM],
        output_schema: dict[str, Any],
        model_config: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> ResultadoLLM:
        """Invoca a Gemini solicitando salida estructurada mediante JSON Schema."""
        max_tokens = int((model_config or {}).get("max_tokens", 8192))
        texto_original, effective_model, usage = self._invocar_gemini(
            messages,
            max_output_tokens=max_tokens,
            output_schema=output_schema,
            model_config=model_config,
            timeout=timeout,
        )
        if not texto_original.strip():
            raise ErrorSalidaLLMInvalida("Gemini devolvió una respuesta vacía sin texto JSON")

        try:
            json_analizado = json.loads(texto_original)
        except json.JSONDecodeError as exc:
            raise ErrorSalidaLLMInvalida(
                f"La respuesta de Gemini no es un JSON válido: {exc}"
            ) from exc

        if not isinstance(json_analizado, dict):
            raise ErrorSalidaLLMInvalida(
                f"La respuesta de Gemini debe ser un objeto JSON (dict), se recibió {type(json_analizado).__name__}"
            )

        return ResultadoLLM(
            content_json=json_analizado,
            raw_text=texto_original,
            provider="GEMINI",
            model=effective_model,
            usage=usage,
        )

    def generar_texto(
        self,
        messages: list[MensajeLLM],
        model_config: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> ResultadoTextoLLM:
        """Invoca a Gemini solicitando prosa académica Markdown sin esquema JSON."""
        max_tokens = int((model_config or {}).get("max_tokens", 4096))
        texto_original, effective_model, usage = self._invocar_gemini(
            messages,
            max_output_tokens=max_tokens,
            output_schema=None,
            model_config=model_config,
            timeout=timeout,
        )
        texto_limpio = texto_original.strip()
        if not texto_limpio:
            raise ErrorSalidaLLMInvalida("Gemini devolvió una respuesta de texto vacía")
        return ResultadoTextoLLM(
            text=texto_limpio,
            provider="GEMINI",
            model=effective_model,
            usage=usage,
        )
