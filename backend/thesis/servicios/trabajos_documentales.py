"""Cola PostgreSQL para el análisis y la indexación de fuentes."""

import logging
import threading
import uuid
from datetime import timedelta

from django.db import close_old_connections, connection, transaction
from django.utils import timezone

from thesis.integraciones.ocr import MAX_PAGINAS_OCR_POR_TRABAJO
from thesis.models import DocumentJob, ManuscriptDocument, DocumentoFuente
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.azure_jobs import disparar_worker_documental_azure
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.lease_documental import (
    LeaseDocumentoPerdido,
    contexto_ejecucion_documental,
    exigir_lease_documental_en_transaccion,
    limpiar_salidas_documentales,
    limpiar_salidas_trabajo_documental,
)


logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
MAX_BIBLIOGRAPHY_WORKERS = 1


def presentar_trabajo(job: DocumentJob) -> dict:
    progreso_ocr = None
    if job.source_id and job.kind in (DocumentJob.Kind.OCR, DocumentJob.Kind.PDF_EXTRACT):
        detalles_fuente = job.source.extraction_details_json or {}
        progreso_ocr = (detalles_fuente.get("ocr_progress") if job.kind == DocumentJob.Kind.OCR
                        else detalles_fuente.get("pdf_progress") or detalles_fuente.get("pdf_layout_progress"))
    return {
        "job_id": str(job.id), "project_id": str(job.project_id),
        "source_id": str(job.source_id) if job.source_id else None,
        "manuscript_id": str(job.manuscript_id) if job.manuscript_id else None,
        "kind": job.kind, "status": job.status,
        "attempts": job.attempts, "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "result": job.result_json, "error_code": job.error_code or None,
        "error_message": job.error_message or None,
        "progress": progreso_ocr,
    }


def encolar_documento_trabajo(actor, project_id, source_id, kind: str, *, parameters: dict | None = None) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if kind not in (DocumentJob.Kind.GROBID, DocumentJob.Kind.BIBLIOGRAPHY, DocumentJob.Kind.INDEX,
                    DocumentJob.Kind.OCR, DocumentJob.Kind.DOI_CHECK, DocumentJob.Kind.PDF_EXTRACT,
                    DocumentJob.Kind.OPENALEX_PDF, DocumentJob.Kind.FORMAT_EXTRACT):
        raise ErrorDominio("VALIDATION_ERROR", "Tipo de trabajo inválido")
    with transaction.atomic():
        fuente = DocumentoFuente.objects.select_for_update().filter(project=proyecto, pk=source_id).first()
        if fuente is None:
            raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
        if kind == DocumentJob.Kind.OCR and fuente.verification_status != DocumentoFuente.Status.OCR_REQUIRED:
            raise ErrorDominio("VALIDATION_ERROR", "La fuente no requiere OCR")
        if kind == DocumentJob.Kind.OCR:
            details = dict(fuente.extraction_details_json or {})
            cantidad_paginas = fuente.page_count or 0
            paginas_nativas = set(details.get("pages_with_digital_text") or [])
            paginas_completadas = set(details.get("pages_with_text_after_ocr") or [])
            paginas_vacias_ocr = set(details.get("ocr_empty_pages") or [])
            paginas_faltantes = set(range(1, cantidad_paginas + 1)) - paginas_nativas - paginas_completadas - paginas_vacias_ocr
            solicitado = (parameters or {}).get("pages")
            if solicitado is None:
                paginas_seleccionadas = sorted(paginas_faltantes)
            else:
                if not isinstance(solicitado, list) or not solicitado:
                    raise ErrorDominio("VALIDATION_ERROR", "Indique una o más páginas físicas para OCR")
                if any(isinstance(pagina, bool) or not isinstance(pagina, int) or not 1 <= pagina <= cantidad_paginas for pagina in solicitado):
                    raise ErrorDominio("VALIDATION_ERROR", "La selección contiene una página física inválida")
                candidatas_explicitas = set(range(1, cantidad_paginas + 1)) - paginas_nativas - paginas_completadas
                paginas_seleccionadas = sorted(set(solicitado) & candidatas_explicitas)
                if not paginas_seleccionadas:
                    raise ErrorDominio("VALIDATION_ERROR", "Las páginas seleccionadas ya tienen texto o no requieren OCR")
            if len(paginas_seleccionadas) > MAX_PAGINAS_OCR_POR_TRABAJO:
                raise ErrorDominio(
                    "VALIDATION_ERROR",
                    f"Cada solicitud de OCR admite hasta {MAX_PAGINAS_OCR_POR_TRABAJO} páginas escaneadas. Seleccione un rango menor.",
                )
            if not paginas_seleccionadas:
                raise ErrorDominio("VALIDATION_ERROR", "No quedan páginas pendientes de OCR")
            details.pop("last_error_code", None)
            details.pop("last_error_message", None)
            details["ocr_requested_pages"] = paginas_seleccionadas
            details["ocr_progress"] = {
                "stage": "QUEUED",
                "requested_pages": paginas_seleccionadas,
                "requested_count": len(paginas_seleccionadas),
                "empty_pages": sorted(paginas_vacias_ocr),
                "page_limit": MAX_PAGINAS_OCR_POR_TRABAJO,
            }
            fuente.extraction_details_json = details
        es_layout_incremental = (
            kind == DocumentJob.Kind.PDF_EXTRACT
            and bool((fuente.extraction_details_json or {}).get("pdf_layout_incremental"))
            and fuente.verification_status in (
                DocumentoFuente.Status.TEXT_CHECKED,
                DocumentoFuente.Status.OCR_REQUIRED,
            )
        )
        if (
            kind in (DocumentJob.Kind.PDF_EXTRACT, DocumentJob.Kind.FORMAT_EXTRACT)
            and not es_layout_incremental
            and fuente.verification_status != DocumentoFuente.Status.PENDING_EXTRACTION
        ):
            raise ErrorDominio("VALIDATION_ERROR", "La fuente no está pendiente de extracción")
        if kind == DocumentJob.Kind.PDF_EXTRACT and fuente.mime_type != "application/pdf":
            raise ErrorDominio("VALIDATION_ERROR", "La extracción PDF requiere un archivo PDF")
        if kind == DocumentJob.Kind.FORMAT_EXTRACT and fuente.mime_type == "application/pdf":
            raise ErrorDominio("VALIDATION_ERROR", "La extracción Office no admite PDF")
        if kind == DocumentJob.Kind.OPENALEX_PDF and (fuente.kind != DocumentoFuente.Kind.EXTERNAL or not fuente.pdf_url or fuente.openalex_retracted is True):
            raise ErrorDominio("VALIDATION_ERROR", "La fuente OpenAlex no tiene un PDF permitido")
        if kind == DocumentJob.Kind.GROBID and fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED:
            raise ErrorDominio("VALIDATION_ERROR", "La fuente requiere texto extraído")
        if kind == DocumentJob.Kind.BIBLIOGRAPHY and fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED:
            raise ErrorDominio("VALIDATION_ERROR", "La fuente requiere texto extraído; ejecute OCR primero si es un escaneo")
        if kind == DocumentJob.Kind.INDEX and not (
            fuente.verification_status in (DocumentoFuente.Status.TEXT_CHECKED, DocumentoFuente.Status.OCR_REQUIRED)
            and (fuente.excerpts.exists() or fuente.segments.exclude(text="").exists())
        ):
            raise ErrorDominio("VALIDATION_ERROR", "La fuente no tiene texto disponible para indexar")
        if kind == DocumentJob.Kind.DOI_CHECK and not fuente.doi:
            raise ErrorDominio("VALIDATION_ERROR", "La fuente no tiene DOI declarado")
        if kind in (DocumentJob.Kind.GROBID, DocumentJob.Kind.BIBLIOGRAPHY) and not fuente.storage_key:
            raise ErrorDominio("VALIDATION_ERROR", "El análisis bibliográfico requiere un PDF disponible")
        if kind == DocumentJob.Kind.BIBLIOGRAPHY and fuente.mime_type != "application/pdf":
            raise ErrorDominio("VALIDATION_ERROR", "El análisis bibliográfico requiere un PDF")
        existente = DocumentJob.objects.filter(
            source=fuente, kind=kind, status__in=[DocumentJob.Status.QUEUED, DocumentJob.Status.RUNNING],
        ).first()
        if existente:
            return presentar_trabajo(existente)
        if kind == DocumentJob.Kind.OCR:
            fuente.save(update_fields=["extraction_details_json"])
        trabajo = DocumentJob.objects.create(project=proyecto, source=fuente, requested_by=actor, kind=kind)
        transaction.on_commit(lambda job_id=trabajo.id: disparar_worker_documental_azure(job_id))
        return presentar_trabajo(trabajo)


def obtener_documento_trabajo(actor, project_id, job_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    trabajo = DocumentJob.objects.select_related("source").filter(project=proyecto, pk=job_id).first()
    if trabajo is None:
        raise ErrorDominio("NOT_FOUND", "Trabajo no encontrado")
    return presentar_trabajo(trabajo)


def _establecer_progreso_ocr(
    job: DocumentJob, stage: str, *, error_code: str | None = None, error_message: str | None = None,
) -> None:
    if job.kind != DocumentJob.Kind.OCR or not job.source_id:
        return
    from thesis.servicios.lease_documental import exigir_lease_documental_en_transaccion

    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        fuente = DocumentoFuente.objects.select_for_update().filter(pk=job.source_id).first()
        if fuente is None:
            return
        details = dict(fuente.extraction_details_json or {})
        progreso = dict(details.get("ocr_progress") or {})
        progreso["stage"] = stage
        if stage in ("RUNNING", "QUEUED"):
            if not error_code:
                progreso.pop("error_code", None)
                details.pop("last_error_code", None)
            if not error_message:
                progreso.pop("error_message", None)
                details.pop("last_error_message", None)
        if error_code:
            progreso["error_code"] = error_code
            details["last_error_code"] = error_code
        if error_message:
            progreso["error_message"] = error_message[:1000]
            details["last_error_message"] = error_message[:1000]
        details["ocr_progress"] = progreso
        fuente.extraction_details_json = details
        fuente.save(update_fields=["extraction_details_json"])


def encolar_manuscrito_trabajo(actor, project_id, manuscript_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    with transaction.atomic():
        manuscrito = ManuscriptDocument.objects.select_for_update().filter(project=proyecto, pk=manuscript_id).first()
        if manuscrito is None:
            raise ErrorDominio("NOT_FOUND", "Borrador no encontrado")
        existente = DocumentJob.objects.filter(manuscript=manuscrito, kind=DocumentJob.Kind.DOCX,
                                              status__in=[DocumentJob.Status.QUEUED, DocumentJob.Status.RUNNING]).first()
        if existente:
            return presentar_trabajo(existente)
        if manuscrito.processing_status == ManuscriptDocument.ProcessingStatus.READY:
            raise ErrorDominio("VALIDATION_ERROR", "El borrador ya fue convertido")
        manuscrito.processing_status = ManuscriptDocument.ProcessingStatus.QUEUED
        manuscrito.save(update_fields=["processing_status"])
        trabajo = DocumentJob.objects.create(project=proyecto, manuscript=manuscrito,
                                         requested_by=actor, kind=DocumentJob.Kind.DOCX)
        transaction.on_commit(lambda job_id=trabajo.id: disparar_worker_documental_azure(job_id))
        return presentar_trabajo(trabajo)


def _validar_filtros(allowed_kinds=None):
    permitidos = {choice for choice, _ in DocumentJob.Kind.choices}
    if allowed_kinds is None:
        return None
    valores = {allowed_kinds} if isinstance(allowed_kinds, str) else set(allowed_kinds)
    if not valores or not valores <= permitidos:
        raise ErrorDominio("VALIDATION_ERROR", "Tipos de trabajo documental inválidos")
    return valores


def recuperar_trabajos_interrumpidos(*, now=None, allowed_kinds=None, job_id=None, limit=200) -> int:
    """Recupera exclusivamente leases RUNNING vencidos; null/futuro siguen en propiedad."""
    ahora = now or timezone.now()
    tipos = _validar_filtros(allowed_kinds)
    filtro = DocumentJob.objects.filter(
        status=DocumentJob.Status.RUNNING, lease_expires_at__lte=ahora,
    )
    if tipos is not None:
        filtro = filtro.filter(kind__in=tipos)
    if job_id is not None:
        filtro = filtro.filter(pk=job_id)
    salidas_por_trabajo = []
    with transaction.atomic():
        vencidos = list(filtro.select_for_update(skip_locked=True).order_by("lease_expires_at", "created_at")[:limit])
        for trabajo in vencidos:
            token_anterior = trabajo.lease_token
            pendientes = list(trabajo.pending_storage_keys_json or [])
            if trabajo.attempts >= MAX_ATTEMPTS:
                trabajo.status = DocumentJob.Status.FAILED
                trabajo.error_code = "WORKER_INTERRUPTED"
                trabajo.error_message = "El trabajador se interrumpió repetidamente"
                trabajo.finished_at = ahora
                if trabajo.manuscript_id:
                    ManuscriptDocument.objects.filter(pk=trabajo.manuscript_id).update(
                        processing_status=ManuscriptDocument.ProcessingStatus.FAILED,
                    )
                if trabajo.source_id:
                    fuente = DocumentoFuente.objects.select_for_update().filter(pk=trabajo.source_id).first()
                    if fuente and trabajo.kind == DocumentJob.Kind.OCR:
                        details = dict(fuente.extraction_details_json or {})
                        progreso = dict(details.get("ocr_progress") or {})
                        progreso.update({
                            "stage": "FAILED",
                            "error_code": "WORKER_INTERRUPTED",
                            "error_message": "El trabajador se interrumpió repetidamente",
                        })
                        details["ocr_progress"] = progreso
                        details["last_error_code"] = "WORKER_INTERRUPTED"
                        details["last_error_message"] = "El trabajador se interrumpió repetidamente"
                        fuente.extraction_details_json = details
                        fuente.save(update_fields=["extraction_details_json"])
                    elif fuente and trabajo.kind in (DocumentJob.Kind.PDF_EXTRACT, DocumentJob.Kind.FORMAT_EXTRACT):
                        details = dict(fuente.extraction_details_json or {})
                        if trabajo.kind == DocumentJob.Kind.PDF_EXTRACT:
                            progreso = dict(details.get("pdf_progress") or details.get("pdf_layout_progress") or {})
                            progreso.update({
                                "stage": "FAILED",
                                "error_code": "WORKER_INTERRUPTED",
                                "error_message": "El trabajador se interrumpió repetidamente",
                            })
                            details["pdf_progress"] = progreso
                        else:
                            details.update({
                                "error_code": "WORKER_INTERRUPTED",
                                "error_message": "El trabajador se interrumpió repetidamente",
                                "extraction_succeeded": False,
                            })
                        details["last_error_code"] = "WORKER_INTERRUPTED"
                        details["last_error_message"] = "El trabajador se interrumpió repetidamente"
                        fuente.extraction_state = DocumentoFuente.ExtractionState.FAILED
                        fuente.extraction_details_json = details
                        fuente.save(update_fields=["extraction_state", "extraction_details_json"])
            else:
                trabajo.status = DocumentJob.Status.QUEUED
                trabajo.started_at = None
            trabajo.lease_token = None
            trabajo.lease_expires_at = None
            trabajo.heartbeat_at = None
            trabajo.save(update_fields=["status", "error_code", "error_message", "finished_at", "started_at",
                                        "lease_token", "lease_expires_at", "heartbeat_at"])
            if pendientes:
                salidas_por_trabajo.append((trabajo.pk, token_anterior,
                    [item["storage_key"] for item in pendientes
                     if item.get("token") == str(token_anterior) and item.get("storage_key")]))
    for clave_trabajo, token, keys in salidas_por_trabajo:
        if keys:
            limpiar_salidas_documentales(clave_trabajo, token, keys)
    return len(vencidos)


def reclamar_trabajo_documental(*, job_id=None, allowed_kinds=None, lease_seconds=120):
    if lease_seconds <= 0:
        raise ErrorDominio("VALIDATION_ERROR", "La duración del lease debe ser positiva")
    tipos = _validar_filtros(allowed_kinds)
    recuperar_trabajos_interrumpidos(allowed_kinds=tipos, job_id=job_id)
    ahora = timezone.now()
    filtro = DocumentJob.objects.filter(status=DocumentJob.Status.QUEUED)
    if tipos is not None:
        filtro = filtro.filter(kind__in=tipos)
    if job_id is not None:
        filtro = filtro.filter(pk=job_id)
    with transaction.atomic():
        if tipos is None or DocumentJob.Kind.BIBLIOGRAPHY in tipos:
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [74112026, 56])
            ejecuciones_bibliograficas = DocumentJob.objects.filter(
                kind=DocumentJob.Kind.BIBLIOGRAPHY,
                status=DocumentJob.Status.RUNNING,
                lease_expires_at__gt=ahora,
            ).count()
            if ejecuciones_bibliograficas >= MAX_BIBLIOGRAPHY_WORKERS:
                filtro = filtro.exclude(kind=DocumentJob.Kind.BIBLIOGRAPHY)
        trabajo = filtro.select_for_update(skip_locked=True).order_by("created_at", "id").first()
        if trabajo is None:
            return None
        token = uuid.uuid4()
        trabajo.status = DocumentJob.Status.RUNNING
        trabajo.attempts += 1
        trabajo.started_at = ahora
        trabajo.finished_at = None
        trabajo.lease_token = token
        trabajo.lease_expires_at = ahora + timedelta(seconds=lease_seconds)
        trabajo.heartbeat_at = ahora
        trabajo.save(update_fields=["status", "attempts", "started_at", "finished_at", "lease_token",
                                    "lease_expires_at", "heartbeat_at"])
        return trabajo, token


def renovar_lease_documental(job_id, token, *, lease_seconds=120, now=None) -> bool:
    ahora = now or timezone.now()
    return DocumentJob.objects.filter(
        pk=job_id, status=DocumentJob.Status.RUNNING, lease_token=token,
        lease_expires_at__gt=ahora,
    ).update(heartbeat_at=ahora, lease_expires_at=ahora + timedelta(seconds=lease_seconds)) == 1


def _ejecutar_operacion_documental(trabajo):
    if trabajo.kind == DocumentJob.Kind.GROBID:
        from thesis.servicios.grobid import analyze_fuente_grobid
        return analyze_fuente_grobid(trabajo.requested_by, trabajo.project_id, trabajo.source_id)
    if trabajo.kind == DocumentJob.Kind.BIBLIOGRAPHY:
        from thesis.servicios.bibliografia import analizar_fuente_bibliografia
        return analizar_fuente_bibliografia(trabajo.requested_by, trabajo.project_id, trabajo.source_id)
    if trabajo.kind == DocumentJob.Kind.INDEX:
        from thesis.servicios.busqueda import indexar_pasajes_fuente
        return indexar_pasajes_fuente(trabajo.requested_by, trabajo.project_id, trabajo.source_id)
    if trabajo.kind == DocumentJob.Kind.OCR:
        from thesis.servicios.fuentes import procesar_fuente_ocr
        return procesar_fuente_ocr(trabajo.requested_by, trabajo.project_id, trabajo.source_id)
    if trabajo.kind == DocumentJob.Kind.DOI_CHECK:
        from thesis.servicios.evidencia import comprobar_fuente_doi
        return comprobar_fuente_doi(trabajo.requested_by, trabajo.project_id, trabajo.source_id)
    if trabajo.kind == DocumentJob.Kind.DOCX:
        from thesis.servicios.manuscritos import procesar_pendiente_docx
        return procesar_pendiente_docx(trabajo.requested_by, trabajo.project_id, trabajo.manuscript_id)
    if trabajo.kind == DocumentJob.Kind.PDF_EXTRACT:
        from thesis.servicios.fuentes import extraer_pendiente_pdf
        return extraer_pendiente_pdf(trabajo.requested_by, trabajo.project_id, trabajo.source_id)
    if trabajo.kind == DocumentJob.Kind.FORMAT_EXTRACT:
        from thesis.servicios.fuentes import extraer_pendiente_multiformat
        return extraer_pendiente_multiformat(trabajo.requested_by, trabajo.project_id, trabajo.source_id)
    if trabajo.kind == DocumentJob.Kind.OPENALEX_PDF:
        from thesis.servicios.fuentes import importar_openalex_fuente
        fuente = DocumentoFuente.objects.get(pk=trabajo.source_id)
        return importar_openalex_fuente(trabajo.requested_by, trabajo.project_id, fuente.openalex_id)
    raise ErrorDominio("VALIDATION_ERROR", "Tipo de trabajo desconocido")


def _marcar_fallo(trabajo, token, code, message, *, retry=False):
    ahora = timezone.now()
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        registro = DocumentJob.objects.select_for_update().filter(
            pk=trabajo.pk, status=DocumentJob.Status.RUNNING, lease_token=token,
            lease_expires_at__gt=ahora,
        ).first()
        if registro is None:
            raise LeaseDocumentoPerdido("El lease venció antes de registrar el fallo")
        reintentar = retry and registro.attempts < MAX_ATTEMPTS
        registro.status = DocumentJob.Status.QUEUED if reintentar else DocumentJob.Status.FAILED
        registro.result_json = None
        registro.error_code = code
        registro.error_message = message[:1000]
        registro.finished_at = None if reintentar else ahora
        if not reintentar:
            if trabajo.manuscript_id:
                ManuscriptDocument.objects.filter(pk=trabajo.manuscript_id).update(
                    processing_status=ManuscriptDocument.ProcessingStatus.FAILED,
                )
            if trabajo.kind == DocumentJob.Kind.OCR and trabajo.source_id:
                _establecer_progreso_ocr(trabajo, "FAILED", error_code=code, error_message=message)
            if trabajo.source_id and trabajo.kind in (DocumentJob.Kind.PDF_EXTRACT, DocumentJob.Kind.FORMAT_EXTRACT):
                fuente = DocumentoFuente.objects.select_for_update().filter(pk=trabajo.source_id).first()
                if fuente:
                    details = dict(fuente.extraction_details_json or {})
                    if trabajo.kind == DocumentJob.Kind.PDF_EXTRACT:
                        progreso = dict(details.get("pdf_progress") or details.get("pdf_layout_progress") or {})
                        progreso.update({"stage": "FAILED", "error_code": code, "error_message": message[:1000]})
                        details["pdf_progress"] = progreso
                    else:
                        details.update({
                            "error_code": code,
                            "error_message": message[:1000],
                            "extraction_succeeded": False,
                        })
                    details["last_error_code"] = code
                    details["last_error_message"] = message[:1000]
                    fuente.extraction_state = DocumentoFuente.ExtractionState.FAILED
                    fuente.extraction_details_json = details
                    fuente.save(update_fields=["extraction_state", "extraction_details_json"])
        registro.lease_token = None
        registro.lease_expires_at = None
        registro.heartbeat_at = None
        registro.save(update_fields=["status", "result_json", "error_code", "error_message", "finished_at",
                                    "lease_token", "lease_expires_at", "heartbeat_at"])
        return True


def _finalizar_trabajo(trabajo, token, resultado) -> bool:
    ahora = timezone.now()
    with transaction.atomic():
        from thesis.servicios.lease_documental import exigir_lease_documental_en_transaccion
        exigir_lease_documental_en_transaccion()
        actualizado = DocumentJob.objects.filter(
            pk=trabajo.pk, status=DocumentJob.Status.RUNNING, lease_token=token,
            lease_expires_at__gt=ahora,
        ).update(status=DocumentJob.Status.SUCCEEDED, result_json=resultado,
                 error_code="", error_message="", finished_at=ahora,
                 lease_token=None, lease_expires_at=None, heartbeat_at=None)
        if not actualizado:
            raise LeaseDocumentoPerdido("El lease venció antes de finalizar el trabajo")
    return True


def ejecutar_trabajo_documental(*, job_id=None, allowed_kinds=None, lease_seconds=120) -> bool:
    reclamado = reclamar_trabajo_documental(
        job_id=job_id, allowed_kinds=allowed_kinds, lease_seconds=lease_seconds,
    )
    if reclamado is None:
        return False
    trabajo, token = reclamado
    limpiar_salidas_trabajo_documental(trabajo.pk)
    detenido = threading.Event()
    lease_perdido = threading.Event()
    intervalo = max(0.25, min(lease_seconds / 3, 30))

    def latir():
        while not detenido.wait(intervalo):
            close_old_connections()
            try:
                if not renovar_lease_documental(trabajo.pk, token, lease_seconds=lease_seconds):
                    lease_perdido.set()
                    return
            except Exception:
                logger.exception("No se pudo renovar lease del trabajo %s", trabajo.pk)
                lease_perdido.set()
                return
            finally:
                close_old_connections()

    latido = threading.Thread(target=latir, name=f"document-job-heartbeat-{trabajo.pk}", daemon=True)
    latido.start()
    try:
        with contexto_ejecucion_documental(trabajo.pk, token):
            _establecer_progreso_ocr(trabajo, "RUNNING")
            try:
                resultado = _ejecutar_operacion_documental(trabajo)
            except LeaseDocumentoPerdido:
                raise
            except ErrorDominio as exc:
                _marcar_fallo(trabajo, token, exc.code, exc.message, retry=False)
                limpiar_salidas_trabajo_documental(trabajo.pk)
            except Exception:
                logger.exception("Falló el trabajo documental %s", trabajo.pk)
                _marcar_fallo(trabajo, token, "INTERNAL_ERROR", "Error interno del procesamiento", retry=True)
                limpiar_salidas_trabajo_documental(trabajo.pk)
            else:
                if lease_perdido.is_set():
                    raise LeaseDocumentoPerdido("El latido detectó un lease vencido")
                _finalizar_trabajo(trabajo, token, resultado)
                limpiar_salidas_trabajo_documental(trabajo.pk)
    except LeaseDocumentoPerdido:
        limpiar_salidas_trabajo_documental(trabajo.pk)
    finally:
        detenido.set()
        latido.join(timeout=max(1, intervalo * 2))
    return True


def ejecutar_siguiente_trabajo_documental() -> bool:
    """Compatibilidad para el consumidor local que procesa como máximo un trabajo."""
    return ejecutar_trabajo_documental()


def ejecutar_pdf_extract_bajo_demanda(actor, project_id, job_id, *, lease_seconds=120) -> dict:
    """Ejecuta un único PDF_EXTRACT usando la reclamación y el lease del worker común."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    trabajo = DocumentJob.objects.filter(project=proyecto, pk=job_id).first()
    if trabajo is None:
        raise ErrorDominio("NOT_FOUND", "Trabajo no encontrado")
    if trabajo.kind != DocumentJob.Kind.PDF_EXTRACT:
        raise ErrorDominio("VALIDATION_ERROR", "La ejecución bajo demanda solo admite extracción PDF")

    ejecutar_trabajo_documental(
        job_id=trabajo.id,
        allowed_kinds=[DocumentJob.Kind.PDF_EXTRACT],
        lease_seconds=lease_seconds,
    )
    return obtener_documento_trabajo(actor, project_id, job_id)


def ejecutar_bibliografia_bajo_demanda(actor, project_id, job_id, *, lease_seconds=120) -> dict:
    """Ejecuta un único análisis bibliográfico local sin depender de un daemon."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    trabajo = DocumentJob.objects.filter(project=proyecto, pk=job_id).first()
    if trabajo is None:
        raise ErrorDominio("NOT_FOUND", "Trabajo no encontrado")
    if trabajo.kind != DocumentJob.Kind.BIBLIOGRAPHY:
        raise ErrorDominio("VALIDATION_ERROR", "La ejecución bajo demanda solo admite análisis bibliográfico local")

    ejecutar_trabajo_documental(
        job_id=trabajo.id,
        allowed_kinds=[DocumentJob.Kind.BIBLIOGRAPHY],
        lease_seconds=lease_seconds,
    )
    return obtener_documento_trabajo(actor, project_id, job_id)
