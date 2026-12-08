"""Cliente JSON de OpenAIRE Research Graph."""

import re
from typing import Any
import requests

from thesis.servicios.errores import ErrorDominio


OPENAIRE_SEARCH_URL = "https://api.openaire.eu/search/publications"


def _texto_valor(val: Any) -> str:
    if isinstance(val, dict):
        return str(val.get("$") or val.get("value") or "").strip()
    if isinstance(val, list) and val:
        return _texto_valor(val[0])
    return str(val or "").strip()


def _normalizar_openaire(entry: dict[str, Any]) -> dict[str, Any] | None:
    header = entry.get("header") if isinstance(entry.get("header"), dict) else {}
    raw_id = _texto_valor(header.get("dri:objIdentifier"))
    metadata = entry.get("metadata") if isinstance(entry.get("metadata"), dict) else {}
    entity = metadata.get("oaf:entity") if isinstance(metadata.get("oaf:entity"), dict) else {}
    res = entity.get("oaf:result") if isinstance(entity.get("oaf:result"), dict) else {}

    title = " ".join(_texto_valor(res.get("title")).split())
    if not title or not raw_id:
        return None
    rec_id = re.sub(r"[^A-Za-z0-9._:-]", "_", raw_id)[:128]

    creators = res.get("creator")
    if isinstance(creators, dict):
        creators = [creators]
    authors = [
        _texto_valor(c)
        for c in (creators or [])
        if _texto_valor(c)
    ][:20]

    date_str = _texto_valor(res.get("dateofacceptance"))
    year = None
    m_year = re.match(r"^(\d{4})", date_str)
    if m_year:
        y = int(m_year.group(1))
        if 1900 <= y <= 2100:
            year = y

    doi = None
    pids = res.get("pid")
    if isinstance(pids, dict):
        pids = [pids]
    for pid in pids or []:
        if isinstance(pid, dict) and str(pid.get("@classid") or "").lower() == "doi":
            val = _texto_valor(pid)[:255]
            if val:
                doi = val
                break

    landing = f"https://explore.openaire.eu/search/publication?articleId={raw_id}"
    pdf_url = ""
    children = res.get("children") if isinstance(res.get("children"), dict) else {}
    instances = children.get("instance")
    if isinstance(instances, dict):
        instances = [instances]
    for inst in instances or []:
        if not isinstance(inst, dict):
            continue
        webres = inst.get("webresource")
        if isinstance(webres, dict):
            webres = [webres]
        for wr in webres or []:
            url = _texto_valor(wr.get("url") if isinstance(wr, dict) else wr)
            if url.startswith("https://"):
                if url.lower().endswith(".pdf"):
                    pdf_url = url
                    break
                if landing.startswith("https://explore.openaire.eu"):
                    landing = url
        if pdf_url:
            break

    abstract = " ".join(_texto_valor(res.get("description")).split())[:4000]
    venue = _texto_valor(res.get("publisher")) or "OpenAIRE Research Graph"

    return {
        "provider": "OPENAIRE",
        "provider_record_id": rec_id,
        "title": title[:2000],
        "authors": authors,
        "publication_year": year,
        "doi": doi,
        "abstract": abstract,
        "publication_venue": venue[:255],
        "record_url": landing,
        "landing_page_url": landing,
        "pdf_url": pdf_url,
        "open_access_pdf_available": bool(pdf_url),
        "source_type": "ARTICLE",
    }


def buscar_openaire(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    q = " ".join((query or "").split())
    if len(q) < 2:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta debe tener al menos 2 caracteres")
    limit = max(1, min(int(limit), 20))
    try:
        resp = requests.get(
            OPENAIRE_SEARCH_URL,
            params={"keywords": q, "size": limit, "format": "json"},
            headers={"Accept": "application/json", "User-Agent": "TesisMCP/0.1"},
            timeout=(3, 8),
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar OpenAIRE") from exc

    results = (((data or {}).get("response") or {}).get("results") or {}).get("result")
    if isinstance(results, dict):
        results = [results]
    if not isinstance(results, list):
        return []
    salida: list[dict[str, Any]] = []
    for item in results:
        if isinstance(item, dict):
            norm = _normalizar_openaire(item)
            if norm:
                salida.append(norm)
    return salida[:limit]
