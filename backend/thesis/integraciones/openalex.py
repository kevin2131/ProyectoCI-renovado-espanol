"""Adaptador HTTP: nunca convierte metadatos en evidencia de texto completo."""

import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from thesis.servicios.errores import ErrorDominio


OPENALEX_WORKS_URL = "https://api.openalex.org/works"
WORK_ID = re.compile(r"^(?:https://openalex\.org/)?(W[1-9][0-9]*)$")


def _solicitar_json(url: str) -> dict:
    solicitud = Request(url, headers={"User-Agent": "TesisMCP/0.1 (academic discovery)", "Accept": "application/json"})
    try:
        with urlopen(solicitud, timeout=10) as respuesta:
            carga_util = json.load(respuesta)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ErrorDominio("SEARCH_UNAVAILABLE", "No se pudo consultar el registro en OpenAlex") from exc
    if not isinstance(carga_util, dict):
        raise ErrorDominio("SEARCH_UNAVAILABLE", "OpenAlex devolvió una respuesta inesperada")
    return carga_util


def obtener_trabajo(openalex_id: str) -> dict:
    coincidencia = WORK_ID.fullmatch(openalex_id.strip())
    if not coincidencia:
        raise ErrorDominio("VALIDATION_ERROR", "Identificador OpenAlex inválido")
    work_id = coincidencia.group(1)
    params = {}
    correo = os.getenv("OPENALEX_CONTACT_EMAIL", "").strip()
    if correo:
        params["mailto"] = correo
    suffix = f"?{urlencode(params)}" if params else ""
    trabajo = _solicitar_json(f"{OPENALEX_WORKS_URL}/{work_id}{suffix}")
    normalizado = _normalizar_trabajo(trabajo)
    if normalizado is None or normalizado["openalex_id"] != f"https://openalex.org/{work_id}":
        raise ErrorDominio("SEARCH_UNAVAILABLE", "OpenAlex no devolvió el trabajo solicitado")
    return normalizado


def buscar_trabajos(query: str, limit: int = 5) -> list[dict]:
    if not 1 <= limit <= 10:
        raise ErrorDominio("VALIDATION_ERROR", "limit debe estar entre 1 y 10")
    params = {"search": query, "per_page": limit}
    correo = os.getenv("OPENALEX_CONTACT_EMAIL", "").strip()
    if correo:
        params["mailto"] = correo
    carga_util = _solicitar_json(f"{OPENALEX_WORKS_URL}?{urlencode(params)}")

    if not isinstance(carga_util, dict) or not isinstance(carga_util.get("results"), list):
        raise ErrorDominio("SEARCH_UNAVAILABLE", "OpenAlex devolvió una respuesta inesperada")

    trabajos = []
    for trabajo in carga_util["results"]:
        normalizado = _normalizar_trabajo(trabajo)
        if normalizado:
            trabajos.append(normalizado)
    return trabajos


def _normalizar_trabajo(work: dict) -> dict | None:
    if not isinstance(work, dict) or not work.get("id") or not work.get("title"):
        return None
    autores = []
    for authorship in work.get("authorships") or []:
        if isinstance(authorship, dict):
            autor = authorship.get("author") or {}
            if isinstance(autor, dict) and autor.get("display_name"):
                autores.append(autor["display_name"])
    ubicacion = work.get("best_oa_location") or {}
    primary = work.get("primary_location") or {}
    if not isinstance(ubicacion, dict):
        ubicacion = {}
    if not isinstance(primary, dict):
        primary = {}
    return {
        "openalex_id": work["id"], "title": work["title"], "authors": autores,
        "publication_year": work.get("publication_year"), "doi": work.get("doi"),
        "record_url": work["id"],
        "landing_page_url": ubicacion.get("landing_page_url") or primary.get("landing_page_url"),
        "pdf_url": ubicacion.get("pdf_url"), "openalex_retracted": work.get("is_retracted"),
        "verification_level": "METADATA_ONLY",
        "full_text_inspected": False,
    }
