#!/usr/bin/env python3
"""Evaluate refparse only on ARIA's unstructured-field failure cases."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ensayo_bibliografia_componentes import parse_output, run_sampled
from evaluar_bibliografia_etapas import GOLD, score_stages

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_evaluacion_bibliografia_etapas_2026-11-12.json"
HYBRID = ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_hibrido_anystyle_bibliografia_2026-11-12.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    experiment_python = Path("/tmp/tesismcp-bib-extras/bin/python")
    if not experiment_python.is_file():
        raise SystemExit(f"isolated experiment Python is missing: {experiment_python}")
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    baseline_doc = next(row for row in baseline["documents"] if row["id"] == "aria_2025")
    local = baseline_doc["engines"]["tesismcp_light"]["output"]
    candidates = local.get("references", [])
    gold_file = json.loads(GOLD.read_text(encoding="utf-8"))
    gold = next(row for row in gold_file["documents"] if row["id"] == "aria_2025")

    with tempfile.TemporaryDirectory(prefix="tesismcp-refparse-aria-") as temp_name:
        temp_root = Path(temp_name)
        candidate_path = temp_root / "aria-candidates.json"
        candidate_path.write_text(json.dumps(candidates, ensure_ascii=False), encoding="utf-8")
        command = [str(experiment_python), "-I",
                   str(ROOT / "scripts/bibliografia_refparse_probe.py"), str(candidate_path)]
        sample = run_sampled(command)
        measured = parse_output(sample, label="refparse:scopus")

    hybrid_doc = next(row for row in json.loads(HYBRID.read_text(encoding="utf-8"))["documents"]
                      if row["id"] == "aria_2025")
    output = None
    stages = None
    if measured["status"] == "MEASURED":
        parsed_rows = measured["result"].get("references", [])
        refs = []
        for index, candidate in enumerate(candidates):
            parsed = parsed_rows[index].get("parsed") if index < len(parsed_rows) else None
            parsed = parsed if isinstance(parsed, dict) else {}
            refs.append({
                "reference_id": candidate.get("reference_id"),
                "raw_text": candidate.get("raw_text", ""),
                "title": parsed.get("title") or "",
                "authors": [parsed["author"]] if parsed.get("author") else [],
                "year": parsed.get("year"),
                "doi": parsed.get("doi"),
                "physical_page": candidate.get("physical_page"),
                "physical_pages": candidate.get("physical_pages", []),
            })
        output = {"engine": "tesismcp_local_segmentation+refparse_scopus_fields",
                  "section_found": local.get("section_found"),
                  "section_start_page": local.get("section_start_page"),
                  "references": refs}
        stages = score_stages(gold, output, engine=output["engine"])

    metadata = subprocess.run(
        [str(experiment_python), "-I", "-c",
         "import importlib.metadata,json; d=importlib.metadata.distribution('refparse'); "
         "print(json.dumps({'version':d.version,'license':d.metadata.get('License'),"
         "'requires_dist':d.requires or [],'classifiers':[x for x in d.metadata.get_all('Classifier',[]) if 'License' in x or 'Development Status' in x]}))"],
        capture_output=True, text=True, check=True)
    result = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "ARIA only; the known local gap is structured title/author fields after candidate segmentation",
        "input": {"pdf_path": baseline_doc["path"], "pdf_sha256": baseline_doc["sha256"],
                  "physical_pages": baseline_doc["physical_page_count_pdfinfo"],
                  "candidate_count": len(candidates), "candidate_text_characters": sum(len(str(x.get("raw_text") or "")) for x in candidates),
                  "candidate_fields_preserved": ["reference_id", "raw_text", "physical_page", "physical_pages"]},
        "refparse": {"source": "scopus", "metadata": json.loads(metadata.stdout),
                     "network": "not used during parsing", "measurement": measured,
                     "stages": stages, "output": output},
        "baseline_tesismcp_stages": baseline_doc["engines"]["tesismcp_light"].get("stages"),
        "hybrid_anystyle_stages": hybrid_doc.get("hybrid_stage_metrics"),
        "baseline_sha256": sha256_file(BASELINE), "hybrid_sha256": sha256_file(HYBRID),
        "limitations": [
            "refparse documents Scopus, Web of Science, and CSSCI export strings; ARIA is a journal-style bibliography, not a Scopus export.",
            "Only the Scopus mode was measured because it is the documented mode that returns titles; the documented Web of Science mode omits titles.",
            "Gold author evaluation checks only exact lead-author presence, not the complete author list.",
        ],
    }
    path = ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_refparse_aria_bibliografia_2026-11-12.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(path), "status": measured["status"],
                      "parsed_nonempty_count": measured.get("result", {}).get("parsed_nonempty_count"),
                      "fields": {field: stages.get("fields", {}).get(field, {}).get("exact_on_unique")
                                 for field in ("title", "authors", "year", "doi")} if stages else None}, ensure_ascii=False))
    return 0 if measured["status"] == "MEASURED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
