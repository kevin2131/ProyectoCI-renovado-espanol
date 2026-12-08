"""Rutas de capítulos registradas en el enrutador compartido."""

from uuid import UUID
from django.http import FileResponse
from ninja import Status
from thesis.servicios.pasos import obtener_capitulo, obtener_capitulo_instantanea, listar_capitulo_instantaneas, guardar_paso, enviar_capitulo
from thesis.servicios.revisiones import (
    agregar_comentario, asignar_asesor, decidir_capitulo, guardar_nota_asesor_capitulo,
    listar_comentarios, obtener_nota_asesor_capitulo, resolver_comentario, resumen_proyectos_asesor,
)
from thesis.servicios.documentos_capitulo import (
    obtener_capitulo_documento,
    guardar_capitulo_documento,
    limpiar_bloques_punto_cero_capitulo_1,
)
from thesis.servicios.sintesis_capitulo import (
    sintetizar_capitulo_prosa,
    mejorar_parrafo_capitulo,
)
from thesis.servicios.exportaciones import exportar_capitulo_documento_docx
from thesis.servicios.citas_ieee import obtener_actual_ieee_cita_view
from thesis.servicios.evidencia_citas import crear_cita_evidencia_candidato, listar_cita_evidencia, revisar_cita_evidencia
from thesis.servicios.calidad_capitulo import obtener_informe_capitulo, solicitar_evaluacion_semantica
from thesis.servicios.reemplazos_citas import crear_cita_reemplazo_propuesta, decidir_cita_reemplazo, vista_previa_cita_reemplazo
from .esquemas import (
    AsignarAsesorEntrada, CandidatoEvidenciaCitaEntrada, ComentarioEntrada, DecisionEntrada,
    DecisionEvidenciaCitaEntrada, DecisionReemplazoCitaEntrada, GuardarDocumentoCapituloEntrada,
    GuardarPasoEntrada, MejorarParrafoEntrada, NotaAsesorCapituloEntrada,
    PropuestaReemplazoCitaEntrada, SintetizarCapituloProsaEntrada,
)
from .enrutadores import router


@router.post("/{project_id}/advisor", operation_id="thesis_api_projects_set_advisor")
def ruta_asignar_asesor(request, project_id: UUID, payload: AsignarAsesorEntrada):
    return asignar_asesor(request.user, project_id, payload.email)


@router.get("/advisor/dashboard", operation_id="thesis_api_projects_advisor_projects")
def ruta_listar_proyectos_asesor(request):
    return resumen_proyectos_asesor(request.user)


@router.put("/{project_id}/steps/{step_code}", operation_id="thesis_api_projects_save_project_step")
def ruta_guardar_paso_proyecto(request, project_id: UUID, step_code: str, payload: GuardarPasoEntrada):
    return guardar_paso(request.user, project_id, step_code, payload.content_md,
                     payload.output_data, payload.expected_version, str(payload.idempotency_key))


@router.get("/{project_id}/chapters/{chapter_no}", operation_id="thesis_api_projects_chapter_state")
def ruta_estado_capitulo(request, project_id: UUID, chapter_no: int):
    return obtener_capitulo(request.user, project_id, chapter_no)


@router.get("/{project_id}/chapters/{chapter_no}/document", operation_id="thesis_api_projects_chapter_document")
def ruta_documento_capitulo(request, project_id: UUID, chapter_no: int):
    return obtener_capitulo_documento(request.user, project_id, chapter_no)


@router.put("/{project_id}/chapters/{chapter_no}/document", operation_id="thesis_api_projects_save_project_chapter_document")
def ruta_guardar_documento_capitulo_proyecto(request, project_id: UUID, chapter_no: int, payload: GuardarDocumentoCapituloEntrada):
    return guardar_capitulo_documento(
        request.user,
        project_id,
        chapter_no,
        payload.content_tree,
        payload.expected_version,
        str(payload.idempotency_key),
        citations=[cita.dict() for cita in payload.citations],
    )


@router.post("/{project_id}/chapters/1/clean-punto-cero", operation_id="thesis_api_projects_clean_punto_cero_chapter1")
def ruta_limpiar_punto_cero_capitulo_1(request, project_id: UUID, idempotency_key: UUID | None = None):
    from uuid import uuid4
    clave = str(idempotency_key or uuid4())
    return limpiar_bloques_punto_cero_capitulo_1(request.user, project_id, clave)


@router.post("/{project_id}/chapters/{chapter_no}/synthesize-prose", operation_id="thesis_api_projects_synthesize_chapter_prose")
def ruta_sintetizar_capitulo_prosa(request, project_id: UUID, chapter_no: int, payload: SintetizarCapituloProsaEntrada):
    return sintetizar_capitulo_prosa(request.user, project_id, chapter_no, focus=payload.focus)


@router.post("/{project_id}/chapters/{chapter_no}/paragraphs/enhance", operation_id="thesis_api_projects_enhance_chapter_paragraph")
def ruta_mejorar_parrafo_capitulo(request, project_id: UUID, chapter_no: int, payload: MejorarParrafoEntrada):
    return mejorar_parrafo_capitulo(
        request.user,
        project_id,
        chapter_no,
        block_id=payload.block_id,
        text=payload.text,
        mode=payload.mode,
        instruction=payload.instruction,
    )


@router.get("/{project_id}/chapters/{chapter_no}/export/draft.docx", operation_id="thesis_api_projects_export_chapter_draft")
def ruta_exportar_borrador_capitulo_proyecto(request, project_id: UUID, chapter_no: int, style: str = "APA_7"):
    flujo = exportar_capitulo_documento_docx(request.user, project_id, chapter_no, style)
    style_slug = "ieee" if style == "IEEE" else "apa-7"
    return FileResponse(
        flujo,
        as_attachment=True,
        filename=f"capitulo-{chapter_no}-{style_slug}.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.get("/{project_id}/chapters/{chapter_no}/citations/ieee", operation_id="thesis_api_projects_chapter_ieee_citations")
def ruta_citas_ieee_capitulo(request, project_id: UUID, chapter_no: int):
    return obtener_actual_ieee_cita_view(request.user, project_id, chapter_no)


@router.post("/{project_id}/chapters/{chapter_no}/citations/{occurrence_id}/evidence", response={200: dict, 201: dict}, operation_id="thesis_api_projects_add_citation_evidence")
def ruta_agregar_cita_evidencia(request, project_id: UUID, chapter_no: int,
                          occurrence_id: UUID, payload: CandidatoEvidenciaCitaEntrada):
    resultado = crear_cita_evidencia_candidato(
        request.user, project_id, chapter_no, occurrence_id, payload.excerpt_id,
        payload.claim_start, payload.claim_end, payload.excerpt_start, payload.excerpt_end,
        payload.idempotency_key,
    )
    return Status(200 if resultado["idempotent"] else 201, resultado)


@router.get("/{project_id}/chapters/{chapter_no}/citations/{occurrence_id}/evidence", operation_id="thesis_api_projects_citation_evidence_history")
def ruta_historial_evidencia_cita(request, project_id: UUID, chapter_no: int, occurrence_id: UUID):
    return {"reviews": listar_cita_evidencia(request.user, project_id, chapter_no, occurrence_id)}


@router.post("/{project_id}/chapters/{chapter_no}/citation-evidence/{review_id}/decision", operation_id="thesis_api_projects_decide_citation_evidence")
def ruta_decidir_cita_evidencia(request, project_id: UUID, chapter_no: int,
                              review_id: UUID, payload: DecisionEvidenciaCitaEntrada):
    return revisar_cita_evidencia(
        request.user, project_id, chapter_no, review_id, payload.status, payload.expected_version,
        payload.idempotency_key, payload.note,
    )


@router.post("/{project_id}/chapters/{chapter_no}/citations/{occurrence_id}/replacement-proposals", response={200: dict, 201: dict}, operation_id="thesis_api_projects_propose_citation_replacement")
def ruta_proponer_cita_reemplazo(request, project_id: UUID, chapter_no: int,
                                 occurrence_id: UUID, payload: PropuestaReemplazoCitaEntrada):
    resultado = crear_cita_reemplazo_propuesta(
        request.user, project_id, chapter_no, occurrence_id, payload.replacement_source_id,
        payload.rationale, payload.idempotency_key,
    )
    return Status(200 if resultado["idempotent"] else 201, resultado)


@router.get("/{project_id}/chapters/{chapter_no}/citation-replacement-proposals/{proposal_id}", operation_id="thesis_api_projects_citation_replacement_proposal")
def ruta_propuesta_reemplazo_cita(request, project_id: UUID, chapter_no: int, proposal_id: UUID):
    return vista_previa_cita_reemplazo(request.user, project_id, chapter_no, proposal_id)


@router.post("/{project_id}/chapters/{chapter_no}/citation-replacement-proposals/{proposal_id}/decision", operation_id="thesis_api_projects_decide_citation_replacement_proposal")
def ruta_decidir_cita_reemplazo_propuesta(request, project_id: UUID, chapter_no: int,
                                          proposal_id: UUID, payload: DecisionReemplazoCitaEntrada):
    return decidir_cita_reemplazo(
        request.user, project_id, chapter_no, proposal_id, payload.action,
        payload.expected_document_version, payload.idempotency_key, payload.reason,
    )


@router.post("/{project_id}/chapters/{chapter_no}/submit", operation_id="thesis_api_projects_submit_project_chapter")
def ruta_enviar_capitulo_proyecto(request, project_id: UUID, chapter_no: int):
    return enviar_capitulo(request.user, project_id, chapter_no)


@router.get("/{project_id}/chapters/{chapter_no}/quality", operation_id="thesis_api_projects_chapter_quality")
def ruta_calidad_capitulo(request, project_id: UUID, chapter_no: int):
    return obtener_informe_capitulo(request.user, project_id, chapter_no)


@router.post("/{project_id}/chapters/{chapter_no}/quality/assess", response={202: dict}, operation_id="thesis_api_projects_assess_chapter_quality")
def ruta_evaluar_calidad_capitulo(request, project_id: UUID, chapter_no: int):
    return Status(202, solicitar_evaluacion_semantica(request.user, project_id, chapter_no))


@router.get("/{project_id}/chapters/{chapter_no}/snapshots", operation_id="thesis_api_projects_list_snapshots")
def ruta_listar_instantaneas(request, project_id: UUID, chapter_no: int):
    return listar_capitulo_instantaneas(request.user, project_id, chapter_no)


@router.get("/{project_id}/chapters/{chapter_no}/snapshots/{snapshot_id}", operation_id="thesis_api_projects_get_snapshot")
def ruta_obtener_instantanea(request, project_id: UUID, chapter_no: int, snapshot_id: UUID):
    return obtener_capitulo_instantanea(request.user, project_id, chapter_no, snapshot_id)


@router.post("/{project_id}/chapters/{chapter_no}/comments", operation_id="thesis_api_projects_add_review_comment")
def ruta_agregar_revisar_comentario(request, project_id: UUID, chapter_no: int, payload: ComentarioEntrada):
    return agregar_comentario(request.user, project_id, chapter_no, payload.start_cp,
                       payload.end_cp, payload.selected_text, payload.body, payload.snapshot_id,
                       payload.anchor_block_id, payload.anchor_segment_index,
                       payload.anchor_start_cp, payload.anchor_end_cp)


@router.get("/{project_id}/chapters/{chapter_no}/comments", operation_id="thesis_api_projects_review_comments")
def ruta_revisar_comentarios(request, project_id: UUID, chapter_no: int, snapshot_id: UUID | None = None):
    return listar_comentarios(request.user, project_id, chapter_no, snapshot_id)


@router.post("/{project_id}/comments/{comment_id}/resolve", operation_id="thesis_api_projects_resolve_review_comment")
def ruta_resolver_revisar_comentario(request, project_id: UUID, comment_id: int):
    return resolver_comentario(request.user, project_id, comment_id)


@router.post("/{project_id}/chapters/{chapter_no}/decision", operation_id="thesis_api_projects_review_decision")
def ruta_revisar_decision(request, project_id: UUID, chapter_no: int, payload: DecisionEntrada):
    return decidir_capitulo(request.user, project_id, chapter_no, payload.action, payload.reason)


@router.get("/{project_id}/chapters/{chapter_no}/advisor-note", operation_id="thesis_api_projects_get_advisor_note")
def ruta_obtener_nota_asesor(request, project_id: UUID, chapter_no: int):
    return obtener_nota_asesor_capitulo(request.user, project_id, chapter_no)


@router.put("/{project_id}/chapters/{chapter_no}/advisor-note", operation_id="thesis_api_projects_save_advisor_note")
def ruta_guardar_nota_asesor(request, project_id: UUID, chapter_no: int, payload: NotaAsesorCapituloEntrada):
    return guardar_nota_asesor_capitulo(
        request.user,
        project_id,
        chapter_no,
        payload.rubric.model_dump(),
        payload.private_note,
    )
