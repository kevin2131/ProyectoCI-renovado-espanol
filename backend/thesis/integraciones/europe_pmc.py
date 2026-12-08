"""Cliente JSON de Europe PMC para artículos biomédicos y de salud."""

import re
from typing import Any
from urllib.parse import quote
import requests

from thesis.servicios.errores import ErrorDominio


EUROPE_PMC_SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def _normalizar_europe_pmc(raw: dict[str, Any]) -> dict[str, Any] | None:
    title = " ".join(str(raw.get("title") or "").split())
    rec_id = str(raw.get("id") or raw.get("pmid") or raw.get("pmcid") or "").strip()
    source = str(raw.get("source") or "MED").strip()
    if not title or not rec_id:
        return None
    safe_id = re.sub(r"[^A-Za-z0-9._-]", "_", f"{source}_{rec_id}")[:128]

    author_str = str(raw.get("authorString") or "").strip()
    authors = [a.strip() for a in author_str.split(",") if a.strip()][:20]

    year = None
    try:
        y = int(str(raw.get("pubYear") or "").strip())
        if 1900 <= y <= 2100:
            year = y
    except (ValueError, TypeError):
        year = None

    doi = str(raw.get("doi") or "").strip()[:255] or None
    pmcid = str(raw.get("pmcid") or "").strip()
    is_oa = str(raw.get("isOpenAccess") or "").upper() == "Y"
    record_url = f"https://europepmc.org/article/{quote(source, safe='')}/{quote(rec_id, safe='')}"
    pdf_url = f"https://europepmc.org/articles/{quote(pmcid, safe='')}?pdf=render" if (is_oa and pmcid) else ""

    return {
        "provider": "EUROPE_PMC",
        "provider_record_id": safe_id,
        "title": title[:2000],
        "authors": authors,
        "publication_year": year,
        "doi": doi,
        "abstract": " ".join(str(raw.get("abstractText") or "").split())[:4000],
        "publication_venue": str(raw.get("journalTitle") or "Europe PMC").strip()[:255],
        "record_url": record_url,
        "landing_page_url": record_url,
        "pdf_url": pdf_url,
        "open_access_pdf_available": bool(pdf_url),
        "source_type": "ARTICLE",
    }


def buscar_europe_pmc(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    q = " ".join((query or "").split())
    if len(q) < 2:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta debe tener al menos 2 caracteres")
    limit = max(1, min(int(limit), 20))
    try:
        resp = requests.get(
            EUROPE_PMC_SEARCH_URL,
            params={"query": q, "format": "json", "resultType": "core", "pageSize": limit},
            headers={"Accept": "application/json", "User-Agent": "TesisMCP/0.1"},
            timeout=(3, 8),
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar Europe PMC") from exc

    results = ((data or {}).get("resultList") or {}).get("result")
    if not isinstance(results, list):
        return []
    salida: list[dict[str, Any]] = []
    for item in results:
        if isinstance(item, dict):
            norm = _normalizar_europe_pmc(item)
            if norm:
                salida.append(norm)
    return salida[:limit]
