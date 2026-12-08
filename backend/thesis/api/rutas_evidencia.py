"""Rutas de evidence; registradas en el router compartido."""

from uuid import UUID
from ninja import File, Form, Status, UploadedFile
from thesis.models import DocumentJob
from thesis.servicios.trabajos_documentales import (
    encolar_documento_trabajo, ejecutar_bibliografia_bajo_demanda,
    ejecutar_pdf_extract_bajo_demanda, obtener_documento_trabajo,
)
from thesis.servicios.evidencia import obtener_fuente_metadatos_comprobar, localizar_cita
from thesis.servicios.vinculos_evidencia import (
    crear_evidencia_vinculo,
    crear_evidencia_vinculo_desde_pasaje,
    listar_evidencia_vinculos,
    revisar_evidencia_vinculo,
)
from thesis.servicios.fuentes import reintentar_extraccion_fuente
from thesis.servicios.grobid import obtener_fuente_grobid
from thesis.servicios.bibliografia import (
    asistir_paginas_bibliografia_ia,
    asistir_referencia_bibliografia_ia,
    confirmar_ficha_bibliografica_fuente,
    crear_revision_bibliografia, listar_revisiones_bibliografia, obtener_fuente_bibliografia,
    cotejar_revision_bibliografica, listar_cotejos_bibliografia,
    crear_decision_cotejo_bibliografico,
)
from thesis.servicios.manuscritos import obtener_manuscrito, listar_manuscritos, subir_docx_pendiente
from thesis.servicios.busqueda import buscar_pasajes_fuente
from .esquemas import (
    AsistenciaIAPaginasBibliografiaEntrada,
    AsistenciaIAReferenciaBibliograficaEntrada,
    ConfirmarFichaBibliograficaFuenteEntrada,
    DecisionEvidenciaEntrada, VinculoEvidenciaEntrada, PaginasOCREntrada, ExtraccionFuenteEntrada,
    CitaTextualEntrada, BuscarPasajesEntrada, RevisionReferenciaBibliograficaEntrada,
    ConsultarCrossrefReferenciaEntrada, DecisionCotejoBibliograficoEntrada,
    VincularPasajeEvidenciaEntrada,
)
from .enrutadores import router


@router.post("/{project_id}/sources/{source_id}/doi-check", response={202: dict}, operation_id="thesis_api_projects_check_doi")
def ruta_comprobar_doi(request, project_id: UUID, source_id: UUID):
    return Status(202, encolar_documento_trabajo(request.user, project_id, source_id, DocumentJob.Kind.DOI_CHECK))


@router.get("/{project_id}/sources/{source_id}/doi-check", operation_id="thesis_api_projects_doi_check")
def ruta_verificar_doi(request, project_id: UUID, source_id: UUID):
    return obtener_fuente_metadatos_comprobar(request.user, project_id, source_id)


@router.post("/{project_id}/sources/{source_id}/locate", operation_id="thesis_api_projects_locate_source_quote")
def ruta_localizar_fuente_cita(request, project_id: UUID, source_id: UUID, payload: CitaTextualEntrada):
    return localizar_cita(request.user, project_id, source_id, payload.quote, limit=payload.limit)


@router.post("/{project_id}/evidence-links", operation_id="thesis_api_projects_add_evidence")
def ruta_agregar_evidencia(request, project_id: UUID, payload: VinculoEvidenciaEntrada):
    return crear_evidencia_vinculo(request.user, project_id, payload.excerpt_id, payload.claim_text,
                                payload.start_char, payload.end_char, payload.matched_text, payload.revision_id)


@router.post(
    "/{project_id}/evidence-links/from-passage",
    response={201: dict},
    operation_id="thesis_api_projects_add_evidence_from_passage",
)
def ruta_vincular_pasaje_a_afirmacion(
    request, project_id: UUID, payload: VincularPasajeEvidenciaEntrada,
):
    return Status(201, crear_evidencia_vinculo_desde_pasaje(
        request.user, project_id, payload.passage_id, payload.claim_text, payload.idempotency_key,
    ))


@router.get("/{project_id}/evidence-links", operation_id="thesis_api_projects_evidence_links")
def ruta_vinculos_evidencia(request, project_id: UUID, limit: int = 50):
    return listar_evidencia_vinculos(request.user, project_id, limit=limit)


@router.post("/{project_id}/evidence-links/{link_id}/review", operation_id="thesis_api_projects_review_evidence")
def ruta_revisar_evidencia(request, project_id: UUID, link_id: int, payload: DecisionEvidenciaEntrada):
    return revisar_evidencia_vinculo(request.user, project_id, link_id, payload.decision, payload.note)


@router.post("/{project_id}/sources/{source_id}/extract", response={202: dict}, operation_id="thesis_api_projects_source_extract")
def ruta_reintentar_extraccion_fuente(
    request, project_id: UUID, source_id: UUID, payload: ExtraccionFuenteEntrada | None = None,
):
    return Status(
        202,
        reintentar_extraccion_fuente(
            request.user,
            project_id,
            source_id,
            pdf_text_mode=payload.pdf_text_mode if payload else None,
            pdf_layout_pages=payload.pdf_layout_pages if payload else None,
        ),
    )


@router.post("/{project_id}/sources/{source_id}/ocr", response={202: dict}, operation_id="thesis_api_projects_ocr_source")
def ruta_ocr_fuente(request, project_id: UUID, source_id: UUID, payload: PaginasOCREntrada | None = None):
    return Status(202, encolar_documento_trabajo(
        request.user, project_id, source_id, DocumentJob.Kind.OCR,
        parameters={"pages": payload.pages} if payload else None,
    ))


@router.post("/{project_id}/sources/{source_id}/grobid", response={202: dict}, operation_id="thesis_api_projects_grobid_source")
def ruta_grobid_fuente(request, project_id: UUID, source_id: UUID):
    return Status(202, encolar_documento_trabajo(request.user, project_id, source_id, DocumentJob.Kind.GROBID))


@router.get("/{project_id}/sources/{source_id}/grobid", operation_id="thesis_api_projects_grobid_analysis")
def ruta_grobid_analisis(request, project_id: UUID, source_id: UUID, offset: int = 0, limit: int = 20):
    return obtener_fuente_grobid(request.user, project_id, source_id, offset=offset, limit=limit)


@router.post("/{project_id}/sources/{source_id}/bibliography", response={202: dict}, operation_id="thesis_api_projects_bibliography_source")
def ruta_bibliografia_fuente(request, project_id: UUID, source_id: UUID):
    return Status(202, encolar_documento_trabajo(request.user, project_id, source_id, DocumentJob.Kind.BIBLIOGRAPHY))


@router.get("/{project_id}/sources/{source_id}/bibliography", operation_id="thesis_api_projects_bibliography_analysis")
def ruta_bibliografia_analisis(request, project_id: UUID, source_id: UUID, offset: int = 0, limit: int = 20):
    return obtener_fuente_bibliografia(request.user, project_id, source_id, offset=offset, limit=limit)


@router.get("/{project_id}/sources/{source_id}/bibliography/reviews", operation_id="thesis_api_projects_bibliography_reviews")
def ruta_listar_revisiones_bibliografia(
    request, project_id: UUID, source_id: UUID, input_sha256: str, output_sha256: str,
    offset: int = 0, limit: int = 50,
):
    return listar_revisiones_bibliografia(
        request.user, project_id, source_id, input_sha256=input_sha256,
        output_sha256=output_sha256, offset=offset, limit=limit,
    )


@router.post("/{project_id}/sources/{source_id}/bibliography/reviews", response={201: dict}, operation_id="thesis_api_projects_bibliography_review")
def ruta_crear_revision_bibliografia(
    request, project_id: UUID, source_id: UUID, payload: RevisionReferenciaBibliograficaEntrada,
):
    resultado = crear_revision_bibliografia(
        request.user, project_id, source_id, input_sha256=payload.input_sha256,
        output_sha256=payload.output_sha256, reference_id=payload.reference_id,
        excerpt_id=payload.excerpt_id, excerpt_sha256=payload.excerpt_sha256,
        start_char=payload.start_char, end_char=payload.end_char,
        reviewed_text=payload.reviewed_text, idempotency_key=payload.idempotency_key,
    )
    return Status(201, resultado)


@router.get("/{project_id}/sources/{source_id}/bibliography/lookups", operation_id="thesis_api_projects_bibliography_lookups")
def ruta_listar_cotejos_bibliografia(
    request, project_id: UUID, source_id: UUID, input_sha256: str, output_sha256: str,
    offset: int = 0, limit: int = 50,
):
    return listar_cotejos_bibliografia(
        request.user, project_id, source_id, input_sha256=input_sha256, output_sha256=output_sha256,
        offset=offset, limit=limit,
    )


@router.post(
    "/{project_id}/sources/{source_id}/bibliography/reviews/{review_id}/crossref",
    response={200: dict, 202: dict},
    operation_id="thesis_api_projects_bibliography_review_crossref",
)
def ruta_cotejar_revision_bibliografica(
    request, project_id: UUID, source_id: UUID, review_id: int, payload: ConsultarCrossrefReferenciaEntrada,
):
    resultado = cotejar_revision_bibliografica(
        request.user, project_id, source_id, review_id, idempotency_key=payload.idempotency_key,
    )
    return Status(202, resultado) if resultado["status"] == "PENDING" else resultado


@router.post(
    "/{project_id}/sources/{source_id}/bibliography/lookups/{lookup_id}/decisions",
    response={201: dict},
    operation_id="thesis_api_projects_bibliography_lookup_decision",
)
def ruta_decidir_cotejo_bibliografico(
    request, project_id: UUID, source_id: UUID, lookup_id: UUID, payload: DecisionCotejoBibliograficoEntrada,
):
    resultado = crear_decision_cotejo_bibliografico(
        request.user, project_id, source_id, lookup_id,
        decision=payload.decision, candidate_id=payload.candidate_id,
        corrected_metadata=payload.corrected_metadata, note=payload.note,
        idempotency_key=payload.idempotency_key,
    )
    return Status(201, resultado)


@router.post(
    "/{project_id}/sources/{source_id}/bibliography/confirm-card",
    operation_id="thesis_api_projects_bibliography_confirm_card",
)
def ruta_confirmar_ficha_bibliografica_fuente(
    request, project_id: UUID, source_id: UUID, payload: ConfirmarFichaBibliograficaFuenteEntrada,
):
    return confirmar_ficha_bibliografica_fuente(
        request.user, project_id, source_id, payload.model_dump(exclude_none=False, exclude_unset=True),
    )


@router.post(
    "/{project_id}/sources/{source_id}/bibliography/ai-parse-reference",
    operation_id="thesis_api_projects_bibliography_ai_parse_reference",
)
def ruta_asistir_referencia_bibliografia_ia(
    request, project_id: UUID, source_id: UUID, payload: AsistenciaIAReferenciaBibliograficaEntrada,
):
    return asistir_referencia_bibliografia_ia(
        request.user,
        project_id,
        source_id,
        input_sha256=payload.input_sha256,
        output_sha256=payload.output_sha256,
        reference_id=payload.reference_id,
        raw_text=payload.raw_text,
        physical_page=payload.physical_page,
    )


@router.post(
    "/{project_id}/sources/{source_id}/bibliography/ai-parse-pages",
    operation_id="thesis_api_projects_bibliography_ai_parse_pages",
)
def ruta_asistir_paginas_bibliografia_ia(
    request, project_id: UUID, source_id: UUID, payload: AsistenciaIAPaginasBibliografiaEntrada,
):
    return asistir_paginas_bibliografia_ia(
        request.user,
        project_id,
        source_id,
        input_sha256=payload.input_sha256,
        output_sha256=payload.output_sha256,
        pages=payload.pages,
    )


@router.post("/{project_id}/sources/{source_id}/index", response={202: dict}, operation_id="thesis_api_projects_index_source")
def ruta_indexar_fuente(request, project_id: UUID, source_id: UUID):
    return Status(202, encolar_documento_trabajo(request.user, project_id, source_id, DocumentJob.Kind.INDEX))


@router.get("/{project_id}/jobs/{job_id}", operation_id="thesis_api_projects_document_job")
def ruta_consultar_trabajo_documental(request, project_id: UUID, job_id: UUID):
    return obtener_documento_trabajo(request.user, project_id, job_id)


@router.post("/{project_id}/jobs/{job_id}/run-pdf-extraction", response={200: dict, 202: dict}, operation_id="thesis_api_projects_run_pdf_extraction_once")
def ruta_ejecutar_trabajo_pdf_unico(request, project_id: UUID, job_id: UUID):
    resultado = ejecutar_pdf_extract_bajo_demanda(request.user, project_id, job_id)
    return Status(202, resultado) if resultado["status"] in {DocumentJob.Status.QUEUED, DocumentJob.Status.RUNNING} else resultado


@router.post("/{project_id}/jobs/{job_id}/run-bibliography", response={200: dict, 202: dict}, operation_id="thesis_api_projects_run_bibliography_once")
def ruta_ejecutar_trabajo_bibliografia_unico(request, project_id: UUID, job_id: UUID):
    resultado = ejecutar_bibliografia_bajo_demanda(request.user, project_id, job_id)
    return Status(202, resultado) if resultado["status"] in {DocumentJob.Status.QUEUED, DocumentJob.Status.RUNNING} else resultado


@router.post("/{project_id}/passages/search", operation_id="thesis_api_projects_search_source_passages")
def ruta_buscar_pasajes_fuente(request, project_id: UUID, payload: BuscarPasajesEntrada):
    return buscar_pasajes_fuente(request.user, project_id, payload.query,
                           limit=payload.limit, source_ids=payload.source_ids)


@router.post("/{project_id}/manuscripts/upload", response={200: dict, 202: dict}, operation_id="thesis_api_projects_upload_manuscript")
def ruta_cargar_manuscrito(request, project_id: UUID, label: Form[str], file: File[UploadedFile]):
    resultado = subir_docx_pendiente(request.user, project_id, label, file)
    return Status(202, resultado) if resultado["processing_status"] == "QUEUED" else resultado


@router.get("/{project_id}/manuscripts", operation_id="thesis_api_projects_manuscripts")
def ruta_listar_manuscritos(request, project_id: UUID):
    return listar_manuscritos(request.user, project_id)


@router.get("/{project_id}/manuscripts/{manuscript_id}", operation_id="thesis_api_projects_manuscript")
def ruta_obtener_manuscrito(request, project_id: UUID, manuscript_id: UUID):
    return obtener_manuscrito(request.user, project_id, manuscript_id)
