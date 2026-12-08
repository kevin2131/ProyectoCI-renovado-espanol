"""Cliente de DOAJ (Directory of Open Access Journals)."""

from typing import Any
from urllib.parse import quote
import requests

from thesis.servicios.errores import ErrorDominio


DOAJ_SEARCH_URL = "https://doaj.org/api/search/articles"


def _normalizar_doaj(raw: dict[str, Any]) -> dict[str, Any] | None:
    bib = raw.get("bibjson") if isinstance(raw.get("bibjson"), dict) else {}
    title = " ".join(str(bib.get("title") or "").split())
    rec_id = str(raw.get("id") or "").strip()[:128]
    if not title or not rec_id:
        return None

    authors = [
        str(a.get("name") or "").strip()
        for a in (bib.get("author") or [])
        if isinstance(a, dict) and str(a.get("name") or "").strip()
    ][:20]

    year = None
    try:
        y = int(str(bib.get("year") or "").strip())
        if 1900 <= y <= 2100:
            year = y
    except (ValueError, TypeError):
        year = None

    doi = None
    for ident in bib.get("identifier") or []:
        if isinstance(ident, dict) and str(ident.get("type") or "").lower() == "doi":
            doi_val = str(ident.get("id") or "").strip()[:255]
            if doi_val:
                doi = doi_val
                break

    links = bib.get("link") or []
    landing = ""
    pdf_url = ""
    for lk in links:
        if not isinstance(lk, dict):
            continue
        url = str(lk.get("url") or "").strip()
        if not url.startswith("https://"):
            continue
        if not landing:
            landing = url
        if url.lower().endswith(".pdf") or str(lk.get("content_type") or "").lower() == "pdf":
            pdf_url = url

    journal = bib.get("journal") if isinstance(bib.get("journal"), dict) else {}
    venue = str(journal.get("title") or "DOAJ Open Access").strip()[:255]
    record_url = f"https://doaj.org/article/{quote(rec_id, safe='')}"

    return {
        "provider": "DOAJ",
        "provider_record_id": rec_id,
        "title": title[:2000],
        "authors": authors,
        "publication_year": year,
        "doi": doi,
        "abstract": " ".join(str(bib.get("abstract") or "").split())[:4000],
        "publication_venue": venue,
        "record_url": record_url,
        "landing_page_url": landing or record_url,
        "pdf_url": pdf_url,
        "open_access_pdf_available": bool(pdf_url),
        "source_type": "ARTICLE",
    }


def buscar_doaj(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    q = " ".join((query or "").split())
    if len(q) < 2:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta debe tener al menos 2 caracteres")
    limit = max(1, min(int(limit), 20))
    try:
        resp = requests.get(
            f"{DOAJ_SEARCH_URL}/{quote(q, safe='')}",
            params={"pageSize": limit},
            headers={"Accept": "application/json", "User-Agent": "TesisMCP/0.1"},
            timeout=(3, 8),
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar DOAJ") from exc

    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        return []
    salida: list[dict[str, Any]] = []
    for item in results:
        if isinstance(item, dict):
            norm = _normalizar_doaj(item)
            if norm:
                salida.append(norm)
    return salida[:limit]
