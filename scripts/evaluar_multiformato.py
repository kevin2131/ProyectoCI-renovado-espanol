#!/usr/bin/env python3
"""Benchmark local, reproducible y no destructivo del corpus multiformato B7.

Uso: python scripts/evaluar_multiformato.py /ruta/al/corpus --output /tmp/b7.json
No sube archivos ni interpreta corrección científica. Los originales no se modifican.
"""

import argparse
import hashlib
import json
import mimetypes
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_DEBUG", "1")
import django  # noqa: E402
django.setup()

from thesis.integraciones.pdf import extraer_paginas  # noqa: E402
from thesis.integraciones.multiformato import extraer_documento_ofimatica  # noqa: E402
from thesis.servicios.errores import ErrorDominio  # noqa: E402


SUPPORTED = {".pdf", ".docx", ".pptx", ".xlsx"}


def inspeccionar_archivo(path: Path) -> dict:
    resumen_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    started = time.perf_counter()
    details: dict = {}
    estado = "OK"
    try:
        if path.suffix.lower() == ".pdf":
            cantidad_paginas, paginas = extraer_paginas(path)
            details = {
                "physical_pages": cantidad_paginas,
                "pages_with_extractable_digital_text": len(paginas),
                "pages_without_extractable_digital_text": max(0, cantidad_paginas - len(paginas)),
                "text_characters": sum(len(text) for _, text in paginas),
                "selective_ocr_indicated": len(paginas) < cantidad_paginas,
                "locator_level": "physical_page",
                "extractor": "Poppler pdfinfo+pdftotext",
                "ocr_executed": False,
            }
        else:
            segmentos, metadatos = extraer_documento_ofimatica(path, path.suffix.lower())
            details = {
                **metadatos,
                "text_segments": sum(bool(item["text"].strip()) for item in segmentos),
                "text_characters": sum(len(item["text"]) for item in segmentos),
                "image_references": sum(item["kind"] == "IMAGE_REFERENCE" for item in segmentos),
                "locators_sample": [item["locator_json"] for item in segmentos[:10]],
            }
    except (ErrorDominio, OSError, ValueError) as exc:
        estado = "FAILED"
        details = {"error_code": getattr(exc, "code", "LOCAL_IO_ERROR"), "error": str(exc)}
    return {
        "filename": path.name,
        "extension": path.suffix.lower(),
        "mime_type_guess": mimetypes.guess_type(path.name)[0],
        "size_bytes": path.stat().st_size,
        "sha256": resumen_hash,
        "status": estado,
        "elapsed_seconds": round(time.perf_counter() - started, 6),
        "details": details,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path, help="Directorio con documentos de evaluación")
    parser.add_argument("--output", type=Path, required=True, help="Ruta donde guardar JSON del benchmark")
    args = parser.parse_args()
    corpus = args.corpus.expanduser().resolve()
    if not corpus.is_dir():
        parser.error("corpus debe ser un directorio local existente")
    archivos = sorted(path for path in corpus.iterdir() if path.is_file() and path.suffix.lower() in SUPPORTED)
    report = {
        "benchmark": "TesisMCP B7 local multiformat",
        "corpus_path": str(corpus),
        "files_total": len(archivos),
        "scope": "Extracción estructural/recuento; sin evaluación de veracidad científica",
        "files": [inspeccionar_archivo(path) for path in archivos],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    failures = sum(item["status"] != "OK" for item in report["files"])
    print(json.dumps({"files_total": len(archivos), "failures": failures, "report": str(args.output)}))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
