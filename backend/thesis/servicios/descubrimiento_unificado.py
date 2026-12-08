"""Servicio de búsqueda académica unificada en 9 APIs abiertas sin costo."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import time
from typing import Any
from uuid import UUID

import requests

from thesis.integraciones.alicia import buscar_tesis_alicia
from thesis.integraciones.arxiv import buscar_arxiv
from thesis.integraciones.doaj import buscar_doaj
from thesis.integraciones.europe_pmc import buscar_europe_pmc
from thesis.integraciones.open_library import buscar_open_library
from thesis.integraciones.openaire import buscar_openaire
from thesis.integraciones.openalex import buscar_trabajos
from thesis.integraciones.semantic_scholar import buscar_articulos
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio


PROVEEDORES_SOPORTADOS = (
    "OPENALEX",
    "SEMANTIC_SCHOLAR",
    "CROSSREF",
    "ALICIA",
    "OPEN_LIBRARY",
    "ARXIV",
    "DOAJ",
    "OPENAIRE",
    "EUROPE_PMC",
)


def _buscar_crossref_unificado(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    try:
        resp = requests.get(
            "https://api.crossref.org/works",
            params={"query": query, "rows": limit},
            headers={"Accept": "application/json", "User-Agent": "TesisMCP/0.1"},
            timeout=(3, 8),
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar Crossref") from exc

    items = ((data or {}).get("message") or {}).get("items") or []
    salida: list[dict[str, Any]] = []
    for raw in items[:limit]:
        if not isinstance(raw, dict):
            continue
        doi = str(raw.get("DOI") or "").strip()
        titles = raw.get("title") or []
        title = " ".join(str(titles[0] if titles else "").split())
        if not doi or not title:
            continue
        authors = []
        for a in (raw.get("author") or [])[:20]:
            if isinstance(a, dict):
                nombre = " ".join(x for x in (str(a.get("given") or "").strip(), str(a.get("family") or "").strip()) if x)
                if nombre:
                    authors.append(nombre)
        year = None
        for campo in ("published-print", "published-online", "issued", "created"):
            partes = ((raw.get(campo) or {}).get("date-parts") or [[]])[0]
            if partes and isinstance(partes[0], int):
                year = partes[0]
                break
        venue_list = raw.get("container-title") or []
        venue = str(venue_list[0] if venue_list else "Crossref").strip()[:255]
        url = str(raw.get("URL") or f"https://doi.org/{doi}").strip()
        salida.append({
            "provider": "CROSSREF",
            "provider_record_id": doi[:255],
            "title": title[:2000],
            "authors": authors,
            "publication_year": year,
            "doi": doi[:255],
            "abstract": "",
            "publication_venue": venue,
            "record_url": url,
            "landing_page_url": url,
            "pdf_url": "",
            "open_access_pdf_available": False,
            "source_type": "ARTICLE",
        })
    return salida


def _normalizar_openalex_o_s2(raw: dict[str, Any], provider: str) -> dict[str, Any]:
    item = dict(raw)
    item.setdefault("provider", provider)
    if "provider_record_id" not in item:
        for k in ("openalex_id", "paper_id", "id", "doi"):
            if item.get(k):
                val = str(item[k]).strip()
                if provider == "OPENALEX":
                    val = val.removeprefix("https://openalex.org/")
                item["provider_record_id"] = val[:255]
                break
    pdf_url = str(item.get("pdf_url") or "").strip()
    item["pdf_url"] = pdf_url
    item["open_access_pdf_available"] = bool(pdf_url)
    item.setdefault("source_type", "THESIS" if provider == "ALICIA" else "ARTICLE")
    return item


def _ejecutar_proveedor(provider: str, query: str, limit: int) -> list[dict[str, Any]]:
    if provider == "OPENALEX":
        return [_normalizar_openalex_o_s2(x, "OPENALEX") for x in buscar_trabajos(query, limit=limit)]
    if provider == "SEMANTIC_SCHOLAR":
        return [_normalizar_openalex_o_s2(x, "SEMANTIC_SCHOLAR") for x in buscar_articulos(query, limit=limit)]
    if provider == "CROSSREF":
        return _buscar_crossref_unificado(query, limit=limit)
    if provider == "ALICIA":
        return [_normalizar_openalex_o_s2(x, "ALICIA") for x in buscar_tesis_alicia(query, limit=limit)]
    if provider == "OPEN_LIBRARY":
        return buscar_open_library(query, limit=limit)
    if provider == "ARXIV":
        return buscar_arxiv(query, limit=limit)
    if provider == "DOAJ":
        return buscar_doaj(query, limit=limit)
    if provider == "OPENAIRE":
        return buscar_openaire(query, limit=limit)
    if provider == "EUROPE_PMC":
        return buscar_europe_pmc(query, limit=limit)
    return []


def _clave_dedup(item: dict[str, Any]) -> str:
    doi = str(item.get("doi") or "").strip().lower()
    if doi:
        return f"doi:{doi}"
    titulo = re.sub(r"[^a-z0-9]+", " ", str(item.get("title") or "").lower()).strip()
    return f"title:{titulo[:140]}"


def buscar_fuentes_unificadas(
    actor: Any,
    project_id: UUID,
    *,
    query: str,
    providers: list[str] | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    only_open_pdf: bool = False,
    limit_per_provider: int = 6,
) -> dict[str, Any]:
    """Consulta en paralelo las APIs seleccionadas, deduplica y filtra resultados."""
    requerir_proyecto(actor, project_id)
    q = " ".join((query or "").split())
    if len(q) < 2:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta debe tener al menos 2 caracteres")

    seleccionados = [
        p.strip().upper()
        for p in (providers or ["OPENALEX", "OPEN_LIBRARY", "ARXIV"])
        if p and p.strip().upper() in PROVEEDORES_SOPORTADOS
    ]
    if not seleccionados:
        raise ErrorDominio("VALIDATION_ERROR", "Selecciona al menos un proveedor válido")
    # Mantener orden único
    seleccionados = list(dict.fromkeys(seleccionados))
    limit_per_provider = max(1, min(int(limit_per_provider), 12))

    resultados_brutos: list[dict[str, Any]] = []
    provider_statuses: list[dict[str, Any]] = []

    def _run_one(prov: str) -> tuple[str, list[dict[str, Any]], str | None, int]:
        t0 = time.monotonic()
        try:
            items = _ejecutar_proveedor(prov, q, limit_per_provider)
            return prov, items, None, round((time.monotonic() - t0) * 1000)
        except Exception as exc:
            msg = exc.message if isinstance(exc, ErrorDominio) else str(exc)
            return prov, [], msg[:200], round((time.monotonic() - t0) * 1000)

    with ThreadPoolExecutor(max_workers=min(len(seleccionados), 6)) as pool:
        futuros = {pool.submit(_run_one, prov): prov for prov in seleccionados}
        for fut in as_completed(futuros):
            prov, items, err, ms = fut.result()
            provider_statuses.append({
                "provider": prov,
                "ok": err is None,
                "count": len(items),
                "error": err,
                "latency_ms": ms,
            })
            resultados_brutos.extend(items)

    vistos: set[str] = set()
    filtrados: list[dict[str, Any]] = []
    for item in resultados_brutos:
        anio = item.get("publication_year")
        if year_from is not None and (anio is None or int(anio) < year_from):
            continue
        if year_to is not None and (anio is None or int(anio) > year_to):
            continue
        if only_open_pdf and not item.get("open_access_pdf_available"):
            continue
        clave = _clave_dedup(item)
        if clave in vistos:
            continue
        vistos.add(clave)
        filtrados.append(item)

    # Priorizar los que tienen PDF abierto o año más reciente
    filtrados.sort(
        key=lambda x: (
            1 if x.get("open_access_pdf_available") else 0,
            x.get("publication_year") or 0,
        ),
        reverse=True,
    )

    return {
        "query": q,
        "total": len(filtrados),
        "items": filtrados,
        "provider_statuses": sorted(provider_statuses, key=lambda s: s["provider"]),
    }
