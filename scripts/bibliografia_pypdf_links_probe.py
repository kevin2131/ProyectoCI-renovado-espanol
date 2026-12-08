#!/usr/bin/env python3
"""Inventory DOI URI annotations and cautious same-page candidate mappings."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from pypdf import PdfReader

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s<>\"{}|\\^`]+", re.IGNORECASE)


def doi_norm(value: str) -> str:
    match = DOI_RE.search(unquote(value or ""))
    return match.group(0).rstrip(".,;:)]}").casefold() if match else ""


def page_number(candidate: dict) -> int | None:
    try:
        value = candidate.get("physical_page") or candidate.get("page")
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit("usage: bibliografia_pypdf_links_probe.py PDF CANDIDATES_JSON")
    pdf_path, candidate_path = Path(sys.argv[1]), Path(sys.argv[2])
    candidates = json.loads(candidate_path.read_text(encoding="utf-8"))
    by_page: dict[int, list[dict]] = {}
    for candidate in candidates:
        page = page_number(candidate)
        if page is not None:
            by_page.setdefault(page, []).append(candidate)

    reader = PdfReader(str(pdf_path), strict=False)
    links = []
    for physical_page, page in enumerate(reader.pages, start=1):
        for annotation_ref in page.get("/Annots", []):
            annotation = annotation_ref.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            action = annotation.get("/A")
            if action is None:
                continue
            action = action.get_object()
            uri = str(action.get("/URI") or "")
            doi = doi_norm(uri)
            if not doi:
                continue
            page_candidates = by_page.get(physical_page, [])
            exact_candidates = [item for item in page_candidates
                                if doi_norm(str(item.get("raw_text") or "")) == doi]
            unique_exact = exact_candidates[0] if len(exact_candidates) == 1 else None
            unique_page = page_candidates[0] if len(page_candidates) == 1 else None
            links.append({
                "physical_page": physical_page,
                "doi_candidate": doi,
                "uri_host": urlparse(uri).hostname,
                "annotation_rect": [float(value) for value in annotation.get("/Rect", [])]
                if annotation.get("/Rect") is not None else None,
                "same_page_candidate_reference_ids": [item.get("reference_id") for item in page_candidates],
                "exact_doi_text_reference_ids": [item.get("reference_id") for item in exact_candidates],
                "exact_text_association_reference_id": unique_exact.get("reference_id") if unique_exact else None,
                "page_only_hypothesis_reference_id": unique_page.get("reference_id") if unique_page else None,
                "association_status": (
                    "ASSOCIATED_BY_EXACT_DOI_TEXT" if unique_exact else
                    "PAGE_ONLY_HYPOTHESIS" if unique_page else
                    "AMBIGUOUS_CANDIDATES_ON_PAGE" if page_candidates else
                    "NO_CANDIDATE_ON_PAGE"
                ),
                "candidate_doi_already_present_in_text": any(
                    str(item.get("doi") or "") and doi_norm(str(item.get("doi"))) == doi
                    for item in page_candidates
                ),
                "verified": False,
                "registry_lookup": "NOT_PERFORMED",
            })

    print(json.dumps({"probe": "pypdf DOI link annotations",
                      "pypdf_version": __import__("pypdf").__version__,
                      "pdf_pages": len(reader.pages), "candidate_count": len(candidates),
                      "doi_link_annotation_count": len(links), "links": links}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
