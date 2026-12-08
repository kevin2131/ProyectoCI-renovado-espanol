"""Rutas de recorridos registradas en el enrutador compartido."""

from uuid import UUID
from thesis.servicios.recorridos import (
    actualizar_prompt_tarea_recorrido,
    crear_o_actualizar_borrador,
    ejecutar_personalizado_recorrido_tarea,
    obtener_efectivo_prompt,
    obtener_ejecuciones_tarea_personalizada_recorrido,
    obtener_estado_recorrido,
    publicar_recorrido_borrador,
    restaurar_version_recorrido,
    validar_recorrido_borrador,
)
from .esquemas import (
    ActualizarPromptTareaEntrada,
    BorradorRecorridoEntrada,
    EjecutarTareaRecorridoEntrada,
    PublicarRecorridoEntrada,
    RestaurarRecorridoEntrada,
)
from .enrutadores import router


@router.get("/{project_id}/workflow", operation_id="thesis_api_projects_workflow_state")
def ruta_obtener_estado_recorrido(request, project_id: UUID):
    return obtener_estado_recorrido(request.user, project_id)


@router.put("/{project_id}/workflow/draft", operation_id="thesis_api_projects_update_workflow_draft")
def ruta_actualizar_recorrido_borrador(request, project_id: UUID, payload: BorradorRecorridoEntrada):
    datos_carga = payload.dict(exclude_unset=True) if hasattr(payload, "dict") else payload.model_dump(exclude_unset=True)
    return crear_o_actualizar_borrador(request.user, project_id, datos_carga, payload.expected_version)


@router.post("/{project_id}/workflow/validate", operation_id="thesis_api_projects_validate_draft")
def ruta_validar_borrador(request, project_id: UUID):
    return validar_recorrido_borrador(request.user, project_id)


@router.post("/{project_id}/workflow/publish", operation_id="thesis_api_projects_publish_draft")
def ruta_publicar_borrador(request, project_id: UUID, payload: PublicarRecorridoEntrada):
    return publicar_recorrido_borrador(request.user, project_id, payload.change_summary, payload.expected_version)


@router.post("/{project_id}/workflow/restore", operation_id="thesis_api_projects_restore_workflow")
def ruta_restaurar_recorrido(request, project_id: UUID, payload: RestaurarRecorridoEntrada):
    return restaurar_version_recorrido(request.user, project_id, payload.target_version_no, payload.change_summary)


@router.get("/{project_id}/workflow/tasks/{task_id}/prompt", operation_id="thesis_api_projects_effective_prompt")
def ruta_obtener_prompt_vigente(request, project_id: UUID, task_id: str):
    return obtener_efectivo_prompt(request.user, project_id, task_id)


@router.put("/{project_id}/workflow/tasks/{task_id}/prompt", operation_id="thesis_api_projects_update_effective_prompt")
def ruta_actualizar_prompt_vigente(request, project_id: UUID, task_id: str, payload: ActualizarPromptTareaEntrada):
    return actualizar_prompt_tarea_recorrido(
        request.user,
        project_id,
        task_id,
        prompt_text=payload.prompt_text,
        reset_to_default=payload.reset_to_default,
    )


@router.post("/{project_id}/workflow/tasks/{task_id}/execute", operation_id="thesis_api_projects_execute_workflow_task")
def ruta_ejecutar_tarea_recorrido(request, project_id: UUID, task_id: str, payload: EjecutarTareaRecorridoEntrada):
    return ejecutar_personalizado_recorrido_tarea(
        request.user, project_id, task_id, payload.input_data,
        payload.output_data, payload.idempotency_key,
    )


@router.get("/{project_id}/workflow/tasks/{task_id}/executions", operation_id="thesis_api_projects_workflow_task_executions")
def ruta_listar_ejecuciones_tarea_recorrido(request, project_id: UUID, task_id: str, workflow_version_no: int | None = None):
    return obtener_ejecuciones_tarea_personalizada_recorrido(
        request.user, project_id, task_id, workflow_version_no,
    )
