"""Adaptador para buscar artículos con al menos una filiación institucional peruana.

La clasificación de OpenAlex y el país de filiación no acreditan revisión por pares.
"""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from thesis.servicios.errores import ErrorDominio

OPENALEX_PERU_URL = "https://api.openalex.org/works"


def buscar_articulos_con_afiliacion_peru(query: str, limit: int = 5) -> list[dict]:
    """Busca trabajos de tipo artículo con filiación en instituciones peruanas."""
    if not 1 <= limit <= 10:
        raise ErrorDominio("VALIDATION_ERROR", "limit debe estar entre 1 y 10")

    query = query.strip()
    if not query:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta de búsqueda no puede estar vacía")

    params = {
        "search": query,
        "filter": "authorships.institutions.country_code:PE",
        "per_page": limit,
    }
    url = f"{OPENALEX_PERU_URL}?{urlencode(params)}"
    solicitud = Request(
        url,
        headers={"User-Agent": "TesisMCP/0.1 (academic discovery with Peruvian affiliation)", "Accept": "application/json"},
    )
    try:
        with urlopen(solicitud, timeout=12) as respuesta:
            carga_util = json.load(respuesta)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ErrorDominio("SEARCH_UNAVAILABLE", "No se pudo consultar el catálogo de artículos peruanos") from exc

    resultados = []
    for trabajo in carga_util.get("results") or []:
        if not isinstance(trabajo, dict) or not trabajo.get("title") or trabajo.get("type") != "article":
            continue

        autores = []
        institutions = []
        for authorship in trabajo.get("authorships") or []:
            if isinstance(authorship, dict):
                autor = authorship.get("author") or {}
                if isinstance(autor, dict) and autor.get("display_name"):
                    autores.append(autor["display_name"])
                for inst in authorship.get("institutions") or []:
                    if isinstance(inst, dict) and inst.get("display_name"):
                        institutions.append(inst["display_name"])

        ubicacion = trabajo.get("best_oa_location") or {}
        pagina_destino = ubicacion.get("landing_page_url") or (trabajo.get("primary_location") or {}).get("landing_page_url") or trabajo.get("id")

        resultados.append({
            "source_origin": "ARTICULO_CON_FILIACION_PERUANA",
            "record_id": trabajo.get("id"),
            "title": trabajo["title"].strip(),
            "authors": autores,
            "publication_year": trabajo.get("publication_year"),
            "doi": trabajo.get("doi"),
            "institutions": list(set(institutions)),
            "landing_page_url": pagina_destino,
            "pdf_url": ubicacion.get("pdf_url"),
            "peer_review_verified": False,
            "verification_level": "METADATA_ONLY",
            "full_text_inspected": False,
        })
    return resultados
