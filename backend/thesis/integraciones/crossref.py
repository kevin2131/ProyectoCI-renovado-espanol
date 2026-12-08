"""Lectura de metadatos DOI del registro Crossref."""

import os
import re
from urllib.parse import quote

import requests

from thesis.servicios.errores import ErrorDominio


DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
MAX_CROSSREF_BIBLIOGRAPHIC_QUERY_CHARS = 1000


def _user_agent() -> str:
    correo = os.getenv("OPENALEX_CONTACT_EMAIL", "").strip()
    agent = "TesisMCP/0.1"
    return f"{agent} (mailto:{correo})" if correo else agent


def obtener_registro_doi(doi: str) -> dict:
    doi = doi.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    if not DOI_PATTERN.fullmatch(doi) or len(doi) > 255:
        raise ErrorDominio("VALIDATION_ERROR", "DOI inválido")
    try:
        respuesta = requests.get(f"https://api.crossref.org/works/{quote(doi, safe='/')}",
                                headers={"User-Agent": _user_agent()}, timeout=(3, 8))
        if respuesta.status_code == 404:
            raise ErrorDominio("NOT_FOUND", "DOI no encontrado en Crossref")
        respuesta.raise_for_status()
        carga_util = respuesta.json()
    except ErrorDominio:
        raise
    except (requests.RequestException, ValueError) as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar Crossref") from exc
    mensaje = carga_util.get("message")
    if not isinstance(mensaje, dict) or not mensaje.get("DOI"):
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "Crossref devolvió una respuesta inválida")
    return mensaje


def buscar_registros_bibliograficos(texto_referencia: str, *, cantidad: int = 3) -> list[dict]:
    """Busca candidatos Crossref enviando solo el texto de una referencia, nunca el PDF."""
    consulta = " ".join((texto_referencia or "").split())[:MAX_CROSSREF_BIBLIOGRAPHIC_QUERY_CHARS]
    if len(consulta) < 20 or not 1 <= cantidad <= 5:
        raise ErrorDominio("VALIDATION_ERROR", "La referencia o el límite de búsqueda no son válidos")
    try:
        respuesta = requests.get(
            "https://api.crossref.org/works",
            params={"query.bibliographic": consulta, "rows": cantidad},
            headers={"User-Agent": _user_agent(), "Accept": "application/json"},
            timeout=(3, 8),
        )
        respuesta.raise_for_status()
        carga_util = respuesta.json()
    except (requests.RequestException, ValueError) as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar Crossref") from exc
    mensaje = carga_util.get("message") if isinstance(carga_util, dict) else None
    elementos = mensaje.get("items") if isinstance(mensaje, dict) else None
    if not isinstance(elementos, list):
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "Crossref devolvió una lista inválida")
    return [elemento for elemento in elementos[:cantidad] if isinstance(elemento, dict) and elemento.get("DOI")]


def obtener_registro_datacite(doi: str) -> dict:
    """Consulta metadatos públicos DataCite para DOI que no aparecen en Crossref."""
    doi = doi.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    if not DOI_PATTERN.fullmatch(doi) or len(doi) > 255:
        raise ErrorDominio("VALIDATION_ERROR", "DOI inválido")
    try:
        respuesta = requests.get(
            f"https://api.datacite.org/dois/{quote(doi, safe='/')}",
            headers={"User-Agent": _user_agent(), "Accept": "application/vnd.api+json"},
            timeout=(3, 8),
        )
        if respuesta.status_code == 404:
            raise ErrorDominio("NOT_FOUND", "DOI no encontrado en DataCite")
        respuesta.raise_for_status()
        carga_util = respuesta.json()
    except ErrorDominio:
        raise
    except (requests.RequestException, ValueError) as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar DataCite") from exc
    datos = carga_util.get("data") if isinstance(carga_util, dict) else None
    atributos = datos.get("attributes") if isinstance(datos, dict) else None
    if not isinstance(atributos, dict) or not atributos.get("doi"):
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "DataCite devolvió una respuesta inválida")
    titulos = [
        elemento.get("title") for elemento in atributos.get("titles", [])
        if isinstance(elemento, dict) and elemento.get("title")
    ]
    autores = []
    for autor in atributos.get("creators", []):
        if not isinstance(autor, dict):
            continue
        given = autor.get("givenName", "")
        family = autor.get("familyName", "")
        nombre = " ".join(str(parte).strip() for parte in (given, family) if parte)
        if not nombre:
            nombre = str(autor.get("name", "")).strip()
        if nombre:
            autores.append({"given": given, "family": family, "name": nombre})
    return {
        "DOI": atributos["doi"],
        "title": titulos,
        "author": autores,
        "URL": atributos.get("url", ""),
        "registry": "DataCite",
    }
