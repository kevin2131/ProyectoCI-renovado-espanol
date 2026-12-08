#!/usr/bin/env python3
"""Run only the existing database-backed bibliography queue concurrency tests."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = [
    "backend/thesis/tests/test_trabajos_documentales.py::test_bibliography_concurrency_cap_does_not_block_other_document_kinds",
    "backend/thesis/tests/test_trabajos_documentales.py::test_simultaneous_bibliography_claims_never_exceed_one_running_worker",
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_concurrencia_bibliografia_2026-11-12.json")
    args = parser.parse_args()
    command = [str(ROOT / ".venv/bin/pytest"), "-q", *TESTS]
    environment = os.environ.copy()
    environment.update({"DJANGO_DEBUG": "1", "TESISMCP_URL_APLICACION": "http://127.0.0.1:8000",
                        "TESISMCP_BIBLIOGRAPHY_CROSSREF": "0", "PYTHONPATH": str(ROOT / "backend")})
    started = time.perf_counter()
    completed = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, text=True)
    elapsed = time.perf_counter() - started
    result = {"schema_version": 1, "created_at_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "PostgreSQL ephemeral tmpfs; two existing database-backed queue race tests; no PDF inference or sustained load test.",
              "database_url_source": "temporary PostgreSQL supplied by ensayo_concurrencia_bibliografia.sh",
              "command": command, "exit_code": completed.returncode, "elapsed_seconds": elapsed,
              "tests": TESTS, "stdout": completed.stdout, "stderr": completed.stderr[-6000:],
              "asserted_behavior": {"maximum_simultaneous_running_bibliography_jobs": 1,
                                     "other_document_kind_can_be_claimed": True,
                                     "sustained_throughput_measured": False}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "exit_code": completed.returncode,
                      "elapsed_seconds": elapsed}, ensure_ascii=False))
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
