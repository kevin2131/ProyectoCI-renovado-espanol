"""Gestión y cifrado de credenciales LLM personales por usuario."""

import base64
import hashlib
import json
import urllib.error
import urllib.request

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

from thesis.integraciones.llm.http_proveedores import validar_base_url_llm
from thesis.models import CredencialLLMUsuario
from thesis.servicios.errores import ErrorDominio

PROVEEDORES_LLM = {
    "GEMINI": {
        "label": "Google Gemini",
        "default_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash", "gemini-3.8-flash"],
        "requires_base_url": False,
    },
    "OPENAI": {
        "label": "OpenAI (ChatGPT)",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"],
        "requires_base_url": False,
    },
    "ANTHROPIC": {
        "label": "Anthropic (Claude)",
        "default_model": "claude-3-5-haiku-latest",
        "models": ["claude-3-5-haiku-latest", "claude-3-5-sonnet-latest", "claude-sonnet-4-0"],
        "requires_base_url": False,
    },
    "OPENROUTER": {
        "label": "OpenRouter",
        "default_model": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "models": [
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "openrouter/free",
            "nvidia/nemotron-3.5-lightning:free",
            "inclusionai/ling-3.2-flash:free",
            "openai/gpt-4o-mini",
            "anthropic/claude-3.5-sonnet",
            "google/gemini-2.5-flash",
        ],
        "requires_base_url": False,
    },
    "GROQ": {
        "label": "Groq",
        "default_model": "llama-3.3-70b-versatile",
        "models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
        "requires_base_url": False,
    },
    "OPENAI_COMPATIBLE": {
        "label": "Otra API compatible con OpenAI",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "deepseek-chat", "llama3.1"],
        "requires_base_url": True,
    },
}

MODELOS_GEMINI_PERMITIDOS = tuple(PROVEEDORES_LLM["GEMINI"]["models"])


def _obtener_fernet() -> Fernet:
    clave_derivada = hashlib.sha256(f"tesismcp-user-llm:{settings.SECRET_KEY}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(clave_derivada))


def _enmascarar_clave(clave: str) -> str:
    limpia = clave.strip()
    if len(limpia) <= 8:
        return "••••••••"
    return f"{limpia[:4]}••••{limpia[-4:]}"


def _deserializar_secreto(texto_descifrado: str) -> tuple[str, str]:
    try:
        datos = json.loads(texto_descifrado)
        if isinstance(datos, dict) and isinstance(datos.get("api_key"), str):
            return datos["api_key"], str(datos.get("base_url") or "")
    except (json.JSONDecodeError, TypeError):
        pass
    return texto_descifrado, ""


def obtener_estado_credencial_llm(usuario) -> dict:
    """Devuelve solo metadatos seguros de la clave guardada, nunca la clave descifrada."""
    cred = CredencialLLMUsuario.objects.filter(user=usuario).first()
    if cred is None:
        return {
            "configured": False,
            "provider": "GEMINI",
            "model": PROVEEDORES_LLM["GEMINI"]["default_model"],
            "base_url": "",
            "key_hint": None,
            "updated_at": None,
            "available_models": list(MODELOS_GEMINI_PERMITIDOS),
            "available_providers": [
                {"id": k, **v} for k, v in PROVEEDORES_LLM.items()
            ],
        }
    base_url = ""
    descifrable = True
    try:
        _, base_url = _deserializar_secreto(
            _obtener_fernet().decrypt(cred.encrypted_api_key.encode("utf-8")).decode("utf-8")
        )
    except InvalidToken:
        base_url = ""
        descifrable = False
    info_prov = PROVEEDORES_LLM.get(cred.provider, PROVEEDORES_LLM["GEMINI"])
    return {
        "configured": descifrable,
        "provider": cred.provider,
        "model": cred.model,
        "base_url": base_url,
        "key_hint": cred.key_hint if descifrable else None,
        "updated_at": cred.updated_at.isoformat() if descifrable else None,
        "available_models": list(info_prov["models"]),
        "available_providers": [
            {"id": k, **v} for k, v in PROVEEDORES_LLM.items()
        ],
    }


def guardar_credencial_llm(
    usuario,
    *,
    provider: str,
    model: str,
    api_key: str = "",
    base_url: str = "",
) -> dict:
    """Valida, cifra con Fernet y guarda la API key personal del usuario (o actualiza modelo si ya existe)."""
    prov = (provider or "GEMINI").strip().upper()
    if prov not in PROVEEDORES_LLM:
        raise ErrorDominio("VALIDATION_ERROR", "Proveedor de IA no admitido.")
    info_prov = PROVEEDORES_LLM[prov]
    modelo_limpio = (model or info_prov["default_model"]).strip()
    if not modelo_limpio or len(modelo_limpio) > 80:
        raise ErrorDominio("VALIDATION_ERROR", "El modelo debe tener entre 1 y 80 caracteres.")
    clave_limpia = (api_key or "").strip()
    cred_existente = CredencialLLMUsuario.objects.filter(user=usuario).first()

    if not clave_limpia:
        if cred_existente is None or cred_existente.provider != prov:
            raise ErrorDominio("VALIDATION_ERROR", "Debes ingresar una API key válida.")
        config_actual = obtener_config_llm_usuario(usuario)
        if config_actual is None:
            raise ErrorDominio("VALIDATION_ERROR", "La credencial guardada no pudo leerse; vuelve a ingresar tu API key.")
        _, _, clave_limpia, base_url_actual = config_actual
        if not base_url:
            base_url = base_url_actual

    if len(clave_limpia) < 12 or len(clave_limpia) > 300:
        raise ErrorDominio("VALIDATION_ERROR", "La API key ingresada no tiene una longitud válida.")
    try:
        base_url_limpia = validar_base_url_llm(base_url)
    except ValueError as exc:
        raise ErrorDominio("VALIDATION_ERROR", str(exc)) from exc
    if info_prov["requires_base_url"] and not base_url_limpia:
        raise ErrorDominio("VALIDATION_ERROR", "Debes indicar la URL base HTTPS para el proveedor compatible con OpenAI.")

    secreto = json.dumps({"api_key": clave_limpia, "base_url": base_url_limpia}) if base_url_limpia else clave_limpia
    cifrada = _obtener_fernet().encrypt(secreto.encode("utf-8")).decode("utf-8")
    hint = _enmascarar_clave(clave_limpia)
    CredencialLLMUsuario.objects.update_or_create(
        user=usuario,
        defaults={
            "provider": prov,
            "model": modelo_limpio,
            "encrypted_api_key": cifrada,
            "key_hint": hint,
        },
    )
    return obtener_estado_credencial_llm(usuario)


def eliminar_credencial_llm(usuario) -> dict:
    CredencialLLMUsuario.objects.filter(user=usuario).delete()
    return obtener_estado_credencial_llm(usuario)


def obtener_config_llm_usuario(usuario) -> tuple[str, str, str, str] | None:
    """Uso exclusivo interno del worker: devuelve (provider, model, api_key, base_url) o None."""
    if usuario is None:
        return None
    cred = CredencialLLMUsuario.objects.filter(user=usuario).first()
    if cred is None:
        return None
    try:
        descifrado = _obtener_fernet().decrypt(cred.encrypted_api_key.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None
    clave, base_url = _deserializar_secreto(descifrado)
    return cred.provider, cred.model, clave, base_url


def listar_modelos_reales_llm(
    usuario,
    *,
    provider: str,
    api_key: str = "",
    base_url: str = "",
) -> dict:
    """Consulta en vivo los modelos disponibles en el proveedor para la clave dada o guardada."""
    prov = (provider or "GEMINI").strip().upper()
    if prov not in PROVEEDORES_LLM:
        raise ErrorDominio("VALIDATION_ERROR", "Proveedor de IA no admitido.")
    info_prov = PROVEEDORES_LLM[prov]

    clave_limpia = (api_key or "").strip()
    base_url_limpia = (base_url or "").strip()
    if not clave_limpia:
        config_actual = obtener_config_llm_usuario(usuario)
        if config_actual is None or config_actual[0] != prov:
            raise ErrorDominio("VALIDATION_ERROR", "Ingresa una API key o selecciona tu proveedor activo para consultar sus modelos.")
        _, _, clave_limpia, base_url_guardada = config_actual
        if not base_url_limpia:
            base_url_limpia = base_url_guardada

    if len(clave_limpia) < 12 or len(clave_limpia) > 300:
        raise ErrorDominio("VALIDATION_ERROR", "La API key no tiene una longitud válida.")

    try:
        base_url_limpia = validar_base_url_llm(base_url_limpia)
    except ValueError as exc:
        raise ErrorDominio("VALIDATION_ERROR", str(exc)) from exc

    headers = {"User-Agent": "TesisMCP/1.0", "Accept": "application/json"}
    if prov == "GEMINI":
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={clave_limpia}"
    elif prov == "OPENAI":
        url = "https://api.openai.com/v1/models"
        headers["Authorization"] = f"Bearer {clave_limpia}"
    elif prov == "GROQ":
        url = "https://api.groq.com/openai/v1/models"
        headers["Authorization"] = f"Bearer {clave_limpia}"
    elif prov == "OPENROUTER":
        url = "https://openrouter.ai/api/v1/models"
        headers["Authorization"] = f"Bearer {clave_limpia}"
    elif prov == "ANTHROPIC":
        url = "https://api.anthropic.com/v1/models"
        headers["x-api-key"] = clave_limpia
        headers["anthropic-version"] = "2023-06-01"
    else:
        if not base_url_limpia:
            raise ErrorDominio("VALIDATION_ERROR", "Debes indicar la URL base HTTPS para consultar sus modelos.")
        url = f"{base_url_limpia.rstrip('/')}/models"
        headers["Authorization"] = f"Bearer {clave_limpia}"

    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            cuerpo = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ErrorDominio("PROVIDER_ERROR", f"{prov} devolvió HTTP {exc.code} al consultar modelos. Verifica tu API key.") from exc
    except Exception as exc:
        raise ErrorDominio("PROVIDER_ERROR", f"No se pudo consultar modelos de {prov}: {exc}") from exc

    modelos: list[str] = []
    if prov == "GEMINI":
        for m in cuerpo.get("models", []):
            metodos = m.get("supportedGenerationMethods") or []
            nombre = str(m.get("name") or "")
            if "generateContent" in metodos and nombre:
                modelos.append(nombre.removeprefix("models/"))
    else:
        items = cuerpo.get("data", []) if isinstance(cuerpo, dict) else []
        for m in items:
            mid = str(m.get("id") or "").strip()
            if not mid:
                continue
            if prov == "GROQ" and any(x in mid.lower() for x in ("whisper", "orpheus", "prompt-guard", "safeguard")):
                continue
            if prov == "OPENAI" and not any(mid.startswith(pref) for pref in ("gpt-", "o1", "o3", "o4")):
                continue
            modelos.append(mid)

    modelos_ordenados = sorted(dict.fromkeys(modelos))
    if not modelos_ordenados:
        modelos_ordenados = list(info_prov["models"])
    return {"provider": prov, "models": modelos_ordenados[:80], "source": "live"}
