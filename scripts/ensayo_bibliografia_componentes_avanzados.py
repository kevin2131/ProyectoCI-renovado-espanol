#!/usr/bin/env python3
"""Measure local pypdf DOI links and an isolated OpenParse layout probe."""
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
from evaluar_bibliografia_etapas import GOLD, score_stages

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_evaluacion_bibliografia_etapas_2026-11-12.json"
EXPERIMENT_PYTHON = Path("/tmp/tesismcp-bib-extras/bin/python")


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def measure_json(command: list[str], *, timeout: int = 300) -> dict:
    sample = run_sampled(command, timeout=timeout)
    result = parse_output(sample, label="advanced_bibliography_probe")
    return result


def experiment_package_metadata(python: Path) -> list[dict]:
    inspect_metadata = (
        "import importlib.metadata as m,json; names=['openparse','pypdf','pymupdf','pymupdf-layout',"
        "'pymupdf4llm','pdfminer.six','tiktoken']; out=[]; "
        "[(lambda d,n: out.append({'name':d.metadata.get('Name',n),'version':d.version,"
        "'license':d.metadata.get('License'),'license_expression':d.metadata.get('License-Expression'),"
        "'requires_dist':d.requires or []}))(m.distribution(n),n) for n in names if any(x.metadata.get('Name','').casefold()==n.casefold() for x in m.distributions())]; "
        "print(json.dumps(out))"
    )
    result = subprocess.run([str(python), "-I", "-c", inspect_metadata], capture_output=True,
                            text=True, check=True, timeout=30)
    return json.loads(result.stdout)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_bibliografia_extras_2026-11-12.json")
    parser.add_argument("--experiment-python", type=Path, default=EXPERIMENT_PYTHON)
    args = parser.parse_args()
    if not args.experiment_python.is_file():
        raise SystemExit(f"isolated experiment Python is missing: {args.experiment_python}")

    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    baseline_docs = {row["id"]: row for row in baseline["documents"]}
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    gold_docs = {row["id"]: row for row in gold["documents"]}
    records = []

    with tempfile.TemporaryDirectory(prefix="tesismcp-pypdf-links-") as tmp:
        temp_root = Path(tmp)
        for document in gold["documents"]:
            path = ROOT / document["path"]
            candidates = baseline_docs[document["id"]]["engines"]["tesismcp_light"]["output"]["references"]
            candidates_path = temp_root / f"{document['id']}.candidates.json"
            candidates_path.write_text(json.dumps(candidates, ensure_ascii=False), encoding="utf-8")
            command = [str(args.experiment_python), "-I",
                       str(ROOT / "scripts/bibliografia_pypdf_links_probe.py"),
                       str(path), str(candidates_path)]
            pypdf_result = measure_json(command)
            payload = pypdf_result.get("result") if pypdf_result.get("status") == "MEASURED" else None
            records.append({"id": document["id"], "pdf_path": document["path"],
                            "pdf_sha256": file_sha(path), "physical_pages": document["physical_pages"],
                            "pypdf": pypdf_result, "summary": {
                                "doi_link_annotation_count": payload.get("doi_link_annotation_count") if payload else None,
                                "links": payload.get("links", []) if payload else []}})

    multicolumn = next(item for item in gold["documents"] if item["id"] == "cogwriter_2025")
    path = ROOT / multicolumn["path"]
    local_command = [str(ROOT / ".venv/bin/python"), "-I",
                     str(ROOT / "scripts/bibliografia_current_fallback_probe.py"), str(path)]
    local_measured = measure_json(local_command)
    local_output = local_measured.get("result") if local_measured.get("status") == "MEASURED" else None

    openparse_command = [str(args.experiment_python), "-I",
                         str(ROOT / "scripts/bibliografia_openparse_layout_probe.py"), str(path)]
    openparse_measured = measure_json(openparse_command, timeout=300)
    openparse_output = openparse_measured.get("result") if openparse_measured.get("status") == "MEASURED" else None
    if openparse_output:
        section_output = openparse_output.get("extraction", {})
        openparse_measured["stage_metrics"] = score_stages(
            gold_docs[multicolumn["id"]], section_output,
            engine="openparse_noop_pdfminer_layout+tesismcp_segmenter")
    if local_output:
        local_measured["stage_metrics"] = score_stages(
            gold_docs[multicolumn["id"]], local_output, engine="tesismcp_current_pdfplumber_fallback")

    result = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "baseline_file": str(args.baseline.relative_to(ROOT)) if args.baseline.is_relative_to(ROOT) else str(args.baseline),
        "baseline_sha256": file_sha(args.baseline),
        "experiment_environment": {"python": subprocess.run([str(args.experiment_python), "-V"],
                                                               capture_output=True, text=True).stdout.strip(),
                                   "venv_path": str(args.experiment_python.parent.parent),
                                   "pip_network_used_for_install_only": True,
                                   "document_processing_network": "none by probe; no API/model calls",
                                   "sampling_interval_seconds": 0.1,
                                   "package_metadata": experiment_package_metadata(args.experiment_python)},
        "pypdf_documents": records,
        "multicolumn_comparison": {
            "document_id": multicolumn["id"], "pdf_sha256": file_sha(path),
            "gold_reference_n": len(multicolumn["references"]),
            "tesismcp_current_fallback": local_measured,
            "openparse_layout": openparse_measured,
            "interpretation": "The OpenParse probe reuses the local TesisMCP section/segmentation code over OpenParse text nodes ordered by physical page and geometric columns. It does not use the PDFPlumber fallback in that arm.",
        },
        "limitations": [
            "pypdf finds link targets, but a URI does not prove that its target is the citation's true DOI.",
            "A same-page-only candidate association is reported as a hypothesis, not a verified DOI or a confirmed reference mapping.",
            "OpenParse uses processing_pipeline=None because its default token counter attempts to fetch cl100k_base; the default pipeline was not run offline.",
            "An exploratory default-pipeline invocation failed while resolving the static cl100k_base tokenizer at openaipublic.blob.core.windows.net; the DNS request contained no PDF or extracted text and produced no measured parse result.",
            "No PDFs or extracted text were sent to a remote service; no OCR or registry validation was used.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output),
                      "pypdf_statuses": {row["id"]: row["pypdf"]["status"] for row in records},
                      "openparse_status": openparse_measured["status"],
                      "current_fallback_status": local_measured["status"]}, ensure_ascii=False))
    return 0 if all(row["pypdf"]["status"] == "MEASURED" for row in records) and local_measured["status"] == "MEASURED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
