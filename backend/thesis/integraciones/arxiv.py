"""Cliente Atom XML de arXiv con enlaces PDF directos."""

import re
from typing import Any
from urllib.parse import quote
import xml.etree.ElementTree as ET

import requests

from thesis.servicios.errores import ErrorDominio


ARXIV_API_URL = "https://export.arxiv.org/api/query"
_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


def _parsear_atom_arxiv(xml_text: str) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "arXiv devolvió XML inválido") from exc

    salida: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", _ATOM_NS):
        id_raw = (entry.findtext("atom:id", default="", namespaces=_ATOM_NS) or "").strip()
        title = " ".join((entry.findtext("atom:title", default="", namespaces=_ATOM_NS) or "").split())
        summary = " ".join((entry.findtext("atom:summary", default="", namespaces=_ATOM_NS) or "").split())
        published = (entry.findtext("atom:published", default="", namespaces=_ATOM_NS) or "").strip()
        if not id_raw or not title:
            continue

        arxiv_id = id_raw.rsplit("/", 1)[-1]
        arxiv_id_clean = re.sub(r"[^A-Za-z0-9._-]", "_", arxiv_id)[:128]
        authors = [
            " ".join((a.findtext("atom:name", default="", namespaces=_ATOM_NS) or "").split())
            for a in entry.findall("atom:author", _ATOM_NS)
        ]
        authors = [a for a in authors if a][:20]

        year = None
        m_year = re.match(r"^(\d{4})", published)
        if m_year:
            year = int(m_year.group(1))

        abs_url = f"https://arxiv.org/abs/{quote(arxiv_id, safe='./')}"
        pdf_url = f"https://arxiv.org/pdf/{quote(arxiv_id, safe='./')}.pdf"

        salida.append({
            "provider": "ARXIV",
            "provider_record_id": arxiv_id_clean,
            "title": title[:2000],
            "authors": authors,
            "publication_year": year,
            "doi": None,
            "abstract": summary[:4000],
            "publication_venue": "arXiv Preprint",
            "record_url": abs_url,
            "landing_page_url": abs_url,
            "pdf_url": pdf_url,
            "open_access_pdf_available": True,
            "source_type": "ARTICLE",
        })
    return salida


def buscar_arxiv(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    q = " ".join((query or "").split())
    if len(q) < 2:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta debe tener al menos 2 caracteres")
    limit = max(1, min(int(limit), 20))
    try:
        resp = requests.get(
            ARXIV_API_URL,
            params={"search_query": f"all:{q}", "start": 0, "max_results": limit},
            headers={"User-Agent": "TesisMCP/0.1"},
            timeout=(3, 8),
        )
        resp.raise_for_status()
        return _parsear_atom_arxiv(resp.text)[:limit]
    except ErrorDominio:
        raise
    except requests.RequestException as exc:
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "No se pudo consultar arXiv") from exc
