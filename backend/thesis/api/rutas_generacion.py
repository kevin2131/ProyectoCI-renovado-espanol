"""Rutas de generación registradas en el enrutador compartido."""

from uuid import UUID
from ninja import Status
from thesis.servicios.trabajos_ia import (
    listar_trabajos_generacion_proyecto,
    mejorar_instruccion_prompt,
    obtener_ia_trabajo,
    solicitar_generacion_tarea,
)
from thesis.servicios.lotes_ia import crear_ia_lote, obtener_ia_lote, listar_ia_lotes, cancelar_ia_lote
from thesis.servicios.sintesis_lotes import cancelar_lote_sintesis, crear_lote_sintesis, decidir_lote_sintesis, obtener_lote_sintesis, listar_sintesis_lote
from .esquemas import (
    CrearLoteIAEntrada,
    CrearSintesisLoteEntrada,
    DecidirSintesisLoteEntrada,
    GenerarPropuestaTareaEntrada,
    MejorarInstruccionEntrada,
)
from .enrutadores import router


@router.post("/{project_id}/ai-prompts/improve", response={200: dict}, operation_id="thesis_api_projects_improve_prompt")
def ruta_mejorar_instruccion_prompt(request, project_id: UUID, payload: MejorarInstruccionEntrada):
    return mejorar_instruccion_prompt(
        request.user,
        project_id,
        raw_instruction=payload.raw_instruction,
        chapter_no=payload.chapter_no,
        task_id=payload.task_id,
        tone=payload.tone,
        depth=payload.depth,
        focus=payload.focus,
    )


@router.post("/{project_id}/workflow/tasks/{task_id}/generate", response={200: dict, 202: dict}, operation_id="thesis_api_projects_generate_proposal")
def ruta_generar_propuesta(request, project_id: UUID, task_id: str, payload: GenerarPropuestaTareaEntrada):
    trabajo = solicitar_generacion_tarea(
        actor=request.user,
        project_id=project_id,
        task_id=task_id,
        input_data=payload.input_data,
        context_refs=payload.context_refs,
        idempotency_key=payload.idempotency_key,
        expected_state_version=payload.expected_state_version,
        workflow_version_no=payload.workflow_version_no,
        execution_mode=payload.execution_mode,
        agent_connection_id=payload.agent_connection_id,
        prompt_override=payload.prompt_override,
    )
    codigo_estado = 200 if trabajo.get("status") == "SUCCEEDED" else 202
    return Status(codigo_estado, trabajo)


@router.get("/{project_id}/ai-jobs", operation_id="thesis_api_projects_list_generation_jobs")
def ruta_listar_trabajos_generacion(request, project_id: UUID):
    return {"items": listar_trabajos_generacion_proyecto(request.user, project_id)}


@router.get("/{project_id}/ai-jobs/{job_id}", operation_id="thesis_api_projects_get_generation_job")
def ruta_obtener_generacion_trabajo(request, project_id: UUID, job_id: UUID):
    return obtener_ia_trabajo(request.user, project_id, job_id)


@router.post("/{project_id}/ai-batches", response={202: dict}, operation_id="thesis_api_projects_create_generation_batch")
def ruta_crear_generacion_lote(request, project_id: UUID, payload: CrearLoteIAEntrada):
    lote = crear_ia_lote(
        actor=request.user,
        project_id=project_id,
        tasks=[tarea.dict() for tarea in payload.tasks],
        expected_state_version=payload.expected_state_version,
        workflow_version_no=payload.workflow_version_no,
        idempotency_key=payload.idempotency_key,
    )
    return Status(202, lote)


@router.get("/{project_id}/ai-batches", operation_id="thesis_api_projects_get_generation_batches")
def ruta_listar_lotes_generacion(request, project_id: UUID):
    return {"items": listar_ia_lotes(request.user, project_id)}


@router.get("/{project_id}/ai-batches/{batch_id}", operation_id="thesis_api_projects_get_generation_batch")
def ruta_obtener_lote_generacion(request, project_id: UUID, batch_id: UUID):
    return obtener_ia_lote(request.user, project_id, batch_id)


@router.post("/{project_id}/ai-batches/{batch_id}/cancel", operation_id="thesis_api_projects_cancel_generation_batch")
def ruta_cancelar_generacion_lote(request, project_id: UUID, batch_id: UUID):
    return cancelar_ia_lote(request.user, project_id, batch_id)


@router.post("/{project_id}/ai-batches/{batch_id}/syntheses", response={202: dict}, operation_id="thesis_api_projects_create_generation_batch_synthesis")
def ruta_crear_sintesis_lote_generacion(request, project_id: UUID, batch_id: UUID, payload: CrearSintesisLoteEntrada):
    resultado = crear_lote_sintesis(
        request.user, project_id, batch_id, payload.job_ids, payload.idempotency_key,
    )
    return Status(202, resultado)


@router.get("/{project_id}/ai-batches/{batch_id}/syntheses", operation_id="thesis_api_projects_get_generation_batch_syntheses")
def ruta_listar_sintesis_lotes_generacion(request, project_id: UUID, batch_id: UUID):
    return {"items": listar_sintesis_lote(request.user, project_id, batch_id)}


@router.get("/{project_id}/ai-batches/{batch_id}/syntheses/{synthesis_id}", operation_id="thesis_api_projects_get_generation_batch_synthesis")
def ruta_obtener_sintesis_lote_generacion(request, project_id: UUID, batch_id: UUID, synthesis_id: UUID):
    return obtener_lote_sintesis(request.user, project_id, batch_id, synthesis_id)


@router.post("/{project_id}/ai-batches/{batch_id}/syntheses/{synthesis_id}/cancel", operation_id="thesis_api_projects_cancel_generation_batch_synthesis")
def ruta_cancelar_sintesis_lote_generacion(request, project_id: UUID, batch_id: UUID, synthesis_id: UUID):
    return cancelar_lote_sintesis(request.user, project_id, batch_id, synthesis_id)


@router.post("/{project_id}/ai-batches/{batch_id}/syntheses/{synthesis_id}/decision", operation_id="thesis_api_projects_decide_generation_batch_synthesis")
def ruta_decidir_sintesis_lote_generacion(
    request, project_id: UUID, batch_id: UUID, synthesis_id: UUID, payload: DecidirSintesisLoteEntrada,
):
    return decidir_lote_sintesis(
        request.user, project_id, batch_id, synthesis_id,
        payload.decision, payload.decision_key, payload.reason,
    )
