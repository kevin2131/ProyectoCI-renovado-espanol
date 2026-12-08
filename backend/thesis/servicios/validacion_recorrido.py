"""Servicios de recorridos configurables."""

from typing import Any
from uuid import UUID

from thesis.models import ProjectWorkflow, WorkflowDependency
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.plantilla_recorrido import BASE_DEPENDENCIES, detect_recorrido_cycles


def validar_recorrido_borrador(actor: Any, project_id: UUID) -> dict[str, Any]:
    """Valida la consistencia estructural del borrador (ciclos, tareas protegidas, referencias)."""
    proyecto = requerir_proyecto(actor, project_id)
    borrador = (
        ProjectWorkflow.objects.filter(project=proyecto, status=ProjectWorkflow.Status.DRAFT)
        .order_by("-version_no")
        .first()
    )
    if not borrador:
        return {"valid": True, "errors": [], "warnings": []}

    errors: list[str] = []
    warnings: list[str] = []

    tasks = list(borrador.tasks.all())
    ids_tareas = [t.task_id for t in tasks]
    active_tasks = {t.task_id: t for t in tasks if t.is_active}

    # 1. Unicidad de task_ids
    if len(set(ids_tareas)) != len(ids_tareas):
        errors.append("Existen identificadores de tareas duplicados en el recorrido")

    # 2. Una tarea protegida activa no puede desactivarse en una versión nueva.
    # P28 permanece protegida pero inactiva en la plantilla piloto hasta su activación académica.
    publicado = (
        ProjectWorkflow.objects.filter(project=proyecto, status=ProjectWorkflow.Status.PUBLISHED)
        .order_by("-version_no")
        .first()
    )
    previously_active_protected = set()
    if publicado is not None:
        previously_active_protected = set(
            publicado.tasks.filter(is_protected=True, is_active=True).values_list("task_id", flat=True)
        )
    for t in tasks:
        if t.is_protected:
            if not t.is_active and t.task_id in previously_active_protected:
                errors.append(f"La tarea protegida '{t.task_id}' no puede estar desactivada")
            if t.is_optional:
                errors.append(f"La tarea protegida '{t.task_id}' no puede ser opcional")

    # 3. Detección de ciclos
    deps = list(borrador.dependencies.select_related("source_task", "target_task"))
    dependency_keys = {
        (d.source_task.task_id, d.target_task.task_id, d.dependency_type, d.is_blocking)
        for d in deps
    }
    for requerido in BASE_DEPENDENCIES:
        fuente, destino = requerido["source"], requerido["target"]
        if fuente in active_tasks and destino in active_tasks and (
            fuente, destino, WorkflowDependency.Type.DATA_REQUIRED, True
        ) not in dependency_keys:
            errors.append(f"Dependencia académica obligatoria ausente o no bloqueante: {fuente} requiere {destino}")
    for dependencia in deps:
        if (
            dependencia.workflow_id != borrador.pk
            or dependencia.source_task.workflow_id != borrador.pk
            or dependencia.target_task.workflow_id != borrador.pk
            or dependencia.source_task_id == dependencia.target_task_id
        ):
            errors.append("Dependencia inválida: las tareas deben pertenecer al mismo recorrido y ser distintas")
        if dependencia.dependency_type != WorkflowDependency.Type.DATA_REQUIRED:
            errors.append(
                f"La dependencia {dependencia.dependency_type} aún no tiene compuerta de ejecución y no se puede publicar"
            )
    dep_dicts = [
        {"source": d.source_task.task_id, "target": d.target_task.task_id}
        for d in deps
    ]
    cycles = detect_recorrido_cycles(list(active_tasks.keys()), dep_dicts)
    if cycles:
        errors.append(f"Dependencia cíclica detectada en: {' -> '.join(cycles)}")

    # 4. Dependencias que apuntan a tareas inactivas
    for d in deps:
        if d.source_task.task_id in active_tasks and d.target_task.task_id not in active_tasks:
            errors.append(
                f"La tarea activa '{d.source_task.task_id}' depende de '{d.target_task.task_id}', que está desactivada"
            )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }
