"""OCR aislado sobre una copia derivada; el PDF original nunca se modifica."""

import os
import importlib.metadata
import importlib.util
import shutil
import subprocess
import sys
import csv
import io
import statistics
import tempfile
from pathlib import Path

from thesis.servicios.errores import ErrorDominio

OCR_TIMEOUT_SECONDS = int(os.getenv("TESISMCP_OCR_TIMEOUT_SECONDS", "1800"))
OCR_JOBS = int(os.getenv("TESISMCP_OCR_JOBS", "2"))
OCR_OPTIMIZE = int(os.getenv("TESISMCP_OCR_OPTIMIZE", "0"))
MAX_PAGINAS_OCR_POR_TRABAJO = int(os.getenv("TESISMCP_MAX_OCR_PAGES_PER_JOB", "50"))
if OCR_TIMEOUT_SECONDS <= 0 or OCR_JOBS <= 0 or MAX_PAGINAS_OCR_POR_TRABAJO <= 0 or OCR_OPTIMIZE not in range(4):
    raise RuntimeError("Timeout, trabajos y límite de páginas OCR deben ser positivos; TESISMCP_OCR_OPTIMIZE debe estar entre 0 y 3")


def _configuracion_tesseract(environment: dict[str, str], languages: str) -> tuple[str, list[str]]:
    executable = shutil.which("tesseract")
    if not executable:
        raise ErrorDominio("OCR_UNAVAILABLE", "Tesseract no está instalado en el servidor")
    try:
        disponible = subprocess.run(
            [executable, "--list-langs"], capture_output=True, text=True, check=True, timeout=15,
            env=environment,
        )
        version_local = subprocess.run(
            [executable, "--version"], capture_output=True, text=True, check=True, timeout=15,
            env=environment,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ErrorDominio("OCR_UNAVAILABLE", "No se pudo consultar la instalación de Tesseract") from exc

    installed = {
        linea.strip() for linea in disponible.stdout.splitlines()
        if linea.strip() and not linea.lower().startswith("list of available languages")
    }
    solicitado = languages.split("+")
    faltantes = [language for language in solicitado if language not in installed]
    if faltantes:
        raise ErrorDominio("OCR_UNAVAILABLE", f"Faltan idiomas de Tesseract: {', '.join(faltantes)}")

    linea_version = next((linea.strip() for linea in version_local.stdout.splitlines() if linea.strip()), "")
    if not linea_version:
        raise ErrorDominio("OCR_UNAVAILABLE", "Tesseract no informó su versión")

    preprocessing = ["--deskew"]
    if "osd" in installed:
        preprocessing.append("--rotate-pages")
    return linea_version, preprocessing


def crear_pdf_con_busqueda(original: Path, output: Path, *, pages: list[int] | None = None) -> dict:
    if importlib.util.find_spec("ocrmypdf") is None:
        raise ErrorDominio("OCR_UNAVAILABLE", "OCRmyPDF no está instalado en el servidor")
    languages = os.getenv("TESISMCP_OCR_LANGUAGES", "spa+eng")
    if not languages or any(not parte.isalpha() for parte in languages.split("+")):
        raise ErrorDominio("OCR_UNAVAILABLE", "TESISMCP_OCR_LANGUAGES es inválido")
    environment = os.environ.copy()
    local_tessdata = Path(__file__).resolve().parents[3] / "var" / "tessdata"
    if (local_tessdata / "spa.traineddata").is_file():
        environment.setdefault("TESSDATA_PREFIX", str(local_tessdata))
    version_tesseract, preprocessing = _configuracion_tesseract(environment, languages)
    if pages is not None and (not pages or any(not isinstance(pagina, int) or pagina < 1 for pagina in pages)):
        raise ErrorDominio("VALIDATION_ERROR", "La selección de páginas para OCR es inválida")
    argumentos_pagina = ["--pages", ",".join(map(str, sorted(set(pages))))] if pages is not None else []
    bandera_paginas_texto = "--force-ocr" if pages is not None else "--skip-text"
    try:
        subprocess.run(
            [sys.executable, "-m", "ocrmypdf", *preprocessing, "--jobs", str(OCR_JOBS), "--language", languages,
             "--output-type", "pdf", "--optimize", str(OCR_OPTIMIZE), bandera_paginas_texto, *argumentos_pagina,
             str(original), str(output)],
            check=True, capture_output=True, text=True, timeout=OCR_TIMEOUT_SECONDS, env=environment,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        output.unlink(missing_ok=True)
        raise ErrorDominio("OCR_FAILED", "OCRmyPDF no pudo procesar el PDF; revise idiomas y dependencias") from exc
    try:
        version_ocrmypdf = importlib.metadata.version("ocrmypdf")
    except importlib.metadata.PackageNotFoundError:
        version_ocrmypdf = "unknown"
    return {
        "engine": "OCRmyPDF/Tesseract",
        "ocrmypdf_version": version_ocrmypdf,
        "tesseract_version": version_tesseract,
        "languages": languages.split("+"),
        "preprocessing": [option.removeprefix("--") for option in preprocessing],
        "jobs": OCR_JOBS,
        "max_pages_per_job": MAX_PAGINAS_OCR_POR_TRABAJO,
        "pdf_optimization": OCR_OPTIMIZE,
        "timeout_seconds": OCR_TIMEOUT_SECONDS,
        "skipped_pages_with_text": pages is None,
        "forced_selected_pages": pages is not None,
        "quality_metric": "NOT_MEASURED",
        "requires_visual_review": True,
    }


def medir_confianza_ocr(pdf: Path, pages: list[int]) -> dict:
    """Mide confianza de palabras de Tesseract sobre páginas renderizadas; no valida la ciencia."""
    pdftoppm = shutil.which("pdftoppm")
    tesseract = shutil.which("tesseract")
    if not pdftoppm or not tesseract or not pages:
        return {"quality_metric": "NOT_MEASURED", "requires_visual_review": True}
    idioma = os.getenv("TESISMCP_OCR_LANGUAGES", "spa+eng")
    resultados = []
    try:
        with tempfile.TemporaryDirectory(prefix="tesismcp-ocr-quality-") as directorio:
            for pagina in sorted(set(pages)):
                prefijo = Path(directorio) / f"page-{pagina}"
                subprocess.run([pdftoppm, "-f", str(pagina), "-l", str(pagina), "-r", "150",
                                "-singlefile", "-gray", "-png", str(pdf), str(prefijo)],
                               capture_output=True, check=True, timeout=90)
                lectura = subprocess.run([tesseract, str(prefijo.with_suffix(".png")), "stdout", "-l", idioma, "tsv"],
                                         capture_output=True, text=True, check=True, timeout=90)
                filas = csv.DictReader(io.StringIO(lectura.stdout), delimiter="\t")
                confianzas = [float(fila["conf"]) for fila in filas
                              if fila.get("text", "").strip() and float(fila.get("conf", "-1")) >= 0]
                resultados.append({"physical_page": pagina,
                                   "mean_word_confidence": round(statistics.mean(confianzas), 2) if confianzas else None,
                                   "word_count": len(confianzas)})
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return {"quality_metric": "NOT_MEASURED", "requires_visual_review": True}
    # Umbral operativo de aviso, no medida validada de precisión de extracción.
    return {"quality_metric": "TESSERACT_MEAN_WORD_CONFIDENCE", "page_confidence": resultados,
            "low_confidence_pages": [fila["physical_page"] for fila in resultados
                                     if fila["mean_word_confidence"] is None or fila["mean_word_confidence"] < 50],
            "low_confidence_threshold": 50, "requires_visual_review": True}
