#!/usr/bin/env python3
"""Ensayos locales reproducibles de FastEmbed concurrente y API + workers.

Usa solo PostgreSQL temporal indicado por DATABASE_URL y almacenamiento en
MEDIA_ROOT temporal. No persiste contenido de documentos en el JSON de salida.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import io
import json
import os
import pathlib
import re
import resource
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
SCRIPT = Path(__file__).resolve()
SAMPLE_PDF = ROOT / "docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf"
SAMPLE_DOCX = ROOT / "docs/06_informe_final_curso/informe_reducido_semana_10_IEEE.docx"
SAMPLE_PPTX = ROOT / "docs/06_informe_final_curso/avance3_tesismcp/salidas/TesisMCP_Avance3_hasta_6_3.pptx"
SAMPLE_XLSX = None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _json_last_line(path: Path) -> dict:
    for line in reversed(path.read_text(encoding="utf-8", errors="replace").splitlines()):
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            continue
    return {}


def _setup_django() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()


def _guard_database(expected_name: str) -> dict:
    from django.conf import settings
    from django.db import connection

    database = settings.DATABASES["default"]
    if (database.get("NAME") != expected_name or database.get("HOST") not in {"127.0.0.1", "localhost"}
            or not str(database.get("PORT"))):
        raise RuntimeError("Guardia: se exige la base de ensayo en loopback con el nombre esperado")
    with connection.cursor() as cursor:
        cursor.execute("SELECT version(), current_database(), current_setting('max_connections')::int")
        version, name, max_connections = cursor.fetchone()
        cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        vector = cursor.fetchone()
    if name != expected_name or not vector:
        raise RuntimeError("Guardia: PostgreSQL temporal no contiene pgvector o el nombre no coincide")
    return {"database_name": name, "postgres_version": version, "pgvector_version": vector[0],
            "max_connections": max_connections, "host": "127.0.0.1", "port": str(database["PORT"]),
            "active_database_used": False}


def _proc_groups(roots: dict[str, int]) -> dict:
    clock_ticks = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
    page_kib = os.sysconf("SC_PAGE_SIZE") // 1024
    procs = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "stat").read_text()
            fields = raw[raw.rfind(")") + 2:].split()
            pid, ppid, pgrp = int(entry.name), int(fields[1]), int(fields[2])
            ticks = int(fields[11]) + int(fields[12])
            rss_pages = int((entry / "statm").read_text().split()[1])
            rollup = (entry / "smaps_rollup").read_text().splitlines()
            pss = next((int(row.split()[1]) for row in rollup if row.startswith("Pss:")), 0)
            procs[pid] = {"ppid": ppid, "pgrp": pgrp, "ticks": ticks,
                          "rss_kib": rss_pages * page_kib, "pss_kib": pss}
        except (OSError, ValueError, IndexError):
            continue
    result = {}
    for label, root_pid in roots.items():
        rows = [row for row in procs.values() if row["pgrp"] == root_pid]
        result[label] = {"pids": [pid for pid, row in procs.items() if row["pgrp"] == root_pid],
                         "cpu_ticks": sum(row["ticks"] for row in rows),
                         "rss_kib": sum(row["rss_kib"] for row in rows),
                         "pss_kib": sum(row["pss_kib"] for row in rows)}
    result["clock_ticks_per_second"] = clock_ticks
    return result


def _bytes_from_metric(value: str) -> int | None:
    match = re.search(r"([0-9.]+)\s*(B|kB|KB|KiB|MB|MiB|GB|GiB|TB|TiB)", value)
    if not match:
        return None
    scales = {"B": 1, "kB": 1000, "KB": 1000, "KiB": 1024, "MB": 1000**2,
              "MiB": 1024**2, "GB": 1000**3, "GiB": 1024**3,
              "TB": 1000**4, "TiB": 1024**4}
    return int(float(match.group(1)) * scales[match.group(2)])


def _container_cgroup_dir(container: str) -> Path | None:
    """Resuelve el cgroup v2 del contenedor antes de iniciar la carga medida."""
    try:
        result = subprocess.run(["docker", "inspect", "--format", "{{.State.Pid}}", container],
                                capture_output=True, text=True, timeout=5, check=True)
        pid = int(result.stdout.strip())
        group = next((line.split(":", 2)[2] for line in Path(f"/proc/{pid}/cgroup").read_text().splitlines()
                      if line.startswith("0::")), None)
        path = Path("/sys/fs/cgroup") / str(group or "").lstrip("/")
        if (path / "memory.current").is_file() and (path / "cpu.stat").is_file():
            return path
    except (OSError, ValueError, subprocess.SubprocessError, StopIteration):
        return None
    return None


class ResourceSampler:
    """Muestrea aplicación por /proc y PostgreSQL por contadores cgroup v2."""

    def __init__(self, roots: dict[str, int], tmp_roots: list[Path], db_container: str,
                 interval: float = 0.02, db_cgroup_dir: Path | None = None):
        self.roots = roots
        self.tmp_roots = tmp_roots
        self.db_container = db_container
        self.db_cgroup_dir = db_cgroup_dir
        self.interval = interval
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.samples = 0
        self.last_ticks: dict[tuple[str, int], int] = {}
        self.cpu_ticks: dict[str, int] = {name: 0 for name in roots}
        self.peak_pss: dict[str, int] = {name: 0 for name in roots}
        self.peak_rss: dict[str, int] = {name: 0 for name in roots}
        self.combined_pss_peak = 0
        self.tmp_peak_bytes = 0
        self.db_connection_samples = []
        self.db_stats_samples = []
        self.container_samples = []
        self.errors = []
        self.db_cpu_seconds_sampled = 0.0
        self.db_last_cpu_usec = None

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> dict:
        self.stop_event.set()
        self.thread.join(timeout=10)
        hz = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
        active = [x for x in self.db_connection_samples if x.get("other_total") is not None]
        return {
            "sampling_interval_seconds": self.interval,
            "samples": self.samples,
            "processes": {name: {"pss_peak_kib_sampled": self.peak_pss[name],
                                 "rss_peak_kib_sampled": self.peak_rss[name],
                                 "cpu_seconds_sampled": self.cpu_ticks[name] / hz}
                          for name in self.roots},
            "combined_app_pss_peak_kib_sampled": self.combined_pss_peak,
            "temporary_files_peak_bytes_sampled": self.tmp_peak_bytes,
            "database_connections": {
                "monitor_connection_excluded": True,
                "other_connections_peak": max((x["other_total"] for x in active), default=None),
                "other_active_connections_peak": max((x["other_active"] for x in active), default=None),
                "samples": self.db_connection_samples,
            },
            "postgres_container_stats": self.container_samples,
            "postgres_container_memory_peak_bytes_sampled": max(
                (x["memory_bytes"] for x in self.container_samples if x.get("memory_bytes") is not None), default=None),
            "postgres_container_cpu_seconds_sampled": self.db_cpu_seconds_sampled,
            "errors": self.errors,
            "method": "/proc process-group stat ticks, smaps_rollup PSS and statm RSS; cgroup v2 memory.current/cpu.stat for PostgreSQL; pg_stat_activity excludes observer; directory sizes sampled.",
        }

    def _run(self) -> None:
        from django.db import connection
        while not self.stop_event.is_set():
            snap = _proc_groups(self.roots)
            pss_total = 0
            for label in self.roots:
                group = snap[label]
                pss_total += group["pss_kib"]
                self.peak_pss[label] = max(self.peak_pss[label], group["pss_kib"])
                self.peak_rss[label] = max(self.peak_rss[label], group["rss_kib"])
                for pid in group["pids"]:
                    current = next((row["ticks"] for row in []), None)
                    # Re-read the tiny stat file to get per-PID ticks without adding RSS and PSS.
                    try:
                        raw = Path(f"/proc/{pid}/stat").read_text()
                        fields = raw[raw.rfind(")") + 2:].split()
                        current = int(fields[11]) + int(fields[12])
                    except (OSError, ValueError, IndexError):
                        continue
                    key = (label, pid)
                    prior = self.last_ticks.get(key, 0)
                    self.cpu_ticks[label] += max(0, current - prior)
                    self.last_ticks[key] = current
            self.combined_pss_peak = max(self.combined_pss_peak, pss_total)
            temp_bytes = 0
            for root in self.tmp_roots:
                if root.exists():
                    for path in root.rglob("*"):
                        try:
                            if path.is_file():
                                temp_bytes += path.stat().st_size
                        except OSError:
                            pass
            self.tmp_peak_bytes = max(self.tmp_peak_bytes, temp_bytes)
            self.samples += 1
            try:
                with connection.cursor() as cursor:
                    cursor.execute("""SELECT count(*) FILTER (WHERE pid <> pg_backend_pid()),
                                            count(*) FILTER (WHERE state='active' AND pid <> pg_backend_pid())
                                     FROM pg_stat_activity WHERE datname=current_database()""")
                    total, active = cursor.fetchone()
                self.db_connection_samples.append({"monotonic_seconds": time.monotonic(),
                                                   "other_total": total, "other_active": active})
            except Exception as exc:
                self.errors.append(f"pg_stat_activity: {type(exc).__name__}: {str(exc)[:200]}")
            now = time.monotonic()
            if self.db_cgroup_dir is not None:
                try:
                    memory_bytes = int((self.db_cgroup_dir / "memory.current").read_text().strip())
                    cpu_data = dict(row.split() for row in (self.db_cgroup_dir / "cpu.stat").read_text().splitlines())
                    cpu_usec = int(cpu_data["usage_usec"])
                    if self.db_last_cpu_usec is None:
                        self.db_last_cpu_usec = cpu_usec
                    else:
                        self.db_cpu_seconds_sampled += max(0, cpu_usec - self.db_last_cpu_usec) / 1_000_000
                        self.db_last_cpu_usec = cpu_usec
                    self.container_samples.append({"monotonic_seconds": now, "memory_bytes": memory_bytes,
                                                   "cpu_seconds_delta": self.db_cpu_seconds_sampled})
                except (OSError, KeyError, ValueError) as exc:
                    self.errors.append(f"cgroup PostgreSQL: {type(exc).__name__}: {str(exc)[:200]}")
            time.sleep(self.interval)
        try:
            connection.close()
        except Exception:
            pass


def _db_size_snapshot() -> dict:
    from django.db import connection
    tables = ["document_job", "source_document", "source_excerpt", "source_segment", "source_passage"]
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_database_size(current_database())")
        database_bytes = cursor.fetchone()[0]
        sizes = {}
        for table in tables:
            cursor.execute("SELECT to_regclass(%s)", [table])
            if cursor.fetchone()[0]:
                cursor.execute("SELECT pg_total_relation_size(%s)", [table])
                sizes[table] = cursor.fetchone()[0]
        cursor.execute("""SELECT xact_commit, tup_inserted, tup_updated, tup_deleted, blks_hit, blks_read,
                                temp_bytes, deadlocks
                         FROM pg_stat_database WHERE datname=current_database()""")
        stats = dict(zip(["xact_commit", "tup_inserted", "tup_updated", "tup_deleted", "blks_hit", "blks_read",
                          "temp_bytes", "deadlocks"], cursor.fetchone()))
    return {"database_bytes": database_bytes, "relation_bytes": sizes, "pg_stat_database": stats}


def _stat_delta(before: dict, after: dict) -> dict:
    return {key: after[key] - before[key] for key in before if isinstance(before[key], int)}


def _api_child(media_root: Path, port: int) -> int:
    import signal
    _setup_django()
    from django.core.management import call_command
    from django.test.utils import override_settings
    before = resource.getrusage(resource.RUSAGE_SELF)

    def stop_server(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop_server)
    try:
        with override_settings(MEDIA_ROOT=str(media_root)):
            call_command("runserver", f"127.0.0.1:{port}", use_reloader=False, verbosity=0)
    except KeyboardInterrupt:
        pass
    finally:
        after = resource.getrusage(resource.RUSAGE_SELF)
        print(json.dumps({"benchmark_api_metrics": {
            "self_user_cpu_seconds": after.ru_utime - before.ru_utime,
            "self_system_cpu_seconds": after.ru_stime - before.ru_stime,
            "self_peak_rss_kib": after.ru_maxrss,
        }}, ensure_ascii=False), flush=True)
    return 0


def _worker_child(media_root: Path, tmp_root: Path, job_id: str) -> int:
    os.environ["TMPDIR"] = str(tmp_root)
    _setup_django()
    from django.core.management import call_command
    from django.test.utils import override_settings
    self_before = resource.getrusage(resource.RUSAGE_SELF)
    child_before = resource.getrusage(resource.RUSAGE_CHILDREN)
    started = time.perf_counter()
    with override_settings(MEDIA_ROOT=str(media_root)):
        call_command("run_document_worker", "--once", "--job-id", job_id, stdout=io.StringIO())
    self_after = resource.getrusage(resource.RUSAGE_SELF)
    child_after = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(json.dumps({"benchmark_worker_metrics": {
        "job_id": job_id, "wall_seconds": time.perf_counter() - started,
        "self_user_cpu_seconds": self_after.ru_utime - self_before.ru_utime,
        "self_system_cpu_seconds": self_after.ru_stime - self_before.ru_stime,
        "children_user_cpu_seconds": child_after.ru_utime - child_before.ru_utime,
        "children_system_cpu_seconds": child_after.ru_stime - child_before.ru_stime,
        "self_peak_rss_kib": self_after.ru_maxrss,
        "children_maxrss_kib": child_after.ru_maxrss,
    }}, ensure_ascii=False), flush=True)
    return 0


def _export_child(project_id: str, user_id: str, media_root: Path) -> int:
    _setup_django()
    from django.contrib.auth import get_user_model
    from django.test.utils import override_settings
    with override_settings(MEDIA_ROOT=str(media_root)):
        from thesis.servicios.exportaciones import exportar_borrador_docx
        from docx import Document
        actor = get_user_model().objects.get(pk=user_id)
        self_before = resource.getrusage(resource.RUSAGE_SELF)
        started = time.perf_counter()
        stream = exportar_borrador_docx(actor, project_id, style="IEEE")
        payload = stream.getvalue()
        document = Document(io.BytesIO(payload))
        body = "\n".join(p.text for p in document.paragraphs)
        if "MEDICION_EXPORT_SINTETICA" not in body or not zipfile.ZipFile(io.BytesIO(payload)).testzip() is None:
            raise RuntimeError("DOCX exportado sin contenido de control o ZIP íntegro")
        usage = resource.getrusage(resource.RUSAGE_SELF)
        print(json.dumps({"status": "ok", "export_bytes": len(payload),
                          "export_sha256": hashlib.sha256(payload).hexdigest(),
                          "paragraph_count": len(document.paragraphs), "section_count": len(document.sections),
                          "marker_preserved": True, "duration_seconds": time.perf_counter() - started,
                          "self_user_cpu_seconds": usage.ru_utime - self_before.ru_utime,
                          "self_system_cpu_seconds": usage.ru_stime - self_before.ru_stime,
                          "self_peak_rss_kib": usage.ru_maxrss},
                         ensure_ascii=False))
    return 0


def _http_get(url: str) -> dict:
    started = time.perf_counter()
    try:
        with urlopen(url, timeout=8) as response:
            status = response.status
            raw = response.read()
        payload = json.loads(raw)
        is_session = url.endswith("/api/v1/auth/session/")
        valid = (payload.get("status") == "ok") if url.endswith("/health/") else (
            payload.get("authenticated") is False and isinstance(payload.get("csrf_token"), str)
            and len(payload["csrf_token"]) > 20)
        return {"status": status, "seconds": time.perf_counter() - started,
                "valid_contract": valid, "route": "session" if is_session else "health"}
    except Exception as exc:
        return {"status": None, "seconds": time.perf_counter() - started,
                "valid_contract": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}", "route": url}


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int((len(ordered) - 1) * fraction + 0.999999)))
    return ordered[index]


def _seed_document_jobs(media_root: Path) -> tuple[dict, object]:
    _setup_django()
    from django.test.utils import override_settings
    from thesis.models import DocumentJob, DocumentoFuente
    from docx import Document as WordDocument
    spec = importlib.util.spec_from_file_location("tesismcp_documental_benchmark", ROOT / "scripts/ensayo_documental.py")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    with override_settings(MEDIA_ROOT=str(media_root)):
        actor = helper._new_actor()
        inputs = [
            ("real_pdf_34p", SAMPLE_PDF, DocumentJob.Kind.PDF_EXTRACT),
            ("real_docx", SAMPLE_DOCX, DocumentJob.Kind.FORMAT_EXTRACT),
            ("real_pptx", SAMPLE_PPTX, DocumentJob.Kind.FORMAT_EXTRACT),
        ]
        jobs = []
        for label, path, kind in inputs:
            if not path.is_file():
                raise FileNotFoundError(path)
            job_id, source_id = helper._new_source_job(actor, path, f"carga concurrente {label}", kind)
            source = DocumentoFuente.objects.get(pk=source_id)
            jobs.append({"label": label, "job_id": job_id, "source_id": source_id, "kind": kind,
                         "file": path.name, "bytes": path.stat().st_size, "sha256": _sha256(path),
                         "storage_key": source.storage_key})
        from thesis.servicios.proyectos import crear_proyecto
        from thesis.servicios.pasos import guardar_paso
        from thesis.tests.test_flujo_academico import outputs
        export_project = crear_proyecto(actor, f"Export ensayo sintético {uuid.uuid4()}")
        source_document = WordDocument(SAMPLE_DOCX)
        source_parts = [paragraph.text.strip() for paragraph in source_document.paragraphs if paragraph.text.strip()]
        for table in source_document.tables:
            for row in table.rows:
                source_parts.append(" | ".join(cell.text.replace("\n", " ").strip() for cell in row.cells))
        content = "\n\n".join(source_parts) + "\n\nMEDICION_EXPORT_SINTETICA"
        guardar_paso(actor, export_project.id, "P01", content, outputs()[0], 0, str(uuid.uuid4()))
        state = {"owner_id": str(actor.pk), "export_project_id": str(export_project.pk),
                 "jobs": jobs, "export_markdown_characters": len(content),
                 "export_markdown_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                 "export_source": {"file": SAMPLE_DOCX.name, "bytes": SAMPLE_DOCX.stat().st_size,
                                   "sha256": _sha256(SAMPLE_DOCX), "paragraphs": len(source_document.paragraphs),
                                   "tables": len(source_document.tables), "sections": len(source_document.sections),
                                   "content_mode": "texto de párrafos y filas unido a Markdown para exportación"}}
        return state, actor


def _job_records(state: dict, media_root: Path) -> dict:
    from django.test.utils import override_settings
    from thesis.models import DocumentJob, DocumentoFuente, ExtractoFuente, SegmentoFuente
    from thesis.servicios.almacenamiento_archivos import hash_archivo
    records = []
    with override_settings(MEDIA_ROOT=str(media_root)):
        for job_info in state["jobs"]:
            job = DocumentJob.objects.get(pk=job_info["job_id"])
            source = DocumentoFuente.objects.get(pk=job_info["source_id"])
            stored_sha, stored_bytes = hash_archivo(source.storage_key)
            if (stored_sha, stored_bytes) != (job_info["sha256"], job_info["bytes"]):
                raise RuntimeError(f"Hash/tamaño original cambió: {job_info['label']}")
            excerpts = list(ExtractoFuente.objects.filter(source=source).order_by("page_no", "chunk_no")
                            .values_list("page_no", "text", "text_sha256"))
            excerpt_hashes_valid = all(_sha256_text(text) == recorded for _page, text, recorded in excerpts)
            excerpt_pages = [page for page, _text, _hash in excerpts]
            segments = list(SegmentoFuente.objects.filter(source=source).order_by("sequence_no")
                            .values_list("sequence_no", "locator_json", "text", "text_sha256"))
            segment_hashes_valid = all(_sha256_text(text) == recorded for _sequence, _locator, text, recorded in segments)
            segment_locators_valid = all(bool(locator) for _sequence, locator, _text, _hash in segments)
            segment_sequences_contiguous = [row[0] for row in segments] == list(range(1, len(segments) + 1))
            if not excerpt_hashes_valid or not segment_hashes_valid or not segment_locators_valid or not segment_sequences_contiguous:
                raise RuntimeError(f"Hash, secuencia o localizador extraído inválido: {job_info['label']}")
            if source.page_count and excerpt_pages != list(range(1, source.page_count + 1)):
                raise RuntimeError(f"Localizadores de página física incompletos: {job_info['label']}")
            records.append({**{k: job_info[k] for k in ("label", "kind", "file", "bytes", "sha256")},
                            "status": job.status, "attempts": job.attempts,
                            "queue_wait_seconds": (job.started_at - job.created_at).total_seconds() if job.started_at else None,
                            "duration_seconds": (job.finished_at - job.started_at).total_seconds()
                            if job.finished_at and job.started_at else None,
                            "source_sha256_preserved": stored_sha == source.sha256 == job_info["sha256"],
                            "physical_pages": source.page_count,
                            "extraction_method": source.extraction_method,
                            "extraction_state": source.extraction_state,
                            "excerpt_pages": excerpt_pages,
                            "excerpt_hashes_valid": excerpt_hashes_valid,
                            "segment_hashes_valid": segment_hashes_valid,
                            "segment_locators_valid": segment_locators_valid,
                            "segment_sequences_contiguous": segment_sequences_contiguous,
                            "excerpt_count": ExtractoFuente.objects.filter(source=source).count(),
                            "segment_count": SegmentoFuente.objects.filter(source=source).count(),
                            "error_code": job.error_code or None})
    return {"jobs": records, "all_succeeded": all(r["status"] == "SUCCEEDED" for r in records)}


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _run_api_workers(args) -> dict:
    _setup_django()
    db_info = _guard_database(args.expected_db)
    db_cgroup_dir = _container_cgroup_dir(args.db_container)
    from django.conf import settings
    from django.db import connections
    from django.test.utils import override_settings
    before = _db_size_snapshot()
    media_root, tmp_root = args.media_root, args.tmp_root
    media_root.mkdir(parents=True, exist_ok=True)
    tmp_root.mkdir(parents=True, exist_ok=True)
    state, actor = _seed_document_jobs(media_root)
    api_port = _free_loopback_port()
    url_base = f"http://127.0.0.1:{api_port}"
    logs = tmp_root / "api-workers"
    logs.mkdir(parents=True, exist_ok=True)
    child_env = os.environ.copy()
    child_env.update({"DJANGO_DEBUG": "1", "DJANGO_SETTINGS_MODULE": "config.settings",
                      "PYTHONDONTWRITEBYTECODE": "1"})
    server_log = (logs / "api.log").open("w", encoding="utf-8")
    server = subprocess.Popen([sys.executable, str(SCRIPT), "__api", str(media_root), str(api_port)],
                              cwd=ROOT, env=child_env, stdout=server_log, stderr=subprocess.STDOUT,
                              start_new_session=True)
    startup = time.perf_counter()
    warmup_status = None
    while time.perf_counter() - startup < 45:
        warm = _http_get(url_base + "/health/")
        if warm["status"] == 200 and warm["valid_contract"]:
            warmup_status = warm
            break
        if server.poll() is not None:
            break
        time.sleep(0.1)
    api_start_seconds = time.perf_counter() - startup
    if warmup_status is None:
        server.terminate()
        raise RuntimeError("API local no llegó a health 200; revisar api.log en el directorio de ensayo")

    workers = {}
    logs_files = {}
    for job in state["jobs"]:
        worker_tmp = tmp_root / f"worker-{job['label']}"
        worker_tmp.mkdir(parents=True, exist_ok=True)
        stdout_path = logs / f"worker-{job['label']}.log"
        logs_files[job["label"]] = str(stdout_path)
        stream = stdout_path.open("w", encoding="utf-8")
        env = child_env.copy()
        env["TESISMCP_BENCH_TMP_ROOT"] = str(worker_tmp)
        command = [sys.executable, str(SCRIPT), "__worker", str(media_root), str(worker_tmp), job["job_id"]]
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        workers[job["label"]] = process
    processes = {"api": server.pid, **{f"worker:{name}": proc.pid for name, proc in workers.items()}}
    sampler = ResourceSampler(processes, [tmp_root], args.db_container, db_cgroup_dir=db_cgroup_dir)
    sampler.start()
    routes = [url_base + "/health/", url_base + "/api/v1/auth/session/"]
    request_started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(_http_get, [routes[i % 2] for i in range(40)]))
    request_elapsed = time.perf_counter() - request_started
    worker_exits = {}
    for label, proc in workers.items():
        try:
            worker_exits[label] = proc.wait(timeout=300)
        except subprocess.TimeoutExpired:
            proc.terminate()
            worker_exits[label] = "TIMEOUT"
    resources = sampler.stop()
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)
    server_log.close()
    api_process_metrics = _json_last_line(logs / "api.log").get("benchmark_api_metrics", {})
    worker_process_metrics = {name: _json_last_line(Path(path)).get("benchmark_worker_metrics", {})
                              for name, path in logs_files.items()}
    jobs_result = _job_records(state, media_root)
    after = _db_size_snapshot()
    latencies = [response["seconds"] for response in responses]
    export_result = _run_export(state, actor, media_root, tmp_root, args.db_container)
    actor_result = {
        "database": db_info,
        "samples": [{k: row[k] for k in ("label", "kind", "file", "bytes", "sha256")} for row in state["jobs"]],
        "api": {"bind": "127.0.0.1", "startup_seconds": api_start_seconds,
                "warmup_health_status": warmup_status["status"], "concurrent_requests": len(responses),
                "concurrency": 4, "routes": {"/health/": 20, "/api/v1/auth/session/": 20},
                "status_counts": {str(code): sum(1 for r in responses if r["status"] == code)
                                  for code in sorted({r["status"] for r in responses}, key=lambda x: str(x))},
                "contract_valid_count": sum(bool(r["valid_contract"]) for r in responses),
                "errors": [r for r in responses if not r["valid_contract"]],
                "request_elapsed_seconds": request_elapsed,
                "request_latency_seconds": {"p50": _percentile(latencies, .50),
                                             "p95": _percentile(latencies, .95),
                                             "max": max(latencies) if latencies else None}},
        "workers": {"count": len(workers), "concurrency": len(workers),
                    "exit_codes": worker_exits, "logs": logs_files,
                    "process_metrics": worker_process_metrics, **jobs_result},
        "api_process_metrics": api_process_metrics,
        "export_docx": export_result,
        "resource_samples": resources,
        "postgres_delta": {"database_bytes_before": before["database_bytes"],
                           "database_bytes_after": after["database_bytes"],
                           "relation_bytes_before": before["relation_bytes"],
                           "relation_bytes_after": after["relation_bytes"],
                           "stats_before": before["pg_stat_database"],
                           "stats_after": after["pg_stat_database"],
                           "stats_delta": _stat_delta(before["pg_stat_database"], after["pg_stat_database"])},
        "limits": ["40 GET locales; no auth writes, SMTP, external DOI/OpenAlex, cloud or user documents.",
                   "La memoria API/worker es PSS/RSS de process groups; PostgreSQL es docker stats del contenedor y se informa aparte."],
    }
    if not jobs_result["all_succeeded"] or any(code != 0 for code in worker_exits.values()) or actor_result["api"]["errors"]:
        actor_result["exit_code"] = 1
    else:
        actor_result["exit_code"] = 0
    return actor_result


def _free_loopback_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _run_export(state: dict, actor, media_root: Path, tmp_root: Path, db_container: str) -> dict:
    db_cgroup_dir = _container_cgroup_dir(db_container)
    output = tmp_root / "export.log"
    process = subprocess.Popen([sys.executable, str(SCRIPT), "__export", state["export_project_id"],
                                str(actor.pk), str(media_root)], cwd=ROOT, env=os.environ.copy(),
                               stdout=output.open("w", encoding="utf-8"), stderr=subprocess.STDOUT,
                               start_new_session=True)
    sampler = ResourceSampler({"export": process.pid}, [tmp_root], db_container,
                              db_cgroup_dir=db_cgroup_dir)
    sampler.start()
    code = process.wait(timeout=120)
    resources = sampler.stop()
    result = _json_last_line(output)
    result.update({"exit_code": code, "resource_samples": resources,
                   "source_markdown_characters": state["export_markdown_characters"],
                   "source_markdown_sha256": state["export_markdown_sha256"]})
    return result


def _pdf_pages_json(pdf: Path, output: Path) -> dict:
    info = subprocess.run(["pdfinfo", str(pdf)], check=True, capture_output=True, text=True).stdout
    match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.MULTILINE)
    if not match:
        raise RuntimeError("pdfinfo no informó páginas físicas")
    count = int(match.group(1))
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True,
                          capture_output=True, text=True).stdout
    pages = text.split("\f")
    while len(pages) > count and not pages[-1].strip():
        pages.pop()
    if len(pages) != count:
        raise RuntimeError(f"pdftotext={len(pages)} páginas; pdfinfo={count}")
    data = {"pdf_sha256": _sha256(pdf), "pdf_bytes": pdf.stat().st_size,
            "repository_path": str(pdf.relative_to(ROOT)), "pdf_filename": pdf.name,
            "physical_pages": count, "pages": pages}
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return {"bytes": pdf.stat().st_size, "sha256": data["pdf_sha256"], "physical_pages": count,
            "pages_with_text": sum(bool(page.strip()) for page in pages)}


def _seed_fastembed(media_root: Path, tmp_root: Path) -> tuple[dict, dict]:
    _setup_django()
    from django.test.utils import override_settings
    spec = importlib.util.spec_from_file_location("tesismcp_semantic_seed", ROOT / "scripts/ensayo_busqueda_semantica.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pages_path = tmp_root / "semantic-pages.json"
    sample = _pdf_pages_json(SAMPLE_PDF, pages_path)
    args = argparse.Namespace(pdf=SAMPLE_PDF, pages_json=pages_path, synthetic_per_project=32)
    with override_settings(MEDIA_ROOT=str(media_root)):
        state = module._sembrar(args)
    return state, sample


def _fastembed_child(state_path: Path, media_root: Path, tmp_root: Path, model_path: Path,
                     expected_db: str) -> int:
    process_started = time.perf_counter()
    _setup_django()
    database = _guard_database(expected_db)
    from django.contrib.auth import get_user_model
    from django.db import connection
    from django.db.models import Q
    from django.test.utils import override_settings
    storage_settings = override_settings(MEDIA_ROOT=str(media_root))
    storage_settings.enable()
    from pgvector.django import CosineDistance
    state = json.loads(state_path.read_text(encoding="utf-8"))
    from thesis.integraciones.incrustaciones import (
        NOMBRE_MODELO_INCRUSTACION, REVISION_MODELO_INCRUSTACION, VECTOR_DIMENSIONS,
        _modelo, incrustar_textos,
    )
    from thesis.models import SourcePassage
    from thesis.servicios.busqueda import buscar_pasajes_fuente, indexar_pasajes_fuente
    from thesis.servicios.errores import ErrorDominio

    if os.getenv("HF_HUB_OFFLINE") != "1" or VECTOR_DIMENSIONS != 384:
        raise RuntimeError("FastEmbed exige modo offline y las 384 dimensiones fijadas")
    actor = get_user_model().objects.get(pk=state["owner_id"])
    outsider = get_user_model().objects.get(pk=state["outsider_id"])
    if SourcePassage.objects.exists():
        raise RuntimeError("La base aislada debe comenzar sin pasajes vectoriales")
    postgres_before = _db_size_snapshot()
    pdf_source_id = state["pdf"]["source_id"]
    synthetic_sources = state["synthetic_sources"]

    model_started = time.perf_counter()
    model = _modelo()
    model_ready_seconds = time.perf_counter() - model_started
    model_metadata = {
        "name": NOMBRE_MODELO_INCRUSTACION,
        "revision": REVISION_MODELO_INCRUSTACION,
        "dimensions": VECTOR_DIMENSIONS,
        "path": str(model_path),
        "bytes": sum(path.stat().st_size for path in model_path.iterdir() if path.is_file()),
        "fastembed_version": importlib.metadata.version("fastembed"),
        "onnxruntime_version": importlib.metadata.version("onnxruntime"),
        "offline": True,
    }
    if model is None:
        raise RuntimeError("FastEmbed no devolvió el modelo fijado")

    # Proceso nuevo y modelo residente frío; el artefacto ya está preparado en disco.
    cold_started = time.perf_counter()
    cold_result = indexar_pasajes_fuente(actor, state["projects"]["alfa"], pdf_source_id)
    cold_index_seconds = time.perf_counter() - cold_started

    def index_one(name: str) -> dict:
        started = time.perf_counter()
        result = indexar_pasajes_fuente(actor, state["projects"][name], synthetic_sources[name])
        return {"project": name, "source_id": result["source_id"],
                "passages": result["indexed_passages"], "status": result["index_status"],
                "duration_seconds": time.perf_counter() - started}

    concurrent_index_started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        concurrent_index = list(pool.map(index_one, ("beta", "gamma", "delta", "alfa")))
    concurrent_index_seconds = time.perf_counter() - concurrent_index_started

    before_retry = list(SourcePassage.objects.filter(
        Q(excerpt__source_id=synthetic_sources["beta"]) | Q(segment__source_id=synthetic_sources["beta"])
    ).order_by("pk").values("text_sha256", "start_char", "excerpt_id", "segment_id"))
    retry_started = time.perf_counter()
    retry = indexar_pasajes_fuente(actor, state["projects"]["beta"], synthetic_sources["beta"])
    retry_seconds = time.perf_counter() - retry_started
    after_retry = list(SourcePassage.objects.filter(
        Q(excerpt__source_id=synthetic_sources["beta"]) | Q(segment__source_id=synthetic_sources["beta"])
    ).order_by("pk").values("text_sha256", "start_char", "excerpt_id", "segment_id"))
    retry_equivalent = before_retry == after_retry and len(after_retry) == retry["indexed_passages"]
    if not retry_equivalent:
        raise RuntimeError("La reindexación no conservó pasajes, hashes y localizadores")

    queries = {
        "alfa": "marcador exclusivo proyecto alfa",
        "beta": "token exclusivo proyecto beta evidencia azul",
        "gamma": "marcador exclusivo proyecto gamma",
        "delta": "marcador exclusivo proyecto delta",
    }

    def search_one(name: str) -> dict:
        started = time.perf_counter()
        result = buscar_pasajes_fuente(actor, state["projects"][name], queries[name], limit=5)
        duration = time.perf_counter() - started
        allowed = {synthetic_sources[name]}
        if name == "alfa":
            allowed.add(pdf_source_id)
        ids = sorted({str(item["source_id"]) for item in result["results"]})
        if not set(ids).issubset(allowed) or synthetic_sources[name] not in ids:
            raise RuntimeError(f"Búsqueda o aislamiento incorrectos en el proyecto {name}: {ids}")
        known_phrase_retrieved = any(queries[name].casefold() in row["text"].casefold()
                                     for row in result["results"])
        if not known_phrase_retrieved:
            raise RuntimeError(f"La búsqueda no devolvió el pasaje de control conocido de {name}")
        return {
            "project": name, "status": result["search_status"], "result_count": len(result["results"]),
            "source_ids": ids, "source_isolation": True, "duration_seconds": duration,
            "known_phrase_retrieved": known_phrase_retrieved,
            "top_results": [{"source_id": str(row["source_id"]), "physical_page": row["physical_page"],
                             "locator_kind": row["locator_kind"], "locator": row["locator"],
                             "text_sha256": row["text_sha256"], "cosine_distance": row["cosine_distance"],
                             "embedding_model": row["embedding_model"]} for row in result["results"]],
        }

    concurrent_search_started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        concurrent_search = list(pool.map(search_one, ("alfa", "beta", "gamma", "delta")))
    concurrent_search_seconds = time.perf_counter() - concurrent_search_started
    try:
        buscar_pasajes_fuente(outsider, state["projects"]["alfa"], queries["alfa"], limit=5)
    except ErrorDominio as exc:
        if exc.code != "NOT_FOUND":
            raise
        outsider_denied = True
    else:
        raise RuntimeError("Un actor fuera del proyecto obtuvo resultados")

    vector = incrustar_textos([queries["alfa"]])[0]
    query = SourcePassage.objects.filter(embedding_model=NOMBRE_MODELO_INCRUSTACION).filter(
        Q(excerpt__source__project_id=state["projects"]["alfa"])
        | Q(segment__source__project_id=state["projects"]["alfa"])
    ).annotate(distance=CosineDistance("embedding", vector)).order_by("distance", "pk")[:5]
    explain = json.loads(query.explain(analyze=True, buffers=True, format="json"))[0]

    dimensions = sorted({len(item.embedding) for item in SourcePassage.objects.only("embedding")})
    if dimensions != [384]:
        raise RuntimeError(f"Dimensiones de vectores inesperadas: {dimensions}")
    pdf_passages = SourcePassage.objects.filter(excerpt__source_id=state["pdf"]["source_id"])
    pdf_pages = sorted(set(pdf_passages.values_list("excerpt__page_no", flat=True)))
    if any(page not in state["pdf"]["physical_pages_with_text"] for page in pdf_pages):
        raise RuntimeError("La indexación inventó un localizador de página física")
    for item in SourcePassage.objects.filter(
        Q(excerpt__source_id=state["pdf"]["source_id"])
        | Q(segment__source_id__in=list(state["synthetic_sources"].values()))
    ).only("text", "text_sha256"):
        if hashlib.sha256(item.text.encode("utf-8")).hexdigest() != item.text_sha256:
            raise RuntimeError("El hash de texto indexado no coincide")

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_database_size(current_database())")
        database_size = cursor.fetchone()[0]
        cursor.execute("SELECT pg_total_relation_size('source_passage'), pg_relation_size('source_passage')")
        passage_total, passage_heap = cursor.fetchone()
        cursor.execute("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid <> pg_backend_pid()")
        db_connections_after = cursor.fetchone()[0]
    postgres_after = _db_size_snapshot()
    report = {
        "exit_code": 0, "database": database,
        "model": model_metadata,
        "startup": {"process_to_model_ready_seconds": time.perf_counter() - process_started,
                    "model_initialization_seconds": model_ready_seconds,
                    "cold_first_pdf_index_seconds": cold_index_seconds,
                    "cold_first_pdf_passages": cold_result["indexed_passages"]},
        "corpus": {"pdf_bytes": state["pdf"]["bytes"], "pdf_sha256": state["pdf"]["sha256"],
                   "pdf_physical_pages": state["pdf"]["physical_pages"], "pdf_pages_indexed": pdf_pages,
                   "synthetic_project_count": len(state["projects"]),
                   "synthetic_passages": state["synthetic_passages_total"],
                   "total_passages": SourcePassage.objects.count()},
        "indexing": {"concurrency": 4, "wall_seconds": concurrent_index_seconds,
                     "runs": concurrent_index,
                     "warm_reindex": {"project": "beta", "duration_seconds": retry_seconds,
                                      "passages": retry["indexed_passages"],
                                      "equivalent_hashes_and_locators": retry_equivalent}},
        "search": {"concurrency": 4, "wall_seconds": concurrent_search_seconds,
                   "runs": concurrent_search, "outsider_denied": outsider_denied},
        "postgres": {"database_size_bytes": database_size,
                     "source_passage_total_bytes": passage_total,
                     "source_passage_heap_bytes": passage_heap,
                     "other_connections_after": db_connections_after,
                     "pg_stat_database_before": postgres_before["pg_stat_database"],
                     "pg_stat_database_after": postgres_after["pg_stat_database"],
                     "pg_stat_database_delta": _stat_delta(postgres_before["pg_stat_database"],
                                                           postgres_after["pg_stat_database"]),
                     "database_bytes_before": postgres_before["database_bytes"],
                     "database_bytes_after": postgres_after["database_bytes"],
                     "explain_analyze_buffers": explain},
        "integrity": {"vector_dimensions": dimensions, "sha256_passages_valid": True,
                      "physical_page_locators_valid": True, "source_hashes": _verify_fastembed_hashes(state)},
    }
    print(json.dumps(report, ensure_ascii=False, default=str))
    return 0


def _verify_fastembed_hashes(state: dict) -> dict:
    from thesis.models import DocumentoFuente, ExtractoFuente, SegmentoFuente, SourcePassage
    from thesis.servicios.almacenamiento_archivos import hash_archivo

    pdf = state["pdf"]
    source = DocumentoFuente.objects.get(pk=pdf["source_id"])
    digest, size = hash_archivo(source.storage_key)
    if (digest, size) != (pdf["sha256"], pdf["bytes"]):
        raise RuntimeError("SHA-256 o tamaño del PDF guardado cambió")
    excerpts = list(ExtractoFuente.objects.filter(source=source).order_by("page_no").values_list(
        "page_no", "text", "text_sha256"))
    for _page, text, recorded in excerpts:
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != recorded:
            raise RuntimeError("Hash de extracto PDF no coincide")
    synthetic = {}
    for name, source_id in state["synthetic_sources"].items():
        item = DocumentoFuente.objects.get(pk=source_id)
        item_digest, item_size = hash_archivo(item.storage_key)
        segments = list(SegmentoFuente.objects.filter(source=item).values_list("text", "text_sha256", "locator_json"))
        if item_digest != item.sha256:
            raise RuntimeError(f"Hash de archivo sintético {name} no coincide")
        for text, recorded, locator in segments:
            if hashlib.sha256(text.encode("utf-8")).hexdigest() != recorded or not locator.get("ordinal"):
                raise RuntimeError(f"Hash o localizador sintético {name} no coincide")
        count = SourcePassage.objects.filter(segment__source=item).count()
        if count != state["synthetic_passages_expected"][name]:
            raise RuntimeError(f"Conteo de pasajes sintéticos {name} no coincide")
        synthetic[name] = {"sha256": item_digest, "bytes": item_size,
                           "segments": len(segments), "passages": count}
    return {"pdf_sha256": digest, "pdf_bytes": size, "pdf_excerpt_count": len(excerpts),
            "synthetic_sources": synthetic}


def _main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "__api":
        return _api_child(Path(argv[1]), int(argv[2]))
    if argv and argv[0] == "__worker":
        return _worker_child(Path(argv[1]), Path(argv[2]), argv[3])
    if argv and argv[0] == "__export":
        return _export_child(argv[1], argv[2], Path(argv[3]))
    if argv and argv[0] == "__fastembed":
        return _fastembed_child(Path(argv[1]), Path(argv[2]), Path(argv[3]), Path(argv[4]), argv[5])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("api-workers", "fastembed", "all"), default="all")
    parser.add_argument("--expected-db", default="tesismcp_cargas")
    parser.add_argument("--db-container", required=True)
    parser.add_argument("--media-root", type=Path, required=True)
    parser.add_argument("--tmp-root", type=Path, required=True)
    parser.add_argument("--model-path", type=Path, default=ROOT / "var/models/fastembed/pinned")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    _setup_django()
    database = _guard_database(args.expected_db)
    args.media_root.mkdir(parents=True, exist_ok=True)
    args.tmp_root.mkdir(parents=True, exist_ok=True)
    result = {"schema_version": 1, "created_at_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "local only; PostgreSQL/pgvector temporary; no external email/metadata/cloud; local copies in temporary MEDIA_ROOT",
              "database": database, "environment": _versions(), "sample_inventory": _inventory(),
              "measurements": {}}
    exit_code = 0
    if args.mode in {"api-workers", "all"}:
        result["measurements"]["api_workers"] = _run_api_workers(args)
        exit_code = max(exit_code, result["measurements"]["api_workers"]["exit_code"])
    if args.mode in {"fastembed", "all"}:
        if os.getenv("HF_HUB_OFFLINE") != "1":
            raise RuntimeError("FastEmbed requiere HF_HUB_OFFLINE=1")
        from django.db import connections
        connections.close_all()
        state, sample = _seed_fastembed(args.media_root, args.tmp_root)
        state_path = args.tmp_root / "fastembed-state.json"
        state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        stdout = args.tmp_root / "fastembed-child.jsonl"
        stderr = args.tmp_root / "fastembed-child.log"
        env = os.environ.copy()
        env.update({"HF_HUB_OFFLINE": "1", "TESISMCP_FASTEMBED_MODEL_PATH": str(args.model_path),
                    "DJANGO_SETTINGS_MODULE": "config.settings"})
        db_cgroup_dir = _container_cgroup_dir(args.db_container)
        with stdout.open("w", encoding="utf-8") as out, stderr.open("w", encoding="utf-8") as err:
            child = subprocess.Popen([sys.executable, str(SCRIPT), "__fastembed", str(state_path),
                                      str(args.media_root), str(args.tmp_root), str(args.model_path),
                                      args.expected_db], cwd=ROOT, env=env, stdout=out, stderr=err,
                                     start_new_session=True)
            sampler = ResourceSampler({"fastembed": child.pid}, [args.tmp_root], args.db_container,
                                      db_cgroup_dir=db_cgroup_dir)
            sampler.start()
            code = child.wait(timeout=600)
            resources = sampler.stop()
        child_report = _json_last_line(stdout)
        child_report["exit_code"] = code
        child_report["resource_samples"] = resources
        child_report["stderr_tail"] = stderr.read_text(encoding="utf-8", errors="replace")[-2000:]
        child_report["sample"] = sample
        child_report["log_paths"] = {"stdout": str(stdout), "stderr": str(stderr)}
        result["measurements"]["fastembed"] = child_report
        exit_code = max(exit_code, code)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise FileExistsError(f"No se sobrescribe evidencia previa: {args.output}")
    result["exit_code"] = exit_code
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "exit_code": exit_code,
                      "measurement_names": list(result["measurements"])}, ensure_ascii=False))
    return exit_code


def _versions() -> dict:
    names = ["Django", "psycopg", "pgvector", "fastembed", "onnxruntime", "python-docx", "python-pptx", "openpyxl"]
    versions = {}
    for name in names:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = "MISSING"
    return {"python": sys.version, "platform": sys.platform, "cpu_count": os.cpu_count(), "packages": versions}


def _inventory() -> list[dict]:
    files = []
    for label, path in (("real_pdf_34p", SAMPLE_PDF), ("real_docx", SAMPLE_DOCX), ("real_pptx", SAMPLE_PPTX)):
        if not path.is_file():
            continue
        record = {"label": label, "file": path.name, "bytes": path.stat().st_size, "sha256": _sha256(path),
                  "provenance": "local repository; original read-only; copied to temporary MEDIA_ROOT for jobs"}
        if path.suffix.lower() == ".pdf":
            info = subprocess.run(["pdfinfo", str(path)], check=True, capture_output=True, text=True).stdout
            record["physical_pages"] = int(re.search(r"^Pages:\s+(\d+)\s*$", info, re.M).group(1))
        elif path.suffix.lower() == ".docx":
            from docx import Document
            doc = Document(path)
            record["paragraphs"] = len(doc.paragraphs)
            record["tables"] = len(doc.tables)
            record["sections"] = len(doc.sections)
        elif path.suffix.lower() == ".pptx":
            from pptx import Presentation
            record["slides"] = len(Presentation(path).slides)
        files.append(record)
    files.append({"label": "real_xlsx", "status": "NO MUESTRA LOCAL EN docs", "measurement": "NO MEDIDO"})
    return files


def main() -> int:
    return _main()


if __name__ == "__main__":
    raise SystemExit(main())
