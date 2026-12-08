#!/usr/bin/env python3
"""Evaluación estricta por etapas; no usa similitud difusa ni emparejamiento voraz."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))
GOLD = ROOT / "docs/02_arquitectura_y_sistema/datos_gold_bibliografia_etapas_2026-11-12.json"
UNIONS = ROOT / "docs/02_arquitectura_y_sistema/datos_revision_manual_uniones_bibliografia_2026-11-12.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def anchor_norm(value: object) -> str:
    decomposed = unicodedata.normalize("NFKD", str(value or ""))
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.casefold()).split())


def complete_norm(value: object) -> str:
    """Only folds Unicode form and whitespace; keeps punctuation and case for full citations."""
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split())


def as_text(value: object) -> str:
    if isinstance(value, list):
        return " ".join(as_text(item) for item in value)
    if isinstance(value, dict):
        return " ".join(as_text(item) for item in value.values())
    return str(value or "")


def authors_text(value: object) -> str:
    if not isinstance(value, list):
        return as_text(value)
    names = []
    for author in value:
        if isinstance(author, dict):
            names.append(" ".join(str(author.get(key) or "") for key in ("particle", "family", "given")))
        else:
            names.append(str(author))
    return " ".join(names)


def candidate_fields(candidate: dict) -> dict:
    parsed = candidate.get("parsed") if isinstance(candidate.get("parsed"), dict) else {}
    return {
        "title": candidate.get("title") or parsed.get("title") or "",
        "authors": candidate.get("authors") or candidate.get("author") or parsed.get("author") or [],
        "year": candidate.get("year") or candidate.get("date") or parsed.get("date") or "",
        "doi": candidate.get("doi") or parsed.get("doi") or "",
    }


def candidate_raw(candidate: dict) -> str:
    for key in ("raw_text", "raw_ref", "reference", "raw_reference", "raw"):
        if candidate.get(key):
            return as_text(candidate[key])
    return " ".join((as_text(candidate_fields(candidate)["title"]), as_text(candidate_fields(candidate)["authors"])))


def _physical_page(candidate: dict) -> int | None:
    value = candidate.get("physical_page") or candidate.get("page")
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def score_stages(gold_document: dict, output: dict, *, engine: str,
                 union_review: dict | None = None) -> dict:
    gold = gold_document["references"]
    candidates = output.get("references") or []
    candidates = [item if isinstance(item, dict) else {"raw_text": str(item)} for item in candidates]
    raw = [candidate_raw(item) for item in candidates]
    normalized_raw = [anchor_norm(value) for value in raw]
    anchors = [anchor_norm(ref.get("title") or ref.get("anchor")) for ref in gold]

    # Many-to-many exact normalized anchor search. This locates text only; it does not
    # score a complete reference as correct and does not assign a candidate greedily.
    relations = []
    gold_matches: dict[int, list[int]] = {}
    candidate_gold: dict[int, list[int]] = {}
    for gi, expected in enumerate(gold):
        title = anchors[gi]
        hits = [ci for ci, text in enumerate(normalized_raw) if title and title in text]
        gold_matches[gi] = hits
        for ci in hits:
            candidate_gold.setdefault(ci, []).append(gi)
        relations.append({"gold_id": expected.get("gold_id"), "exact_text_anchor": expected.get("title") or expected.get("anchor"),
                          "candidate_indexes": hits, "status": "LOCATED" if hits else "NOT_LOCATED"})

    localized = sum(bool(hits) for hits in gold_matches.values())
    unique_gold = [gi for gi, hits in gold_matches.items() if len(hits) == 1]
    ambiguous_gold = [gi for gi, hits in gold_matches.items() if len(hits) > 1]
    field_counts: dict[str, dict] = {}
    field_details = []
    for field in ("title", "authors", "year", "doi"):
        field_gold_value = "lead_author" if field == "authors" else field
        eligible = [gi for gi in unique_gold if gold[gi].get(field_gold_value)]
        exact = 0
        for gi in eligible:
            ci = gold_matches[gi][0]
            fields = candidate_fields(candidates[ci])
            expected_value = gold[gi].get(field_gold_value)
            actual_value = fields[field]
            if field == "title":
                ok = anchor_norm(expected_value) == anchor_norm(as_text(actual_value))
            elif field == "authors":
                ok = anchor_norm(gold[gi].get("lead_author")) in anchor_norm(authors_text(actual_value))
            elif field == "year":
                ok = str(expected_value) == as_text(actual_value).strip()
            else:
                doi_pattern = r"10\.\d{4,9}/[^\s<>\"{}|\\^`]+"
                expected_doi = re.search(doi_pattern, str(expected_value), re.I)
                actual_doi = re.search(doi_pattern, as_text(actual_value), re.I)
                ok = bool(expected_doi and actual_doi and expected_doi.group(0).rstrip(".,;:)]}").casefold()
                          == actual_doi.group(0).rstrip(".,;:)]}").casefold())
            exact += int(ok)
            field_details.append({"field": field, "gold_id": gold[gi].get("gold_id"),
                                  "candidate_index": ci, "expected": expected_value,
                                  "actual": actual_value, "exact": ok})
        field_counts[field] = {"gold_with_value": sum(bool(ref.get(field_gold_value)) for ref in gold),
                               "uniquely_anchor_located": len(eligible), "exact_on_unique": exact,
                               "not_exact_on_unique": len(eligible) - exact,
                               "not_assessable_anchor_missing_or_ambiguous": len(gold) - len(eligible)}

    unions = []
    for ci, gis in sorted(candidate_gold.items()):
        if len(gis) > 1:
            unions.append({"candidate_index": ci, "gold_ids": [gold[gi].get("gold_id") for gi in gis],
                           "gold_reference_count_in_candidate": len(gis), "raw_text": raw[ci]})
    review_by_local = (union_review or {}).get("reviews", [])
    confirmed = []
    reviewed_ids = {item.get("predicted_reference_id"): item for item in review_by_local
                    if item.get("document_id") == gold_document.get("id") and item.get("judgment") == "CONFIRMED_UNION"}
    for ci, candidate in enumerate(candidates):
        local_id = candidate.get("reference_id")
        reviewed = reviewed_ids.get(local_id)
        if reviewed:
            observed = [gold[gi].get("gold_id") for gi in candidate_gold.get(ci, [])]
            confirmed.append({"local_reference_id": local_id, "reviewed_gold_ids": reviewed.get("gold_ids", []),
                              "observed_anchor_gold_ids": observed,
                              "review_match": set(observed) == set(reviewed.get("gold_ids", [])),
                              "review": reviewed.get("judgment")})

    fragmented = []
    for gi, expected in enumerate(gold):
        if gold_matches[gi] or not anchors[gi]:
            continue
        for ci in range(len(candidates) - 1):
            pages_a, pages_b = _physical_page(candidates[ci]), _physical_page(candidates[ci + 1])
            if pages_a is None or pages_b is None or pages_a != pages_b:
                continue
            joined = anchor_norm(raw[ci] + " " + raw[ci + 1])
            if anchors[gi] in joined:
                fragmented.append({"gold_id": expected.get("gold_id"), "candidate_indexes": [ci, ci + 1],
                                   "physical_page": pages_a, "criterion": "exact text anchor appears only across adjacent entries"})
                break

    citations = [ref for ref in gold if ref.get("citation_text")]
    complete_details = []
    for expected in citations:
        exact_candidates = [ci for ci, value in enumerate(raw)
                            if complete_norm(value) == complete_norm(expected["citation_text"])]
        complete_details.append({"gold_id": expected.get("gold_id"), "candidate_indexes": exact_candidates,
                                 "complete_citation_exact": bool(exact_candidates),
                                 "gold_physical_page": expected.get("physical_page"),
                                 "gold_physical_column": expected.get("physical_column")})

    page_assessable = [gi for gi in unique_gold if _physical_page(candidates[gold_matches[gi][0]]) is not None]
    page_exact = sum(_physical_page(candidates[gold_matches[gi][0]]) == gold[gi].get("physical_page")
                     for gi in page_assessable)
    section_expected = gold_document.get("section_pages", {})
    start = output.get("section_start_page")
    section_known = output.get("section_found") is not None or start is not None
    section_in_range = (bool(output.get("section_found") and start is not None and
                             section_expected.get("first", start) <= start <= section_expected.get("last", start))
                        if section_known else "NOT_PROVIDED_BY_COMPONENT")
    return {
        "engine": engine,
        "gold_scope": gold_document.get("gold_scope"),
        "gold_n": len(gold), "candidate_n": len(candidates),
        "section": {"found": (bool(output.get("section_found")) if output.get("section_found") is not None
                                 else "NOT_PROVIDED_BY_COMPONENT"),
                    "gold_physical_pages": section_expected, "predicted_start_physical_page": start,
                    "start_page_inside_gold_section_span": section_in_range},
        "segmentation": {"exact_normalized_title_anchor_located": localized,
                         "gold_n": len(gold), "anchor_recall": localized / len(gold) if gold else None,
                         "gold_with_multiple_candidate_hits": len(ambiguous_gold),
                         "candidates_with_multiple_gold_anchors_union_signals": len(unions),
                         "union_signals": unions, "fragmentation_signals": fragmented,
                         "manual_union_review": {"reviewed_n": len(confirmed), "review_exact_n": sum(x["review_match"] for x in confirmed),
                                                  "details": confirmed}},
        "fields": field_counts, "field_details": field_details,
        "physical_locator": {"gold_uniquely_anchor_located_with_candidate_page": len(page_assessable),
                             "page_exact_n": page_exact,
                             "page_exact_rate_among_assessable": page_exact / len(page_assessable) if page_assessable else None,
                             "details": [{"gold_id": gold[gi].get("gold_id"), "expected_page": gold[gi].get("physical_page"),
                                          "actual_page": _physical_page(candidates[gold_matches[gi][0]])}
                                         for gi in page_assessable]},
        "complete_reference": {"manual_complete_text_gold_n": len(citations),
                                "exact_full_citation_n": sum(x["complete_citation_exact"] for x in complete_details),
                                "exact_full_citation_rate": (sum(x["complete_citation_exact"] for x in complete_details) / len(citations)) if citations else None,
                                "details": complete_details,
                                "not_evaluated_for_gold_without_full_transcription": len(gold) - len(citations)},
        "anchor_relations": relations,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--components", type=Path)
    parser.add_argument("--performance", type=Path)
    parser.add_argument("--concurrency", type=Path)
    parser.add_argument("--reuse-engine-outputs", type=Path,
                        help="Re-score previously stored engine raw outputs without repeating PDF inference.")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_evaluacion_bibliografia_etapas_2026-11-12.json")
    args = parser.parse_args()
    from scripts.evaluar_bibliografia_ab import run_grobid, run_local
    from scripts.ensayo_documental import _start_grobid_if_available, _stop_grobid

    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    union_review = json.loads(UNIONS.read_text(encoding="utf-8"))
    components = json.loads(args.components.read_text(encoding="utf-8")) if args.components else {}
    performance = json.loads(args.performance.read_text(encoding="utf-8")) if args.performance else {}
    concurrency = json.loads(args.concurrency.read_text(encoding="utf-8")) if args.concurrency else {}
    prior = json.loads(args.reuse_engine_outputs.read_text(encoding="utf-8")) if args.reuse_engine_outputs else None
    prior_documents = {row["id"]: row for row in prior.get("documents", [])} if prior else {}
    grobid_state = prior.get("grobid_service", {"available": False, "reason": "No GROBID run (re-scored stored raw outputs)."}) if prior else _start_grobid_if_available()
    records = []
    try:
        for expected in gold["documents"]:
            path = ROOT / expected["path"]
            import subprocess
            info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, check=True, timeout=30).stdout
            pages_match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.M)
            physical_pages = int(pages_match.group(1)) if pages_match else None
            if physical_pages != expected["physical_pages"]:
                raise RuntimeError(f"Conteo físico discrepante: {path.name}: pdfinfo={physical_pages}, gold={expected['physical_pages']}")
            record = {"id": expected["id"], "path": expected["path"], "sha256": sha256(path),
                      "bytes": path.stat().st_size, "physical_page_count_pdfinfo": physical_pages,
                      "gold_scope": expected["gold_scope"], "gold_n": len(expected["references"]), "engines": {}}
            for engine in ("tesismcp_light", "grobid"):
                if prior:
                    previous = prior_documents.get(expected["id"], {}).get("engines", {}).get(engine, {})
                    output = previous.get("output") if previous.get("status") in {"MEASURED", "MEASURED_COMPONENT"} else None
                    failure = previous.get("error")
                elif engine == "tesismcp_light":
                    output = run_local(path)
                    output["section_found"] = output.get("section_found", False)
                    failure = None
                elif grobid_state.get("available"):
                    output, state = run_grobid(path)
                    failure = state.get("message") if output is None else None
                else:
                    output, failure = None, grobid_state.get("reason", "GROBID unavailable")
                if output is None:
                    record["engines"][engine] = {"status": "NOT_MEASURED", "error": failure}
                else:
                    review = union_review if expected["id"] == "udep_2025" and engine == "tesismcp_light" else None
                    record["engines"][engine] = {"status": "MEASURED", "output": output,
                                                  "stages": score_stages(expected, output, engine=engine, union_review=review)}
            component_data = components.get("documents", {}).get(expected["id"], {})
            for mode, output in component_data.get("refextract", {}).get("result", {}).items():
                if not isinstance(output, dict) or "references" not in output:
                    continue
                stage_output = {"references": output["references"], "section_found": None,
                                "section_start_page": None}
                record["engines"][f"refextract:{mode}"] = {
                    "status": "MEASURED_COMPONENT", "output": output,
                    "resource_measurement": component_data["refextract"].get("measurement"),
                    "stages": score_stages(expected, stage_output, engine=f"refextract:{mode}")}
            for mode, mode_record in component_data.get("anystyle", {}).items():
                output = mode_record.get("result") if isinstance(mode_record, dict) else None
                if not isinstance(output, dict) or "references" not in output:
                    continue
                stage_output = {"references": output["references"], "section_found": None,
                                "section_start_page": None}
                record["engines"][f"anystyle:{mode}"] = {
                    "status": "MEASURED_COMPONENT", "output": output,
                    "resource_measurement": mode_record.get("measurement"),
                    "stages": score_stages(expected, stage_output, engine=f"anystyle:{mode}")}
            records.append(record)
    finally:
        if not prior:
            _stop_grobid()

    doi_pilot = {
        "pdfs_or_snippets_sent": False,
        "queries": [
            {"doi": "10.22937/IJCSNS.2021.21.10.47", "source": "manual UDEP gold DOI", "providers": [
                {"provider": "Crossref", "http_status": 404, "elapsed_seconds": 0.586, "response_bytes": None},
                {"provider": "OpenAlex", "http_status": 404, "elapsed_seconds": 0.535, "response_bytes": None},
                {"provider": "DataCite", "http_status": 404, "elapsed_seconds": 1.306, "response_bytes": None}]},
            {"doi": "10.1007/s10639-019-09998-w", "source": "manual UDEP gold DOI", "providers": [
                {"provider": "Crossref", "http_status": 200, "elapsed_seconds": 0.469, "response_bytes": 33199,
                 "returned_title": "Disengagement, engagement and digital skills in technology-enhanced learning", "doi_exact": True},
                {"provider": "OpenAlex", "http_status": 200, "elapsed_seconds": 0.433, "response_bytes": 16810,
                 "returned_title": "Disengagement, engagement and digital skills in technology-enhanced learning", "doi_exact": True}]},
            {"doi": "10.5281/zenodo.5810694", "source": "manual test DOI", "providers": [
                {"provider": "DataCite", "http_status": 404, "elapsed_seconds": 0.944, "response_bytes": None}]},
            {"doi": "10.6084/m9.figshare.21545982", "source": "DataCite documented example", "providers": [
                {"provider": "DataCite", "http_status": 200, "elapsed_seconds": 1.506, "response_bytes": 12726,
                 "returned_title": "A modified thickened flame model for simulating extinction"}]},
        ],
        "limitations": "Ensayo pequeño de conectividad/lookup; no es evaluación de exactitud integral, cuota o SLA. Se enviaron identificadores DOI únicamente."
    }
    result = {
        "schema_version": 2, "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "evaluation_method": "Many-to-many exact normalized title-anchor location; no RapidFuzz, no greedy assignment. This is localization only. Full citation equality preserves punctuation/case and folds only Unicode form/whitespace.",
        "gold_file": str(GOLD.relative_to(ROOT)), "manual_union_review_file": str(UNIONS.relative_to(ROOT)),
        "grobid_service": grobid_state, "documents": records,
        "components_file": str(args.components.relative_to(ROOT)) if args.components and args.components.is_relative_to(ROOT) else str(args.components) if args.components else None,
        "performance_file": str(args.performance.relative_to(ROOT)) if args.performance and args.performance.is_relative_to(ROOT) else str(args.performance) if args.performance else None,
        "re_scored_engine_outputs_from": str(args.reuse_engine_outputs.relative_to(ROOT)) if args.reuse_engine_outputs and args.reuse_engine_outputs.is_relative_to(ROOT) else str(args.reuse_engine_outputs) if args.reuse_engine_outputs else None,
        "performance_queue_jobs": performance.get("document_jobs", []),
        "queue_concurrency_evidence": concurrency,
        "doi_registry_pilot": doi_pilot,
        "limits": ["Gold de ARIA y UDEP exhaustivo según anotador único; CogWriter y LOC1 son muestras manuales pequeñas, no exhaustivas.",
                   "La coincidencia de título solo localiza texto bruto; nunca certifica una referencia completa.",
                   "Referencias completas solo se evalúan donde se transcribió la cita completa (CogWriter, n=10).",
                   "GROBID es comparador, no gold.",
                   "Los componentes globales sin localizadores físicos no pueden recibir puntuación de página física.",
                   "Los ensayos DOI son cuatro identificadores, no prueba de cobertura ni cuota de proveedor."]
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "documents": len(records), "grobid_available": grobid_state.get("available"),
                      "evaluated_engines": {row["id"]: list(row["engines"]) for row in records}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
