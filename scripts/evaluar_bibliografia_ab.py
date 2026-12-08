#!/usr/bin/env python3
"""Compara extractores bibliográficos locales contra anotaciones PDF manuales."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))
GOLD_PATH = ROOT / "docs/02_arquitectura_y_sistema/datos_gold_bibliografia_2026-11-12.json"
MULTICOLUMN_CHALLENGE = ROOT / "docs/antecedentes_descargados/INT3_CogWriter_Cognitive_Writing_2025.pdf"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize(text: str | None) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    without_marks = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", without_marks.casefold()).split())


def pdf_facts(path: Path) -> tuple[int, list[str]]:
    import subprocess

    info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, check=True, timeout=30).stdout
    match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.MULTILINE)
    if match is None:
        raise RuntimeError(f"pdfinfo no reportó páginas físicas: {path.name}")
    count = int(match.group(1))
    pages_text = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True, timeout=180,
    ).stdout.split("\f")
    while len(pages_text) > count and not pages_text[-1].strip():
        pages_text.pop()
    if len(pages_text) != count:
        raise RuntimeError(f"Conteo de páginas no coincide en {path.name}: pdfinfo={count}, texto={len(pages_text)}")
    return count, pages_text


def match_gold(gold: dict, extracted: list[dict], threshold: int) -> tuple[list[dict], set[int]]:
    used: set[int] = set()
    decisions = []
    for expected in gold:
        best_index, best_score, reason = None, 0, ""
        for index, item in enumerate(extracted):
            if index in used:
                continue
            if expected.get("title"):
                score = fuzz.token_set_ratio(normalize(expected["title"]), normalize(item.get("title")))
                candidate_reason = "title_token_set_ratio"
            else:
                anchor = normalize(expected.get("anchor"))
                haystack = normalize(" ".join((item.get("raw_text") or "", item.get("title") or "")))
                score = 100 if anchor and anchor in haystack else 0
                candidate_reason = "manual_anchor"
            if score > best_score:
                best_index, best_score, reason = index, score, candidate_reason
        if best_index is not None and best_score >= threshold:
            used.add(best_index)
            decisions.append({"expected": expected, "extracted_index": best_index, "score": best_score, "match_method": reason})
        else:
            decisions.append({"expected": expected, "extracted_index": None, "score": best_score, "match_method": reason or "unmatched"})
    return decisions, used


def score(engine: str, expected_document: dict, actual: dict, duration: float | None, error: str | None) -> dict:
    gold_refs = expected_document["references"]
    extracted_refs = actual.get("references", [])
    decisions, used = match_gold(gold_refs, extracted_refs, 90)
    correct = len(used)
    expected_dois = [row for row in gold_refs if row.get("doi")]
    doi_by_ref = {row["expected"].get("title"): row for row in decisions if row["extracted_index"] is not None}
    doi_correct = 0
    doi_missing_or_wrong = 0
    doi_details = []
    for expected in expected_dois:
        decision = doi_by_ref.get(expected.get("title"))
        found = None
        if decision is not None:
            found = extracted_refs[decision["extracted_index"]].get("doi")
        match = normalize(expected["doi"]) == normalize(found)
        doi_correct += int(match)
        doi_missing_or_wrong += int(not match)
        doi_details.append({"expected_title": expected.get("title"), "expected_doi": expected["doi"],
                            "extracted_doi": found, "correct": match})
    exact_title = normalize(expected_document["title"]) == normalize(actual.get("title"))
    expected_authors = {normalize(author) for author in expected_document["authors"]}
    extracted_authors = {normalize(author) for author in actual.get("authors", [])}
    exact_authors = expected_authors == extracted_authors and bool(expected_authors)
    page_locs = sum(bool(extracted_refs[row["extracted_index"]].get("physical_page"))
                    for row in decisions if row["extracted_index"] is not None)
    gold_count, predicted_count = len(gold_refs), len(extracted_refs)
    precision = correct / predicted_count if predicted_count else None
    recall = correct / gold_count if gold_count else None
    f1 = (2 * precision * recall / (precision + recall)) if precision is not None and recall and precision + recall else 0.0
    matched_rows = []
    for decision in decisions:
        expected = decision["expected"]
        index = decision["extracted_index"]
        actual_ref = extracted_refs[index] if index is not None else None
        matched_rows.append({
            "expected_title": expected.get("title"), "expected_lead_author": expected.get("lead_author"),
            "expected_year": expected.get("year"), "expected_physical_page": expected.get("physical_page"),
            "match_status": "CORRECT" if actual_ref else "MISSED",
            "extracted_title": actual_ref.get("title") if actual_ref else None,
            "extracted_doi": actual_ref.get("doi") if actual_ref else None,
            "extracted_physical_page": actual_ref.get("physical_page") if actual_ref else None,
            "title_similarity": decision["score"], "match_method": decision["match_method"],
        })
    return {
        "engine": engine,
        "duration_seconds": duration,
        "error": error,
        "document_title_normalized_exact": exact_title,
        "document_title_similarity": round(fuzz.token_set_ratio(normalize(expected_document["title"]), normalize(actual.get("title"))), 2),
        "document_authors_exact_set": exact_authors,
        "document_authors_expected": expected_document["authors"],
        "document_authors_extracted": actual.get("authors", []),
        "reference_counts": {"gold": gold_count, "extracted": predicted_count,
                             "correct": correct, "missed": gold_count - correct, "incorrect": predicted_count - correct},
        "reference_precision": precision,
        "reference_recall": recall,
        "reference_f1": f1,
        "doi_counts": {"gold_dois": len(expected_dois), "correct": doi_correct,
                       "missing_or_wrong": doi_missing_or_wrong},
        "doi_details": doi_details,
        "physical_page_locator_count": page_locs,
        "physical_page_locator_coverage": page_locs / correct if correct else None,
        "reference_details": matched_rows,
        "incorrect_extracted_indices": sorted(set(range(predicted_count)) - used),
        "verification_level": "MACHINE_EXTRACTED_UNVERIFIED",
    }


def run_local(path: Path) -> dict:
    from thesis.integraciones.bibliografia_local import analizar_pdf_bibliografia

    started = time.perf_counter()
    output = analizar_pdf_bibliografia(path)
    return {"engine": output["engine"], "version": output["engine_version"], "title": output["extracted_title"],
            "authors": output["extracted_authors"], "references": output["references"],
            "physical_page_count": output["physical_page_count"], "metadata_origin": output["metadata_origin"],
            "section_found": output["section_found"], "section_start_page": output["section_start_page"],
            "warnings": output["warnings"], "duration_seconds": time.perf_counter() - started,
            "input_sha256": sha256(path)}


def run_grobid(path: Path) -> tuple[dict | None, dict]:
    try:
        from thesis.integraciones.grobid import analizar_tei, procesar_texto_completo
        started = time.perf_counter()
        tei = procesar_texto_completo(path)
        parsed = analizar_tei(tei)
        return ({"engine": "GROBID", "version": os.getenv("TESISMCP_GROBID_IMAGE", "docker.io/grobid/grobid:0.9.1-crf"),
                 "title": parsed["title"], "authors": parsed["authors"], "references": parsed["references"],
                 "duration_seconds": time.perf_counter() - started, "input_sha256": sha256(path),
                 "tei_sha256": hashlib.sha256(tei).hexdigest()}, {"status": "MEASURED"})
    except Exception as exc:
        return None, {"status": "FAILED", "error_type": type(exc).__name__, "message": str(exc)[:500]}


def probe_pdfplumber_columns(path: Path) -> dict:
    """Prueba exploratoria de recorte por columna; no pertenece al motor del producto."""
    try:
        import pdfplumber
    except ImportError:
        return {"status": "NOT_INSTALLED"}
    started = time.perf_counter()
    outputs = []
    with pdfplumber.open(path) as pdf:
        for physical_page in (9, 10, 11, 12):
            page = pdf.pages[physical_page - 1]
            midpoint = page.width / 2
            columns = [
                page.crop((0, 0, midpoint, page.height)).extract_text() or "",
                page.crop((midpoint, 0, page.width, page.height)).extract_text() or "",
            ]
            outputs.append({"physical_page": physical_page, "columns": columns})
    flattened = "\n".join(column for page in outputs for column in page["columns"])
    merged = sorted(set(re.findall(r"\b[A-Z][a-z]{2,}[A-Z][a-z]{2,}\b", flattened)))
    return {
        "status": "MEASURED_EXPLORATORY_ONLY",
        "version": importlib.metadata.version("pdfplumber"),
        "license": "MIT (verified at the official pdfplumber repository)",
        "layout_strategy": "crop each physical page into equal-width left/right columns; test pages 9-12",
        "physical_pages_tested": [9, 10, 11, 12],
        "references_heading_detected_in_right_column_page_9": "References" in outputs[0]["columns"][1],
        "extracted_characters": len(flattened),
        "merged_word_examples": merged[:8],
        "duration_seconds": time.perf_counter() - started,
        "product_dependency": False,
        "quality_score": "NOT MEASURED: no complete manual gold for this PDF",
    }


def main() -> int:
    gold = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    documents = []
    grobid_state = {"available": False, "reason": "No iniciado"}
    try:
        from scripts.ensayo_documental import _start_grobid_if_available, _stop_grobid
        grobid_state = _start_grobid_if_available()
    except Exception as exc:
        grobid_state = {"available": False, "reason": f"{type(exc).__name__}: {str(exc)[:300]}"}
    try:
        for expected in gold["documents"]:
            path = ROOT / expected["path"]
            physical_pages, _ = pdf_facts(path)
            if physical_pages != expected["physical_pages"]:
                raise RuntimeError(f"Páginas físicas difieren del gold de {path.name}: {physical_pages}")
            record = {"id": expected["id"], "path": expected["path"], "bytes": path.stat().st_size,
                      "sha256": sha256(path), "physical_pages": physical_pages,
                      "gold_reference_count": len(expected["references"]), "gold_source_page": expected["cover_page"],
                      "engines": {}}
            for engine in ("poppler_regex", "grobid"):
                try:
                    if engine == "poppler_regex":
                        actual = run_local(path)
                        failure = None
                    elif grobid_state.get("available"):
                        actual, state = run_grobid(path)
                        failure = state.get("message") if actual is None else None
                    else:
                        actual, failure = None, grobid_state.get("reason", "Servicio GROBID no disponible")
                    if actual is None:
                        record["engines"][engine] = {"status": "NO MEDIDO", "error": failure}
                    else:
                        record["engines"][engine] = {"status": "MEASURED", "output": actual,
                            "score": score(engine, expected, actual, actual.get("duration_seconds"), None)}
                except Exception as exc:
                    record["engines"][engine] = {"status": "FAILED", "error_type": type(exc).__name__,
                                                 "error": str(exc)[:500]}
            documents.append(record)
        challenge_pages, _ = pdf_facts(MULTICOLUMN_CHALLENGE)
        challenge = {
            "id": "cogwriter_multicolumn_exploratory",
            "path": str(MULTICOLUMN_CHALLENGE.relative_to(ROOT)),
            "provenance": "real_arxiv_preprint_not_scored",
            "bytes": MULTICOLUMN_CHALLENGE.stat().st_size,
            "sha256": sha256(MULTICOLUMN_CHALLENGE),
            "physical_pages": challenge_pages,
            "visual_layout_inspected_pages": [1, 8, 10, 11, 12, 13],
            "gold_status": "NOT_SCORED_NO_COMPLETE_MANUAL_REFERENCE_ANNOTATION",
            "engines": {},
        }
        challenge["pdfplumber_candidate_probe"] = probe_pdfplumber_columns(MULTICOLUMN_CHALLENGE)
        for engine in ("poppler_regex", "grobid"):
            if engine == "poppler_regex":
                actual = run_local(MULTICOLUMN_CHALLENGE)
                failure = None
            elif grobid_state.get("available"):
                actual, state = run_grobid(MULTICOLUMN_CHALLENGE)
                failure = state.get("message") if actual is None else None
            else:
                actual, failure = None, grobid_state.get("reason", "Servicio GROBID no disponible")
            challenge["engines"][engine] = (
                {"status": "MEASURED", "output": actual, "reference_accuracy": "NOT SCORED"}
                if actual is not None else {"status": "NO MEDIDO", "error": failure}
            )
    finally:
        try:
            from scripts.ensayo_documental import _stop_grobid
            _stop_grobid()
        except Exception:
            pass
    output = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "gold_file": str(GOLD_PATH.relative_to(ROOT)),
        "gold_annotation_method": gold["annotation_method"],
        "title_matching_rule": "RapidFuzz token_set_ratio >= 90 after Unicode accent folding; titleless gold references use the manually recorded DOI-free URL/event anchor.",
        "doi_matching_rule": "Exact normalized DOI equality on title/anchor-matched references; missing and wrong DOIs both count as not correct.",
        "grobid_service": grobid_state,
        "documents": documents,
        "exploratory_layout_challenge": challenge,
        "limitations": [
            "Dos PDFs reales locales, sin escaneo representativo; el corpus no mide cobertura disciplinaria amplia.",
            "El gold fue revisado por un único anotador, sin concordancia interanotador.",
            "Las referencias sin título impreso en el PDF se cotejan con anclas textuales observadas en la misma página.",
            "La calidad GROBID se mide contra el mismo gold y no se considera fuente de verdad.",
            "Los datos crudos conservan salidas bibliográficas de PDFs académicos, pero no copian los PDF completos.",
        ],
    }
    target = ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_evaluacion_bibliografia_2026-11-12.json"
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"raw_output": str(target), "grobid_available": grobid_state.get("available"),
                      "documents": len(documents)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
