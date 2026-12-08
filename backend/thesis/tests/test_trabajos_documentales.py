import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.files.storage.memory import InMemoryStorage
from django.db import close_old_connections, connections, transaction
from django.test import Client
from django.utils import timezone

from thesis.models import DocumentJob, DocumentoFuente, ExtractoFuente, SourceMetadataCheck
from thesis.servicios.trabajos_documentales import (
    encolar_documento_trabajo, obtener_documento_trabajo, recuperar_trabajos_interrumpidos,
    ejecutar_siguiente_trabajo_documental, ejecutar_trabajo_documental, reclamar_trabajo_documental,
)
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.lease_documental import (
    exigir_lease_documental_en_transaccion,
    registrar_salida_documental,
)
from thesis.servicios.almacenamiento_archivos import guardar_bytes
from thesis.servicios.proyectos import crear_proyecto


@pytest.fixture
def context(db):
    user = get_user_model().objects.create_user(email="job-owner@example.org", password="pass", display_name="Ana")
    other = get_user_model().objects.create_user(email="job-other@example.org", password="pass", display_name="Otra")
    proyecto = crear_proyecto(user, "Trabajos")
    fuente = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, title="Archivo",
        authors_json=[], storage_key="source.pdf", sha256="a" * 64,
        mime_type="application/pdf", verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    ExtractoFuente.objects.create(source=fuente, chunk_no=1, page_no=1,
                                 text="Evidencia", text_sha256=hashlib.sha256(b"Evidencia").hexdigest())
    return user, other, proyecto, fuente


def test_enqueue_is_idempotent_and_project_scoped(context):
    user, other, proyecto, fuente = context
    first = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.GROBID)
    second = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.GROBID)
    assert first["job_id"] == second["job_id"]
    assert first["status"] == "QUEUED"
    assert DocumentJob.objects.count() == 1
    with pytest.raises(ErrorDominio) as denied:
        obtener_documento_trabajo(other, proyecto.id, first["job_id"])
    assert denied.value.code == "NOT_FOUND"


def test_http_enqueues_without_running_heavy_work(context):
    user, other, proyecto, fuente = context
    client = Client()
    client.force_login(user)
    with patch("thesis.servicios.grobid.analyze_fuente_grobid") as heavy:
        respuesta = client.post(f"/api/v1/projects/{proyecto.id}/sources/{fuente.id}/grobid")
    assert respuesta.status_code == 202
    heavy.assert_not_called()
    job_id = respuesta.json()["job_id"]
    assert client.get(f"/api/v1/projects/{proyecto.id}/jobs/{job_id}").json()["status"] == "QUEUED"
    client.force_login(other)
    assert client.get(f"/api/v1/projects/{proyecto.id}/jobs/{job_id}").status_code == 404


def test_worker_saves_result_and_failure(context):
    user, _, proyecto, fuente = context
    first = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    with patch("thesis.servicios.busqueda.indexar_pasajes_fuente", return_value={"indexed_passages": 2}) as trabajo:
        assert ejecutar_siguiente_trabajo_documental() is True
    trabajo.assert_called_once_with(user, proyecto.id, fuente.id)
    done = obtener_documento_trabajo(user, proyecto.id, first["job_id"])
    assert done["status"] == "SUCCEEDED"
    assert done["result"] == {"indexed_passages": 2}
    assert done["attempts"] == 1
    assert ejecutar_siguiente_trabajo_documental() is False

    second = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.GROBID)
    with patch("thesis.servicios.grobid.analyze_fuente_grobid", side_effect=ErrorDominio("GROBID_UNAVAILABLE", "Servicio apagado")):
        assert ejecutar_siguiente_trabajo_documental() is True
    failed = obtener_documento_trabajo(user, proyecto.id, second["job_id"])
    assert failed["status"] == "FAILED"
    assert failed["error_code"] == "GROBID_UNAVAILABLE"
    assert failed["result"] is None


def test_worker_recovers_interrupted_job(context):
    user, _, proyecto, fuente = context
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    DocumentJob.objects.filter(pk=queued["job_id"]).update(
        status=DocumentJob.Status.RUNNING, attempts=1,
        lease_token=__import__("uuid").uuid4(), lease_expires_at=timezone.now() - timedelta(seconds=1),
    )
    recuperar_trabajos_interrumpidos()
    assert obtener_documento_trabajo(user, proyecto.id, queued["job_id"])["status"] == "QUEUED"


def test_doi_check_runs_in_worker(context):
    user, _, proyecto, fuente = context
    fuente.doi = "10.1234/example"
    fuente.save(update_fields=["doi"])
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.DOI_CHECK)
    with patch("thesis.servicios.evidencia.comprobar_fuente_doi", return_value={"registry_record_found": True}) as comprobar:
        assert ejecutar_siguiente_trabajo_documental() is True
    comprobar.assert_called_once_with(user, proyecto.id, fuente.id)
    assert obtener_documento_trabajo(user, proyecto.id, queued["job_id"])["result"]["registry_record_found"] is True


def _ejecutar_en_hilo(**kwargs):
    close_old_connections()
    try:
        return ejecutar_trabajo_documental(**kwargs)
    finally:
        connections.close_all()


@pytest.mark.django_db(transaction=True)
def test_two_workers_claim_and_run_different_jobs_concurrently(context):
    user, _, proyecto, fuente = context
    first = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    second = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.GROBID)
    ambos_dentro = threading.Barrier(2)

    def trabajo(*args):
        ambos_dentro.wait(timeout=8)
        return {"worker": threading.current_thread().name}

    with (patch("thesis.servicios.busqueda.indexar_pasajes_fuente", side_effect=trabajo) as indexar,
          patch("thesis.servicios.grobid.analyze_fuente_grobid", side_effect=trabajo) as grobid,
          ThreadPoolExecutor(max_workers=2) as pool):
        futuros = [
            pool.submit(_ejecutar_en_hilo, job_id=first["job_id"], allowed_kinds=[DocumentJob.Kind.INDEX]),
            pool.submit(_ejecutar_en_hilo, job_id=second["job_id"], allowed_kinds=[DocumentJob.Kind.GROBID]),
        ]
        assert [future.result(timeout=15) for future in futuros] == [True, True]
    indexar.assert_called_once()
    grobid.assert_called_once()
    assert set(DocumentJob.objects.filter(pk__in=[first["job_id"], second["job_id"]])
               .values_list("status", flat=True)) == {DocumentJob.Status.SUCCEEDED}


@pytest.mark.django_db(transaction=True)
def test_duplicate_delivery_of_same_job_id_executes_once(context):
    user, _, proyecto, fuente = context
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    started = threading.Event()
    finish = threading.Event()

    def trabajo(*args):
        started.set()
        assert finish.wait(timeout=8)
        return {"indexed_passages": 1}

    with patch("thesis.servicios.busqueda.indexar_pasajes_fuente", side_effect=trabajo) as indexar:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_ejecutar_en_hilo, job_id=queued["job_id"])
            assert started.wait(timeout=8)
            assert ejecutar_trabajo_documental(job_id=queued["job_id"]) is False
            finish.set()
            assert future.result(timeout=15) is True
    indexar.assert_called_once()
    assert obtener_documento_trabajo(user, proyecto.id, queued["job_id"])["status"] == "SUCCEEDED"


@pytest.mark.django_db(transaction=True)
def test_only_expired_lease_is_recovered_and_crash_before_effect_is_safe(context):
    user, _, proyecto, fuente = context
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    trabajo, token = reclamar_trabajo_documental(job_id=queued["job_id"], lease_seconds=60)
    assert trabajo.lease_token == token
    assert recuperar_trabajos_interrumpidos() == 0
    DocumentJob.objects.filter(pk=queued["job_id"]).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
    assert recuperar_trabajos_interrumpidos() == 1
    refreshed = DocumentJob.objects.get(pk=queued["job_id"])
    assert refreshed.status == DocumentJob.Status.QUEUED
    assert refreshed.attempts == 1
    assert refreshed.lease_token is None


@pytest.mark.django_db(transaction=True)
def test_crash_after_idempotent_effect_before_finalize_can_retry(context):
    user, _, proyecto, fuente = context
    fuente.doi = "10.1234/retry"
    fuente.save(update_fields=["doi"])
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.DOI_CHECK)
    llamadas = 0

    def efecto(*args):
        nonlocal llamadas
        llamadas += 1
        with transaction.atomic():
            exigir_lease_documental_en_transaccion()
            SourceMetadataCheck.objects.update_or_create(
                source_id=fuente.id,
                defaults={"doi": fuente.doi, "registered_title": "mismo efecto"},
            )
        if llamadas == 1:
            raise KeyboardInterrupt("simulación de caída después del commit")
        return {"registry_record_found": True}

    with patch("thesis.servicios.evidencia.comprobar_fuente_doi", side_effect=efecto):
        with pytest.raises(KeyboardInterrupt):
            ejecutar_trabajo_documental(job_id=queued["job_id"])
        assert SourceMetadataCheck.objects.filter(source=fuente).count() == 1
        DocumentJob.objects.filter(pk=queued["job_id"]).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        assert ejecutar_trabajo_documental(job_id=queued["job_id"]) is True
    assert llamadas == 2
    assert SourceMetadataCheck.objects.filter(source=fuente).count() == 1
    assert obtener_documento_trabajo(user, proyecto.id, queued["job_id"])["status"] == "SUCCEEDED"


@pytest.mark.django_db(transaction=True)
def test_retry_after_partial_ocr_commit_does_not_expand_requested_pages(context):
    user, _, proyecto, fuente = context
    fuente.verification_status = DocumentoFuente.Status.OCR_REQUIRED
    fuente.page_count = 3
    fuente.extraction_details_json = {
        "pages_with_digital_text": [1], "pages_with_text_after_ocr": [],
    }
    fuente.save(update_fields=["verification_status", "page_count", "extraction_details_json"])
    queued = encolar_documento_trabajo(
        user, proyecto.id, fuente.id, DocumentJob.Kind.OCR, parameters={"pages": [2]},
    )
    from thesis.servicios.fuentes import procesar_fuente_ocr

    llamadas = 0

    def handler(*args):
        nonlocal llamadas
        llamadas += 1
        if llamadas == 1:
            with transaction.atomic():
                exigir_lease_documental_en_transaccion()
                registro = DocumentoFuente.objects.select_for_update().get(pk=fuente.id)
                registro.extraction_details_json = {
                    **registro.extraction_details_json,
                    "ocr_requested_pages": [],
                    "pages_with_text_after_ocr": [1, 2],
                    "ocr_progress": {
                        "stage": "PARTIAL", "effect_committed": True,
                        "requested_pages": [2], "completed_count": 1,
                    },
                }
                registro.save(update_fields=["extraction_details_json"])
            raise KeyboardInterrupt("caída después de guardar OCR parcial")
        return procesar_fuente_ocr(*args)

    with patch("thesis.servicios.fuentes.procesar_fuente_ocr", side_effect=handler):
        with pytest.raises(KeyboardInterrupt):
            ejecutar_trabajo_documental(job_id=queued["job_id"])
        DocumentJob.objects.filter(pk=queued["job_id"]).update(
            lease_expires_at=timezone.now() - timedelta(seconds=1),
        )
        with patch("thesis.integraciones.ocr.crear_pdf_con_busqueda") as ejecutar_ocr:
            assert ejecutar_trabajo_documental(job_id=queued["job_id"]) is True
        ejecutar_ocr.assert_not_called()
    fuente.refresh_from_db()
    assert fuente.extraction_details_json["pages_with_text_after_ocr"] == [1, 2]
    assert fuente.extraction_details_json["ocr_requested_pages"] == []
    assert obtener_documento_trabajo(user, proyecto.id, queued["job_id"])["status"] == "SUCCEEDED"


@pytest.mark.django_db(transaction=True)
def test_expired_attempt_cleans_orphan_object_and_preserves_referenced_object(context):
    user, _, proyecto, fuente = context
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    almacenamiento = InMemoryStorage()
    key_orphan = f"worker-output/{queued['job_id']}/orphan.bin"
    key_referenced = f"worker-output/{queued['job_id']}/referenced.bin"
    fuente.derived_storage_key = key_referenced
    fuente.save(update_fields=["derived_storage_key"])

    def escribir_y_caer(*args):
        registrar_salida_documental(key_orphan)
        guardar_bytes(key_orphan, "huérfano".encode())
        registrar_salida_documental(key_referenced)
        guardar_bytes(key_referenced, b"referenciado")
        raise KeyboardInterrupt("caída después de subir objetos y antes de enlazarlos todos")

    with patch("thesis.servicios.almacenamiento_archivos.default_storage", almacenamiento):
        with patch("thesis.servicios.busqueda.indexar_pasajes_fuente", side_effect=escribir_y_caer):
            with pytest.raises(KeyboardInterrupt):
                ejecutar_trabajo_documental(job_id=queued["job_id"])
        trabajo = DocumentJob.objects.get(pk=queued["job_id"])
        assert almacenamiento.exists(key_orphan)
        assert almacenamiento.exists(key_referenced)
        DocumentJob.objects.filter(pk=queued["job_id"]).update(
            lease_expires_at=timezone.now() - timedelta(seconds=1),
        )
        assert recuperar_trabajos_interrumpidos() == 1
        assert not almacenamiento.exists(key_orphan)
        assert almacenamiento.exists(key_referenced)
    assert DocumentJob.objects.get(pk=queued["job_id"]).pending_storage_keys_json == []


@pytest.mark.django_db(transaction=True)
def test_stale_worker_cannot_overwrite_or_finalize_after_lease_reclaimed(context):
    user, _, proyecto, fuente = context
    fuente.doi = "10.1234/fenced"
    fuente.save(update_fields=["doi"])
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.DOI_CHECK)
    old_started = threading.Event()
    release_old = threading.Event()
    calls_lock = threading.Lock()
    calls = 0

    def fenced_effect(*args):
        nonlocal calls
        with calls_lock:
            calls += 1
            attempt = calls
        if attempt == 1:
            old_started.set()
            assert release_old.wait(timeout=10)
            title = "trabajador viejo"
        else:
            title = "trabajador vigente"
        with transaction.atomic():
            exigir_lease_documental_en_transaccion()
            SourceMetadataCheck.objects.update_or_create(
                source_id=fuente.id,
                defaults={"doi": fuente.doi, "registered_title": title},
            )
        return {"registered_title": title}

    with patch("thesis.servicios.evidencia.comprobar_fuente_doi", side_effect=fenced_effect):
        with ThreadPoolExecutor(max_workers=1) as pool:
            vieja = pool.submit(_ejecutar_en_hilo, job_id=queued["job_id"], lease_seconds=60)
            assert old_started.wait(timeout=8)
            DocumentJob.objects.filter(pk=queued["job_id"]).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
            assert ejecutar_trabajo_documental(job_id=queued["job_id"], lease_seconds=60) is True
            release_old.set()
            assert vieja.result(timeout=15) is True
    assert calls == 2
    assert SourceMetadataCheck.objects.get(source=fuente).registered_title == "trabajador vigente"
    trabajo = DocumentJob.objects.get(pk=queued["job_id"])
    assert trabajo.status == DocumentJob.Status.SUCCEEDED
    assert trabajo.attempts == 2


@pytest.mark.django_db(transaction=True)
def test_long_job_renews_lease_and_duplicate_cannot_claim(context):
    user, _, proyecto, fuente = context
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    started = threading.Event()
    release = threading.Event()
    initial = {}

    def long_task(*args):
        started.set()
        assert release.wait(timeout=10)
        return {"indexed_passages": 1}

    with patch("thesis.servicios.busqueda.indexar_pasajes_fuente", side_effect=long_task):
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_ejecutar_en_hilo, job_id=queued["job_id"], lease_seconds=3)
            assert started.wait(timeout=8)
            initial["lease"] = DocumentJob.objects.get(pk=queued["job_id"]).lease_expires_at
            time.sleep(1.3)
            renewed = DocumentJob.objects.get(pk=queued["job_id"])
            assert renewed.heartbeat_at is not None
            assert renewed.lease_expires_at > initial["lease"]
            assert ejecutar_trabajo_documental(job_id=queued["job_id"]) is False
            release.set()
            assert future.result(timeout=15) is True
    assert DocumentJob.objects.get(pk=queued["job_id"]).status == DocumentJob.Status.SUCCEEDED


@pytest.mark.django_db(transaction=True)
def test_expired_attempts_are_exhausted_after_three_claims(context):
    user, _, proyecto, fuente = context
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    for intento in range(1, 4):
        reclamado = reclamar_trabajo_documental(job_id=queued["job_id"], lease_seconds=60)
        assert reclamado is not None
        trabajo, _ = reclamado
        assert trabajo.attempts == intento
        DocumentJob.objects.filter(pk=queued["job_id"]).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        if intento < 3:
            assert recuperar_trabajos_interrumpidos() == 1
    assert recuperar_trabajos_interrumpidos() == 1
    agotado = DocumentJob.objects.get(pk=queued["job_id"])
    assert agotado.status == DocumentJob.Status.FAILED
    assert agotado.error_code == "WORKER_INTERRUPTED"
    assert agotado.attempts == 3
    assert reclamar_trabajo_documental(job_id=queued["job_id"]) is None


@pytest.mark.django_db(transaction=True)
def test_one_shot_command_can_target_job_and_kind(context):
    user, _, proyecto, fuente = context
    queued = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    with patch("thesis.servicios.busqueda.indexar_pasajes_fuente", return_value={"indexed_passages": 1}) as indexar:
        call_command("run_document_worker", "--once", "--job-id", queued["job_id"], "--kind", DocumentJob.Kind.INDEX)
    indexar.assert_called_once_with(user, proyecto.id, fuente.id)
    assert DocumentJob.objects.get(pk=queued["job_id"]).status == DocumentJob.Status.SUCCEEDED


@pytest.mark.django_db(transaction=True)
def test_worker_allowed_kinds_leave_other_queues_untouched(context):
    user, _, proyecto, fuente = context
    index_job = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.INDEX)
    grobid_job = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.GROBID)
    with (patch("thesis.servicios.busqueda.indexar_pasajes_fuente", return_value={"indexed_passages": 1}) as indexar,
          patch("thesis.servicios.grobid.analyze_fuente_grobid") as grobid):
        assert ejecutar_trabajo_documental(allowed_kinds=[DocumentJob.Kind.INDEX]) is True
    indexar.assert_called_once()
    grobid.assert_not_called()
    assert DocumentJob.objects.get(pk=index_job["job_id"]).status == DocumentJob.Status.SUCCEEDED
    assert DocumentJob.objects.get(pk=grobid_job["job_id"]).status == DocumentJob.Status.QUEUED


def test_http_enqueues_bibliography_without_running_the_extractor(context):
    user, _, project, source = context
    client = Client()
    client.force_login(user)
    with patch("thesis.servicios.bibliografia.analizar_fuente_bibliografia") as heavy:
        response = client.post(f"/api/v1/projects/{project.id}/sources/{source.id}/bibliography")
    assert response.status_code == 202
    assert response.json()["kind"] == DocumentJob.Kind.BIBLIOGRAPHY
    heavy.assert_not_called()


def test_http_runs_one_bibliography_job_on_demand_and_replays_finished_result(context):
    user, _, project, source = context
    client = Client()
    client.force_login(user)
    queued = client.post(f"/api/v1/projects/{project.id}/sources/{source.id}/bibliography")
    job_id = queued.json()["job_id"]
    result = {"engine": "tesismcp-excerpts-regex-layout", "reference_count": 1}
    with patch("thesis.servicios.bibliografia.analizar_fuente_bibliografia", return_value=result) as analyze:
        first = client.post(f"/api/v1/projects/{project.id}/jobs/{job_id}/run-bibliography")
        second = client.post(f"/api/v1/projects/{project.id}/jobs/{job_id}/run-bibliography")
    assert first.status_code == 200
    assert first.json()["status"] == DocumentJob.Status.SUCCEEDED
    assert first.json()["result"] == result
    assert second.status_code == 200
    assert second.json()["status"] == DocumentJob.Status.SUCCEEDED
    analyze.assert_called_once_with(user, project.id, source.id)


def test_bibliography_run_endpoint_rejects_other_job_kinds_and_non_owner(context):
    user, other, project, source = context
    client = Client()
    client.force_login(user)
    queued = encolar_documento_trabajo(user, project.id, source.id, DocumentJob.Kind.INDEX)
    wrong_kind = client.post(f"/api/v1/projects/{project.id}/jobs/{queued['job_id']}/run-bibliography")
    assert wrong_kind.status_code == 400
    client.force_login(other)
    denied = client.post(f"/api/v1/projects/{project.id}/jobs/{queued['job_id']}/run-bibliography")
    assert denied.status_code == 404


def test_bibliography_worker_retries_internal_failure_and_preserves_result(context):
    user, _, project, source = context
    queued = encolar_documento_trabajo(user, project.id, source.id, DocumentJob.Kind.BIBLIOGRAPHY)
    resultado = {"engine": "tesismcp-poppler-regex", "reference_count": 2}
    with patch(
        "thesis.servicios.bibliografia.analizar_fuente_bibliografia",
        side_effect=[RuntimeError("transient extractor process failure"), resultado],
    ) as analizar:
        assert ejecutar_trabajo_documental(job_id=queued["job_id"]) is True
        pendiente = obtener_documento_trabajo(user, project.id, queued["job_id"])
        assert pendiente["status"] == DocumentJob.Status.QUEUED
        assert pendiente["attempts"] == 1
        assert ejecutar_trabajo_documental(job_id=queued["job_id"]) is True
    completado = obtener_documento_trabajo(user, project.id, queued["job_id"])
    assert completado["status"] == DocumentJob.Status.SUCCEEDED
    assert completado["attempts"] == 2
    assert completado["result"] == resultado
    assert analizar.call_count == 2


def test_bibliography_concurrency_cap_does_not_block_other_document_kinds(context):
    user, _, project, source = context
    second_source = DocumentoFuente.objects.create(
        project=project, kind=DocumentoFuente.Kind.UPLOAD, title="Segundo PDF",
        authors_json=[], storage_key="second-source.pdf", sha256="b" * 64,
        mime_type="application/pdf", verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    first_bibliography = encolar_documento_trabajo(user, project.id, source.id, DocumentJob.Kind.BIBLIOGRAPHY)
    second_bibliography = encolar_documento_trabajo(user, project.id, second_source.id, DocumentJob.Kind.BIBLIOGRAPHY)
    grobid = encolar_documento_trabajo(user, project.id, source.id, DocumentJob.Kind.GROBID)

    first_claim = reclamar_trabajo_documental(job_id=first_bibliography["job_id"], allowed_kinds=[DocumentJob.Kind.BIBLIOGRAPHY])
    assert first_claim is not None
    assert reclamar_trabajo_documental(
        job_id=second_bibliography["job_id"], allowed_kinds=[DocumentJob.Kind.BIBLIOGRAPHY],
    ) is None
    other_kind_claim = reclamar_trabajo_documental(
        job_id=grobid["job_id"], allowed_kinds=[DocumentJob.Kind.BIBLIOGRAPHY, DocumentJob.Kind.GROBID],
    )
    assert other_kind_claim is not None
    assert other_kind_claim[0].kind == DocumentJob.Kind.GROBID
    assert DocumentJob.objects.filter(kind=DocumentJob.Kind.BIBLIOGRAPHY, status=DocumentJob.Status.RUNNING).count() == 1


@pytest.mark.django_db(transaction=True)
def test_simultaneous_bibliography_claims_never_exceed_one_running_worker(context):
    user, _, project, source = context
    second_source = DocumentoFuente.objects.create(
        project=project, kind=DocumentoFuente.Kind.UPLOAD, title="Segundo PDF simultáneo",
        authors_json=[], storage_key="second-simultaneous-source.pdf", sha256="c" * 64,
        mime_type="application/pdf", verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    queued = [
        encolar_documento_trabajo(user, project.id, item.id, DocumentJob.Kind.BIBLIOGRAPHY)
        for item in (source, second_source)
    ]
    start_together = threading.Barrier(2)

    def claim(job_id):
        close_old_connections()
        try:
            start_together.wait(timeout=5)
            return reclamar_trabajo_documental(
                job_id=job_id, allowed_kinds=[DocumentJob.Kind.BIBLIOGRAPHY],
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        claims = list(executor.map(claim, [item["job_id"] for item in queued]))

    assert sum(item is not None for item in claims) == 1
    assert DocumentJob.objects.filter(
        kind=DocumentJob.Kind.BIBLIOGRAPHY, status=DocumentJob.Status.RUNNING,
    ).count() == 1
    assert DocumentJob.objects.filter(
        kind=DocumentJob.Kind.BIBLIOGRAPHY, status=DocumentJob.Status.QUEUED,
    ).count() == 1
