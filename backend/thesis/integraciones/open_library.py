"""Cliente de Open Library (Internet Archive) para libros académicos y Marco Teórico."""

from typing import Any
import requests

from thesis.servicios.errores import ErrorDominio


OPEN_LIBRARY_SEARCH_URL = "https://openlibrary.org/search.json"


def _normalizar_doc_open_library(doc: dict[str, Any]) -> dict[str, Any] | None:
    title = str(doc.get("title") or "").strip()
    key = str(doc.get("key") or "").strip().lstrip("/")
    if not title or not key:
        return None
    record_id = key.replace("/", "_")[:256]
    authors = [str(a).strip() for a in (doc.get("author_name") or []) if str(a).strip()][:20]
    year_raw = doc.get("first_publish_year")
    year = int(year_raw) if isinstance(year_raw, int) and 1400 <= year_raw <= 2100 else None
    publishers = [str(p).strip() for p in (doc.get("publisher") or []) if str(p).strip()]
    isbns = [str(i).strip() for i in (doc.get("isbn") or []) if str(i).strip()]
    venue = publishers[0][:200] if publishers else "Open Library / Internet Archive"
    if isbns:
        venue = f"{venue} · ISBN {isbns[0][:30]}"

    record_url = f"https://openlibrary.org/{key}"
    ia_ids = [str(x).strip() for x in (doc.get("ia") or []) if str(x).strip()]
    pdf_url = ""
    if doc.get("ebook_access") == "public" and ia_ids:
        pdf_url = f"https://archive.org/download/{ia_ids[0]}/{ia_ids[0]}.pdf"

    return {
        "provider": "OPEN_LIBRARY",
        "provider_record_id": record_id,
        "title": title[:2000],
        "authors": authors,
        "publication_year": year,
        "doi": None,
        "abstract": f"Libro en Open Library ({venue}).",
        "publication_venue": venue[:255],
        "record_url": record_url,
        "landing_page_url": record_url,
        "pdf_url": pdf_url,
        "open_access_pdf_available": bool(pdf_url),
        "source_type": "BOOK",
    }


def buscar_open_library(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    q = " ".join((query or "").split())
    if len(q) < 2:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta debe tener al menos 2 caracteres")
    limit = max(1, min(int(limit), 20))
    try:
        resp = requests.get(
            OPEN_LIBRARY_SEARCH_URL,
            params={
                "q": q,
                "limit": limit,
                "fields": "key,title,author_name,first_publish_year,publisher,isbn,ia,ebook_access",
            },
            headers={"Accept": "application/json", "User-Agent": "TesisMCP/0.1"},
            timeout=(3, 8),
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar Open Library") from exc

    docs = data.get("docs") if isinstance(data, dict) else None
    if not isinstance(docs, list):
        return []
    salida: list[dict[str, Any]] = []
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        item = _normalizar_doc_open_library(doc)
        if item:
            salida.append(item)
    return salida[:limit]
