"""Orquestación atómica de lotes sobre los jobs de generación existentes."""

import hashlib
import json
from typing import Any
from uuid import UUID, NAMESPACE_URL, uuid5

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from thesis.models import (
    AIGenerationBatch, AIGenerationBatchItem, AIGenerationJob,
    ProjectWorkflow, ResearchProfile, WorkflowDependency, WorkflowTask,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.trabajos_ia import presentar_ia_trabajo, solicitar_generacion_tarea
from thesis.servicios.errores import ErrorDominio


MAX_TAREAS_POR_LOTE = 8
_TERMINAL = {
    AIGenerationJob.Status.SUCCEEDED,
    AIGenerationJob.Status.FAILED,
    AIGenerationJob.Status.CANCELLED,
}


def _hash_canonico(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _validar_tareas(tasks: Any) -> list[dict[str, Any]]:
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= MAX_TAREAS_POR_LOTE:
        raise ErrorDominio("VALIDATION_ERROR", f"tasks debe contener entre 1 y {MAX_TAREAS_POR_LOTE} elementos")
    normalizado = []
    seen = set()
    for elemento in tasks:
        if not isinstance(elemento, dict) or set(elemento) - {"task_id", "input_data", "context_refs"}:
            raise ErrorDominio("VALIDATION_ERROR", "Cada tarea solo admite task_id, input_data y context_refs")
        id_tarea = elemento.get("task_id")
        datos_entrada = elemento.get("input_data", {})
        referencias_contexto = elemento.get("context_refs", [])
        if not isinstance(id_tarea, str) or not id_tarea.strip() or len(id_tarea) > 50:
            raise ErrorDominio("VALIDATION_ERROR", "task_id debe ser texto no vacío de hasta 50 caracteres")
        if id_tarea in seen:
            raise ErrorDominio("VALIDATION_ERROR", f"La tarea '{id_tarea}' está repetida en el lote")
        if not isinstance(datos_entrada, dict) or not isinstance(referencias_contexto, list):
            raise ErrorDominio("VALIDATION_ERROR", "input_data debe ser objeto y context_refs debe ser lista")
        seen.add(id_tarea)
        normalizado.append({"task_id": id_tarea, "input_data": datos_entrada, "context_refs": referencias_contexto})
    return normalizado


def _lote_estado(jobs: list[AIGenerationJob]) -> str:
    statuses = [trabajo_actual.status for trabajo_actual in jobs]
    if not statuses:
        return "FAILED"
    if all(estado == AIGenerationJob.Status.QUEUED for estado in statuses):
        return "QUEUED"
    if any(estado == AIGenerationJob.Status.RUNNING for estado in statuses):
        return "RUNNING"
    if any(estado == AIGenerationJob.Status.QUEUED for estado in statuses):
        return "QUEUED"
    if all(estado == AIGenerationJob.Status.SUCCEEDED for estado in statuses):
        return "SUCCEEDED"
    if all(estado == AIGenerationJob.Status.FAILED for estado in statuses):
        return "FAILED"
    if all(estado == AIGenerationJob.Status.CANCELLED for estado in statuses):
        return "CANCELLED"
    if all(estado in _TERMINAL for estado in statuses):
        return "PARTIAL"
    return "RUNNING"


def _presentar_lote(batch: AIGenerationBatch) -> dict[str, Any]:
    elementos = list(
        AIGenerationBatchItem.objects.filter(batch=batch).select_related("job").order_by("item_order")
    )
    trabajos = [elemento.job for elemento in elementos]
    counts = {
        estado.lower(): sum(trabajo_actual.status == estado for trabajo_actual in trabajos)
        for estado in (
            AIGenerationJob.Status.QUEUED,
            AIGenerationJob.Status.RUNNING,
            AIGenerationJob.Status.SUCCEEDED,
            AIGenerationJob.Status.FAILED,
            AIGenerationJob.Status.CANCELLED,
        )
    }
    return {
        "batch_id": str(batch.id),
        "project_id": str(batch.project_id),
        "status": _lote_estado(trabajos),
        "item_count": len(elementos),
        "status_counts": counts,
        "completed_count": sum(trabajo_actual.status in _TERMINAL for trabajo_actual in trabajos),
        "request_sha256": batch.request_sha256,
        "workflow_version_no": batch.workflow_version_no,
        "state_version_at_request": batch.state_version_at_request,
        "created_at": batch.created_at.isoformat(),
        "items": [
            {
                "item_order": elemento.item_order,
                "input_sha256": elemento.input_sha256,
                **presentar_ia_trabajo(elemento.job),
            }
            for elemento in elementos
        ],
    }


def crear_ia_lote(
    actor: Any, project_id: UUID, tasks: list[dict[str, Any]],
    expected_state_version: int, workflow_version_no: int, idempotency_key: str | UUID,
) -> dict[str, Any]:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    tareas_normalizadas = _validar_tareas(tasks)
    try:
        clave = UUID(str(idempotency_key))
    except (ValueError, TypeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser un UUID válido") from exc
    if expected_state_version < 0 or workflow_version_no < 1:
        raise ErrorDominio("VALIDATION_ERROR", "Las versiones solicitadas deben ser enteros válidos")
    datos_solicitud = {
        "tasks": tareas_normalizadas,
        "expected_state_version": expected_state_version,
        "workflow_version_no": workflow_version_no,
    }
    hash_solicitud_sha256 = _hash_canonico(datos_solicitud)

    with transaction.atomic():
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        existente = AIGenerationBatch.objects.filter(project=proyecto, idempotency_key=clave).first()
        if existente:
            if existente.request_sha256 != hash_solicitud_sha256:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La clave ya fue usada con otra solicitud de lote")
            return _presentar_lote(existente)
        if getattr(settings, "TESISMCP_SYNC_AI_GENERATION", False):
            raise ErrorDominio(
                "ASYNC_GENERATION_REQUIRED",
                "Los lotes requieren generación asíncrona; desactiva TESISMCP_SYNC_AI_GENERATION.",
            )
        if perfil.lock_version != expected_state_version:
            raise ErrorDominio("VERSION_CONFLICT", "El estado del proyecto cambió desde que se preparó el lote")

        recorrido = perfil.active_workflow
        if recorrido is None:
            recorrido = (
                ProjectWorkflow.objects.filter(project=proyecto, status=ProjectWorkflow.Status.PUBLISHED)
                .order_by("-version_no").first()
            )
        if recorrido is None:
            raise ErrorDominio("NOT_FOUND", "No existe un recorrido publicado para este proyecto")
        if recorrido.version_no != workflow_version_no:
            raise ErrorDominio("VERSION_CONFLICT", "La versión del recorrido cambió desde que se preparó el lote")

        ids_tareas = [elemento_en_curso["task_id"] for elemento_en_curso in tareas_normalizadas]
        workflow_tasks = {
            tarea.task_id: tarea
            for tarea in WorkflowTask.objects.filter(workflow=recorrido, task_id__in=ids_tareas, is_active=True)
        }
        faltantes = [id_tarea for id_tarea in ids_tareas if id_tarea not in workflow_tasks]
        if faltantes:
            raise ErrorDominio("NOT_FOUND", f"Tareas inexistentes o inactivas: {', '.join(faltantes)}")
        internal_dependency = WorkflowDependency.objects.filter(
            workflow=recorrido,
            is_blocking=True,
            source_task__task_id__in=ids_tareas,
            target_task__task_id__in=ids_tareas,
        ).exists()
        if internal_dependency:
            raise ErrorDominio(
                "BATCH_DEPENDENCY_CONFLICT",
                "El lote contiene tareas unidas por una dependencia bloqueante del recorrido",
            )

        lote = AIGenerationBatch.objects.create(
            project=proyecto,
            requested_by=actor,
            workflow=recorrido,
            workflow_version_no=recorrido.version_no,
            state_version_at_request=perfil.lock_version,
            idempotency_key=clave,
            request_data=datos_solicitud,
            request_sha256=hash_solicitud_sha256,
        )
        for orden_elemento, elemento in enumerate(tareas_normalizadas, start=1):
            clave_hija = uuid5(NAMESPACE_URL, f"tesismcp:ai-batch:{lote.id}:task:{elemento['task_id']}")
            datos_trabajo = solicitar_generacion_tarea(
                actor=actor,
                project_id=proyecto.id,
                task_id=elemento["task_id"],
                input_data=elemento["input_data"],
                context_refs=elemento["context_refs"],
                idempotency_key=clave_hija,
                expected_state_version=perfil.lock_version,
                workflow_version_no=recorrido.version_no,
            )
            trabajo = AIGenerationJob.objects.get(pk=datos_trabajo["job_id"], project=proyecto)
            AIGenerationBatchItem.objects.create(
                batch=lote,
                job=trabajo,
                task_id=elemento["task_id"],
                item_order=orden_elemento,
                input_sha256=_hash_canonico({
                    "input_data": elemento["input_data"], "context_refs": elemento["context_refs"],
                }),
            )
        return _presentar_lote(lote)


def obtener_ia_lote(actor: Any, project_id: UUID, batch_id: UUID) -> dict[str, Any]:
    proyecto = requerir_proyecto(actor, project_id)
    lote = AIGenerationBatch.objects.filter(project=proyecto, pk=batch_id).first()
    if not lote:
        raise ErrorDominio("NOT_FOUND", "Lote de generación no encontrado en el proyecto")
    return _presentar_lote(lote)


def listar_ia_lotes(actor: Any, project_id: UUID) -> list[dict[str, Any]]:
    proyecto = requerir_proyecto(actor, project_id)
    return [_presentar_lote(batch) for batch in AIGenerationBatch.objects.filter(project=proyecto)[:50]]


def cancelar_ia_lote(actor: Any, project_id: UUID, batch_id: UUID) -> dict[str, Any]:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    with transaction.atomic():
        lote = AIGenerationBatch.objects.select_for_update().filter(project=proyecto, pk=batch_id).first()
        if not lote:
            raise ErrorDominio("NOT_FOUND", "Lote de generación no encontrado en el proyecto")
        trabajos = list(
            AIGenerationJob.objects.select_for_update()
            .filter(batch_item__batch=lote).order_by("created_at")
        )
        cancelled = 0
        still_running = 0
        already_terminal = 0
        now = timezone.now()
        for trabajo in trabajos:
            if trabajo.status == AIGenerationJob.Status.QUEUED:
                trabajo.status = AIGenerationJob.Status.CANCELLED
                trabajo.finished_at = now
                trabajo.save(update_fields=["status", "finished_at"])
                cancelled += 1
            elif trabajo.status == AIGenerationJob.Status.RUNNING:
                still_running += 1
            else:
                already_terminal += 1
        resultado = _presentar_lote(lote)
        resultado["cancellation"] = {
            "cancelled": cancelled,
            "already_terminal": already_terminal,
            "still_running": still_running,
        }
        return resultado
