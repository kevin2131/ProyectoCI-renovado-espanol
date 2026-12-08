"""Servicios de dominio para la gestión y ejecución de recorridos configurables."""

import re
from typing import Any
from uuid import UUID

from django.db import transaction

from thesis.models import (
    Project,
    ProjectWorkflow,
    ResearchProfile,
    StepProgress,
    WorkflowDependency,
    WorkflowPrompt,
    WorkflowTask,
    WorkflowTaskExecution,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.validacion_recorrido import validar_recorrido_borrador
from thesis.servicios.ejecucion_recorrido import ejecutar_personalizado_recorrido_tarea, obtener_ejecuciones_tarea_personalizada_recorrido
from thesis.servicios.serializacion_recorrido import _serializar_tarea, _serializar_recorrido
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.esquemas_salida import validar_salida_esquema_definition
from thesis.servicios.plantilla_recorrido import (
    calcular_hash_recorrido,
    initialize_proyecto_recorrido,
    recorrido_contenido_dump,
)






def _asegurar_proyecto_tiene_recorrido(project: Project, actor: Any) -> ProjectWorkflow:
    publicado = (
        ProjectWorkflow.objects.filter(project=project, status=ProjectWorkflow.Status.PUBLISHED)
        .order_by("-version_no")
        .first()
    )
    if not publicado:
        publicado = initialize_proyecto_recorrido(project, actor)
    return publicado


def obtener_estado_recorrido(actor: Any, project_id: UUID) -> dict[str, Any]:
    """Obtiene el estado completo del recorrido del proyecto: publicado, borrador e historial."""
    proyecto = requerir_proyecto(actor, project_id)
    _asegurar_proyecto_tiene_recorrido(proyecto, actor)

    publicado = (
        ProjectWorkflow.objects.filter(project=proyecto, status=ProjectWorkflow.Status.PUBLISHED)
        .order_by("-version_no")
        .first()
    )
    borrador = (
        ProjectWorkflow.objects.filter(project=proyecto, status=ProjectWorkflow.Status.DRAFT)
        .order_by("-version_no")
        .first()
    )
    history = list(
        ProjectWorkflow.objects.filter(project=proyecto)
        .order_by("-version_no")
        .values("version_no", "status", "change_summary", "content_sha256", "created_at")
    )
    for h in history:
        h["created_at"] = h["created_at"].isoformat()

    return {
        "project_id": str(proyecto.id),
        "published": _serializar_recorrido(publicado) if publicado else None,
        "draft": _serializar_recorrido(borrador) if borrador else None,
        "history": history,
    }


def crear_o_actualizar_borrador(
    actor: Any, project_id: UUID, draft_payload: dict[str, Any], expected_version: int
) -> dict[str, Any]:
    """Crea o edita la versión en borrador del recorrido para el titular del proyecto."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    with transaction.atomic():
        publicado = _asegurar_proyecto_tiene_recorrido(proyecto, actor)
        borrador = (
            ProjectWorkflow.objects.select_for_update()
            .filter(project=proyecto, status=ProjectWorkflow.Status.DRAFT)
            .order_by("-version_no")
            .first()
        )

        if not borrador:
    # Crear un borrador nuevo a partir de la versión publicada.
            version_mas_reciente = (
                ProjectWorkflow.objects.filter(project=proyecto)
                .order_by("-version_no")
                .first()
                .version_no
            )
            borrador = ProjectWorkflow.objects.create(
                project=proyecto,
                version_no=version_mas_reciente + 1,
                status=ProjectWorkflow.Status.DRAFT,
                base_template_version=publicado.base_template_version,
                change_summary="Borrador de cambios al recorrido",
                created_by=actor,
                parent_workflow=publicado,
                lock_version=0,
            )
    # Copiar tareas y prompts.
            mapa_tareas = {}
            for t in publicado.tasks.select_related("prompt").all():
                new_t = WorkflowTask.objects.create(
                    workflow=borrador,
                    task_id=t.task_id,
                    legacy_step_code=t.legacy_step_code,
                    title=t.title,
                    description=t.description,
                    chapter_no=t.chapter_no,
                    order_index=t.order_index,
                    is_active=t.is_active,
                    is_optional=t.is_optional,
                    is_protected=t.is_protected,
                    contract_name=t.contract_name,
                    output_schema=t.output_schema,
                    branch_condition=t.branch_condition,
                )
                mapa_tareas[t.task_id] = new_t
                if hasattr(t, "prompt") and t.prompt:
                    WorkflowPrompt.objects.create(
                        task=new_t,
                        prompt_text=t.prompt.prompt_text,
                        prompt_version=t.prompt.prompt_version,
                        provenance=t.prompt.provenance,
                        parameters_schema=t.prompt.parameters_schema,
                        created_by=actor,
                    )
            # Clone dependencies
            for d in publicado.dependencies.all():
                s_id = d.source_task.task_id
                t_id = d.target_task.task_id
                if s_id in mapa_tareas and t_id in mapa_tareas:
                    WorkflowDependency.objects.create(
                        workflow=borrador,
                        source_task=mapa_tareas[s_id],
                        target_task=mapa_tareas[t_id],
                        dependency_type=d.dependency_type,
                        required_field=d.required_field,
                        is_blocking=d.is_blocking,
                        reason=d.reason,
                    )

    # Comprobar el control de concurrencia optimista.
        if borrador.lock_version != expected_version:
            raise ErrorDominio(
                "VERSION_CONFLICT",
                f"El borrador del recorrido cambió (versión actual: {borrador.lock_version}, esperada: {expected_version})",
            )

    # Aplicar los cambios a las tareas del borrador.
        existing_tasks = {t.task_id: t for t in borrador.tasks.select_related("prompt").all()}
        for t_update in draft_payload.get("tasks", []):
            id_tarea_recorrido = t_update.get("task_id")
            if not id_tarea_recorrido:
                continue
            if id_tarea_recorrido not in existing_tasks:
                titulo = (t_update.get("title") or "").strip()
                texto_prompt = (t_update.get("prompt_text") or "").strip()
                if not re.fullmatch(r"USR_[A-Z0-9_-]{4,44}", id_tarea_recorrido) or not titulo:
                    raise ErrorDominio(
                        "VALIDATION_ERROR",
                        "Las tareas nuevas requieren un ID USR_ único y un título no vacío",
                    )
                if not texto_prompt:
                    raise ErrorDominio("VALIDATION_ERROR", "Una tarea personalizada requiere un prompt no vacío")
                if len(titulo) > 200 or len(texto_prompt) > 50000:
                    raise ErrorDominio("VALIDATION_ERROR", "El título o el prompt supera el límite permitido")
                esquema_salida = t_update.get("output_schema") or {}
                if esquema_salida:
                    validar_salida_esquema_definition(esquema_salida)
                numero_capitulo = t_update.get("chapter_no")
                if numero_capitulo is not None and not 1 <= numero_capitulo <= 7:
                    raise ErrorDominio("VALIDATION_ERROR", "chapter_no debe estar entre 1 y 7 o ser null")
                if t_update.get("order_index") is not None and int(t_update["order_index"]) < 1:
                    raise ErrorDominio("VALIDATION_ERROR", "order_index debe ser positivo")
                objeto_tarea = WorkflowTask.objects.create(
                    workflow=borrador, task_id=id_tarea_recorrido, title=titulo,
                    description=(t_update.get("description") or "").strip(),
                    chapter_no=t_update.get("chapter_no"),
                    order_index=int(t_update.get("order_index") or (len(existing_tasks) + 1)),
                    is_active=True if t_update.get("is_active") is None else bool(t_update["is_active"]),
                    is_optional=True if t_update.get("is_optional") is None else bool(t_update["is_optional"]),
                    is_protected=False, contract_name="",
                    output_schema=esquema_salida,
                )
                existing_tasks[id_tarea_recorrido] = objeto_tarea
                WorkflowPrompt.objects.create(
                    task=objeto_tarea, prompt_text=texto_prompt, prompt_version=1,
                    provenance=WorkflowPrompt.Provenance.USER_EDITED, created_by=actor,
                )
                continue
            objeto_tarea = existing_tasks[id_tarea_recorrido]

            # Validate protected rules
            if objeto_tarea.is_protected:
                if t_update.get("is_active") is False and objeto_tarea.is_active:
                    raise ErrorDominio(
                        "VALIDATION_ERROR",
                        f"No se puede desactivar la tarea protegida '{objeto_tarea.task_id}' ({objeto_tarea.title})",
                    )
                if t_update.get("is_optional") is True:
                    raise ErrorDominio(
                        "VALIDATION_ERROR",
                        f"No se puede marcar como opcional la tarea protegida '{objeto_tarea.task_id}'",
                    )

            if t_update.get("order_index") is not None:
                objeto_tarea.order_index = int(t_update["order_index"])
            if t_update.get("is_active") is not None:
                objeto_tarea.is_active = bool(t_update["is_active"])
            if t_update.get("is_optional") is not None:
                objeto_tarea.is_optional = bool(t_update["is_optional"])
            if t_update.get("title") is not None and t_update["title"].strip():
                objeto_tarea.title = t_update["title"].strip()
            if t_update.get("output_schema") is not None:
                esquema_salida = t_update["output_schema"] or {}
                if esquema_salida:
                    validar_salida_esquema_definition(esquema_salida)
                objeto_tarea.output_schema = esquema_salida
            objeto_tarea.save()

    # Actualizar el texto del prompt.
            if t_update.get("prompt_text") is not None:
                texto_p = t_update["prompt_text"].strip()
                if hasattr(objeto_tarea, "prompt") and objeto_tarea.prompt:
                    p = objeto_tarea.prompt
                    p.prompt_text = texto_p
                    p.prompt_version += 1
                    p.provenance = WorkflowPrompt.Provenance.USER_EDITED
                    p.save(update_fields=["prompt_text", "prompt_version", "provenance"])
                else:
                    WorkflowPrompt.objects.create(
                        task=objeto_tarea,
                        prompt_text=texto_p,
                        prompt_version=1,
                        provenance=WorkflowPrompt.Provenance.USER_EDITED,
                        created_by=actor,
                    )

    # Actualizar las dependencias si se proporcionaron.
        if "dependencies" in draft_payload:
            incoming_deps = draft_payload["dependencies"]
            if incoming_deps is None:
                raise ErrorDominio("VALIDATION_ERROR", "dependencies debe ser una lista, no null")
            borrador.dependencies.all().delete()
            for dep_in in incoming_deps:
                s_id = dep_in.get("source")
                t_id = dep_in.get("target")
                if s_id not in existing_tasks or t_id not in existing_tasks:
                    raise ErrorDominio("VALIDATION_ERROR", f"Dependencia referencia una tarea inexistente: {s_id} -> {t_id}")
                if s_id == t_id:
                    raise ErrorDominio("VALIDATION_ERROR", "Una tarea no puede depender de sí misma")
                try:
                    tipo_dependencia = WorkflowDependency.Type(dep_in.get("type", WorkflowDependency.Type.DATA_REQUIRED))
                except ValueError as exc:
                    raise ErrorDominio("VALIDATION_ERROR", "Tipo de dependencia no reconocido") from exc
                WorkflowDependency.objects.create(
                    workflow=borrador, source_task=existing_tasks[s_id], target_task=existing_tasks[t_id],
                    dependency_type=tipo_dependencia, required_field=dep_in.get("field", ""),
                    is_blocking=dep_in.get("blocking", True), reason=dep_in.get("reason", ""),
                )

        borrador.lock_version += 1
        borrador.save(update_fields=["lock_version", "updated_at"])

    return obtener_estado_recorrido(actor, project_id)






def publicar_recorrido_borrador(
    actor: Any, project_id: UUID, change_summary: str, expected_version: int
) -> dict[str, Any]:
    """Publica el borrador como nueva versión inmutable activa del proyecto."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    with transaction.atomic():
        borrador = (
            ProjectWorkflow.objects.select_for_update()
            .filter(project=proyecto, status=ProjectWorkflow.Status.DRAFT)
            .order_by("-version_no")
            .first()
        )
        if not borrador:
            raise ErrorDominio("NOT_FOUND", "No existe un borrador de recorrido pendiente de publicar")

        if borrador.lock_version != expected_version:
            raise ErrorDominio(
                "VERSION_CONFLICT",
                f"El borrador cambió (versión: {borrador.lock_version}, esperada: {expected_version})",
            )

        val = validar_recorrido_borrador(actor, project_id)
        if not val["valid"]:
            raise ErrorDominio("VALIDATION_ERROR", f"Borrador no válido: {'; '.join(val['errors'])}")

        # Calculate hash
        volcado_tareas, dependencias_serializadas, prompts_serializados = recorrido_contenido_dump(borrador)
        borrador.content_sha256 = calcular_hash_recorrido(volcado_tareas, dependencias_serializadas, prompts_serializados)

        # Retire previously published workflows
        ProjectWorkflow.objects.filter(
            project=proyecto, status=ProjectWorkflow.Status.PUBLISHED
        ).update(status=ProjectWorkflow.Status.RETIRED)

        borrador.status = ProjectWorkflow.Status.PUBLISHED
        borrador.change_summary = change_summary.strip() or "Recorrido publicado"
        borrador.save(update_fields=["status", "change_summary", "content_sha256", "updated_at"])

    # Actualizar el perfil para activar el modo de grafo configurable.
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        perfil.workflow_mode = ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH
        perfil.active_workflow = borrador
        perfil.save(update_fields=["workflow_mode", "active_workflow", "updated_at"])

    return obtener_estado_recorrido(actor, project_id)


def restaurar_version_recorrido(
    actor: Any, project_id: UUID, target_version_no: int, change_summary: str
) -> dict[str, Any]:
    """Restaura una versión histórica creando una nueva versión publicada inmutable."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    with transaction.atomic():
        historical = ProjectWorkflow.objects.filter(
            project=proyecto, version_no=target_version_no
        ).first()
        if not historical:
            raise ErrorDominio("NOT_FOUND", f"Versión histórica {target_version_no} no encontrada")

        version_mas_reciente = (
            ProjectWorkflow.objects.filter(project=proyecto)
            .order_by("-version_no")
            .first()
            .version_no
        )

        new_wf = ProjectWorkflow.objects.create(
            project=proyecto,
            version_no=version_mas_reciente + 1,
            status=ProjectWorkflow.Status.PUBLISHED,
            base_template_version=historical.base_template_version,
            change_summary=f"Restaurado desde versión {target_version_no}: {change_summary}".strip(),
            created_by=actor,
            parent_workflow=historical,
            lock_version=0,
        )

        mapa_tareas = {}
        volcado_tareas = []
        prompts_serializados = {}

        for t in historical.tasks.select_related("prompt").all():
            new_t = WorkflowTask.objects.create(
                workflow=new_wf,
                task_id=t.task_id,
                legacy_step_code=t.legacy_step_code,
                title=t.title,
                description=t.description,
                chapter_no=t.chapter_no,
                order_index=t.order_index,
                is_active=t.is_active,
                is_optional=t.is_optional,
                is_protected=t.is_protected,
                contract_name=t.contract_name,
                output_schema=t.output_schema,
                branch_condition=t.branch_condition,
            )
            mapa_tareas[t.task_id] = new_t
            if hasattr(t, "prompt") and t.prompt:
                WorkflowPrompt.objects.create(
                    task=new_t,
                    prompt_text=t.prompt.prompt_text,
                    prompt_version=t.prompt.prompt_version,
                    provenance=t.prompt.provenance,
                    parameters_schema=t.prompt.parameters_schema,
                    created_by=actor,
                )
                prompts_serializados[t.task_id] = {
                    "text": t.prompt.prompt_text, "version": t.prompt.prompt_version,
                    "provenance": t.prompt.provenance,
                    "parameters_schema": t.prompt.parameters_schema,
                }

        dependencias_serializadas = []
        for d in historical.dependencies.all():
            s_id = d.source_task.task_id
            t_id = d.target_task.task_id
            if s_id in mapa_tareas and t_id in mapa_tareas:
                WorkflowDependency.objects.create(
                    workflow=new_wf,
                    source_task=mapa_tareas[s_id],
                    target_task=mapa_tareas[t_id],
                    dependency_type=d.dependency_type,
                    required_field=d.required_field,
                    is_blocking=d.is_blocking,
                    reason=d.reason,
                )
                dependencias_serializadas.append({
                    "source": s_id, "target": t_id, "type": d.dependency_type,
                    "required_field": d.required_field, "blocking": d.is_blocking,
                    "reason": d.reason,
                })

        volcado_tareas, dependencias_serializadas, prompts_serializados = recorrido_contenido_dump(new_wf)

        new_wf.content_sha256 = calcular_hash_recorrido(volcado_tareas, dependencias_serializadas, prompts_serializados)
        new_wf.save(update_fields=["content_sha256", "updated_at"])

        # Retire previously published
        ProjectWorkflow.objects.filter(
            project=proyecto, status=ProjectWorkflow.Status.PUBLISHED
        ).exclude(pk=new_wf.pk).update(status=ProjectWorkflow.Status.RETIRED)

    # Actualizar el perfil.
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        perfil.workflow_mode = ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH
        perfil.active_workflow = new_wf
        perfil.save(update_fields=["workflow_mode", "active_workflow", "updated_at"])

    return obtener_estado_recorrido(actor, project_id)




def obtener_efectivo_prompt(actor: Any, project_id: UUID, task_id: str) -> dict[str, Any]:
    """Consulta el texto exacto del prompt y metadatos efectivos para una tarea en la versión activa."""
    proyecto = requerir_proyecto(actor, project_id)
    _asegurar_proyecto_tiene_recorrido(proyecto, actor)

    perfil = ResearchProfile.objects.get(project=proyecto)
    recorrido_activo = perfil.active_workflow
    if not recorrido_activo:
        recorrido_activo = (
            ProjectWorkflow.objects.filter(project=proyecto, status=ProjectWorkflow.Status.PUBLISHED)
            .order_by("-version_no")
            .first()
        )

    tarea = WorkflowTask.objects.select_related("prompt").filter(workflow=recorrido_activo, task_id=task_id).first()
    if not tarea:
        raise ErrorDominio("NOT_FOUND", f"Tarea '{task_id}' no encontrada en el recorrido activo")

    prompt = tarea.prompt if hasattr(tarea, "prompt") else None
    return {
        "task_id": tarea.task_id,
        "title": tarea.title,
        "workflow_version_no": recorrido_activo.version_no,
        "is_protected": tarea.is_protected,
        "is_optional": tarea.is_optional,
        "is_active": tarea.is_active,
        "prompt_text": prompt.prompt_text if prompt else "",
        "prompt_version": prompt.prompt_version if prompt else 1,
        "provenance": prompt.provenance if prompt else "BASE_CATALOG",
        "parameters_schema": prompt.parameters_schema if prompt else {},
    }


def actualizar_prompt_tarea_recorrido(
    actor: Any,
    project_id: UUID,
    task_id: str,
    *,
    prompt_text: str | None = None,
    reset_to_default: bool = False,
) -> dict[str, Any]:
    """Permite al tesista personalizar o restablecer la plantilla maestra de un paso."""
    from mcp_server.prompts.templates import TEMPLATES_POR_PASO
    from thesis.models import WorkflowPrompt

    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    _asegurar_proyecto_tiene_recorrido(proyecto, actor)

    with transaction.atomic():
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        recorrido_activo = perfil.active_workflow or (
            ProjectWorkflow.objects.filter(project=proyecto, status=ProjectWorkflow.Status.PUBLISHED)
            .order_by("-version_no")
            .first()
        )
        if not recorrido_activo:
            raise ErrorDominio("NOT_FOUND", "No existe un recorrido publicado para este proyecto")
        tarea = WorkflowTask.objects.select_related("prompt").filter(
            workflow=recorrido_activo, task_id=task_id,
        ).first()
        if not tarea:
            raise ErrorDominio("NOT_FOUND", f"Tarea '{task_id}' no encontrada en el recorrido activo")

        if reset_to_default:
            tpl = TEMPLATES_POR_PASO.get(task_id)
            if not tpl:
                raise ErrorDominio("VALIDATION_ERROR", f"No existe plantilla maestra por defecto para '{task_id}'")
            nuevo_texto = str(tpl.get("guia_metodologica") or "").strip()
            nueva_procedencia = WorkflowPrompt.Provenance.BASE_CATALOG
        else:
            nuevo_texto = str(prompt_text or "").strip()
            if len(nuevo_texto) < 10:
                raise ErrorDominio("VALIDATION_ERROR", "La plantilla del prompt debe tener al menos 10 caracteres")
            if len(nuevo_texto) > 8000:
                raise ErrorDominio("VALIDATION_ERROR", "La plantilla del prompt no puede exceder 8000 caracteres")
            nueva_procedencia = WorkflowPrompt.Provenance.USER_EDITED

        prompt = getattr(tarea, "prompt", None)
        if prompt is None:
            prompt = WorkflowPrompt.objects.create(
                task=tarea,
                prompt_text=nuevo_texto,
                prompt_version=1,
                provenance=nueva_procedencia,
            )
        else:
            prompt.prompt_text = nuevo_texto
            prompt.prompt_version = int(prompt.prompt_version or 1) + 1
            prompt.provenance = nueva_procedencia
            prompt.save(update_fields=["prompt_text", "prompt_version", "provenance"])

        perfil.lock_version += 1
        perfil.save(update_fields=["lock_version", "updated_at"])

    return obtener_efectivo_prompt(actor, project_id, task_id)
