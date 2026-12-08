#!/usr/bin/env python3
"""Perfil reproducible de DocumentJob contra PostgreSQL efímero y motores reales.

El modo worker se ejecuta en procesos hijos del mismo Python/venv. No sustituye
ni parchea los adaptadores documentales. Las únicas muestras generadas son
deterministas y quedan fuera del repositorio.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import resource
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
SAMPLE_REAL_PDF = ROOT / "docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf"
SAMPLE_REAL_PDF_UDEP = ROOT / "docs/antecedentes_descargados/LOC3_UDEP_Piura_Repositorio_Digital_Proyectos_2025.pdf"
SAMPLE_REAL_PDF_MULTICOLUMN = ROOT / "docs/antecedentes_descargados/INT3_CogWriter_Cognitive_Writing_2025.pdf"
SAMPLE_REAL_DOCX = ROOT / "docs/06_informe_final_curso/informe_reducido_semana_10_IEEE.docx"
SAMPLE_REAL_PDF_NO_TEXT_PAGE = ROOT / "docs/06_informe_final_curso/avance3_tesismcp/referencias/pauta_avances_presentacion_CI1.pdf"
EXPECTED_DB = "tesismcp_documental"
POLL_SECONDS = 0.02


def sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_stream(stream) -> str:
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def run(command: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, check=True, timeout=timeout)


def pdf_info(path: Path) -> dict:
    info = run(["pdfinfo", str(path)], timeout=30).stdout
    match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.MULTILINE)
    if not match:
        raise RuntimeError(f"pdfinfo no informó páginas físicas para {path.name}")
    count = int(match.group(1))
    text = run(["pdftotext", "-layout", str(path), "-"], timeout=180).stdout
    pages = text.split("\f")
    while len(pages) > count and not pages[-1].strip():
        pages.pop()
    if len(pages) != count:
        raise RuntimeError(f"pdftotext devolvió {len(pages)} páginas para pdfinfo={count}: {path.name}")
    return {
        "physical_pages": count,
        "page_count_source": "pdfinfo",
        "pages_with_digital_text": sum(bool(page.strip()) for page in pages),
        "digital_text_characters": sum(len(page.strip()) for page in pages),
    }


def _write_synthetic_office(directory: Path) -> dict[str, Path]:
    from docx import Document
    from docx.shared import Inches, Pt
    from openpyxl import Workbook
    from PIL import Image, ImageDraw, ImageFont
    from pptx import Presentation
    from pptx.util import Inches as PptxInches

    directory.mkdir(parents=True, exist_ok=True)
    docx_path = directory / "synthetic_office.docx"
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    document.styles["Normal"].font.size = Pt(11)
    document.add_heading("Synthetic Document Processing Benchmark", level=1)
    document.add_paragraph("Synthetic content only. This sentence is not academic evidence.")
    document.add_paragraph("The benchmark records processing resources and structural locators.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "field"
    table.cell(0, 1).text = "value"
    table.cell(1, 0).text = "synthetic"
    table.cell(1, 1).text = "true"
    document.save(docx_path)

    pptx_path = directory / "synthetic_office.pptx"
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "Synthetic slide benchmark"
    slide.placeholders[1].text = "Synthetic slide text for structural extraction only."
    table_shape = slide.shapes.add_table(2, 2, PptxInches(1), PptxInches(3), PptxInches(5), PptxInches(1))
    table_shape.table.cell(0, 0).text = "field"
    table_shape.table.cell(0, 1).text = "value"
    table_shape.table.cell(1, 0).text = "synthetic"
    table_shape.table.cell(1, 1).text = "true"
    presentation.save(pptx_path)

    xlsx_path = directory / "synthetic_office.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Synthetic"
    sheet.append(["field", "value"])
    sheet.append(["synthetic", "true"])
    sheet.append(["formula", "=1+1"])
    workbook.save(xlsx_path)

    digital_docx = directory / "synthetic_digital.docx"
    digital_document = Document()
    digital_document.sections[0].top_margin = Inches(0.7)
    digital_document.sections[0].bottom_margin = Inches(0.7)
    digital_document.add_heading("Synthetic digital PDF page", level=1)
    digital_document.add_paragraph("Synthetic page two contains a searchable digital text layer.")
    digital_document.add_paragraph("Physical page numbering is supplied by pdfinfo, not inferred.")
    digital_document.save(digital_docx)
    profile = directory / "libreoffice-profile"
    run([
        "soffice", f"-env:UserInstallation={profile.as_uri()}", "--headless",
        "--convert-to", "pdf", "--outdir", str(directory), str(digital_docx),
    ], timeout=120)
    digital_pdf = directory / "synthetic_digital.pdf"
    if not digital_pdf.is_file():
        raise RuntimeError("LibreOffice no produjo el PDF sintético digital")

    scanned_pdf = directory / "synthetic_scanned.pdf"
    image = Image.new("RGB", (1275, 1650), "white")
    draw = ImageDraw.Draw(image)
    font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    font = ImageFont.truetype(str(font_path), 54) if font_path.exists() else ImageFont.load_default()
    for index, line in enumerate((
        "SYNTHETIC OCR BENCHMARK",
        "Physical page one is an image.",
        "No real thesis content is present.",
    )):
        draw.text((100, 280 + index * 125), line, fill="black", font=font)
    image.save(scanned_pdf, format="PDF", resolution=150.0)

    mixed_pdf = directory / "synthetic_mixed.pdf"
    run(["pdfunite", str(scanned_pdf), str(digital_pdf), str(mixed_pdf)], timeout=60)
    digital_info = pdf_info(digital_pdf)
    scanned_info = pdf_info(scanned_pdf)
    mixed_info = pdf_info(mixed_pdf)
    if digital_info["physical_pages"] != 1 or digital_info["pages_with_digital_text"] != 1:
        raise RuntimeError("La muestra sintética digital no produjo exactamente una página física con texto")
    if scanned_info["physical_pages"] != 1 or scanned_info["pages_with_digital_text"] != 0:
        raise RuntimeError("La muestra sintética escaneada no produjo una página imagen sin capa de texto")
    if mixed_info["physical_pages"] != 2 or mixed_info["pages_with_digital_text"] != 1:
        raise RuntimeError("La muestra sintética mixta no produjo una página imagen y una página digital")
    return {
        "synthetic_docx": docx_path,
        "synthetic_pptx": pptx_path,
        "synthetic_xlsx": xlsx_path,
        "synthetic_digital_pdf": digital_pdf,
        "synthetic_scanned_pdf": scanned_pdf,
        "synthetic_mixed_pdf": mixed_pdf,
    }


def _office_units(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        from docx import Document
        doc = Document(path)
        return {"paragraphs": len(doc.paragraphs), "tables": len(doc.tables), "sections": len(doc.sections)}
    if suffix == ".pptx":
        from pptx import Presentation
        return {"slides": len(Presentation(path).slides)}
    if suffix == ".xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=False)
        return {"sheets": len(workbook.sheetnames), "sheet_names": workbook.sheetnames}
    return {}


def sample_manifest(path: Path, provenance: str) -> dict:
    entry = {
        "path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name,
        "provenance": provenance,
        "bytes": path.stat().st_size,
        "sha256": sha256_path(path),
        "format": path.suffix.lower().lstrip("."),
    }
    if path.suffix.lower() == ".pdf":
        entry.update(pdf_info(path))
    else:
        entry["physical_pages"] = None
        entry["page_count_source"] = "NO_APLICA_FORMATO_OFFICE"
        entry["structural_units"] = _office_units(path)
    return entry


def inventory_local_files() -> dict:
    extensions = {".pdf", ".docx", ".pptx", ".xlsx", ".odt", ".tif", ".tiff", ".png", ".jpg"}
    inventory = []
    for base in (ROOT / "docs", ROOT / "backend", ROOT / "var"):
        if not base.exists():
            continue
        for path in sorted(item for item in base.rglob("*") if item.is_file() and item.suffix.lower() in extensions):
            try:
                row = {
                    "path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size,
                    "sha256": sha256_path(path), "format": path.suffix.lower().lstrip("."),
                }
                if path.suffix.lower() == ".pdf":
                    row.update(pdf_info(path))
                inventory.append(row)
            except Exception as exc:
                inventory.append({"path": str(path.relative_to(ROOT)), "inventory_error": type(exc).__name__})
    test_files = ROOT / "backend/thesis/tests"
    binary_tests = [
        str(path.relative_to(ROOT)) for path in test_files.rglob("*")
        if path.is_file() and path.suffix.lower() in extensions
    ]
    caches = []
    for cache in (
        ROOT / "var/models/fastembed", ROOT / "var/models/docling",
        Path.home() / ".cache/fastembed", Path.home() / ".cache/docling",
        Path.home() / ".cache/huggingface/hub",
    ):
        if cache.exists():
            files = [item for item in cache.rglob("*") if item.is_file()]
            caches.append({"path": str(cache), "files": len(files), "bytes": sum(item.stat().st_size for item in files)})
        else:
            caches.append({"path": str(cache), "files": 0, "bytes": 0})
    return {
        "files": inventory,
        "test_fixture_binary_paths": binary_tests,
        "model_caches": caches,
    }


def _setup_django() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()


def _check_isolated_database() -> dict:
    from django.conf import settings
    from django.db import connection

    database = settings.DATABASES["default"]
    host = database.get("HOST")
    name = database.get("NAME")
    port = str(database.get("PORT") or "")
    if name != EXPECTED_DB or host not in {"127.0.0.1", "localhost"} or port != os.getenv("TESISMCP_BENCH_PG_PORT", "55444"):
        raise RuntimeError("Guardia de aislamiento: se exige localhost:55444/tesismcp_documental")
    with connection.cursor() as cursor:
        cursor.execute("SELECT version(), current_database()")
        version, actual_name = cursor.fetchone()
        cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        vector = cursor.fetchone()
    if actual_name != EXPECTED_DB or not vector:
        raise RuntimeError("La base temporal no es pgvector o tiene nombre inesperado")
    return {"database_name": actual_name, "postgres_version": version, "pgvector_version": vector[0]}


def _new_actor():
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user, _ = User.objects.get_or_create(
        email="documental-benchmark@example.invalid",
        defaults={"display_name": "Ensayo local", "is_active": True},
    )
    if not user.is_active:
        user.is_active = True
        user.save(update_fields=["is_active"])
    return user


def _new_project(user, label: str):
    from thesis.models import Project, ProjectParticipant
    project = Project.objects.create(name=f"Ensayo {label} {uuid.uuid4().hex[:8]}", title=f"Muestra aislada {label}")
    ProjectParticipant.objects.create(project=project, user=user, role=ProjectParticipant.Role.OWNER)
    return project


def _new_source(user, project, path: Path, *, layout: bool = False):
    from django.core.files import File
    from django.core.files.storage import default_storage
    from thesis.models import DocumentoFuente

    digest = sha256_path(path)
    key = f"bench/sources/{project.pk}/{uuid.uuid4().hex}{path.suffix.lower()}"
    with path.open("rb") as stream:
        saved_key = default_storage.save(key, File(stream, name=path.name))
    mime = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }[path.suffix.lower()]
    source = DocumentoFuente.objects.create(
        project=project, kind=DocumentoFuente.Kind.UPLOAD,
        record_provider=DocumentoFuente.RecordProvider.OTHER,
        metadata_origin=DocumentoFuente.MetadataOrigin.USER_UPLOADED_FILE,
        imported_by=user, title=f"Muestra de ensayo {path.suffix.lower()}",
        storage_key=saved_key, original_filename=path.name, sha256=digest,
        mime_type=mime, verification_status=DocumentoFuente.Status.PENDING_EXTRACTION,
        extraction_state=DocumentoFuente.ExtractionState.NOT_STARTED,
        extraction_details_json={
            "pdf_text_mode": "LAYOUT" if layout else "READING_ORDER",
            "pdf_layout_pages_requested": [1] if layout else [],
        },
    )
    return source


def _enqueue_source_job(user, source, kind: str, *, parameters: dict | None = None) -> str:
    from thesis.servicios.trabajos_documentales import encolar_documento_trabajo
    job = encolar_documento_trabajo(user, source.project_id, source.pk, kind, parameters=parameters)
    return job["job_id"]


def _new_source_job(user, path: Path, label: str, kind: str, *, layout: bool = False, parameters: dict | None = None):
    project = _new_project(user, label)
    source = _new_source(user, project, path, layout=layout)
    job_id = _enqueue_source_job(user, source, kind, parameters=parameters)
    return job_id, str(source.pk)


def _new_manuscript_job(user, path: Path, label: str):
    from django.core.files import File
    from django.core.files.storage import default_storage
    from thesis.models import ManuscriptDocument
    from thesis.servicios.trabajos_documentales import encolar_manuscrito_trabajo

    project = _new_project(user, label)
    digest = sha256_path(path)
    key = f"bench/manuscripts/{project.pk}/{uuid.uuid4().hex}.docx"
    with path.open("rb") as stream:
        saved_key = default_storage.save(key, File(stream, name=path.name))
    manuscript = ManuscriptDocument.objects.create(
        project=project, label=f"Muestra {label}", storage_key=saved_key, sha256=digest,
        markdown="", processing_status=ManuscriptDocument.ProcessingStatus.FAILED,
    )
    job = encolar_manuscrito_trabajo(user, project.pk, manuscript.pk)
    return job["job_id"], str(manuscript.pk)


def _worker_child(argv: list[str]) -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", required=True)
    parser.add_argument("--media-root", required=True)
    parser.add_argument("--job-id", action="append", required=True)
    args = parser.parse_args(argv)
    temp_root = os.environ.get("TESISMCP_BENCH_TMP_ROOT")
    if not temp_root:
        raise RuntimeError("Falta TESISMCP_BENCH_TMP_ROOT")
    os.environ["TMPDIR"] = temp_root
    _setup_django()
    from django.core.management import call_command
    from django.test.utils import override_settings

    events_path = Path(args.events)
    def emit(event: dict) -> None:
        event["monotonic"] = time.monotonic()
        with events_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event) + "\n")
            stream.flush()

    failures = 0
    def cpu_usage() -> dict:
        self_usage = resource.getrusage(resource.RUSAGE_SELF)
        child_usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        return {
            "python_user_seconds": self_usage.ru_utime,
            "python_system_seconds": self_usage.ru_stime,
            "direct_children_user_seconds": child_usage.ru_utime,
            "direct_children_system_seconds": child_usage.ru_stime,
        }

    with override_settings(MEDIA_ROOT=args.media_root):
        for job_id in args.job_id:
            emit({"event": "start", "job_id": job_id, "cpu": cpu_usage()})
            error = None
            try:
                from io import StringIO
                call_command("run_document_worker", "--once", "--job-id", job_id, stdout=StringIO())
            except BaseException as exc:
                failures += 1
                error = {"type": type(exc).__name__, "message": str(exc)[:500], "traceback": traceback.format_exc()[-2000:]}
            emit({"event": "end", "job_id": job_id, "error": error, "cpu": cpu_usage()})
    return 1 if failures else 0


def _proc_snapshot(roots: list[int]) -> dict:
    processes: dict[int, tuple[int, int, int]] = {}
    for item in Path("/proc").iterdir():
        if not item.name.isdigit():
            continue
        pid = int(item.name)
        try:
            raw = (item / "stat").read_text()
            right = raw.rfind(")")
            fields = raw[right + 2:].split()
            ppid, utime, stime = int(fields[1]), int(fields[11]), int(fields[12])
            rss_pages = int((item / "statm").read_text().split()[1])
            processes[pid] = (ppid, utime + stime, rss_pages)
        except (OSError, ValueError, IndexError):
            continue
    selected = set(pid for pid in roots if pid in processes)
    changed = True
    while changed:
        changed = False
        for pid, (ppid, _cpu, _rss) in processes.items():
            if pid not in selected and ppid in selected:
                selected.add(pid)
                changed = True
    pss_kib = 0
    rss_kib = 0
    cpu_ticks = 0
    pss_fallback_pids: list[int] = []
    pss_unreadable_pids: list[int] = []
    for pid in selected:
        _ppid, ticks, rss_pages = processes[pid]
        cpu_ticks += ticks
        rss_kib += rss_pages * os.sysconf("SC_PAGE_SIZE") // 1024
        try:
            rollup = (Path("/proc") / str(pid) / "smaps_rollup").read_text()
            match = re.search(r"^Pss:\s+(\d+)\s+kB", rollup, re.MULTILINE)
            if match:
                pss_kib += int(match.group(1))
            else:
                pss_unreadable_pids.append(pid)
        except FileNotFoundError:
            # A child may exit between enumerating /proc and reading smaps_rollup.
            continue
        except (PermissionError, OSError, ValueError):
            pss_unreadable_pids.append(pid)
    missing_roots = [pid for pid in roots if pid not in selected]
    pss_complete = not pss_fallback_pids and not pss_unreadable_pids and not missing_roots
    return {
        "pids": selected, "cpu_ticks": cpu_ticks,
        "pss_kib": pss_kib if pss_complete else None, "pss_complete": pss_complete,
        "pss_fallback_pids": pss_fallback_pids,
        "pss_unreadable_pids": pss_unreadable_pids, "missing_root_pids": missing_roots,
        "rss_kib": rss_kib,
    }


def _peak_valid_measurement(current: int, sampled: int | None) -> int:
    return max(current, sampled) if sampled is not None else current


def _directory_bytes(root: Path) -> int:
    total = 0
    if not root.exists():
        return 0
    for base, _dirs, files in os.walk(root):
        for name in files:
            try:
                total += (Path(base) / name).stat().st_size
            except OSError:
                pass
    return total


def _container_image_digest(image: str) -> str | None:
    """Obtiene el RepoDigest observado por Docker/Podman para el artefacto ejecutado."""
    cli = os.getenv("TESISMCP_CONTAINER_CLI", "podman")
    if not shutil.which(cli):
        return None
    try:
        result = subprocess.run(
            [cli, "image", "inspect", image], capture_output=True, text=True,
            check=True, timeout=10,
        )
        inspected = json.loads(result.stdout)
        if isinstance(inspected, list):
            inspected = inspected[0] if inspected else {}
        digests = inspected.get("RepoDigests") or []
        if isinstance(digests, list):
            for digest in digests:
                if "@sha256:" in str(digest):
                    return str(digest)
        digest = inspected.get("Digest")
        if digest and "sha256:" in str(digest):
            return f"{image.split(':', 1)[0]}@{digest}"
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
        return None
    return None


def _container_root_pid() -> int | None:
    name = os.getenv("TESISMCP_GROBID_CONTAINER")
    cli = os.getenv("TESISMCP_CONTAINER_CLI", "podman")
    if not name or not shutil.which(cli):
        return None
    try:
        result = subprocess.run([cli, "inspect", name, "--format", "{{.State.Pid}}"],
                                capture_output=True, text=True, check=True, timeout=10)
        pid = int(result.stdout.strip())
        return pid or None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _start_grobid_if_available() -> dict:
    image = os.getenv("TESISMCP_GROBID_IMAGE", "docker.io/grobid/grobid:0.9.1-crf")
    name = os.getenv("TESISMCP_GROBID_CONTAINER")
    cli = os.getenv("TESISMCP_CONTAINER_CLI", "podman")
    if not name:
        return {"available": False, "reason": "No se configuró nombre de contenedor local."}
    if not shutil.which(cli):
        return {"available": False, "reason": f"No está instalado el ejecutable {cli}."}
    try:
        image_check = subprocess.run([cli, "image", "inspect", image],
                                     capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"available": False, "reason": f"Runtime de contenedores no disponible: {type(exc).__name__}"}
    if image_check.returncode != 0:
        return {"available": False, "reason": f"Imagen local ausente; el benchmark no descarga imágenes: {image}"}
    image_digest = _container_image_digest(image)
    started = time.monotonic()
    memory_limit = os.getenv("TESISMCP_GROBID_MEMORY_LIMIT", "3500m")
    cpu_limit = os.getenv("TESISMCP_GROBID_CPU_LIMIT", "2")
    java_opts = os.getenv("TESISMCP_GROBID_JAVA_OPTS", "-Xms256m -Xmx1024m -XX:ActiveProcessorCount=2")
    command = [cli, "run", "--detach", "--rm", "--name", name,
               "--publish", "127.0.0.1:8071:8070", "--memory", memory_limit, "--cpus", cpu_limit,
               "--env", f"JAVA_OPTS={java_opts}", image]
    try:
        # Each sample restarts GROBID. A recently stopped --rm container may still
        # own the name briefly, so clear only this run-scoped benchmark name first.
        subprocess.run([cli, "rm", "--force", name], capture_output=True, text=True, timeout=30)
        start = subprocess.run(command, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"available": False, "reason": f"No inició la imagen local: {type(exc).__name__}"}
    if start.returncode != 0:
        return {"available": False, "reason": start.stderr[-1000:] or "Podman no inició GROBID."}
    url = os.getenv("TESISMCP_GROBID_URL", "http://127.0.0.1:8071")
    deadline = time.monotonic() + 180
    root_pid = None
    peak_pss = 0
    peak_rss = 0
    pss_complete = True
    last_reason = "El endpoint /api/isalive no respondió."
    while time.monotonic() < deadline:
        root_pid = _container_root_pid()
        if root_pid:
            snapshot = _proc_snapshot([root_pid])
            peak_pss = _peak_valid_measurement(peak_pss, snapshot["pss_kib"])
            pss_complete = pss_complete and snapshot["pss_complete"]
            peak_rss = max(peak_rss, snapshot["rss_kib"])
        try:
            import requests
            response = requests.get(f"{url.rstrip('/')}/api/isalive", timeout=3)
            if response.ok:
                return {
                    "available": True, "image": image, "startup_seconds": time.monotonic() - started,
                    "image_digest": image_digest,
                    "container_root_pid": root_pid,
                    "startup_peak_process_tree_pss_kib": peak_pss if pss_complete else None,
                    "startup_pss_complete": pss_complete,
                    "startup_peak_process_tree_rss_kib": peak_rss,
                    "memory_limit": memory_limit, "cpu_limit": cpu_limit, "java_opts": java_opts,
                    "container_cli": cli,
                    "health_response": response.text.strip()[:50],
                }
            last_reason = f"GROBID respondió HTTP {response.status_code}."
        except Exception as exc:
            last_reason = type(exc).__name__
        time.sleep(0.5)
    return {"available": False, "reason": last_reason,
            "startup_seconds": time.monotonic() - started,
            "startup_peak_process_tree_pss_kib": peak_pss if pss_complete else None,
            "startup_pss_complete": pss_complete,
            "startup_peak_process_tree_rss_kib": peak_rss}


def _stop_grobid() -> None:
    name = os.getenv("TESISMCP_GROBID_CONTAINER")
    cli = os.getenv("TESISMCP_CONTAINER_CLI", "podman")
    if name and shutil.which(cli):
        subprocess.run([cli, "stop", name], capture_output=True, text=True, timeout=60)
        subprocess.run([cli, "rm", "--force", name], capture_output=True, text=True, timeout=30)


def _profile_worker(job_ids: list[str], label: str, workdir: Path, *, include_grobid: bool = False) -> dict:
    events = workdir / f"events-{uuid.uuid4().hex}.jsonl"
    log = workdir / f"worker-{uuid.uuid4().hex}.log"
    events.touch()
    temp_root = workdir / "tmp"
    temp_root.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(Path(__file__).resolve()), "--worker",
               "--events", str(events), "--media-root", str(workdir / "media")]
    for job_id in job_ids:
        command.extend(["--job-id", job_id])
    environment = os.environ.copy()
    environment["TMPDIR"] = str(temp_root)
    environment["TESISMCP_BENCH_TMP_ROOT"] = str(temp_root)
    environment["HF_HUB_OFFLINE"] = "1"
    environment["PYTHONUNBUFFERED"] = "1"
    external_pid = _container_root_pid() if include_grobid else None
    roots: list[int] = []
    measurements: dict[str, dict] = {}
    active: str | None = None
    first_start = None
    startup_peak_pss = 0
    startup_peak_rss = 0
    startup_pss_complete = True
    startup_temp_peak = 0
    last_snapshot = {"cpu_ticks": 0, "pss_kib": 0, "pss_complete": True, "rss_kib": 0}
    with log.open("wb") as error_log:
        process = subprocess.Popen(command, env=environment, stdout=subprocess.DEVNULL, stderr=error_log)
        roots = [process.pid] + ([external_pid] if external_pid else [])
        process_started = time.monotonic()
        with events.open("r", encoding="utf-8") as event_stream:
            while process.poll() is None or event_stream.tell() < events.stat().st_size:
                process_running = process.poll() is None
                snapshot = _proc_snapshot(roots) if process_running else last_snapshot
                if process_running and active is None:
                    startup_pss_complete = startup_pss_complete and snapshot["pss_complete"]
                temp_size = _directory_bytes(temp_root)
                if process_running and active is None:
                    startup_peak_pss = _peak_valid_measurement(startup_peak_pss, snapshot["pss_kib"])
                    startup_peak_rss = max(startup_peak_rss, snapshot["rss_kib"])
                    startup_temp_peak = max(startup_temp_peak, temp_size)
                elif process_running:
                    current = measurements[active]
                    current["pss_complete"] = current["pss_complete"] and snapshot["pss_complete"]
                    current["pss_incomplete_sample_count"] += int(not snapshot["pss_complete"])
                    current["peak_process_tree_pss_kib"] = _peak_valid_measurement(current["peak_process_tree_pss_kib"], snapshot["pss_kib"])
                    current["peak_process_tree_rss_kib"] = max(current["peak_process_tree_rss_kib"], snapshot["rss_kib"])
                    current["peak_temp_disk_bytes"] = max(current["peak_temp_disk_bytes"], temp_size)
                    current["sample_count"] += 1
                last_snapshot = snapshot
                while True:
                    line = event_stream.readline()
                    if not line:
                        break
                    event = json.loads(line)
                    job_id = event["job_id"]
                    if event["event"] == "start":
                        first_start = first_start or event["monotonic"]
                        active = job_id
                        measurements[job_id] = {
                            "worker_task_started_monotonic": event["monotonic"],
                            "peak_process_tree_pss_kib": _peak_valid_measurement(startup_peak_pss, snapshot["pss_kib"]),
                            "pss_complete": startup_pss_complete and snapshot["pss_complete"],
                            "pss_incomplete_sample_count": int(not snapshot["pss_complete"]),
                            "peak_process_tree_rss_kib": max(startup_peak_rss, snapshot["rss_kib"]),
                            "peak_temp_disk_bytes": max(startup_temp_peak, temp_size),
                            "sample_count": 0,
                            "cpu_start_ticks": snapshot["cpu_ticks"],
                            "cpu_usage_start": event.get("cpu", {}),
                        }
                    elif event["event"] == "end" and job_id in measurements:
                        current = measurements[job_id]
                        current["worker_task_finished_monotonic"] = event["monotonic"]
                        current["worker_task_wall_seconds"] = max(0.0, event["monotonic"] - current["worker_task_started_monotonic"])
                        current["cpu_sampled_seconds"] = max(0.0, snapshot["cpu_ticks"] - current["cpu_start_ticks"]) / os.sysconf("SC_CLK_TCK")
                        cpu_start = current.pop("cpu_usage_start", {})
                        cpu_end = event.get("cpu", {})
                        for key in ("python_user_seconds", "python_system_seconds",
                                    "direct_children_user_seconds", "direct_children_system_seconds"):
                            current[key] = max(0.0, cpu_end.get(key, 0.0) - cpu_start.get(key, 0.0))
                        current["python_cpu_seconds"] = current["python_user_seconds"] + current["python_system_seconds"]
                        current["direct_children_cpu_seconds"] = (
                            current["direct_children_user_seconds"] + current["direct_children_system_seconds"]
                        )
                        current["sampling_interval_seconds"] = POLL_SECONDS
                        current["error"] = event.get("error")
                        current["_sample_count"] = current.pop("sample_count")
                        current.pop("cpu_start_ticks", None)
                        if not current["pss_complete"]:
                            current["peak_process_tree_pss_kib"] = None
                        active = None
                if process.poll() is None:
                    time.sleep(POLL_SECONDS)
        return_code = process.wait()
    if active and active in measurements:
        measurements[active]["error"] = {"type": "WorkerProcessExited", "message": "Sin evento final"}
    startup_duration = (first_start - process_started) if first_start else None
    for job_id, item in measurements.items():
        item["cold_worker_startup_seconds"] = startup_duration if label == "cold" else None
        item["worker_process_total_seconds"] = time.monotonic() - process_started
        if label == "cold":
            item["peak_process_tree_rss_kib"] = max(item["peak_process_tree_rss_kib"], startup_peak_rss)
            item["peak_temp_disk_bytes"] = max(item["peak_temp_disk_bytes"], startup_temp_peak)
            item["pss_complete"] = item["pss_complete"] and startup_pss_complete
            item["peak_process_tree_pss_kib"] = (
                max(item["peak_process_tree_pss_kib"], startup_peak_pss) if item["pss_complete"] else None
            )
        item["sample_interval_warning"] = "Subprocesos de duración menor al intervalo podrían no quedar muestreados."
        item["process_tree_memory_note"] = "PSS agregado del worker y descendientes muestreados; PostgreSQL excluido. GROBID Java incluido cuando aplica."
    log_tail = log.read_text(encoding="utf-8", errors="replace")[-3000:]
    return {
        "phase": label, "job_ids": job_ids, "command_exit_code": return_code,
        "worker_process_total_seconds": time.monotonic() - process_started,
        "cold_worker_startup_seconds": startup_duration,
        "startup_peak_process_tree_pss_kib": startup_peak_pss if startup_pss_complete else None,
        "startup_pss_complete": startup_pss_complete,
        "startup_peak_process_tree_rss_kib": startup_peak_rss,
        "sample_interval_seconds": POLL_SECONDS,
        "process_tree_roots": roots,
        "job_process_metrics": measurements,
        "stderr_tail": log_tail,
    }


def _pdf_pages_in_storage(storage, key: str, probe_root: Path) -> int:
    probe_root.mkdir(parents=True, exist_ok=True)
    destination = probe_root / f"{uuid.uuid4().hex}.pdf"
    try:
        with storage.open(key, "rb") as source, destination.open("wb") as target:
            shutil.copyfileobj(source, target, length=1024 * 1024)
        return pdf_info(destination)["physical_pages"]
    finally:
        destination.unlink(missing_ok=True)


def _fingerprint(rows) -> str:
    payload = json.dumps(list(rows), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _inspect_job(job_id: str, metadata: dict, workdir: Path) -> dict:
    from django.core.files.storage import default_storage
    from thesis.models import (DocumentJob, DocumentoFuente, ManuscriptDocument,
                               SourceBibliographyAnalysis, SourceGrobidAnalysis, SourcePassage)

    job = DocumentJob.objects.select_related("source", "manuscript").get(pk=job_id)
    record = {
        "job_id": str(job.pk), "kind": job.kind, "status": job.status,
        "attempts": job.attempts, "error_code": job.error_code or None,
        "queued_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "queue_wait_seconds": max(0.0, (job.started_at - job.created_at).total_seconds()) if job.started_at else None,
        "job_duration_seconds": max(0.0, (job.finished_at - job.started_at).total_seconds()) if job.finished_at and job.started_at else None,
        "result_summary": {},
        "checks": {},
    }
    if job.result_json:
        allowed = {"physical_pages", "extracted_chunks", "indexed_passages", "index_status", "embedding_model",
                   "reference_count", "analysis_status", "segment_count", "upload_status", "partial_source"}
        record["result_summary"] = {key: value for key, value in job.result_json.items() if key in allowed}
    if job.source_id:
        source = DocumentoFuente.objects.get(pk=job.source_id)
        with default_storage.open(source.storage_key, "rb") as stream:
            stored_original_sha = sha256_stream(stream)
        record.update({
            "source_id": str(source.pk), "source_bytes": metadata["bytes"],
            "source_expected_sha256": metadata["sha256"], "source_database_sha256": source.sha256,
            "source_stored_sha256": stored_original_sha,
            "source_verification_status": source.verification_status,
            "source_extraction_state": source.extraction_state,
            "source_page_count_database": source.page_count,
        })
        record["checks"]["original_sha_unchanged"] = (
            source.sha256 == metadata["sha256"] == stored_original_sha
        )
        excerpts = list(source.excerpts.order_by("page_no", "chunk_no").values_list("page_no", "chunk_no", "text_sha256"))
        segments = list(source.segments.order_by("sequence_no").values_list("sequence_no", "kind", "locator_json", "text_sha256"))
        record["excerpts"] = {
            "count": len(excerpts), "physical_pages_with_text": sorted({row[0] for row in excerpts}),
            "locator_and_text_hash_fingerprint": _fingerprint(excerpts),
        }
        record["segments"] = {
            "count": len(segments), "kinds": sorted({row[1] for row in segments}),
            "locators_and_text_hash_fingerprint": _fingerprint(segments),
        }
        if metadata["format"] == "pdf":
            pages_in_storage = _pdf_pages_in_storage(default_storage, source.storage_key, workdir / "probe")
            record["source_pdf_physical_pages_stored"] = pages_in_storage
            record["checks"]["source_pdf_pages_preserved"] = (
                pages_in_storage == metadata.get("physical_pages")
                and (source.page_count is None or source.page_count == pages_in_storage)
            )
        details = source.extraction_details_json or {}
        if details.get("pdf_text_mode") == "LAYOUT":
            progress = details.get("pdf_layout_progress") or {}
            requested_pages = details.get("pdf_layout_pages_requested") or []
            failed_pages = details.get("pdf_layout_pages_failed") or []
            record["pdf_layout"] = {
                "engine": details.get("pdf_layout_engine") or progress.get("engine"),
                "requested_pages": requested_pages,
                "completed_count": progress.get("completed_count", 0),
                "table_count": details.get("table_structure_count", 0),
                "failed_pages": failed_pages,
                "progress_stage": progress.get("stage"),
                "layout_model_used": details.get("layout_model_used", False),
                "table_structure_reconstructed": details.get("table_structure_reconstructed", False),
            }
            record["checks"]["layout_requested_pages_completed"] = (
                progress.get("stage") == "COMPLETED"
                and progress.get("completed_count") == len(requested_pages)
                and not failed_pages
            )
        if source.derived_storage_key:
            with default_storage.open(source.derived_storage_key, "rb") as stream:
                derived_sha = sha256_stream(stream)
            derived_pages = _pdf_pages_in_storage(default_storage, source.derived_storage_key, workdir / "probe")
            record["derived"] = {
                "bytes": default_storage.size(source.derived_storage_key),
                "sha256_database": source.derived_sha256, "sha256_stored": derived_sha,
                "physical_pages": derived_pages,
            }
            record["checks"]["derived_hash_matches"] = source.derived_sha256 == derived_sha
            record["checks"]["derived_pdf_pages_preserved"] = derived_pages == source.page_count == metadata.get("physical_pages")
        if job.kind == DocumentJob.Kind.OCR and metadata["format"] == "pdf":
            details = source.extraction_details_json or {}
            pages_with_ocr_text = sorted(details.get("pages_with_text_after_ocr") or [])
            record["ocr"] = {
                "engine": "OCRmyPDF/Tesseract",
                "requested_pages": (details.get("ocr_requested_pages") or []),
                "pages_with_text_after_ocr": pages_with_ocr_text,
                "languages": os.getenv("TESISMCP_OCR_LANGUAGES", "spa+eng"),
            }
            record["checks"]["ocr_page_numbers_valid"] = all(
                1 <= page <= (metadata.get("physical_pages") or 0) for page in pages_with_ocr_text
            )
        if job.kind == DocumentJob.Kind.GROBID:
            analysis = SourceGrobidAnalysis.objects.filter(source=source).first()
            record["grobid"] = {
                "analysis_created": analysis is not None,
                "input_sha_matches": analysis.input_sha256 == source.sha256 if analysis else False,
                "tei_hash_matches": hashlib.sha256(analysis.tei_xml.encode("utf-8")).hexdigest() == analysis.tei_sha256 if analysis else False,
                "references_extracted": len(analysis.references_json) if analysis else 0,
                "verification_level": "MACHINE_EXTRACTED_UNVERIFIED" if analysis else None,
            }
        if job.kind == DocumentJob.Kind.BIBLIOGRAPHY:
            analysis = SourceBibliographyAnalysis.objects.filter(source=source).order_by("-created_at").first()
            record["bibliography"] = {
                "analysis_created": analysis is not None,
                "engine": analysis.engine if analysis else None,
                "engine_version": analysis.engine_version if analysis else None,
                "input_sha256_matches": analysis.input_sha256 == source.sha256 if analysis else False,
                "output_sha256": analysis.output_sha256 if analysis else None,
                "reference_count": len(analysis.references_json) if analysis else 0,
                "physical_page_count": (analysis.analysis_details_json or {}).get("physical_page_count") if analysis else None,
                "verification_level": "MACHINE_EXTRACTED_UNVERIFIED" if analysis else None,
            }
            record["checks"].update({
                "bibliography_analysis_created": analysis is not None,
                "bibliography_input_hash_matches": analysis is not None and analysis.input_sha256 == source.sha256 == metadata["sha256"],
                "bibliography_pages_match_pdf": analysis is not None and
                    (analysis.analysis_details_json or {}).get("physical_page_count") == metadata.get("physical_pages"),
                "bibliography_reference_pages_valid": analysis is not None and all(
                    isinstance(item.get("physical_page"), int)
                    and 1 <= item["physical_page"] <= (metadata.get("physical_pages") or 0)
                    for item in analysis.references_json
                ),
            })
        if job.kind == DocumentJob.Kind.INDEX:
            record["index"] = {
                "passages": SourcePassage.objects.filter(excerpt__source=source).count()
                + SourcePassage.objects.filter(segment__source=source).count(),
                "embedding_model": SourcePassage.objects.filter(
                    excerpt__source=source
                ).values_list("embedding_model", flat=True).first(),
            }
    elif job.manuscript_id:
        manuscript = ManuscriptDocument.objects.get(pk=job.manuscript_id)
        with default_storage.open(manuscript.storage_key, "rb") as stream:
            stored_sha = sha256_stream(stream)
        record["manuscript"] = {
            "bytes": metadata["bytes"], "sha256_database": manuscript.sha256,
            "sha256_stored": stored_sha, "processing_status": manuscript.processing_status,
            "markdown_characters": len(manuscript.markdown),
            "markdown_sha256": hashlib.sha256(manuscript.markdown.encode("utf-8")).hexdigest(),
            "citations": manuscript.citations.count(),
        }
        record["checks"]["original_sha_unchanged"] = manuscript.sha256 == metadata["sha256"] == stored_sha
        record["checks"]["markdown_present_if_ready"] = (
            manuscript.processing_status != ManuscriptDocument.ProcessingStatus.READY or bool(manuscript.markdown)
        )
    return record


def _prepare_profile(user, path: Path, label: str, target_kind: str, *, workdir: Path,
                     support_records: list, layout: bool = False):
    from thesis.models import DocumentJob, DocumentoFuente
    if target_kind in {DocumentJob.Kind.OCR, DocumentJob.Kind.INDEX, DocumentJob.Kind.GROBID,
                       DocumentJob.Kind.BIBLIOGRAPHY}:
        prep_id, source_id = _new_source_job(user, path, f"{label}-prep", DocumentJob.Kind.PDF_EXTRACT)
        prep_profile = _profile_worker([prep_id], "setup", workdir)
        prep_record = _inspect_job(prep_id, sample_manifest(path, "supporting_sample"), workdir)
        prep_record["process_measurement"] = prep_profile["job_process_metrics"].get(prep_id)
        prep_record["run_measurement"] = {key: value for key, value in prep_profile.items() if key != "job_process_metrics"}
        support_records.append(prep_record)
        source = DocumentoFuente.objects.get(pk=source_id)
        if prep_record["status"] != DocumentJob.Status.SUCCEEDED:
            raise RuntimeError(f"Preparación PDF fallida: {prep_record.get('error_code')}")
        expected_status = DocumentoFuente.Status.OCR_REQUIRED if target_kind == DocumentJob.Kind.OCR else DocumentoFuente.Status.TEXT_CHECKED
        if source.verification_status != expected_status:
            raise RuntimeError(f"Estado de preparación {source.verification_status}; esperado {expected_status}")
        job_id = _enqueue_source_job(user, source, target_kind)
        return job_id, source_id
    if target_kind == DocumentJob.Kind.DOCX:
        job_id, target_id = _new_manuscript_job(user, path, label)
    else:
        job_id, target_id = _new_source_job(user, path, label, target_kind, layout=layout)
    return job_id, target_id


def _run_group(user, group_name: str, path: Path, target_kind: str, metadata: dict, *, workdir: Path,
               support_records: list, layout: bool = False, include_grobid: bool = False) -> dict:
    def create(label: str) -> str:
        job_id, _target_id = _prepare_profile(user, path, f"{group_name}-{label}", target_kind,
                                              workdir=workdir, support_records=support_records, layout=layout)
        return job_id

    result = {"group": group_name, "kind": target_kind, "sample": metadata, "cold": None, "warmup": None, "warm": None}
    try:
        cold_id = create("cold")
        cold_run = _profile_worker([cold_id], "cold", workdir, include_grobid=include_grobid)
        cold_record = _inspect_job(cold_id, metadata, workdir)
        cold_record["process_measurement"] = cold_run["job_process_metrics"].get(cold_id)
        cold_record["run_measurement"] = {key: value for key, value in cold_run.items() if key != "job_process_metrics"}
        result["cold"] = cold_record

        warmup_id = create("warmup")
        warm_id = create("warm")
        warm_run = _profile_worker([warmup_id, warm_id], "warm", workdir, include_grobid=include_grobid)
        warmup_record = _inspect_job(warmup_id, metadata, workdir)
        warmup_record["process_measurement"] = warm_run["job_process_metrics"].get(warmup_id)
        warm_record = _inspect_job(warm_id, metadata, workdir)
        warm_record["process_measurement"] = warm_run["job_process_metrics"].get(warm_id)
        warmup_record["run_measurement"] = {key: value for key, value in warm_run.items() if key != "job_process_metrics"}
        result["warmup"] = warmup_record
        result["warm"] = warm_record
        result["acceptance"] = {
            "cold_succeeded": cold_record["status"] == "SUCCEEDED",
            "warmup_succeeded": warmup_record["status"] == "SUCCEEDED",
            "warm_succeeded": warm_record["status"] == "SUCCEEDED",
            "all_hash_and_locator_checks_true": all(
                value is True
                for record in (cold_record, warmup_record, warm_record)
                for value in record["checks"].values()
            ),
        }
    except Exception as exc:
        result["failure"] = {"type": type(exc).__name__, "message": str(exc)[:1000]}
    return result


def _engine_versions() -> dict:
    packages = ["Django", "psycopg", "pgvector", "fastembed", "ocrmypdf", "docling",
                "python-docx", "python-pptx", "openpyxl"]
    versions = {}
    for package in packages:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            if package == "docling":
                try:
                    import docling
                    versions[package] = getattr(docling, "__version__", None)
                except ImportError:
                    versions[package] = None
            else:
                versions[package] = None
    result = {"packages": versions, "python": sys.version, "platform": platform.platform(), "cpu_count": os.cpu_count()}
    for command in (["pdfinfo", "-v"], ["pdftotext", "-v"], ["tesseract", "--version"], ["soffice", "--version"]):
        try:
            output = subprocess.run(command, capture_output=True, text=True, timeout=15)
            result[command[0]] = (output.stdout or output.stderr).splitlines()[:2]
        except Exception as exc:
            result[command[0]] = {"error": type(exc).__name__}
    try:
        result["tesseract_languages"] = subprocess.run(["tesseract", "--list-langs"], capture_output=True,
                                                        text=True, check=True, timeout=15).stdout.splitlines()[1:]
    except Exception as exc:
        result["tesseract_languages"] = {"error": type(exc).__name__}
    return result


def _main(argv: list[str]) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--raw-output", required=True)
    args = parser.parse_args(argv)
    workdir = Path(args.workdir).resolve()
    (workdir / "media").mkdir(parents=True, exist_ok=True)
    (workdir / "tmp").mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(workdir / "tmp")
    _setup_django()
    from django.conf import settings
    from django.test.utils import override_settings

    with override_settings(MEDIA_ROOT=str(workdir / "media")):
        database_info = _check_isolated_database()
        postgres_image = "docker.io/pgvector/pgvector:pg16"
        database_info["postgres_image"] = postgres_image
        database_info["postgres_image_digest"] = _container_image_digest(postgres_image)
        user = _new_actor()
        generated = _write_synthetic_office(workdir / "samples")
        samples = {
            "real_digital_pdf": sample_manifest(SAMPLE_REAL_PDF, "real_repositorio_academico"),
            "real_report_docx": sample_manifest(SAMPLE_REAL_DOCX, "real_informe_repositorio"),
            "real_pdf_page_without_text": sample_manifest(SAMPLE_REAL_PDF_NO_TEXT_PAGE, "real_pauta_repositorio_no_clasificada_como_escaneo"),
            **{key: sample_manifest(path, "sintetica_generada_localmente") for key, path in generated.items()},
        }
        inventory = inventory_local_files()
        support_records: list[dict] = []
        bibliography_benchmark = os.getenv("TESISMCP_BIBLIOGRAPHY_BENCHMARK", "0").strip().lower() in {"1", "true", "yes"}
        bibliography_benchmark_only = os.getenv("TESISMCP_BIBLIOGRAPHY_BENCHMARK_ONLY", "0").strip().lower() in {"1", "true", "yes"}
        cases = [] if bibliography_benchmark_only else [
            ("pdf_digital_real_34p", SAMPLE_REAL_PDF, "PDF_EXTRACT", "real_digital_pdf", False, False),
            ("pdf_escaneado_sintetico", generated["synthetic_scanned_pdf"], "PDF_EXTRACT", "synthetic_scanned_pdf", False, False),
            ("pdf_mixto_sintetico", generated["synthetic_mixed_pdf"], "PDF_EXTRACT", "synthetic_mixed_pdf", False, False),
            ("office_docx_real", SAMPLE_REAL_DOCX, "FORMAT_EXTRACT", "real_report_docx", False, False),
            ("office_docx_sintetico", generated["synthetic_docx"], "FORMAT_EXTRACT", "synthetic_docx", False, False),
            ("office_pptx_sintetico", generated["synthetic_pptx"], "FORMAT_EXTRACT", "synthetic_pptx", False, False),
            ("office_xlsx_sintetico", generated["synthetic_xlsx"], "FORMAT_EXTRACT", "synthetic_xlsx", False, False),
            ("manuscrito_docx_real", SAMPLE_REAL_DOCX, "DOCX", "real_report_docx", False, False),
            ("ocr_escaneado_sintetico", generated["synthetic_scanned_pdf"], "OCR", "synthetic_scanned_pdf", False, False),
            ("ocr_mixto_sintetico", generated["synthetic_mixed_pdf"], "OCR", "synthetic_mixed_pdf", False, False),
            ("index_fastembed_real_pdf", SAMPLE_REAL_PDF, "INDEX", "real_digital_pdf", False, False),
            ("docling_layout_pdf_real", SAMPLE_REAL_PDF, "PDF_EXTRACT", "real_digital_pdf", True, False),
            ("grobid_pdf_real", SAMPLE_REAL_PDF, "GROBID", "real_digital_pdf", False, True),
        ]
        if bibliography_benchmark:
            samples["real_udep_thesis_pdf"] = sample_manifest(SAMPLE_REAL_PDF_UDEP, "real_repositorio_academico_espanol")
            samples["real_multicolumn_pdf"] = sample_manifest(SAMPLE_REAL_PDF_MULTICOLUMN, "real_preprint_academico_dos_columnas")
            holdout_ucv = ROOT / "docs/antecedentes_descargados/LOC1_UCV_Piura_Sistema_Web_Ingenieria_2024.pdf"
            samples["real_ucv_holdout_pdf"] = sample_manifest(holdout_ucv, "real_tesis_local_holdout_fuera_del_ajuste")
            cases.extend([
                ("bibliography_poppler_aria_34p", SAMPLE_REAL_PDF, "BIBLIOGRAPHY", "real_digital_pdf", False, False),
                ("grobid_aria_34p_ab", SAMPLE_REAL_PDF, "GROBID", "real_digital_pdf", False, True),
                ("bibliography_poppler_udep_54p", SAMPLE_REAL_PDF_UDEP, "BIBLIOGRAPHY", "real_udep_thesis_pdf", False, False),
                ("grobid_udep_54p_ab", SAMPLE_REAL_PDF_UDEP, "GROBID", "real_udep_thesis_pdf", False, True),
                ("bibliography_poppler_cogwriter_13p", SAMPLE_REAL_PDF_MULTICOLUMN, "BIBLIOGRAPHY", "real_multicolumn_pdf", True, False),
                ("grobid_cogwriter_13p_ab", SAMPLE_REAL_PDF_MULTICOLUMN, "GROBID", "real_multicolumn_pdf", True, True),
                ("bibliography_poppler_ucv_holdout_96p", holdout_ucv, "BIBLIOGRAPHY", "real_ucv_holdout_pdf", False, False),
                ("grobid_ucv_holdout_96p_ab", holdout_ucv, "GROBID", "real_ucv_holdout_pdf", False, True),
            ])
        grobid_available = False
        grobid_service = {"available": False, "reason": "El ensayo no inicia GROBID antes de los demás motores."}
        grobid_url = os.getenv("TESISMCP_GROBID_URL", "http://127.0.0.1:8071")
        results = []
        for name, path, kind, sample_name, layout, grobid in cases:
            metadata = samples[sample_name]
            if grobid:
                grobid_service = _start_grobid_if_available()
                grobid_available = grobid_service.get("available", False)
            if grobid and not grobid_available:
                results.append({"group": name, "kind": kind, "sample": metadata,
                                "status": "NO MEDIDO", "reason": grobid_service.get("reason")})
                continue
            try:
                results.append(_run_group(user, name, path, kind, metadata, workdir=workdir,
                                          support_records=support_records, layout=layout, include_grobid=grobid))
            finally:
                if grobid:
                    _stop_grobid()
        output = {
            "schema_version": 1,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "isolation": {**database_info, "database_host": "127.0.0.1", "database_port": 55444,
                          "database_name": EXPECTED_DB, "database_data": "tmpfs, eliminado al detener Podman",
                          "media_root": str(workdir / "media"), "temporary_root": str(workdir / "tmp"),
                          "original_repo_files_read_only": True},
            "environment": {
                **_engine_versions(),
                "ocr_languages_override": os.getenv("TESISMCP_OCR_LANGUAGES", "spa+eng"),
                "ocr_languages_override_reason": "El host solo tiene eng/osd; no se alteró el código ni el límite de páginas.",
                "offline_model_resolution": True,
                "grobid_available": grobid_available,
                "grobid_url_local_only": grobid_url if grobid_available else None,
                "grobid_container_memory_limit": grobid_service.get("memory_limit"),
                "grobid_container_cpu_limit": grobid_service.get("cpu_limit"),
                "grobid_java_opts": grobid_service.get("java_opts"),
                "grobid_java_opts_compose_reference": "-Xms256m -Xmx1024m -XX:ActiveProcessorCount=2",
                "bibliography_benchmark_enabled": bibliography_benchmark,
                "bibliography_benchmark_only": bibliography_benchmark_only,
                "container_cli": os.getenv("TESISMCP_CONTAINER_CLI", "podman"),
                "grobid_service_startup": grobid_service,
                "metrics_sampling_interval_seconds": POLL_SECONDS,
                "metrics_method": "PSS de /proc smaps_rollup y CPU por ticks del árbol del worker, muestreados; tmp por tamaño de archivos.",
                "postgres_excluded_from_worker_tree_metrics": True,
                "os_page_cache_cold_controlled": False,
            },
            "sample_inventory": inventory,
            "measured_samples": samples,
            "supporting_jobs": support_records,
            "document_jobs": results,
            "not_measured_job_types": [
                {"kind": "DOI_CHECK", "reason": "Requiere Crossref externo; el ensayo se restringe a motores locales y no hace llamadas de red."},
                {"kind": "OPENALEX_PDF", "reason": "Requiere OpenAlex y descarga HTTPS externa; no se invocó el servicio."},
            ],
            "interpretation_limits": [
                "Muestras sintéticas validan el camino y la integridad; no representan carga académica real ni permiten cambiar límites.",
                "Cada grupo tiene una observación fría de proceso y una ejecución posterior en el mismo proceso con un trabajo de calentamiento; no es una muestra estadística.",
                "El caché de páginas del sistema operativo no se vació; frío describe proceso Python nuevo, no caché de disco frío.",
                "CPU y PSS son muestreos de procesos visibles; subprocesos más breves que el intervalo pueden quedar fuera. No son métricas de cgroup.",
                "Indexación sin modelo local y Docling sin artefactos cacheados pueden terminar como fallos; eso no mide rendimiento de éxito.",
                "Títulos, textos extraídos, TEI y contenido de tesis no se publican; se registran conteos y huellas SHA-256.",
                "El análisis GROBID es máquina y no acredita metadatos ni referencias académicas.",
            ],
        }
        output_path = Path(args.raw_output).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"raw_output": str(output_path), "groups": len(results),
                          "supporting_jobs": len(support_records), "grobid_available": grobid_available}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        raise SystemExit(_worker_child(sys.argv[2:]))
    raise SystemExit(_main(sys.argv[1:]))
