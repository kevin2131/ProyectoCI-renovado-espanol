"""Adaptador para la API REST de ALICIA (CONCYTEC).

Devuelve exclusivamente metadatos normalizados (METADATA_ONLY); no afirma inspección de texto completo.
"""

import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from thesis.servicios.errores import ErrorDominio

ALICIA_API_URL = "https://alicia.concytec.gob.pe/vufind/api/v1/search"


def _solicitar_json(url: str) -> dict:
    solicitud = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(solicitud, timeout=12) as respuesta:
            carga_util = json.load(respuesta)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ErrorDominio("SEARCH_UNAVAILABLE", "No se pudo consultar el catálogo de ALICIA CONCYTEC") from exc
    if not isinstance(carga_util, dict):
        raise ErrorDominio("SEARCH_UNAVAILABLE", "ALICIA CONCYTEC devolvió una respuesta inesperada")
    return carga_util


def _extraer_autores(raw_authors: dict | list | None) -> list[str]:
    if not isinstance(raw_authors, dict):
        return []
    nombres = []
    primary = raw_authors.get("primary") or {}
    if isinstance(primary, dict):
        nombres.extend(list(primary.keys()))
    # Los nombres secundarios pueden corresponder a asesores o colaboradores.
    return [nombre.strip() for nombre in nombres if nombre and nombre.strip()]


def _extraer_identificador(urls: list[dict] | None) -> str | None:
    if not isinstance(urls, list):
        return None
    for entrada in urls:
        if isinstance(entrada, dict) and entrada.get("url"):
            u = entrada["url"]
            if "hdl.handle.net" in u or "handle" in u or "repositorio" in u:
                return u
    return urls[0].get("url") if urls and isinstance(urls[0], dict) else None


def _normalizar_registro_alicia(registro: dict) -> dict | None:
    if not isinstance(registro, dict) or not registro.get("title"):
        return None

    urls = registro.get("urls") or []
    manejador = _extraer_identificador(urls)
    autores = _extraer_autores(registro.get("authors"))

    # Intentar obtener el año de publicación
    anio = None
    pub_dates = registro.get("publicationDates") or registro.get("dcDateIssued") or []
    first_date = pub_dates[0] if isinstance(pub_dates, list) and pub_dates else pub_dates
    coincidencia = re.search(r"\b(?:19|20)\d{2}\b", str(first_date)) if first_date else None
    if coincidencia:
        anio = int(coincidencia.group())

    grantor = registro.get("thesisDegreeGrantor")
    if isinstance(grantor, list) and grantor:
        institution = str(grantor[0])
    else:
        publisher = registro.get("institution") or registro.get("dcPublisher")
        institution = str(publisher[0] if isinstance(publisher, list) and publisher else publisher) if publisher else None

    lista_resumen = registro.get("dcDescriptionAbstract") or []
    resumen = lista_resumen[0] if isinstance(lista_resumen, list) and lista_resumen else (
        lista_resumen if isinstance(lista_resumen, str) else ""
    )

    return {
        "source_origin": "ALICIA_CONCYTEC",
        "record_id": registro.get("id"),
        "title": registro["title"].strip(),
        "authors": autores,
        "publication_year": anio,
        "institution": institution,
        "handle_url": manejador,
        "landing_page_url": manejador,
        "abstract": resumen,
        "verification_level": "METADATA_ONLY",
        "full_text_inspected": False,
    }


def buscar_tesis_alicia(query: str, institutions: list[str] | None = None, limit: int = 5) -> list[dict]:
    """Busca tesis en ALICIA (CONCYTEC) aplicando opcionalmente filtros institucionales."""
    if not 1 <= limit <= 20:
        raise ErrorDominio("VALIDATION_ERROR", "limit debe estar entre 1 y 20")

    query = query.strip()
    if not query:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta de búsqueda no puede estar vacía")

    params = [("lookfor", query), ("limit", str(limit))]
    if institutions:
        for inst in institutions:
            params.append(("filter[]", f'institution:"{inst}"'))

    url = f"{ALICIA_API_URL}?{urlencode(params)}"
    carga_util = _solicitar_json(url)

    resultados = []
    for original in carga_util.get("records") or []:
        norm = _normalizar_registro_alicia(original)
        if norm:
            resultados.append(norm)
    return resultados
