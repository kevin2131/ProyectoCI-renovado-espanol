#!/usr/bin/env python3
"""Measure AnyStyle field parsing over TesisMCP's existing reference candidates.

The local extractor owns section detection, segmentation, raw text, and physical
page locators. AnyStyle receives one existing candidate at a time and cannot
change those fields.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ensayo_bibliografia_componentes import parse_output, run_sampled
from evaluar_bibliografia_etapas import GOLD, UNIONS, score_stages

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_evaluacion_bibliografia_etapas_2026-11-12.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--image", default="tesismcp-anystyle-probe:20261112")
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--reuse-measurement", type=Path,
                        help="Reuse already measured per-candidate parser outputs and recompute hybrid scoring.")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_hibrido_anystyle_bibliografia_2026-11-12.json")
    args = parser.parse_args()

    reused = json.loads(args.reuse_measurement.read_text(encoding="utf-8")) if args.reuse_measurement else None
    if args.reuse_measurement:
        image = reused.get("any_style", {})
    else:
        image_info = subprocess.run([args.docker, "image", "inspect", args.image], capture_output=True,
                                    text=True, check=True, timeout=30)
        image = json.loads(image_info.stdout)[0]
    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    union_review = json.loads(UNIONS.read_text(encoding="utf-8"))
    baseline_docs = {row["id"]: row for row in baseline["documents"]}
    gold_docs = {row["id"]: row for row in gold["documents"]}
    reused_docs = {row["id"]: row for row in reused.get("documents", [])} if reused else {}
    records = []

    with tempfile.TemporaryDirectory(prefix="tesismcp-anystyle-hybrid-") as tmp:
        temp_root = Path(tmp).resolve()
        probe = (ROOT / "scripts/bibliografia_anystyle_probe.rb").resolve()
        for document in gold["documents"]:
            prior = baseline_docs[document["id"]]["engines"]["tesismcp_light"]["output"]
            candidates = prior.get("references", [])
            candidate_texts = []
            for candidate in candidates:
                raw = candidate.get("raw_text") or candidate.get("raw_ref") or ""
                candidate_texts.append(str(raw))

            if reused:
                prior_trial = reused_docs[document["id"]]["anystyle"]
                parsed_record = {key: value for key, value in prior_trial.items()}
            else:
                input_path = temp_root / f"{document['id']}.segments.json"
                input_path.write_text(json.dumps(candidate_texts, ensure_ascii=False), encoding="utf-8")
                container_name = f"tesismcp-anyhybrid-{os.getpid()}-{document['id']}"[:63]
                command = [args.docker, "run", "--rm", "--name", container_name,
                           "--network", "none", "--memory", "1g", "--cpus", "2",
                           "--volume", f"{temp_root}:/probe/data:ro",
                           "--volume", f"{probe}:/probe/bibliografia_anystyle_probe.rb:ro",
                           args.image, "ruby", "/probe/bibliografia_anystyle_probe.rb",
                           "parse_segments", f"/probe/data/{input_path.name}"]
                measurement = run_sampled(command, container_name=container_name, docker_cli=args.docker)
                parsed_record = parse_output(measurement, label="anystyle_parse_segments")
            engine_output = None
            if parsed_record["status"] == "MEASURED":
                engine_output = parsed_record["result"]
                parsed_refs = engine_output.get("references", [])
                if len(parsed_refs) != len(candidates):
                    parsed_record = {"status": "ALIGNMENT_FAILURE", "expected_candidate_count": len(candidates),
                                     "actual_candidate_count": len(parsed_refs),
                                     "measurement": parsed_record["measurement"]}
                    engine_output = None

            hybrid_output = None
            stages = None
            alignment_validation = None
            if engine_output is not None:
                hybrid_refs = []
                for index, candidate in enumerate(candidates):
                    parsed_candidate = engine_output["references"][index]
                    parsed_fields = parsed_candidate.get("parsed") or {}
                    hybrid_refs.append({
                        "reference_id": candidate.get("reference_id"),
                        "raw_text": candidate.get("raw_text", ""),
                        "title": parsed_fields.get("title") or "",
                        "authors": parsed_fields.get("author") or [],
                        "year": parsed_fields.get("date"),
                        "doi": parsed_fields.get("doi"),
                        "physical_page": candidate.get("physical_page"),
                        "physical_pages": candidate.get("physical_pages", []),
                        "physical_column": candidate.get("physical_column"),
                        "parsed": parsed_fields,
                        "tesismcp_fields_before": {
                            "title": candidate.get("title", ""),
                            "authors": candidate.get("authors", []),
                            "year": candidate.get("year"),
                            "doi": candidate.get("doi"),
                        },
                    })
                hybrid_output = {
                    "engine": "tesismcp_local_segmentation+anystyle_fields",
                    "section_found": prior.get("section_found"),
                    "section_start_page": prior.get("section_start_page"),
                    "references": hybrid_refs,
                    "segmentation_source": "tesismcp_light",
                    "fields_source": "AnyStyle.parse, invoked once per existing candidate",
                }
                aligned = len(hybrid_refs) == len(candidates) and all(
                    candidate.get("reference_id") == hybrid["reference_id"]
                    and candidate.get("raw_text", "") == hybrid["raw_text"]
                    and candidate.get("physical_page") == hybrid["physical_page"]
                    and candidate.get("physical_pages", []) == hybrid["physical_pages"]
                    and candidate.get("physical_column") == hybrid["physical_column"]
                    for candidate, hybrid in zip(candidates, hybrid_refs)
                )
                alignment_validation = {
                    "candidate_count_identical": len(hybrid_refs) == len(candidates),
                    "reference_ids_raw_text_and_physical_locators_identical_in_order": aligned,
                    "section_found_identical": hybrid_output.get("section_found") == prior.get("section_found"),
                    "section_start_page_identical": hybrid_output.get("section_start_page") == prior.get("section_start_page"),
                    "all_invariants_pass": aligned and len(hybrid_refs) == len(candidates)
                    and hybrid_output.get("section_found") == prior.get("section_found")
                    and hybrid_output.get("section_start_page") == prior.get("section_start_page"),
                }
                if not alignment_validation["all_invariants_pass"]:
                    raise RuntimeError(f"Hybrid AnyStyle changed TesisMCP segmentation/locators for {document['id']}")
                review = union_review if document["id"] == "udep_2025" else None
                stages = score_stages(document, hybrid_output,
                                      engine="tesismcp_local_segmentation+anystyle_fields",
                                      union_review=review)

            baseline_stages = baseline_docs[document["id"]]["engines"]["tesismcp_light"].get("stages")
            records.append({
                "id": document["id"],
                "input": {"pdf_path": document["path"],
                          "pdf_sha256": baseline_docs[document["id"]]["sha256"],
                          "physical_pages": baseline_docs[document["id"]]["physical_page_count_pdfinfo"],
                          "segmentation_candidate_count": len(candidates),
                          "candidate_text_characters": sum(map(len, candidate_texts)),
                          "field_parser_input": "existing TesisMCP candidate raw_text only; no full-document finder",
                          "preserved_fields": ["section_found", "section_start_page", "reference_id", "raw_text",
                                               "physical_page", "physical_pages", "physical_column"]},
                "anystyle": parsed_record,
                "baseline_tesismcp_stage_metrics": baseline_stages,
                "hybrid_stage_metrics": stages,
                "alignment_validation": alignment_validation,
                "hybrid_output": hybrid_output,
            })

    result = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "experiment": "AnyStyle field parser over each existing TesisMCP candidate; section detection and segmentation remain TesisMCP-owned",
        "baseline_file": str(args.baseline.relative_to(ROOT)) if args.baseline.is_relative_to(ROOT) else str(args.baseline),
        "baseline_sha256": sha256_file(args.baseline),
        "replayed_measurement_file": str(args.reuse_measurement.relative_to(ROOT))
        if args.reuse_measurement and args.reuse_measurement.is_relative_to(ROOT)
        else str(args.reuse_measurement) if args.reuse_measurement else None,
        "any_style": {"image": args.image,
                      "image_id": image.get("Id") or image.get("image_id"),
                      "repo_digests": image.get("RepoDigests") or image.get("repo_digests", []),
                      "created": image.get("Created") or image.get("created"), "network": "none",
                      "memory_limit": "1g", "cpu_limit": 2,
                      "sample_interval_seconds": 0.1,
                      "measurement_scope": "docker CLI + container startup + per-candidate parsing; no model or image build time"},
        "documents": records,
        "limitations": [
            "This experiment does not re-test section detection, segmentation, raw extraction, or physical page attribution.",
            "AnyStyle receives candidate text locally in a network-disabled container; no PDF or excerpt is sent to an external service.",
            "Field score is exact under the stored gold rules; parsing quality outside the transcribed fields is not established.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "documents": len(records),
                      "statuses": {row["id"]: row["anystyle"]["status"] for row in records}}, ensure_ascii=False))
    return 0 if all(row["anystyle"]["status"] == "MEASURED" for row in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
