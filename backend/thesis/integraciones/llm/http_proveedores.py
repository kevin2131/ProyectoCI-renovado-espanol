"""Adaptadores HTTP ligeros para proveedores OpenAI-compatible y Anthropic."""

import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

import httpx

from .base import (
    AdaptadorProveedorLLM,
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorProveedorLLMNoDisponible,
    ErrorSalidaLLMInvalida,
    ErrorTiempoAgotadoProveedorLLM,
    MensajeLLM,
    ResultadoLLM,
    ResultadoTextoLLM,
)

BASE_URLS_POR_DEFECTO = {
    "OPENAI": "https://api.openai.com/v1",
    "OPENROUTER": "https://openrouter.ai/api/v1",
    "GROQ": "https://api.groq.com/openai/v1",
}


_RE_CRED_SENSIBLE = re.compile(
    r"(?:Bearer\s+[A-Za-z0-9._-]+|sk-[A-Za-z0-9_-]{8,})",
    flags=re.IGNORECASE,
)


def _sanitizar_fragmento_error(texto: str) -> str:
    limpio = _RE_CRED_SENSIBLE.sub("[REDACTED]", " ".join((texto or "").split()))
    return limpio.strip()


def _extraer_detalle_error_http(resp: Any) -> str:
    """Extrae un resumen acotado y libre de secretos de respuestas HTTP 429/4xx."""
    partes: list[str] = []
    msg = ""
    try:
        cuerpo = resp.json()
    except Exception:
        cuerpo = None

    if isinstance(cuerpo, dict):
        err = cuerpo.get("error")
        if isinstance(err, dict):
            raw_msg = err.get("message")
            if isinstance(raw_msg, str) and raw_msg.strip():
                msg = _sanitizar_fragmento_error(raw_msg)
                partes.append(msg)
            meta = err.get("metadata")
            if isinstance(meta, dict):
                prov = meta.get("provider_name")
                if isinstance(prov, str) and prov.strip():
                    partes.append(f"proveedor_upstream={_sanitizar_fragmento_error(prov)}")
                raw_meta = meta.get("raw")
                if isinstance(raw_meta, str) and raw_meta.strip():
                    meta_limpio = _sanitizar_fragmento_error(raw_meta)[:120]
                    if meta_limpio and meta_limpio not in msg:
                        partes.append(f"detalle_upstream={meta_limpio}")
        elif isinstance(err, str) and err.strip():
            msg = _sanitizar_fragmento_error(err)
            partes.append(msg)

    headers = getattr(resp, "headers", None)
    if isinstance(headers, Mapping):
        headers_lower = {
            str(k).lower(): v
            for k, v in headers.items()
            if isinstance(k, str) and isinstance(v, (str, int, float))
        }
        remaining = headers_lower.get("x-ratelimit-remaining")
        limit = headers_lower.get("x-ratelimit-limit")
        if remaining is not None or limit is not None:
            partes.append(f"rate_limit={remaining if remaining is not None else '?'}/{limit if limit is not None else '?'}")
        if headers_lower.get("retry-after") is not None:
            partes.append(f"retry_after={_sanitizar_fragmento_error(str(headers_lower['retry-after']))}")
        if headers_lower.get("x-ratelimit-reset") is not None:
            partes.append(f"reset={_sanitizar_fragmento_error(str(headers_lower['x-ratelimit-reset']))}")

    resumen = " | ".join(p for p in partes if p)
    if len(resumen) > 240:
        return resumen[:237].rstrip() + "..."
    return resumen


def validar_base_url_llm(raw: str | None) -> str:
    limpia = (raw or "").strip().rstrip("/")
    if not limpia:
        return ""
    parsed = urlparse(limpia)
    es_local = parsed.hostname in {"localhost", "127.0.0.1"}
    if parsed.scheme != "https" and not (parsed.scheme == "http" and es_local):
        raise ValueError("La URL base debe usar HTTPS (o HTTP solo en localhost).")
    if not parsed.netloc:
        raise ValueError("La URL base no es válida.")
    return limpia


def _limpiar_texto_libre(texto: str) -> str:
    """Elimina bloques de pensamiento (<think>) y envoltorios Markdown externos."""
    limpio = re.sub(r"<think>[\s\S]*?</think>", "", texto or "", flags=re.IGNORECASE)
    limpio = re.sub(r"</?think>", "", limpio, flags=re.IGNORECASE).strip()
    m_bloque = re.fullmatch(r"```(?:markdown|md|text)?\s*\n([\s\S]*?)\n```", limpio, flags=re.IGNORECASE)
    if m_bloque:
        limpio = m_bloque.group(1).strip()
    return limpio


def _extraer_json_objeto(texto: str) -> dict[str, Any]:
    limpio = re.sub(r"<think>[\s\S]*?</think>", "", texto or "", flags=re.IGNORECASE).strip()
    if "```" in limpio:
        m_bloque = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", limpio, flags=re.IGNORECASE)
        if m_bloque:
            limpio = m_bloque.group(1).strip()
    try:
        datos = json.loads(limpio)
    except json.JSONDecodeError:
        inicio = limpio.find("{")
        fin = limpio.rfind("}")
        if inicio == -1 or fin <= inicio:
            raise ErrorSalidaLLMInvalida("El proveedor de IA no devolvió un JSON válido.")
        try:
            datos = json.loads(limpio[inicio:fin + 1])
        except json.JSONDecodeError as exc:
            raise ErrorSalidaLLMInvalida("El proveedor de IA no devolvió un JSON válido.") from exc
    if not isinstance(datos, dict):
        raise ErrorSalidaLLMInvalida("La respuesta JSON del proveedor debe ser un objeto.")
    return datos


def _instruccion_esquema(output_schema: dict[str, Any]) -> str:
    return (
        "\n\nResponde ÚNICAMENTE con un objeto JSON válido que cumpla este esquema JSON:\n"
        f"{json.dumps(output_schema, ensure_ascii=False)}"
    )


class AdaptadorProveedorOpenAICompatible(AdaptadorProveedorLLM):
    """Adaptador para OpenAI, OpenRouter, Groq y cualquier endpoint compatible con /chat/completions."""

    def __init__(self, api_key: str, model: str, base_url: str | None = None, provider: str = "OPENAI"):
        if not api_key or not api_key.strip():
            raise ErrorProveedorLLMNoDisponible("Falta la clave API para el proveedor OpenAI-compatible.")
        if not model or not model.strip():
            raise ErrorProveedorLLMNoDisponible("Falta el identificador del modelo.")
        url_efectiva = validar_base_url_llm(base_url) or BASE_URLS_POR_DEFECTO.get(provider, "")
        if not url_efectiva:
            raise ErrorProveedorLLMNoDisponible("Falta la URL base del proveedor compatible con OpenAI.")
        self._api_key = api_key.strip()
        self.model = model.strip()
        self.base_url = url_efectiva
        self.provider = provider

    def _construir_mensajes_payload(
        self,
        messages: list[MensajeLLM],
        sufijo_system: str = "",
    ) -> list[dict[str, str]]:
        mensajes_payload: list[dict[str, str]] = []
        tiene_system = False
        for msg in messages:
            if msg.role == "system":
                tiene_system = True
                mensajes_payload.append({"role": "system", "content": f"{msg.content}{sufijo_system}"})
            elif msg.role in {"user", "human"}:
                mensajes_payload.append({"role": "user", "content": msg.content})
            elif msg.role in {"assistant", "model"}:
                mensajes_payload.append({"role": "assistant", "content": msg.content})
        if not tiene_system and sufijo_system.strip():
            mensajes_payload.insert(0, {"role": "system", "content": sufijo_system.strip()})
        return mensajes_payload

    def _invocar_chat_completions(self, cuerpo: dict[str, Any], timeout: float) -> tuple[str, dict[str, Any]]:
        import time

        cabeceras = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        esperas_429 = (2.0, 4.0)
        resp = None
        for intento in range(len(esperas_429) + 1):
            try:
                resp = httpx.post(
                    f"{self.base_url}/chat/completions",
                    headers=cabeceras,
                    json=cuerpo,
                    timeout=timeout,
                )
                if resp.status_code == 400 and ("response_format" in cuerpo or "reasoning" in cuerpo):
                    cuerpo_reintento = {
                        k: v for k, v in cuerpo.items() if k not in {"response_format", "reasoning"}
                    }
                    resp = httpx.post(
                        f"{self.base_url}/chat/completions",
                        headers=cabeceras,
                        json=cuerpo_reintento,
                        timeout=timeout,
                    )
            except httpx.TimeoutException as exc:
                raise ErrorTiempoAgotadoProveedorLLM(f"Tiempo agotado al consultar {self.provider} ({timeout}s)") from exc
            except httpx.HTTPError as exc:
                raise ErrorProveedorLLMNoDisponible(f"No se pudo conectar con {self.provider}.") from exc

            if resp.status_code == 429 and intento < len(esperas_429):
                retry_after_raw = resp.headers.get("Retry-After")
                espera = esperas_429[intento]
                if retry_after_raw:
                    try:
                        espera = max(1.0, min(float(retry_after_raw), 6.0))
                    except ValueError:
                        pass
                time.sleep(espera)
                continue
            break

        if resp.status_code == 429:
            detalle = _extraer_detalle_error_http(resp)
            sufijo = f" Detalle: {detalle}" if detalle else ""
            raise ErrorLimiteSolicitudesProveedorLLM(f"{self.provider} limitó temporalmente las solicitudes (HTTP 429).{sufijo}")
        if resp.status_code in {401, 403}:
            raise ErrorProveedorLLMNoDisponible(f"API key rechazada por {self.provider} (HTTP {resp.status_code}).")
        if resp.status_code >= 400:
            detalle = _extraer_detalle_error_http(resp)
            sufijo = f" Detalle: {detalle}" if detalle else ""
            raise ErrorProveedorLLMNoDisponible(f"{self.provider} devolvió error HTTP {resp.status_code}.{sufijo}")

        try:
            data = resp.json()
            contenido = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ErrorSalidaLLMInvalida(f"Respuesta inesperada de {self.provider}.") from exc
        if not isinstance(contenido, str):
            raise ErrorSalidaLLMInvalida(f"Respuesta inesperada de {self.provider}.")
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return contenido, usage

    def _construir_cuerpo_chat(
        self,
        mensajes_payload: list[dict[str, str]],
        model_config: dict[str, Any] | None,
        *,
        max_tokens_defecto: int,
        json_object: bool,
    ) -> dict[str, Any]:
        cfg = model_config or {}
        cuerpo: dict[str, Any] = {
            "model": self.model,
            "messages": mensajes_payload,
            "max_tokens": int(cfg.get("max_tokens", max_tokens_defecto)),
        }
        if json_object:
            cuerpo["response_format"] = {"type": "json_object"}
        if "temperature" in cfg:
            cuerpo["temperature"] = cfg["temperature"]
        if self.provider == "OPENROUTER" and cfg.get("reasoning_effort"):
            cuerpo["reasoning"] = {"effort": str(cfg["reasoning_effort"])}
        return cuerpo

    def generar_estructurado(
        self,
        messages: list[MensajeLLM],
        output_schema: dict[str, Any],
        model_config: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> ResultadoLLM:
        mensajes_payload = self._construir_mensajes_payload(messages, _instruccion_esquema(output_schema))
        cuerpo = self._construir_cuerpo_chat(
            mensajes_payload, model_config, max_tokens_defecto=8192, json_object=True,
        )
        contenido, usage = self._invocar_chat_completions(cuerpo, timeout)
        return ResultadoLLM(
            content_json=_extraer_json_objeto(contenido),
            raw_text=contenido,
            provider=self.provider,
            model=self.model,
            usage=usage,
        )

    def generar_texto(
        self,
        messages: list[MensajeLLM],
        model_config: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> ResultadoTextoLLM:
        mensajes_payload = self._construir_mensajes_payload(messages)
        cuerpo = self._construir_cuerpo_chat(
            mensajes_payload, model_config, max_tokens_defecto=4096, json_object=False,
        )
        contenido, usage = self._invocar_chat_completions(cuerpo, timeout)
        texto_limpio = _limpiar_texto_libre(contenido)
        if not texto_limpio:
            raise ErrorSalidaLLMInvalida("El proveedor de IA devolvió texto vacío.")
        return ResultadoTextoLLM(
            text=texto_limpio,
            provider=self.provider,
            model=self.model,
            usage=usage,
        )


class AdaptadorProveedorAnthropic(AdaptadorProveedorLLM):
    """Adaptador HTTP para Anthropic Claude (/v1/messages)."""

    def __init__(self, api_key: str, model: str, provider: str = "ANTHROPIC"):
        if not api_key or not api_key.strip():
            raise ErrorProveedorLLMNoDisponible("Falta la clave API de Anthropic.")
        if not model or not model.strip():
            raise ErrorProveedorLLMNoDisponible("Falta el modelo de Anthropic.")
        self._api_key = api_key.strip()
        self.model = model.strip()
        self.provider = provider

    def _invocar_anthropic(
        self,
        messages: list[MensajeLLM],
        *,
        sufijo_system: str,
        max_tokens: int,
        timeout: float,
    ) -> tuple[str, dict[str, Any]]:
        system_parts: list[str] = []
        conversacion: list[dict[str, str]] = []
        for msg in messages:
            if msg.role == "system":
                system_parts.append(msg.content)
            elif msg.role in {"user", "human"}:
                conversacion.append({"role": "user", "content": msg.content})
            elif msg.role in {"assistant", "model"}:
                conversacion.append({"role": "assistant", "content": msg.content})
        system_prompt = ("\n\n".join(system_parts) + sufijo_system).strip()

        try:
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self._api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "system": system_prompt,
                    "messages": conversacion,
                },
                timeout=timeout,
            )
        except httpx.TimeoutException as exc:
            raise ErrorTiempoAgotadoProveedorLLM(f"Tiempo agotado al consultar Anthropic ({timeout}s)") from exc
        except httpx.HTTPError as exc:
            raise ErrorProveedorLLMNoDisponible("No se pudo conectar con Anthropic.") from exc

        if resp.status_code == 429:
            detalle = _extraer_detalle_error_http(resp)
            sufijo = f" Detalle: {detalle}" if detalle else ""
            raise ErrorLimiteSolicitudesProveedorLLM(f"Anthropic limitó temporalmente las solicitudes (HTTP 429).{sufijo}")
        if resp.status_code in {401, 403}:
            raise ErrorProveedorLLMNoDisponible(f"API key rechazada por Anthropic (HTTP {resp.status_code}).")
        if resp.status_code >= 400:
            detalle = _extraer_detalle_error_http(resp)
            sufijo = f" Detalle: {detalle}" if detalle else ""
            raise ErrorProveedorLLMNoDisponible(f"Anthropic devolvió error HTTP {resp.status_code}.{sufijo}")

        try:
            data = resp.json()
            bloques = data["content"]
            texto = "".join(b.get("text", "") for b in bloques if isinstance(b, dict) and b.get("type") == "text")
        except (ValueError, KeyError, TypeError) as exc:
            raise ErrorSalidaLLMInvalida("Respuesta inesperada de Anthropic.") from exc
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return texto, usage

    def generar_estructurado(
        self,
        messages: list[MensajeLLM],
        output_schema: dict[str, Any],
        model_config: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> ResultadoLLM:
        max_tokens = int((model_config or {}).get("max_tokens", 8192))
        texto, usage = self._invocar_anthropic(
            messages,
            sufijo_system=_instruccion_esquema(output_schema),
            max_tokens=max_tokens,
            timeout=timeout,
        )
        return ResultadoLLM(
            content_json=_extraer_json_objeto(texto),
            raw_text=texto,
            provider=self.provider,
            model=self.model,
            usage=usage,
        )

    def generar_texto(
        self,
        messages: list[MensajeLLM],
        model_config: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> ResultadoTextoLLM:
        max_tokens = int((model_config or {}).get("max_tokens", 4096))
        texto, usage = self._invocar_anthropic(
            messages,
            sufijo_system="",
            max_tokens=max_tokens,
            timeout=timeout,
        )
        texto_limpio = _limpiar_texto_libre(texto)
        if not texto_limpio:
            raise ErrorSalidaLLMInvalida("Anthropic devolvió texto vacío.")
        return ResultadoTextoLLM(
            text=texto_limpio,
            provider=self.provider,
            model=self.model,
            usage=usage,
        )
