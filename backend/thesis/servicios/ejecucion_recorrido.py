"""Servicios de recorridos configurables."""

import hashlib
import json
from typing import Any
from uuid import UUID

from django.db import transaction

from thesis.models import ProjectWorkflow, ResearchProfile, StepProgress, WorkflowDependency, WorkflowTask, WorkflowTaskExecution
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.plantilla_recorrido import resolver_campo_requerido_dependencia


def obtener_ejecuciones_tarea_personalizada_recorrido(
    actor: Any, project_id: UUID, task_id: str, workflow_version_no: int | None = None,
) -> dict[str, Any]:
    proyecto = requerir_proyecto(actor, project_id)
    recorrido = ProjectWorkflow.objects.filter(
        project=proyecto,
        version_no=workflow_version_no if workflow_version_no is not None else None,
    ).first() if workflow_version_no is not None else ProjectWorkflow.objects.filter(
        project=proyecto, status=ProjectWorkflow.Status.PUBLISHED,
    ).order_by("-version_no").first()
    if recorrido is None:
        raise ErrorDominio("NOT_FOUND", "Versión de recorrido no encontrada")
    tarea = WorkflowTask.objects.filter(workflow=recorrido, task_id=task_id, legacy_step_code="").first()
    if tarea is None:
        raise ErrorDominio("NOT_FOUND", f"Tarea personalizada '{task_id}' no encontrada")
    executions = tarea.executions.filter(workflow=recorrido).order_by("-revision_no")[:100]
    return {
        "task_id": task_id,
        "workflow_version_no": recorrido.version_no,
        "executions": [{
            "execution_id": elemento.pk, "revision_no": elemento.revision_no,
            "input_data": elemento.input_json, "output_data": elemento.output_json,
            "prompt_text_used": elemento.prompt_text_used,
            "prompt_version_used": elemento.prompt_version_used,
            "output_sha256": elemento.output_sha256,
            "created_at": elemento.created_at.isoformat(),
        } for elemento in executions],
    }


def ejecutar_personalizado_recorrido_tarea(
    actor: Any, project_id: UUID, task_id: str, input_data: dict,
    output_data: dict, idempotency_key: UUID,
) -> dict[str, Any]:
    """Persiste una ejecución de tarea USR_ con contrato JSON abierto y versión exacta."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    perfil = ResearchProfile.objects.select_related("active_workflow").get(project=proyecto)
    recorrido = perfil.active_workflow
    if perfil.workflow_mode != ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH or recorrido is None:
        raise ErrorDominio("CONFIG_ERROR", "El proyecto no tiene un recorrido configurable publicado")
    if not task_id.startswith("USR_"):
        raise ErrorDominio("VALIDATION_ERROR", "Este endpoint solo ejecuta tareas personalizadas USR_")
    tarea = WorkflowTask.objects.select_related("prompt").filter(
        workflow=recorrido, task_id=task_id, is_active=True
    ).first()
    if tarea is None:
        raise ErrorDominio("NOT_FOUND", f"Tarea personalizada activa '{task_id}' no encontrada")
    if not isinstance(input_data, dict) or not isinstance(output_data, dict):
        raise ErrorDominio("VALIDATION_ERROR", "input_data y output_data deben ser objetos JSON")
    try:
        entrada_canonica = json.dumps(input_data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        salida_canonica = json.dumps(output_data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "La entrada y salida deben ser JSON serializable") from exc
    if len(entrada_canonica.encode("utf-8")) > 200_000 or len(salida_canonica.encode("utf-8")) > 500_000:
        raise ErrorDominio("VALIDATION_ERROR", "La entrada o salida excede el límite de tamaño")

    for dependencia in tarea.prerequisite_dependencies.filter(is_blocking=True).select_related("target_task"):
        destino = dependencia.target_task
        if not destino.is_active:
            raise ErrorDominio("PREREQUISITE_LOCKED", f"La dependencia {destino.task_id} está inactiva")
        if dependencia.dependency_type != WorkflowDependency.Type.DATA_REQUIRED:
            raise ErrorDominio(
                "CONFIG_ERROR",
                f"La dependencia {dependencia.dependency_type} requiere un flujo de aprobación aún no configurado",
            )
        if destino.legacy_step_code:
            progreso = StepProgress.objects.filter(
                project=proyecto, step_code=destino.legacy_step_code,
                workflow=recorrido, workflow_version_no=recorrido.version_no,
                status=StepProgress.Status.COMPLETED,
            ).first()
            salida_destino = progreso.output_json if progreso else None
        else:
            prior = destino.executions.filter(workflow=recorrido).order_by("-revision_no").first()
            salida_destino = prior.output_json if prior else None
        if salida_destino is None:
            raise ErrorDominio("PREREQUISITE_LOCKED", f"Completa {destino.task_id} antes de {task_id}")
        if dependencia.required_field:
            valor = resolver_campo_requerido_dependencia(
                destino.task_id, dependencia.required_field, salida_destino
            )
            if valor in (None, "", [], {}):
                raise ErrorDominio(
                    "PREREQUISITE_LOCKED",
                    f"La salida de {destino.task_id} no contiene el dato requerido '{dependencia.required_field}'",
                )

    with transaction.atomic():
        locked_profile = ResearchProfile.objects.select_for_update().get(project=proyecto)
        if locked_profile.active_workflow_id != recorrido.pk:
            raise ErrorDominio("VERSION_CONFLICT", "El recorrido cambió durante la ejecución; vuelve a cargarlo")
        tarea = WorkflowTask.objects.select_for_update().get(pk=tarea.pk)
        existente = WorkflowTaskExecution.objects.filter(task=tarea, idempotency_key=idempotency_key).first()
        if existente:
            if existente.input_json != input_data or existente.output_json != output_data:
                raise ErrorDominio("VERSION_CONFLICT", "La clave de idempotencia ya se usó con otros datos")
            return {
                "execution_id": existente.pk, "task_id": tarea.task_id,
                "workflow_version_no": recorrido.version_no,
                "revision_no": existente.revision_no, "idempotent": True,
            }
        ultimo = tarea.executions.filter(workflow=recorrido).order_by("-revision_no").first()
        prompt = getattr(tarea, "prompt", None)
        resumen_hash = hashlib.sha256(salida_canonica.encode("utf-8")).hexdigest()
        ejecucion = WorkflowTaskExecution.objects.create(
            task=tarea, workflow=recorrido, revision_no=(ultimo.revision_no + 1 if ultimo else 1),
            idempotency_key=idempotency_key, input_json=input_data, output_json=output_data,
            prompt_text_used=prompt.prompt_text if prompt else "",
            prompt_version_used=prompt.prompt_version if prompt else None,
            output_sha256=resumen_hash, created_by=actor,
        )
    return {
        "execution_id": ejecucion.pk, "task_id": tarea.task_id,
        "workflow_version_no": recorrido.version_no,
        "prompt_version": ejecucion.prompt_version_used,
        "revision_no": ejecucion.revision_no, "output_sha256": ejecucion.output_sha256,
        "idempotent": False,
    }
