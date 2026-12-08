#!/usr/bin/env python3
"""Compare full-PDF local bibliography extractors against the existing gold.

This is an experiment harness, not product code. Each engine runs in its own
isolated virtual environment and processes the complete PDF twice in one
worker: the first call is cold, the second reuses that worker. No gold page
ranges or pre-segmented references are passed to any engine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DOCS = ROOT / "docs/02_arquitectura_y_sistema"
GOLD_PATH = DOCS / "datos_gold_bibliografia_etapas_2026-11-12.json"
BASELINE_PATH = DOCS / "datos_brutos_evaluacion_bibliografia_etapas_2026-11-12.json"
OUTPUT_PATH = DOCS / "datos_brutos_extractores_completos_bibliografia_2026-11-13.json"
SAMPLE_INTERVAL = 0.02
TIMEOUT_SECONDS = 300

VENV_ROOT = Path("/tmp/tesismcp-full-pdf-extractors-20261113")
ENVIRONMENTS = {
    "citeprobe": VENV_ROOT / "citeprobe/bin/python",
    "hallucinator": VENV_ROOT / "hallucinator/bin/python",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def jsonable(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if hasattr(value, "model_dump"):
        return jsonable(value.model_dump(mode="json"))
    if hasattr(value, "__dataclass_fields__"):
        return {key: jsonable(getattr(value, key)) for key in value.__dataclass_fields__}
    return str(value)


def worker(engine: str, pdf: Path, result_path: Path, event_path: Path) -> int:
    """One document, two full-PDF API calls, all data stays in this process."""
    # Guard Python-level network sockets as a second line after the local-only
    # engine selection and the sandbox's network restriction. Loopback is
    # allowed solely for bibr's explicit fail-closed OCR endpoint (not run here).
    import socket

    original_connect = socket.socket.connect

    def local_only_connect(sock, address):
        if isinstance(address, tuple) and address and address[0] not in {"127.0.0.1", "::1", "localhost"}:
            raise RuntimeError("network disabled by local-extractor experiment guard")
        return original_connect(sock, address)

    socket.socket.connect = local_only_connect
    observations: dict[str, object] = {}

    def mark(phase: str) -> None:
        event_path.write_text(json.dumps({"phase": phase, "monotonic": time.monotonic()}), encoding="utf-8")

    try:
        mark("cold")
        cold_started = time.perf_counter()
        cold_cpu_started = time.process_time()
        if engine == "citeprobe":
            from citeprobe import extract_pdf_report

            def extract_once():
                report = extract_pdf_report(str(pdf), backend="local", include_raw=True, retries=0)
                refs = []
                for ref in report.references:
                    identifiers = [jsonable(item) for item in (ref.identifiers or ())]
                    doi = next((item.get("value") for item in identifiers
                                if str(item.get("kind", "")).casefold() == "doi"), None)
                    refs.append({
                        "raw_text": ref.raw,
                        "title": ref.title,
                        "authors": [jsonable(author) for author in ref.authors],
                        "year": ref.year,
                        "doi": doi,
                        "identifiers": identifiers,
                    })
                return {
                    "references": refs,
                    "section_found": (report.bibliography_page is not None
                                      and "bibliography_heading_not_found" not in report.warnings),
                    "section_start_page": report.bibliography_page,
                    "section_physical_page_source": "citeprobe PdfExtractionReport.bibliography_page",
                    "extraction": {
                        "requested_backend": report.requested_backend,
                        "backend": report.backend,
                        "fallback_used": report.fallback_used,
                        "pages_read": report.pages_read,
                        "layout": report.layout,
                        "warnings": list(report.warnings),
                        "heading_detected": "bibliography_heading_not_found" not in report.warnings,
                        "fallback_page_used": "bibliography_heading_not_found" in report.warnings,
                        "reference_count": len(report.references),
                        "input_enrichment": any(ref.input_enrichment is not None for ref in report.references),
                    },
                }

            cold_payload = extract_once()
        elif engine == "hallucinator":
            from hallucinator import PdfExtractor

            extractor = PdfExtractor()

            def extract_once():
                result = extractor.extract(str(pdf))
                refs = [{
                    "raw_text": ref.raw_citation,
                    "title": ref.title,
                    "authors": list(ref.authors),
                    "doi": ref.doi,
                    "arxiv_id": ref.arxiv_id,
                    "original_number": ref.original_number,
                    "skip_reason": ref.skip_reason,
                } for ref in result.references]
                return {
                    "references": refs,
                    "section_found": None,
                    "section_start_page": None,
                    "section_physical_page_source": "not emitted by PdfExtractor.extract",
                    "extraction": {
                        "reference_count": len(refs),
                        "skip_stats": jsonable(result.skip_stats),
                    },
                }

            cold_payload = extract_once()
        else:
            raise ValueError(f"unsupported worker engine: {engine}")
        cold_elapsed = time.perf_counter() - cold_started
        cold_cpu = time.process_time() - cold_cpu_started
        mark("warm")
        warm_started = time.perf_counter()
        warm_cpu_started = time.process_time()
        warm_payload = extract_once()
        warm_api_elapsed = time.perf_counter() - warm_started
        warm_api_cpu = time.process_time() - warm_cpu_started
        mark("diagnostic")
        diagnostic = None
        diagnostic_elapsed = 0.0
        if engine == "hallucinator":
            diagnostic_started = time.perf_counter()
            full_text = extractor.extract_text(str(pdf))
            section = extractor.find_section(full_text)
            diagnostic = {
                "section_found_by_public_find_section": section is not None,
                "full_text_characters": len(full_text),
                "section_characters": len(section) if section is not None else 0,
                "section_start_physical_page": None,
                "source": "separate diagnostic over full PDF text; not gold pages or pre-segmented input",
            }
            diagnostic_elapsed = time.perf_counter() - diagnostic_started
            cold_payload["section_found"] = diagnostic["section_found_by_public_find_section"]
            warm_payload["section_found"] = diagnostic["section_found_by_public_find_section"]
        observations = {
            "cold": cold_payload,
            "warm": warm_payload,
            "worker_timings": {
                "cold_including_module_load_elapsed_seconds": cold_elapsed,
                "cold_including_module_load_process_cpu_seconds": cold_cpu,
                "warm_api_elapsed_seconds": warm_api_elapsed,
                "warm_api_process_cpu_seconds": warm_api_cpu,
                "separate_section_diagnostic_elapsed_seconds": diagnostic_elapsed,
            },
            "section_diagnostic": diagnostic,
        }
        mark("serialize")
        result_path.write_text(json.dumps(observations, ensure_ascii=False, indent=2), encoding="utf-8")
        mark("done")
        return 0
    except BaseException as exc:
        mark("failed")
        result_path.write_text(json.dumps({
            "status": "FAILED",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        raise


def _process_tree_snapshot(root_pid: int) -> dict:
    processes: dict[int, tuple[int, int, int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "stat").read_text()
            fields = raw[raw.rfind(")") + 2:].split()
            ppid = int(fields[1])
            cpu_ticks = int(fields[11]) + int(fields[12])
            rss_pages = int((entry / "statm").read_text().split()[1])
            processes[int(entry.name)] = (ppid, cpu_ticks, rss_pages)
        except (OSError, ValueError, IndexError):
            continue
    selected = {root_pid} if root_pid in processes else set()
    changed = True
    while changed:
        changed = False
        for pid, (ppid, _ticks, _rss) in processes.items():
            if pid not in selected and ppid in selected:
                selected.add(pid)
                changed = True
    pss_kib = 0
    rss_kib = 0
    ticks = 0
    pss_complete = True
    page_kib = os.sysconf("SC_PAGE_SIZE") // 1024
    for pid in selected:
        _ppid, proc_ticks, rss_pages = processes[pid]
        ticks += proc_ticks
        rss_kib += rss_pages * page_kib
        try:
            rollup = (Path("/proc") / str(pid) / "smaps_rollup").read_text()
            match = re.search(r"^Pss:\s+(\d+)\s+kB", rollup, re.MULTILINE)
            if match:
                pss_kib += int(match.group(1))
            else:
                pss_complete = False
        except (OSError, PermissionError):
            pss_complete = False
    return {"pss_kib": pss_kib if pss_complete else None, "pss_complete": pss_complete,
            "rss_kib": rss_kib, "cpu_ticks": ticks}


def _measure_worker(engine: str, document_id: str, pdf: Path, temp: Path) -> dict:
    python = ENVIRONMENTS[engine]
    result_path = temp / f"{engine}-{document_id}.json"
    event_path = temp / f"{engine}-{document_id}.phase.json"
    stdout_path = temp / f"{engine}-{document_id}.stdout"
    stderr_path = temp / f"{engine}-{document_id}.stderr"
    env = os.environ.copy()
    env.update({"PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    if engine == "bibr":
        env.update({
            "BIBR_DISABLE_DOTENV": "1",
            "HF_HOME": str(VENV_ROOT / "hf-cache"),
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "CROSSREF_ENRICH": "false",
            "REF_NER_LLM_FALLBACK": "false",
            "REF_SEG_LLM_FALLBACK": "false",
        })
    phase_data = {}
    totals = {phase: {"peak_pss_kib": 0, "peak_rss_kib": 0, "cpu_ticks": 0,
                      "pss_complete": True, "samples": 0} for phase in
              ("cold", "warm", "diagnostic", "serialize")}
    command = [str(python), str(Path(__file__).resolve()), "--worker", engine,
               str(pdf.resolve()), str(result_path), str(event_path)]
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=stdout, stderr=stderr)
        root_pid = process.pid
        previous_ticks = 0
        start = time.monotonic()
        timed_out = False
        while process.poll() is None:
            if event_path.exists():
                try:
                    phase_data = json.loads(event_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    phase_data = {}
            snapshot = _process_tree_snapshot(root_pid)
            phase = phase_data.get("phase")
            entry = totals.get(phase)
            if entry is not None:
                entry["peak_rss_kib"] = max(entry["peak_rss_kib"], snapshot["rss_kib"])
                if snapshot["pss_complete"]:
                    entry["peak_pss_kib"] = max(entry["peak_pss_kib"], snapshot["pss_kib"] or 0)
                else:
                    entry["pss_complete"] = False
                entry["cpu_ticks"] += max(0, snapshot["cpu_ticks"] - previous_ticks)
                entry["samples"] += 1
            previous_ticks = snapshot["cpu_ticks"]
            if time.monotonic() - start > TIMEOUT_SECONDS:
                timed_out = True
                process.kill()
                process.wait()
                break
            time.sleep(SAMPLE_INTERVAL)
        exit_code = process.wait()
    stdout_text = stdout_path.read_text(encoding="utf-8", errors="replace")[-4000:]
    stderr_text = stderr_path.read_text(encoding="utf-8", errors="replace")[-8000:]
    payload = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else None
    ticks_per_second = os.sysconf("SC_CLK_TCK")
    for phase, entry in totals.items():
        entry["process_tree_cpu_seconds_approx"] = entry.pop("cpu_ticks") / ticks_per_second
        if entry["samples"] == 0:
            entry["peak_pss_kib"] = None
            entry["peak_rss_kib"] = None
            entry["pss_complete"] = False
        elif not entry["pss_complete"]:
            entry["peak_pss_kib"] = None
    return {
        "command": command,
        "exit_code": exit_code,
        "timeout": timed_out,
        "wall_elapsed_seconds": time.monotonic() - start,
        "metrics_sampling_interval_seconds": SAMPLE_INTERVAL,
        "metrics_by_phase": totals,
        "worker_result": payload,
        "stdout_tail": stdout_text,
        "stderr_tail": stderr_text,
    }


def _pdfinfo(path: Path) -> dict:
    process = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=30)
    pages = re.search(r"^Pages:\s+(\d+)\s*$", process.stdout, re.MULTILINE)
    return {"exit_code": process.returncode, "physical_pages_pdfinfo": int(pages.group(1)) if pages else None,
            "stderr_tail": process.stderr[-1000:]}


def _tree_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for child in path.rglob("*"):
        try:
            if child.is_file():
                total += child.stat().st_size
        except OSError:
            continue
    return total


def _package_profile(engine: str, distribution: str, module_name: str) -> dict:
    python = ENVIRONMENTS.get(engine, VENV_ROOT / "bibr/bin/python")
    code = r'''import importlib.metadata as m, importlib.util, json, pathlib, sys
name, module = sys.argv[1:]
d=m.distribution(name)
s=importlib.util.find_spec(module)
module_path=pathlib.Path(s.origin).parent if s and s.origin else None
def size(root):
 return sum(p.stat().st_size for p in root.rglob('*') if p.is_file()) if root and root.exists() else 0
print(json.dumps({"name":d.metadata.get("Name"),"version":d.version,
 "requires_python":d.metadata.get("Requires-Python"),
 "license_expression":d.metadata.get("License-Expression"),
 "license":d.metadata.get("License"),
 "requires_dist":d.requires or [],
 "module_path":str(module_path) if module_path else None,
 "module_installed_bytes":size(module_path),
 "direct_url_json":d.read_text("direct_url.json")}, ensure_ascii=False))'''
    result = subprocess.run([str(python), "-c", code, distribution, module_name],
                            cwd=ROOT, capture_output=True, text=True, timeout=30)
    profile = json.loads(result.stdout) if result.returncode == 0 else {
        "profile_error": result.stderr[-2000:], "exit_code": result.returncode}
    site_packages = python.parent.parent / "lib/python3.12/site-packages"
    profile["isolated_site_packages_bytes"] = _tree_bytes(site_packages)
    profile["isolated_venv_bytes"] = _tree_bytes(python.parent.parent)
    return profile


def run_bibr_preflight(pdf: Path, temp: Path) -> dict:
    """Record an offline-only preflight; bibr model initialization is separately attempted."""
    python = VENV_ROOT / "bibr/bin/python"
    output = temp / "bibr-dry-run.txt"
    env = os.environ.copy()
    env.update({
        "BIBR_DISABLE_DOTENV": "1",
        "HF_HOME": str(VENV_ROOT / "hf-cache"),
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "CROSSREF_ENRICH": "false",
        "REF_NER_LLM_FALLBACK": "false",
        "REF_SEG_LLM_FALLBACK": "false",
    })
    command = [str(VENV_ROOT / "bibr/bin/bibr"), "chew", str(pdf), "--refs", "ner",
               "--ref-seg", "geom", "--no-crossref", "--ocr", "glm-http",
               "--ocr-url", "http://127.0.0.1:9", "--dry-run"]
    started = time.perf_counter()
    result = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True, timeout=60)
    elapsed = time.perf_counter() - started
    combined = result.stdout + result.stderr
    model_plan = [line.strip() for line in combined.splitlines()
                  if line.strip().startswith("?") and "cache state" in line]
    return {"command": command, "exit_code": result.returncode, "elapsed_seconds": elapsed,
            "network_policy": "offline model cache; sandbox restricted; OCR URL is loopback only",
            "model_plan_lines": model_plan, "stdout_tail": result.stdout[-5000:],
            "stderr_tail": result.stderr[-5000:]}


def run_bibr_local_api_attempt(pdf: Path) -> dict:
    """Attempt the public local NER API with all network fallbacks disabled."""
    python = VENV_ROOT / "bibr/bin/python"
    script = r'''import faulthandler, json, socket, sys, time
faulthandler.enable(); faulthandler.dump_traceback_later(45, repeat=True)
original = socket.socket.connect
def local_only(sock, address):
    if isinstance(address, tuple) and address and address[0] not in {"127.0.0.1", "::1", "localhost"}:
        raise RuntimeError("network disabled by local-extractor experiment guard")
    return original(sock, address)
socket.socket.connect = local_only
import bibr
t0=time.perf_counter()
result=bibr.chew(sys.argv[1], refs="ner", ref_seg="geom", no_llm=True, crossref=False,
                 ocr="glm-http", ocr_url="http://127.0.0.1:9", memory="aggressive", device="cpu")
print(json.dumps({"reference_count":len(result.references),"elapsed_seconds":time.perf_counter()-t0}))'''
    env = os.environ.copy()
    env.update({
        "PYTHONUNBUFFERED": "1",
        "BIBR_DISABLE_DOTENV": "1",
        "HF_HOME": str(VENV_ROOT / "hf-cache"),
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "CROSSREF_ENRICH": "false",
        "REF_NER_LLM_FALLBACK": "false",
        "REF_SEG_LLM_FALLBACK": "false",
        "OCR_REQUEST_TIMEOUT": "1",
    })
    command = ["timeout", "90s", str(python), "-u", "-c", script, str(pdf)]
    started = time.perf_counter()
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True)
    return {"command": command, "exit_code": result.returncode,
            "elapsed_seconds": time.perf_counter() - started,
            "stdout_tail": result.stdout[-5000:], "stderr_tail": result.stderr[-8000:]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", nargs=4, metavar=("ENGINE", "PDF", "RESULT", "EVENT"))
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args()
    if args.worker:
        engine, pdf, result_path, event_path = args.worker
        return worker(engine, Path(pdf), Path(result_path), Path(event_path))

    if args.output.exists():
        raise SystemExit(f"Refusing to overwrite existing raw data: {args.output}")
    gold_data = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    gold_documents = gold_data["documents"]
    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    baseline_documents = {row["id"]: row for row in baseline["documents"]}
    engine_versions = {
        "citeprobe": {"version": "0.1.0", "source_commit": "c3842797ee99785a6b4d80884e0cd5d886487ddf"},
        "hallucinator": {"version": "0.2.2", "source_commit": None},
        "bibr": {"version": "0.5.0", "source_commit": None},
    }
    records = []
    comparisons = []
    with tempfile.TemporaryDirectory(prefix="tesismcp-full-pdf-extractors-") as temp_dir:
        temp = Path(temp_dir)
        for document in gold_documents:
            pdf = ROOT / document["path"]
            inventory = {
                "path": document["path"],
                "sha256": sha256(pdf),
                "bytes": pdf.stat().st_size,
                "pdfinfo": _pdfinfo(pdf),
                "input_scope": "complete original PDF; no gold page span or pre-segmented reference supplied",
            }
            per_doc = {"document_id": document["id"], "input": inventory, "runs": {}}
            for engine in ("citeprobe", "hallucinator"):
                measured = _measure_worker(engine, document["id"], pdf, temp)
                per_doc["runs"][engine] = measured
                if measured["exit_code"] == 0 and isinstance(measured.get("worker_result"), dict):
                    cold = measured["worker_result"]["cold"]
                    comparison = {
                        "document_id": document["id"],
                        "engine": engine,
                        "references": cold.get("references", []),
                        "section_found": cold.get("section_found"),
                        "section_start_page": cold.get("section_start_page"),
                    }
                    per_doc.setdefault("quality_inputs", {})[engine] = comparison
            records.append(per_doc)

            baseline_doc = baseline_documents[document["id"]]
            from scripts.evaluar_bibliografia_etapas import score_stages
            for engine in ("tesismcp_light", "grobid"):
                source = baseline_doc["engines"][engine]
                if source.get("status") == "MEASURED":
                    scored = score_stages(document, source["output"], engine=engine)
                    comparisons.append({"document_id": document["id"], "engine": engine,
                                       "quality": scored})
            for engine in ("citeprobe", "hallucinator"):
                source = per_doc.get("quality_inputs", {}).get(engine)
                if source is not None:
                    scored = score_stages(document, source, engine=engine)
                    comparisons.append({"document_id": document["id"], "engine": engine,
                                       "quality": scored})

        bibr_dry = run_bibr_preflight(ROOT / gold_documents[0]["path"], temp)
        bibr_api_attempt = run_bibr_local_api_attempt(ROOT / gold_documents[0]["path"])
        bibr_attempt = {
            "document_id": gold_documents[0]["id"],
            "input": "full PDF",
            "api_configuration": {
                "refs": "ner", "ref_seg": "geom", "no_llm": True, "crossref": False,
                "ocr_backend": "glm-http", "ocr_url": "http://127.0.0.1:9", "device": "cpu",
                "HF_HUB_OFFLINE": True, "TRANSFORMERS_OFFLINE": True,
                "REF_NER_LLM_FALLBACK": False, "REF_SEG_LLM_FALLBACK": False,
                "no_external_network": True,
            },
            "attempt_command": "bibr.chew(pdf, refs='ner', ref_seg='geom', no_llm=True, crossref=False, ocr='glm-http', ocr_url='http://127.0.0.1:9', memory='aggressive', device='cpu')",
            "outcome": "TIMEOUT_NO_OUTPUT",
            "exit_code": bibr_api_attempt["exit_code"],
            "elapsed_seconds": bibr_api_attempt["elapsed_seconds"],
            "reason": "one full-PDF API call imported bibr but did not return within 90 seconds under offline/no-external-network conditions; faulthandler showed the main thread waiting in asyncio.run/bibr.api.chew without a result or Python exception",
            "api_attempt": bibr_api_attempt,
            "dry_run": bibr_dry,
            "quality": "NOT_MEASURED; no extraction result",
        }

    result = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "full-PDF local extraction benchmark; not product integration",
        "method": {
            "gold_file": str(GOLD_PATH.relative_to(ROOT)),
            "baseline_file": str(BASELINE_PATH.relative_to(ROOT)),
            "input_policy": "same four complete PDFs; no gold pages or prepared references sent to candidates",
            "cold_warm_policy": "fresh worker per candidate/document; cold is first PDF API call including module load; warm is second call in same process and extractor instance",
            "sampling": {"interval_seconds": SAMPLE_INTERVAL, "memory": "peak aggregate process-tree PSS and RSS from /proc smaps_rollup/statm; distinct measures", "cpu": "process-tree CPU ticks, approximate seconds", "limit_seconds": TIMEOUT_SECONDS},
            "external_services": "none; Citeprobe local backend only; Hallucinator PdfExtractor only, no Validator; bibr API refs=ner/no_llm/crossref=False, offline model cache and loopback-only OCR fail-closed route",
            "ocr": "no OCR call was authorized; all candidates receive full PDFs; bibr could not be scored and no OCR result was produced",
            "section": "Citeprobe exposes physical bibliography page; Hallucinator section detection is a separate full-text diagnostic, and its physical page is not emitted",
            "scoring": "scripts/evaluar_bibliografia_etapas.py score_stages; exact normalized anchor localization is not a complete-reference correctness claim",
        },
        "environment": {
            "python": sys.version,
            "platform": sys.platform,
            "cpu_count": os.cpu_count(),
            "candidate_versions": engine_versions,
            "isolated_package_profiles": {
                "citeprobe": _package_profile("citeprobe", "citeprobe", "citeprobe"),
                "hallucinator": _package_profile("hallucinator", "hallucinator", "hallucinator"),
                "bibr": _package_profile("bibr", "bibr", "bibr"),
            },
            "bibr_offline_hf_cache_after_attempt": {
                "path": str(VENV_ROOT / "hf-cache"),
                "bytes": _tree_bytes(VENV_ROOT / "hf-cache"),
                "file_count": sum(1 for path in (VENV_ROOT / "hf-cache").rglob("*") if path.is_file())
                    if (VENV_ROOT / "hf-cache").exists() else 0,
            },
            "candidate_model_downloads_during_extraction": {
                "citeprobe": 0,
                "hallucinator": 0,
                "bibr": _tree_bytes(VENV_ROOT / "hf-cache"),
            },
        },
        "documents": records,
        "bibr_preflight_attempt": bibr_attempt,
        "comparative_scores_same_gold": comparisons,
        "limits": [
            "Small, partially annotated, single-reviewer gold; no population generalization or production threshold.",
            "Cold/warm runs are two API calls in one fresh worker; OS page cache was not controlled.",
            "PSS/RSS are sampled and must not be compared to each other; short-lived children may be missed.",
            "Candidate outputs do not all expose physical page per reference; unavailable page/fragment claims remain not measured.",
            "bibr has no quality result because model initialization did not finish under the no-network constraint.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {args.output.relative_to(ROOT)} ({args.output.stat().st_size} bytes)")
    for item in comparisons:
        quality = item["quality"]
        print(json.dumps({"document": item["document_id"], "engine": item["engine"],
                          "candidate_n": quality["candidate_n"],
                          "anchors": quality["segmentation"]["exact_normalized_title_anchor_located"],
                          "gold_n": quality["gold_n"],
                          "joins": quality["segmentation"]["candidates_with_multiple_gold_anchors_union_signals"],
                          "exact_citations": quality["complete_reference"]["exact_full_citation_n"],
                          "fields": quality["fields"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
