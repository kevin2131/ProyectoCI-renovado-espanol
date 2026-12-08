"""Integración Zotero Web API v3: OAuth 1.0a, lectura personal y copia bibliográfica por proyecto."""

import base64
import hashlib
import os
import re
import time
from urllib.parse import quote, urlparse

import requests
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from django.http import HttpResponseRedirect
from django.utils import timezone
from requests_oauthlib import OAuth1Session

from thesis.models import DocumentoFuente, ZoteroConnection
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio


ZOTERO_API = "https://api.zotero.org"
OAUTH_REQUEST = "https://www.zotero.org/oauth/request"
OAUTH_AUTHORIZE = "https://www.zotero.org/oauth/authorize"
OAUTH_ACCESS = "https://www.zotero.org/oauth/access"
OAUTH_SESSION_KEY = "zotero_oauth_pending"


def _oauth_configuracion() -> tuple[str, str, str]:
    valores = (
        os.getenv("ZOTERO_OAUTH_CLIENT_KEY", "").strip(),
        os.getenv("ZOTERO_OAUTH_CLIENT_SECRET", "").strip(),
        os.getenv("ZOTERO_OAUTH_CALLBACK_URL", "").strip(),
    )
    if not all(valores):
        raise ErrorDominio("CONFIG_ERROR", "Zotero OAuth no está configurado para esta instalación")
    retorno_analizado = urlparse(valores[2])
    local_callback = retorno_analizado.hostname in {"localhost", "127.0.0.1", "::1"}
    if retorno_analizado.scheme != "https" and not (retorno_analizado.scheme == "http" and local_callback):
        raise ErrorDominio("CONFIG_ERROR", "El callback OAuth debe usar HTTPS fuera de localhost")
    if not retorno_analizado.hostname or retorno_analizado.username or retorno_analizado.password:
        raise ErrorDominio("CONFIG_ERROR", "El callback OAuth debe ser una URL válida sin credenciales")
    return valores


def _oauth_disponible() -> bool:
    try:
        _oauth_configuracion()
        return True
    except ErrorDominio:
        return False


def _fernet() -> Fernet:
    clave_original = os.getenv("ZOTERO_CREDENTIAL_ENCRYPTION_KEY", "").strip().encode("ascii")
    if not clave_original:
        if getattr(settings, "DEBUG", False) and getattr(settings, "SECRET_KEY", ""):
            digest = hashlib.sha256(f"zotero-dev:{settings.SECRET_KEY}".encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))
        raise ErrorDominio("CONFIG_ERROR", "Falta ZOTERO_CREDENTIAL_ENCRYPTION_KEY")
    try:
        return Fernet(clave_original)
    except (ValueError, TypeError) as exc:
        raise ErrorDominio("CONFIG_ERROR", "ZOTERO_CREDENTIAL_ENCRYPTION_KEY no es una clave Fernet válida") from exc


def _conexion_estado(connection: ZoteroConnection | None) -> dict:
    return {
        "provider": "ZOTERO",
        "connected": bool(connection and connection.esta_conectada),
        "oauth_configured": _oauth_disponible(),
        "zotero_user_id": connection.zotero_user_id if connection and connection.esta_conectada else None,
        "granted_scopes": connection.granted_scopes if connection and connection.esta_conectada else [],
        "connected_at": connection.connected_at.isoformat() if connection and connection.esta_conectada else None,
    }


def obtener_zotero_conexion_estado(actor) -> dict:
    conexion = ZoteroConnection.objects.filter(user=actor).first()
    return _conexion_estado(conexion)


def conectar_zotero_api_key(actor, *, api_key: str, zotero_user_id: str | None = None) -> dict:
    """Conecta Zotero mediante API Key personal verificada contra api.zotero.org."""
    clave = (api_key or "").strip()
    if len(clave) < 8 or any(c.isspace() for c in clave):
        raise ErrorDominio("VALIDATION_ERROR", "Ingresa una API Key personal válida de Zotero")

    try:
        resp = requests.get(
            f"{ZOTERO_API}/keys/{quote(clave, safe='')}",
            headers={"Zotero-API-Version": "3"},
            timeout=(3.05, 15),
        )
    except requests.RequestException as exc:
        raise ErrorDominio("PROVIDER_ERROR", "No se pudo validar la clave con api.zotero.org") from exc

    if resp.status_code in (401, 403, 404):
        raise ErrorDominio("VALIDATION_ERROR", "La API Key de Zotero es inválida o fue revocada")
    if resp.status_code >= 400:
        raise ErrorDominio("PROVIDER_ERROR", f"Zotero respondió HTTP {resp.status_code} al validar la clave")

    try:
        datos_clave = resp.json()
        id_usuario_zotero = str(datos_clave["userID"]).strip()
    except (ValueError, KeyError, TypeError) as exc:
        raise ErrorDominio("PROVIDER_ERROR", "Zotero devolvió una respuesta incompleta al validar la clave") from exc

    id_indicado = (zotero_user_id or "").strip()
    if id_indicado and id_indicado != id_usuario_zotero:
        raise ErrorDominio(
            "VALIDATION_ERROR",
            f"El User ID indicado ({id_indicado}) no coincide con el propietario de la clave ({id_usuario_zotero})",
        )

    acceso_usuario = ((datos_clave.get("access") or {}).get("user") or {})
    if not acceso_usuario.get("library", True):
        raise ErrorDominio("VALIDATION_ERROR", "La API Key no tiene permiso de lectura sobre la biblioteca personal")

    cifrada = _fernet().encrypt(clave.encode("ascii")).decode("ascii")
    conexion, _ = ZoteroConnection.objects.update_or_create(
        user=actor,
        defaults={
            "zotero_user_id": id_usuario_zotero,
            "api_key_ciphertext": cifrada,
            "granted_scopes": ["library_read"],
            "connected_at": timezone.now(),
            "disconnected_at": None,
        },
    )
    return _conexion_estado(conexion)


def _ruta_retorno_segura(raw: str | None) -> str:
    ruta = (raw or "").strip()
    if ruta.startswith("/") and not ruta.startswith("//") and "\\" not in ruta and "\r" not in ruta and "\n" not in ruta:
        return ruta
    return "/proyectos"


def _resolver_callback_oauth(request, fallback_url: str) -> str:
    """Usa el origen verificado de la petición actual para conservar la cookie de sesión en multi-dominio."""
    if request is None:
        return fallback_url
    origenes_confianza = {
        str(o).rstrip("/").lower()
        for o in getattr(settings, "CSRF_TRUSTED_ORIGINS", []) or []
        if o
    }
    url_app = os.getenv("TESISMCP_URL_APLICACION", "").strip().rstrip("/").lower()
    if url_app:
        origenes_confianza.add(url_app)

    candidatos: list[str] = []
    origin_hdr = (request.headers.get("Origin") or "").strip().rstrip("/")
    if origin_hdr:
        candidatos.append(origin_hdr)
    referer_hdr = (request.headers.get("Referer") or "").strip()
    if referer_hdr:
        parsed_ref = urlparse(referer_hdr)
        if parsed_ref.scheme and parsed_ref.netloc:
            candidatos.append(f"{parsed_ref.scheme}://{parsed_ref.netloc}")
    fwd_host = (request.headers.get("X-Forwarded-Host") or "").split(",")[0].strip()
    fwd_proto = (request.headers.get("X-Forwarded-Proto") or "https").split(",")[0].strip()
    if fwd_host:
        candidatos.append(f"{fwd_proto}://{fwd_host}")

    for cand in candidatos:
        cand_norm = cand.rstrip("/").lower()
        if cand_norm in origenes_confianza:
            return f"{cand.rstrip('/')}/api/v1/integrations/zotero/callback"
    return fallback_url


def iniciar_zotero_oauth(actor, request):
    clave_cliente, client_secret, callback_url_base = _oauth_configuracion()
    callback_url = _resolver_callback_oauth(request, callback_url_base)
    _fernet()  # Fail before asking Zotero to grant a key that cannot be stored securely.
    oauth = OAuth1Session(clave_cliente, client_secret=client_secret, callback_uri=callback_url)
    try:
        credentials = oauth.fetch_request_token(OAUTH_REQUEST)
    except requests.RequestException as exc:
        raise ErrorDominio("PROVIDER_UNAVAILABLE", "No se pudo iniciar la autorización de Zotero") from exc
    if not credentials.get("oauth_token") or not credentials.get("oauth_token_secret"):
        raise ErrorDominio("AUTHORIZATION_ERROR", "Zotero no devolvió una solicitud temporal válida")
    request.session[OAUTH_SESSION_KEY] = {
        "oauth_token": credentials.get("oauth_token", ""),
        "oauth_token_secret": credentials.get("oauth_token_secret", ""),
        "user_id": str(actor.pk),
        "started_at": time.time(),
        "next_path": _ruta_retorno_segura(request.GET.get("next")),
    }
    request.session.modified = True
    authorization_url = oauth.authorization_url(
        OAUTH_AUTHORIZE,
        name="TesisMCP",
        library_access=1,
        notes_access=0,
        write_access=0,
        all_groups="none",
    )
    return HttpResponseRedirect(authorization_url)


def completar_zotero_oauth(actor, request):
    pending = request.session.get(OAUTH_SESSION_KEY)
    if not isinstance(pending, dict) or pending.get("user_id") != str(actor.pk):
        raise ErrorDominio("AUTHORIZATION_ERROR", "No existe una autorización Zotero pendiente para esta sesión")
    try:
        started_at = float(pending.get("started_at", 0))
    except (TypeError, ValueError):
        started_at = 0
    if started_at <= 0 or time.time() - started_at > 600:
        request.session.pop(OAUTH_SESSION_KEY, None)
        raise ErrorDominio("AUTHORIZATION_ERROR", "La autorización Zotero expiró; inicia una nueva conexión")
    token = request.GET.get("oauth_token", "")
    verifier = request.GET.get("oauth_verifier", "")
    secreto_solicitud_token = pending.get("oauth_token_secret")
    if (not token or token != pending.get("oauth_token") or not verifier
            or not isinstance(secreto_solicitud_token, str) or not secreto_solicitud_token):
        request.session.pop(OAUTH_SESSION_KEY, None)
        raise ErrorDominio("AUTHORIZATION_ERROR", "La respuesta OAuth no coincide con la solicitud iniciada")
    clave_cliente, client_secret, _ = _oauth_configuracion()
    oauth = OAuth1Session(
        clave_cliente,
        client_secret=client_secret,
        resource_owner_key=token,
        resource_owner_secret=secreto_solicitud_token,
        verifier=verifier,
    )
    try:
        credentials = oauth.fetch_access_token(OAUTH_ACCESS)
    except requests.RequestException as exc:
        request.session.pop(OAUTH_SESSION_KEY, None)
        raise ErrorDominio("PROVIDER_UNAVAILABLE", "Zotero no completó el intercambio OAuth") from exc
    clave_api = credentials.get("oauth_token", "")
    zotero_user_id = str(credentials.get("userID", "")).strip()
    if not clave_api or not zotero_user_id.isdigit():
        request.session.pop(OAUTH_SESSION_KEY, None)
        raise ErrorDominio("AUTHORIZATION_ERROR", "Zotero no devolvió una identidad y clave utilizables")
    encrypted = _fernet().encrypt(clave_api.encode("utf-8")).decode("ascii")
    conexion, _ = ZoteroConnection.objects.update_or_create(
        user=actor,
        defaults={
            "zotero_user_id": zotero_user_id,
            "api_key_ciphertext": encrypted,
            "granted_scopes": ["personal_library:read"],
            "connected_at": timezone.now(),
            "disconnected_at": None,
        },
    )
    next_path = _ruta_retorno_segura(pending.get("next_path"))
    request.session.pop(OAUTH_SESSION_KEY, None)
    return HttpResponseRedirect(next_path)


def _api_clave(connection: ZoteroConnection) -> str:
    if not connection.esta_conectada:
        raise ErrorDominio("NOT_FOUND", "La cuenta Zotero no está conectada")
    try:
        return _fernet().decrypt(connection.api_key_ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError) as exc:
        raise ErrorDominio("CONFIG_ERROR", "No se puede descifrar la credencial Zotero almacenada") from exc


def _zotero_obtener(connection: ZoteroConnection, path: str, *, params: dict | None = None):
    respuesta = requests.get(
        f"{ZOTERO_API}{path}",
        headers={"Zotero-API-Key": _api_clave(connection), "Zotero-API-Version": "3"},
        params=params or {}, timeout=(3.05, 20),
    )
    if respuesta.status_code == 403:
        raise ErrorDominio("AUTHORIZATION_ERROR", "Zotero rechazó el acceso; revisa o revoca la conexión")
    if respuesta.status_code == 429:
        raise ErrorDominio("RATE_LIMITED", "Zotero limitó temporalmente las consultas; inténtalo más tarde")
    if respuesta.status_code >= 500:
        raise ErrorDominio("PROVIDER_UNAVAILABLE", "Zotero no está disponible temporalmente")
    if not respuesta.ok:
        raise ErrorDominio("PROVIDER_ERROR", f"Zotero respondió con HTTP {respuesta.status_code}")
    return respuesta


def _ruta_biblioteca_personal(connection: ZoteroConnection) -> str:
    return f"/users/{quote(connection.zotero_user_id, safe='')}/items"


def listar_elementos_zotero(actor, project_id, *, query: str = "", start: int = 0, limit: int = 25) -> dict:
    requerir_proyecto(actor, project_id)
    if type(start) is not int or start < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ErrorDominio("VALIDATION_ERROR", "Paginación Zotero inválida")
    if len(query) > 200:
        raise ErrorDominio("VALIDATION_ERROR", "query supera 200 caracteres")
    conexion = ZoteroConnection.objects.filter(user=actor).first()
    if not conexion or not conexion.esta_conectada:
        raise ErrorDominio("NOT_FOUND", "La cuenta Zotero no está conectada")
    respuesta = _zotero_obtener(conexion, _ruta_biblioteca_personal(conexion), params={
        "format": "json", "limit": limit, "start": start, "q": query,
        "itemType": "-attachment",
    })
    try:
        carga_util = respuesta.json()
    except ValueError as exc:
        raise ErrorDominio("PROVIDER_ERROR", "Zotero devolvió JSON inválido") from exc
    elementos = []
    for elemento in carga_util if isinstance(carga_util, list) else []:
        if not isinstance(elemento, dict):
            continue
        datos = elemento.get("data", {})
        if datos.get("itemType") in ("attachment", "note", "annotation"):
            continue
        titulo = str(datos.get("title") or "").strip()
        if not elemento.get("key") or not titulo:
            continue
        elementos.append({
            "item_key": str(elemento["key"]), "item_type": datos.get("itemType"), "title": titulo,
            "authors": _autores(datos.get("creators", [])), "date": datos.get("date", ""),
            "doi": datos.get("DOI", ""), "publication_venue": datos.get("publicationTitle", ""),
            "url": datos.get("url", ""), "abstract": datos.get("abstractNote", ""),
        })
    return {
        "items": elementos,
        "start": start,
        "limit": limit,
        "total_results": _encabezado_entero(respuesta.headers, "Total-Results"),
        "last_modified_version": _encabezado_entero(respuesta.headers, "Last-Modified-Version"),
    }


def _encabezado_entero(headers, name: str) -> int | None:
    try:
        return int(headers[name]) if name in headers else None
    except (TypeError, ValueError):
        return None


def _autores(creators) -> list[str]:
    if not isinstance(creators, list):
        return []
    autores = []
    for creator in creators:
        if not isinstance(creator, dict) or creator.get("creatorType") != "author":
            continue
        nombre = str(creator.get("name") or "").strip()
        if not nombre:
            nombre = " ".join(parte for parte in (
                str(creator.get("firstName") or "").strip(),
                str(creator.get("lastName") or "").strip(),
            ) if parte)
        if nombre:
            autores.append(nombre)
    return autores


def _anio_publicacion(raw_date) -> int | None:
    coincidencia = re.search(r"\b(1[5-9]\d{2}|20\d{2}|21\d{2})\b", str(raw_date or ""))
    return int(coincidencia.group(1)) if coincidencia else None


def importar_zotero_elemento(actor, project_id, item_key: str) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if not isinstance(item_key, str) or not re.fullmatch(r"[A-Z0-9]{8}", item_key):
        raise ErrorDominio("VALIDATION_ERROR", "item_key Zotero debe tener 8 caracteres alfanuméricos")
    conexion = ZoteroConnection.objects.filter(user=actor).first()
    if not conexion or not conexion.esta_conectada:
        raise ErrorDominio("NOT_FOUND", "La cuenta Zotero no está conectada")
    respuesta = _zotero_obtener(
        conexion, f"{_ruta_biblioteca_personal(conexion)}/{quote(item_key, safe='')}",
        params={"format": "json"},
    )
    try:
        elemento = respuesta.json()
        datos = elemento["data"]
        titulo = str(datos.get("title") or "").strip()
    except (ValueError, KeyError, TypeError) as exc:
        raise ErrorDominio("PROVIDER_ERROR", "Zotero devolvió un registro incompleto") from exc
    if elemento.get("key") != item_key or not titulo:
        raise ErrorDominio("NOT_FOUND", "El registro Zotero no existe en la biblioteca autorizada")
    if datos.get("itemType") in {"attachment", "note", "annotation"}:
        raise ErrorDominio("VALIDATION_ERROR", "Solo se importan registros bibliográficos, no notas o adjuntos")

    id_registro_proveedor = f"{conexion.zotero_user_id}:{item_key}"
    with transaction.atomic():
        fuente, creado = DocumentoFuente.objects.get_or_create(
            project=proyecto, record_provider=DocumentoFuente.RecordProvider.ZOTERO,
            provider_record_id=id_registro_proveedor,
            defaults={
                "kind": DocumentoFuente.Kind.EXTERNAL,
                "title": titulo,
                "authors_json": _autores(datos.get("creators", [])),
                "publication_year": _anio_publicacion(datos.get("date")),
                "doi": str(datos.get("DOI") or "")[:255] or None,
                "abstract": str(datos.get("abstractNote") or ""),
                "publication_venue": str(datos.get("publicationTitle") or ""),
                "url": str(datos.get("url") or "") or None,
                "metadata_origin": DocumentoFuente.MetadataOrigin.PROVIDER_API,
                "verification_status": DocumentoFuente.Status.UNVERIFIED_METADATA,
            },
        )
    return {
        "source_id": str(fuente.id), "created": creado,
        "metadata_origin": fuente.metadata_origin,
        "verification_status": fuente.verification_status,
        "provider_record_id": fuente.provider_record_id,
        "title": fuente.title, "authors": fuente.authors_json, "publication_year": fuente.publication_year,
        "doi": fuente.doi, "url": fuente.url,
    }


def desconectar_zotero(actor) -> dict:
    conexion = ZoteroConnection.objects.filter(user=actor).first()
    if conexion is None or not conexion.esta_conectada:
        return {"provider": "ZOTERO", "connected": False, "remote_revocation": "NOT_CONNECTED"}
    clave_api = _api_clave(conexion)
    estado_remoto = "REVOKED"
    estado_respuesta = None
    try:
        respuesta = requests.delete(
            f"{ZOTERO_API}/keys/{quote(clave_api, safe='')}",
            headers={"Zotero-API-Key": clave_api, "Zotero-API-Version": "3"}, timeout=(3.05, 20),
        )
        estado_respuesta = respuesta.status_code
        if respuesta.status_code not in (200, 204, 404):
            estado_remoto = "MANUAL_REVOCATION_REQUIRED"
    except requests.RequestException:
        estado_remoto = "MANUAL_REVOCATION_REQUIRED"
    conexion.api_key_ciphertext = ""
    conexion.disconnected_at = timezone.now()
    conexion.save(update_fields=["api_key_ciphertext", "disconnected_at", "updated_at"])
    return {
        "provider": "ZOTERO", "connected": False,
        "remote_revocation": estado_remoto, "remote_http_status": estado_respuesta,
        "manual_revocation_path": "https://www.zotero.org/settings/keys"
        if estado_remoto == "MANUAL_REVOCATION_REQUIRED" else None,
    }
