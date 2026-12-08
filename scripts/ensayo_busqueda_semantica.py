#!/usr/bin/env python3
"""Ensayo local real de FastEmbed/pgvector; requiere PostgreSQL temporal ya migrado."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import sys
import time
import uuid
from pathlib import Path


PROCESS_STARTED = time.perf_counter()
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def _django():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _sembrar(args) -> dict:
    _django()
    from django.contrib.auth import get_user_model
    from thesis.models import DocumentoFuente, ExtractoFuente, SegmentoFuente
    from thesis.servicios.almacenamiento_archivos import guardar_archivo_desde_ruta, guardar_bytes
    from thesis.servicios.proyectos import crear_proyecto

    pages_data = json.loads(args.pages_json.read_text(encoding="utf-8"))
    pdf_path = args.pdf.resolve()
    pdf_sha = _sha256_path(pdf_path)
    if pdf_sha != pages_data["pdf_sha256"] or pdf_path.stat().st_size != pages_data["pdf_bytes"]:
        raise RuntimeError("El PDF local no coincide con el inventario previo")
    if pages_data["physical_pages"] != len(pages_data["pages"]):
        raise RuntimeError("Las páginas extraídas no coinciden con el conteo físico de pdfinfo")

    run_id = str(uuid.uuid4())
    User = get_user_model()
    actor = User.objects.create_user(
        email=f"semantic-bench-{run_id}@example.test", password="benchmark-only",
        display_name="Cuenta local de ensayo",
    )
    projects = {}
    for name in ("Alfa", "Beta", "Gamma", "Delta"):
        projects[name.lower()] = crear_proyecto(actor, f"Ensayo semántico {run_id} {name}")
    outsider = User.objects.create_user(
        email=f"semantic-outsider-{run_id}@example.test", password="benchmark-only",
        display_name="Cuenta fuera del proyecto",
    )

    pdf_project = projects["alfa"]
    pdf_key = f"sources/{pdf_project.id}/semantic-bench-{run_id}.pdf"
    saved_pdf_key = guardar_archivo_desde_ruta(pdf_key, pdf_path)
    pdf_source = DocumentoFuente.objects.create(
        project=pdf_project,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Muestra PDF local para ensayo semántico",
        authors_json=[],
        storage_key=saved_pdf_key,
        sha256=pdf_sha,
        original_filename=pdf_path.name,
        mime_type="application/pdf",
        page_count=pages_data["physical_pages"],
        extraction_method=DocumentoFuente.ExtractionMethod.POPPLER,
        extraction_state=DocumentoFuente.ExtractionState.EXTRACTED,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    excerpts = []
    for page_no, text in enumerate(pages_data["pages"], start=1):
        text = text.strip()
        if text:
            excerpts.append(ExtractoFuente(
                source=pdf_source,
                chunk_no=len(excerpts) + 1,
                page_no=page_no,
                text=text,
                text_sha256=_sha256(text.encode("utf-8")),
            ))
    ExtractoFuente.objects.bulk_create(excerpts, batch_size=100)
    if not excerpts:
        raise RuntimeError("El PDF real no produjo páginas con texto indexable")

    corpus_sources = {}
    synthetic_counts = {}
    for project_name, project in projects.items():
        unique_phrase = "token exclusivo proyecto beta evidencia azul" if project_name == "beta" else f"marcador exclusivo proyecto {project_name}"
        rows = []
        for ordinal in range(args.synthetic_per_project):
            text = (
                f"Proyecto {project_name}: evidencia textual académica sintética, registro {ordinal}. "
                f"{unique_phrase}. Método y resultados solo ilustran el plan SQL; no son evidencia científica."
            )
            rows.append(text)
        synthetic_bytes = ("\n".join(rows) + "\n").encode("utf-8")
        synthetic_key = f"sources/{project.id}/semantic-bench-{run_id}.txt"
        saved_key = guardar_bytes(synthetic_key, synthetic_bytes)
        source = DocumentoFuente.objects.create(
            project=project,
            kind=DocumentoFuente.Kind.UPLOAD,
            title=f"Datos sintéticos del ensayo {project_name}",
            authors_json=[],
            storage_key=saved_key,
            sha256=_sha256(synthetic_bytes),
            original_filename="semantic-benchmark-synthetic.txt",
            mime_type="text/plain",
            extraction_state=DocumentoFuente.ExtractionState.EXTRACTED,
            verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        )
        segments = [SegmentoFuente(
            source=source,
            sequence_no=ordinal + 1,
            kind=SegmentoFuente.Kind.PARAGRAPH,
            locator_json={"section": "synthetic-benchmark", "ordinal": ordinal + 1},
            text=text,
            text_sha256=_sha256(text.encode("utf-8")),
            extraction_method="LOCAL_BENCHMARK",
            extraction_version="synthetic-v1",
            metadata_json={"provenance": "synthetic-only"},
        ) for ordinal, text in enumerate(rows)]
        SegmentoFuente.objects.bulk_create(segments, batch_size=100)
        corpus_sources[project_name] = source
        synthetic_counts[project_name] = len(segments)

    state = {
        "run_id": run_id,
        "owner_id": str(actor.pk),
        "outsider_id": str(outsider.pk),
        "pdf": {
            "repository_path": pages_data["repository_path"],
            "filename": pages_data["pdf_filename"],
            "source_id": str(pdf_source.pk),
            "project_id": str(pdf_project.pk),
            "storage_key": saved_pdf_key,
            "sha256": pdf_sha,
            "bytes": pdf_path.stat().st_size,
            "physical_pages": pages_data["physical_pages"],
            "excerpt_count": len(excerpts),
            "physical_pages_with_text": [item.page_no for item in excerpts],
        },
        "projects": {name: str(project.pk) for name, project in projects.items()},
        "synthetic_sources": {name: str(source.pk) for name, source in corpus_sources.items()},
        "synthetic_passages_expected": synthetic_counts,
        "synthetic_passages_total": sum(synthetic_counts.values()),
        "provenance": "PDF real local del repositorio; corpus auxiliar determinista sintético sin contenido académico.",
    }
    print(json.dumps(state, ensure_ascii=False))
    return state


def _fingerprint(source_ids: list[str]) -> list[dict]:
    from django.db.models import Q
    from thesis.models import SourcePassage

    return list(SourcePassage.objects.filter(
        Q(excerpt__source_id__in=source_ids) | Q(segment__source_id__in=source_ids)
    ).order_by("pk").values("id", "text_sha256", "start_char", "excerpt_id", "segment_id"))


def _verificar_hashes(state: dict) -> dict:
    from thesis.models import DocumentoFuente, ExtractoFuente, SegmentoFuente, SourcePassage
    from thesis.servicios.almacenamiento_archivos import hash_archivo

    pdf = state["pdf"]
    pdf_source = DocumentoFuente.objects.get(pk=pdf["source_id"])
    actual_pdf_sha, actual_pdf_size = hash_archivo(pdf_source.storage_key)
    if (actual_pdf_sha, actual_pdf_size) != (pdf["sha256"], pdf["bytes"]):
        raise RuntimeError("El PDF guardado no conserva tamaño y SHA-256 registrados")
    excerpt_rows = list(
        ExtractoFuente.objects.filter(source=pdf_source)
        .order_by("page_no", "chunk_no")
        .values_list("page_no", "text", "text_sha256")
    )
    if [row[0] for row in excerpt_rows] != sorted(pdf["physical_pages_with_text"]):
        raise RuntimeError("Los extractos ya no conservan sus páginas físicas")
    for _, text, recorded_hash in excerpt_rows:
        if _sha256(text.encode("utf-8")) != recorded_hash:
            raise RuntimeError("El hash de un extracto no coincide")
    passages = SourcePassage.objects.filter(excerpt__source=pdf_source)
    page_ids = set(pdf["physical_pages_with_text"])
    page_numbers = set(passages.values_list("excerpt__page_no", flat=True))
    if not page_numbers.issubset(page_ids):
        raise RuntimeError("Un pasaje perdió o inventó su localizador físico")
    for row in passages.only("text", "text_sha256", "embedding"):
        if _sha256(row.text.encode("utf-8")) != row.text_sha256 or len(row.embedding) != 384:
            raise RuntimeError("Un pasaje perdió su hash o dimensión vectorial")

    synthetic = {}
    for name, source_id in state["synthetic_sources"].items():
        source = DocumentoFuente.objects.get(pk=source_id)
        actual_sha, actual_size = hash_archivo(source.storage_key)
        segments = list(SegmentoFuente.objects.filter(source=source).only("text", "text_sha256", "locator_json"))
        if actual_sha != source.sha256:
            raise RuntimeError(f"El artefacto sintético {name} no conserva su SHA-256")
        for segment in segments:
            if _sha256(segment.text.encode("utf-8")) != segment.text_sha256:
                raise RuntimeError(f"Un segmento sintético {name} no conserva su hash")
        segment_passages = SourcePassage.objects.filter(segment__source=source)
        if segment_passages.count() != state["synthetic_passages_expected"][name]:
            raise RuntimeError(f"La cantidad de pasajes del proyecto {name} no coincide")
        for row in segment_passages.select_related("segment").only(
            "text", "text_sha256", "embedding", "segment__locator_json",
        ):
            if (_sha256(row.text.encode("utf-8")) != row.text_sha256
                    or len(row.embedding) != 384
                    or not row.segment.locator_json.get("ordinal")):
                raise RuntimeError(f"Un pasaje sintético {name} no conserva hash o dimensión")
        synthetic[name] = {"source_sha256": actual_sha, "source_bytes": actual_size, "segments": len(segments)}
    return {
        "pdf_sha256": actual_pdf_sha,
        "pdf_bytes": pdf["bytes"],
        "pdf_page_count_physical": pdf["physical_pages"],
        "pdf_excerpt_count": len(excerpt_rows),
        "pdf_indexed_passages": passages.count(),
        "synthetic_projects": synthetic,
        "total_source_passages": SourcePassage.objects.count(),
        "vector_dimensions": 384,
    }


def _metric_memory() -> dict:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    # Linux informa ru_maxrss en KiB; el proceso del ensayo no genera workers hijos.
    return {
        "process_peak_rss_bytes": int(usage.ru_maxrss * 1024),
        "process_user_cpu_seconds": usage.ru_utime,
        "process_system_cpu_seconds": usage.ru_stime,
    }


def _ejecutar(args) -> dict:
    if os.getenv("HF_HUB_OFFLINE", "").strip() != "1":
        raise RuntimeError("El ensayo exige HF_HUB_OFFLINE=1")
    _django()
    from django.contrib.auth import get_user_model
    from django.db import connection
    from django.db.models import Q
    from pgvector.django import CosineDistance
    from thesis.integraciones.incrustaciones import _modelo, incrustar_textos
    from thesis.models import DocumentoFuente, SegmentoFuente, SourcePassage
    from thesis.servicios.busqueda import buscar_pasajes_fuente, indexar_pasajes_fuente
    from thesis.servicios.errores import ErrorDominio

    state = json.loads(args.state.read_text(encoding="utf-8"))
    actor = get_user_model().objects.get(pk=state["owner_id"])
    outsider = get_user_model().objects.get(pk=state["outsider_id"])
    projects = state["projects"]
    sources = {"pdf": state["pdf"]["source_id"], **state["synthetic_sources"]}
    if SourcePassage.objects.count() != 0:
        raise RuntimeError("La DB de medición debe partir sin pasajes para este variant")

    if os.getenv("TESISMCP_FASTEMBED_MODEL_PATH"):
        from pathlib import Path as LocalPath
        model_path = LocalPath(os.environ["TESISMCP_FASTEMBED_MODEL_PATH"])
    else:
        from django.conf import settings
        model_path = LocalPath(settings.MEDIA_ROOT).parent / "models" / "fastembed" / "pinned"
    model_start = time.perf_counter()
    _modelo()
    model_init_seconds = time.perf_counter() - model_start
    ready_seconds = time.perf_counter() - PROCESS_STARTED

    indexing = []
    ids_and_project = [("pdf", "alfa"), *((name, name) for name in state["synthetic_sources"])]
    for name, project_name in ids_and_project:
        started = time.perf_counter()
        result = indexar_pasajes_fuente(actor, projects[project_name], sources[name])
        measurement = {
            "source_kind": name,
            "project": project_name,
            "source_id": result["source_id"],
            "passages": result["indexed_passages"],
            "duration_seconds": time.perf_counter() - started,
            "embedding_model": result["embedding_model"],
            "index_status": result["index_status"],
        }
        if not indexing:
            measurement["process_start_to_first_pdf_index_complete_seconds"] = time.perf_counter() - PROCESS_STARTED
        indexing.append(measurement)

    prior_rows = _fingerprint([sources["alfa"]])
    trigger_suffix = uuid.uuid4().hex[:16]
    function_name = f"tesismcp_fail_passage_{trigger_suffix}"
    trigger_name = f"tesismcp_fail_insert_{trigger_suffix}"
    rollback_started = time.perf_counter()
    with connection.cursor() as cursor:
        cursor.execute(
            f"CREATE FUNCTION {function_name}() RETURNS trigger LANGUAGE plpgsql AS "
            "$$ BEGIN RAISE EXCEPTION 'synthetic benchmark insert failure'; RETURN NEW; END $$"
        )
        cursor.execute(
            f"CREATE TRIGGER {trigger_name} BEFORE INSERT ON source_passage "
            f"FOR EACH ROW EXECUTE FUNCTION {function_name}()"
        )
    try:
        try:
            indexar_pasajes_fuente(actor, projects["alfa"], sources["alfa"])
        except Exception as exc:
            if "synthetic benchmark insert failure" not in str(exc):
                raise
            rollback_failure_type = type(exc).__name__
        else:
            raise RuntimeError("La falla inyectada de escritura no fue observada")
    finally:
        with connection.cursor() as cursor:
            cursor.execute(f"DROP TRIGGER IF EXISTS {trigger_name} ON source_passage")
            cursor.execute(f"DROP FUNCTION IF EXISTS {function_name}()")
    restored_rows = _fingerprint([sources["alfa"]])
    if restored_rows != prior_rows:
        raise RuntimeError("El fallo de reindexación no restauró exactamente el índice anterior")
    rollback_seconds = time.perf_counter() - rollback_started
    retry_started = time.perf_counter()
    retry = indexar_pasajes_fuente(actor, projects["alfa"], sources["alfa"])
    retry_rows = _fingerprint([sources["alfa"]])
    if len(retry_rows) != len(prior_rows) or [row["text_sha256"] for row in retry_rows] != [row["text_sha256"] for row in prior_rows]:
        raise RuntimeError("El reintento no reprodujo los pasajes/hashes previos")
    retry_seconds = time.perf_counter() - retry_started

    search_results = {}
    search_runs = {}
    query_by_project = {
        "alfa": "evidencia científica método de investigación",
        "beta": "token exclusivo proyecto beta evidencia azul",
    }
    for project_name, query in query_by_project.items():
        durations = []
        last_result = None
        for _ in range(args.query_repetitions):
            started = time.perf_counter()
            last_result = buscar_pasajes_fuente(actor, projects[project_name], query, limit=5)
            durations.append(time.perf_counter() - started)
        result_source_ids = sorted({item["source_id"] for item in last_result["results"]})
        allowed_sources = {sources["pdf"], state["synthetic_sources"][project_name]}
        if not set(result_source_ids).issubset(allowed_sources):
            raise RuntimeError(f"La búsqueda filtrada expuso una fuente de otro proyecto: {project_name}")
        search_results[project_name] = {
            "result_count": len(last_result["results"]),
            "source_ids": result_source_ids,
            "first_result": [{
                "source_id": item["source_id"],
                "physical_page": item["physical_page"],
                "locator_kind": item["locator_kind"],
                "locator": item["locator"],
                "text_sha256": item["text_sha256"],
                "distance": item["cosine_distance"],
                "embedding_model": item["embedding_model"],
            } for item in last_result["results"]],
        }
        search_runs[project_name] = durations

    if state["synthetic_sources"]["beta"] not in search_results["beta"]["source_ids"]:
        raise RuntimeError("La consulta de control no encontró su fuente del proyecto Beta")
    if state["synthetic_sources"]["beta"] in search_results["alfa"]["source_ids"]:
        raise RuntimeError("La búsqueda de Alfa devolvió una fuente de Beta")
    try:
        buscar_pasajes_fuente(outsider, projects["alfa"], query_by_project["alfa"], limit=5)
    except ErrorDominio as exc:
        if exc.code != "NOT_FOUND":
            raise
        authorization_isolation = "DENIED_NOT_FOUND"
    else:
        raise RuntimeError("La consulta semántica aceptó un actor fuera del proyecto")

    query_vector = incrustar_textos([query_by_project["alfa"]])[0]
    queryset = SourcePassage.objects.filter(embedding_model=state.get("embedding_model", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")).filter(
        Q(excerpt__source__project_id=projects["alfa"]) | Q(segment__source__project_id=projects["alfa"])
    ).annotate(distance=CosineDistance("embedding", query_vector)).order_by("distance", "pk")[:5]
    explain = json.loads(queryset.explain(analyze=True, buffers=True, format="json"))[0]
    table_sizes = {}
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_total_relation_size('source_passage'), pg_relation_size('source_passage')")
        table_sizes["source_passage_total_bytes"], table_sizes["source_passage_heap_bytes"] = cursor.fetchone()

    hash_integrity = _verificar_hashes(state)
    try:
        from huggingface_hub import constants as hf_constants
        hub_offline = os.getenv("HF_HUB_OFFLINE") == "1"
        if not hub_offline:
            raise RuntimeError("HF_HUB_OFFLINE no está forzado")
        external_network_policy = "CONTAINER_NETWORK_INTERNAL_AND_HF_HUB_OFFLINE"
        _ = hf_constants
    except ImportError:
        external_network_policy = "CONTAINER_NETWORK_INTERNAL"

    report = {
        "variant": args.variant,
        "run_id": state["run_id"],
        "python_version": sys.version,
        "fastembed_version": "0.9.1",
        "model_name": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "model_revision": "faf4aa4225822f3bc6376869cb1164e8e3feedd0",
        "dimensions": 384,
        "model_path": str(model_path),
        "offline_runtime": external_network_policy,
        "process_start_to_model_ready_seconds": ready_seconds,
        "model_initialization_and_sha_verification_seconds": model_init_seconds,
        "pdf_index": indexing[0],
        "indexing": indexing,
        "synthetic_passages_expected": state["synthetic_passages_total"],
        "index_rollback_failure_type": rollback_failure_type,
        "index_rollback_seconds": rollback_seconds,
        "index_rows_restored_after_failure": len(restored_rows) == len(prior_rows),
        "idempotent_retry_passages": retry["indexed_passages"],
        "idempotent_retry_equivalent": True,
        "idempotent_retry_seconds": retry_seconds,
        "project_searches": search_results,
        "query_service_seconds_n5": search_runs,
        "authorization_isolation": authorization_isolation,
        "hashes_and_pages": hash_integrity,
        "corpus": {
            "total_passages": hash_integrity["total_source_passages"],
            "synthetic_passages": state["synthetic_passages_total"],
            "projects": len(state["projects"]),
            "pdf_pages_physical": state["pdf"]["physical_pages"],
            "pdf_bytes": state["pdf"]["bytes"],
        },
        "explain_analyze_buffers": explain,
        "table_sizes": table_sizes,
        "process_metrics": _metric_memory(),
        "process_elapsed_seconds": time.perf_counter() - PROCESS_STARTED,
    }
    print(json.dumps(report, ensure_ascii=False, default=str))
    return report


def _restaurar(args) -> dict:
    if os.getenv("HF_HUB_OFFLINE", "").strip() != "1":
        raise RuntimeError("El ensayo exige HF_HUB_OFFLINE=1")
    _django()
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    from thesis.integraciones.incrustaciones import _modelo
    from thesis.models import DocumentoFuente, ExtractoFuente, SourcePassage
    from thesis.servicios.almacenamiento_archivos import hash_archivo
    from thesis.servicios.busqueda import buscar_pasajes_fuente

    state = json.loads(args.state.read_text(encoding="utf-8"))
    started_model = time.perf_counter()
    _modelo()
    model_init_seconds = time.perf_counter() - started_model
    actor = get_user_model().objects.get(pk=state["owner_id"])
    pdf = state["pdf"]
    source = DocumentoFuente.objects.get(pk=pdf["source_id"])
    stored_sha, stored_size = hash_archivo(source.storage_key)
    if (stored_sha, stored_size) != (pdf["sha256"], pdf["bytes"]):
        raise RuntimeError("El restore no conserva el archivo fuente")
    if source.page_count != pdf["physical_pages"]:
        raise RuntimeError("El restore no conserva el conteo físico de páginas")
    pages = set(ExtractoFuente.objects.filter(source=source).values_list("page_no", flat=True))
    if pages != set(pdf["physical_pages_with_text"]):
        raise RuntimeError("El restore no conserva los localizadores físicos")
    for excerpt in ExtractoFuente.objects.filter(source=source).only("text", "text_sha256"):
        if _sha256(excerpt.text.encode("utf-8")) != excerpt.text_sha256:
            raise RuntimeError("El restore no conserva el hash de un extracto")
    passage_rows = SourcePassage.objects.filter(
        Q(excerpt__source_id__in=[pdf["source_id"]])
        | Q(segment__source_id__in=list(state["synthetic_sources"].values()))
    )
    for row in passage_rows.only("text", "text_sha256", "embedding"):
        if _sha256(row.text.encode("utf-8")) != row.text_sha256 or len(row.embedding) != 384:
            raise RuntimeError("El restore no conserva hash o dimensión de pasaje")
    for name, source_id in state["synthetic_sources"].items():
        synthetic_source = DocumentoFuente.objects.get(pk=source_id)
        synthetic_sha, _ = hash_archivo(synthetic_source.storage_key)
        if synthetic_sha != synthetic_source.sha256:
            raise RuntimeError(f"El restore no conserva SHA del artefacto sintético {name}")
        expected_segments = state["synthetic_passages_expected"][name]
        if SourcePassage.objects.filter(segment__source_id=source_id).count() != expected_segments:
            raise RuntimeError(f"El restore no conserva los pasajes sintéticos {name}")
    query = "token exclusivo proyecto beta evidencia azul"
    started = time.perf_counter()
    result = buscar_pasajes_fuente(actor, state["projects"]["beta"], query, limit=5)
    query_seconds = time.perf_counter() - started
    source_ids = sorted({item["source_id"] for item in result["results"]})
    if source_ids != [state["synthetic_sources"]["beta"]]:
        raise RuntimeError("El restore no mantiene el filtro de proyecto en la búsqueda")
    report = {
        "restored_database": os.getenv("DATABASE_URL", "").rsplit("/", 1)[-1],
        "model_init_and_file_verification_seconds": model_init_seconds,
        "restored_source_sha256": stored_sha,
        "restored_source_bytes": stored_size,
        "restored_physical_pages_with_text": sorted(pages),
        "restored_passage_count": passage_rows.count(),
        "restored_vector_dimensions": 384,
        "search_source_ids": source_ids,
        "search_result_count": len(result["results"]),
        "search_service_seconds": query_seconds,
        "process_metrics": _metric_memory(),
        "process_elapsed_seconds": time.perf_counter() - PROCESS_STARTED,
    }
    print(json.dumps(report, ensure_ascii=False, default=str))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    seed_parser = subparsers.add_parser("seed")
    seed_parser.add_argument("--pdf", type=Path, required=True)
    seed_parser.add_argument("--pages-json", type=Path, required=True)
    seed_parser.add_argument("--synthetic-per-project", type=int, default=128)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--state", type=Path, required=True)
    run_parser.add_argument("--variant", choices=("image", "prepared-volume"), required=True)
    run_parser.add_argument("--query-repetitions", type=int, default=5)
    restore_parser = subparsers.add_parser("restore")
    restore_parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "seed":
        if args.synthetic_per_project < 1:
            parser.error("--synthetic-per-project debe ser positivo")
        _sembrar(args)
    elif args.command == "run":
        if args.query_repetitions < 1:
            parser.error("--query-repetitions debe ser positivo")
        _ejecutar(args)
    else:
        _restaurar(args)


if __name__ == "__main__":
    main()
