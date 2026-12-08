"""Envío transaccional de capítulos e instantáneas inmutables."""
import hashlib
import json
from django.db import transaction
from thesis.models import Chapter, ChapterDocument, ChapterRevision, ChapterSnapshot, ResearchProfile, ReviewEvent, StepProgress, WorkflowTaskExecution
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.consultas_capitulo import CHAPTER_STEPS, obtener_capitulo
from thesis.servicios.documentos_capitulo import documento_capitulo_desactualizado
from thesis.servicios.serializacion_capitulo import _resumen_instantanea, _instantanea_evidencia_vinculos
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.calidad_capitulo import construir_informe_calidad


def enviar_capitulo(actor, project_id, chapter_no: int) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if chapter_no not in CHAPTER_STEPS:
        raise ErrorDominio("NOT_FOUND", "Capítulo no disponible en la plataforma")
    with transaction.atomic():
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        capitulo, _ = Chapter.objects.get_or_create(project=proyecto, number=chapter_no)
        capitulo = Chapter.objects.select_for_update().get(pk=capitulo.pk)

# Idempotencia: un reintento mientras el capítulo siga en READY devuelve la instantánea vinculada.
        if capitulo and capitulo.status == Chapter.Status.READY:
            if capitulo.submitted_snapshot_id:
                return {
                    **obtener_capitulo(actor, project_id, chapter_no),
                    "snapshot": _resumen_instantanea(capitulo.submitted_snapshot),
                }
            raise ErrorDominio("VERSION_CONFLICT", "El capítulo ya se encuentra en revisión")

        if capitulo is None or capitulo.status not in (Chapter.Status.DRAFT, Chapter.Status.CHANGES_REQUESTED):
            raise ErrorDominio("VERSION_CONFLICT", "El capítulo no está listo para enviar")

        sections_manifest = []
        partes_contenido = []
        documento = ChapterDocument.objects.select_related("current_revision").filter(chapter=capitulo).first()
        document_revision = documento.current_revision if documento else None
        if document_revision:
            if documento_capitulo_desactualizado(proyecto, perfil, chapter_no, document_revision):
                raise ErrorDominio(
                    "CONTEXT_STALE",
                    "El documento cambió respecto del método o las salidas guardadas; actualízalo antes de enviar",
                )
            if not document_revision.content_md.strip():
                raise ErrorDominio("PREREQUISITE_LOCKED", "El documento del capítulo está vacío")
        recorrido_activo = None
        version_recorrido_no = None

        if perfil.workflow_mode == ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH:
            recorrido_activo = perfil.active_workflow
            if recorrido_activo is None:
                raise ErrorDominio("CONFIG_ERROR", "El proyecto está en modo configurable pero no tiene un workflow activo")
            version_recorrido_no = recorrido_activo.version_no
            chapter_tasks = recorrido_activo.tasks.filter(chapter_no=chapter_no).order_by("order_index", "task_id")
            ids_tareas_requeridos = set(
                chapter_tasks.filter(is_active=True, is_optional=False).values_list("task_id", flat=True)
            )
            ids_tareas_legados = set(
                chapter_tasks.filter(is_active=True, is_optional=False)
                .exclude(legacy_step_code="").values_list("legacy_step_code", flat=True)
            )
            ids_tareas_personalizados = ids_tareas_requeridos - set(
                chapter_tasks.exclude(legacy_step_code="").values_list("task_id", flat=True)
            )
            ids_tareas_completados = set(
                StepProgress.objects.filter(
                    project=proyecto,
                    step_code__in=ids_tareas_legados,
                    workflow=recorrido_activo,
                    workflow_version_no=version_recorrido_no,
                    status=StepProgress.Status.COMPLETED,
                ).values_list("step_code", flat=True)
            )
            ids_tareas_completados.update(
                WorkflowTaskExecution.objects.filter(
                    workflow=recorrido_activo,
                    task__task_id__in=ids_tareas_personalizados,
                ).values_list("task__task_id", flat=True)
            )
            faltantes = ids_tareas_requeridos - ids_tareas_completados
            if faltantes:
                raise ErrorDominio(
                    "PREREQUISITE_LOCKED",
                    f"Completa todas las tareas obligatorias del capítulo antes de enviar: {', '.join(sorted(faltantes))}",
                )

            for tarea in chapter_tasks:
                if tarea.legacy_step_code:
                    if tarea.is_active:
                        rev = capitulo.revisions.filter(
                            step_code=tarea.legacy_step_code,
                            workflow=recorrido_activo,
                            workflow_version_no=version_recorrido_no,
                        ).order_by("-revision_no").first()
                        progreso = StepProgress.objects.filter(
                            project=proyecto,
                            step_code=tarea.legacy_step_code,
                            workflow=recorrido_activo,
                            workflow_version_no=version_recorrido_no,
                        ).first()
                        if progreso and progreso.status == StepProgress.Status.COMPLETED:
                            if rev is None:
                                raise ErrorDominio(
                                    "PREREQUISITE_LOCKED",
                                    f"La tarea {tarea.task_id} no tiene una revisión textual de la versión activa para congelar",
                                )
                            evidencia = _instantanea_evidencia_vinculos(rev)
                            sections_manifest.append({
                                "task_id": tarea.task_id,
                                "legacy_step_code": tarea.legacy_step_code,
                                "order_index": tarea.order_index,
                                "is_active": True,
                                "is_optional": tarea.is_optional,
                                "status": "COMPLETED",
                                "revision_id": rev.pk if rev else None,
                                "revision_no": rev.revision_no if rev else None,
                                "content_md": rev.content_md,
                                "content_sha256": rev.content_sha256 if rev else "",
                                "revision_workflow_id": rev.workflow_id,
                                "revision_workflow_version_no": rev.workflow_version_no,
                                "prompt_text_used": rev.prompt_text_used,
                                "prompt_version_used": rev.prompt_version_used,
                                "context_snapshot": rev.context_snapshot,
                                "created_by_id": rev.created_by_id,
                                "output_json": progreso.output_json,
                                "evidence_links": evidencia,
                                "rendered_in_text": True,
                            })
                            if rev and rev.content_md.strip():
                                partes_contenido.append(rev.content_md.strip())
                        else:
                            sections_manifest.append({
                                "task_id": tarea.task_id,
                                "legacy_step_code": tarea.legacy_step_code,
                                "order_index": tarea.order_index,
                                "is_active": True,
                                "is_optional": tarea.is_optional,
                                "status": "SKIPPED",
                                "rendered_in_text": False,
                            })
                    else:
                        sections_manifest.append({
                            "task_id": tarea.task_id,
                            "legacy_step_code": tarea.legacy_step_code,
                            "order_index": tarea.order_index,
                            "is_active": False,
                            "is_optional": tarea.is_optional,
                            "status": "SKIPPED",
                            "rendered_in_text": False,
                        })
                elif tarea.task_id.startswith("USR_"):
                    if tarea.is_active:
                        exec_obj = tarea.executions.filter(workflow=recorrido_activo).order_by("-revision_no").first()
                        if exec_obj:
                            sections_manifest.append({
                                "task_id": tarea.task_id,
                                "order_index": tarea.order_index,
                                "is_active": True,
                                "is_optional": tarea.is_optional,
                                "status": "COMPLETED",
                                "execution_id": exec_obj.id,
                                "revision_no": exec_obj.revision_no,
                                "output_sha256": exec_obj.output_sha256,
                                "workflow_id": exec_obj.workflow_id,
                                "workflow_version_no": exec_obj.workflow.version_no,
                                "input_json": exec_obj.input_json,
                                "output_json": exec_obj.output_json,
                                "prompt_text_used": exec_obj.prompt_text_used,
                                "prompt_version_used": exec_obj.prompt_version_used,
                                "created_by_id": exec_obj.created_by_id,
                                "created_at": exec_obj.created_at.isoformat(),
                                "rendered_in_text": False,
                            })
                        else:
                            sections_manifest.append({
                                "task_id": tarea.task_id,
                                "order_index": tarea.order_index,
                                "is_active": True,
                                "is_optional": tarea.is_optional,
                                "status": "SKIPPED",
                                "rendered_in_text": False,
                            })
                    else:
                        sections_manifest.append({
                            "task_id": tarea.task_id,
                            "order_index": tarea.order_index,
                            "is_active": False,
                            "is_optional": tarea.is_optional,
                            "status": "SKIPPED",
                            "rendered_in_text": False,
                        })
        else:
            codes = CHAPTER_STEPS[chapter_no]
            completado = set(StepProgress.objects.filter(
                project=proyecto,
                step_code__in=codes,
                workflow__isnull=True,
                workflow_version_no__isnull=True,
                status=StepProgress.Status.COMPLETED,
            ).values_list("step_code", flat=True))
            if completado != set(codes):
                raise ErrorDominio("PREREQUISITE_LOCKED", "Completa todos los pasos del capítulo")

            for idx, codigo in enumerate(codes):
                rev = capitulo.revisions.filter(
                    step_code=codigo,
                    workflow__isnull=True,
                    workflow_version_no__isnull=True,
                ).order_by("-revision_no").first()
                progreso = StepProgress.objects.filter(
                    project=proyecto,
                    step_code=codigo,
                    workflow__isnull=True,
                    workflow_version_no__isnull=True,
                ).first()
                if rev is None or progreso is None:
                    raise ErrorDominio(
                        "PREREQUISITE_LOCKED",
                        f"La tarea {codigo} no tiene una revisión y salida estructurada para congelar",
                    )
                evidencia = _instantanea_evidencia_vinculos(rev)
                sections_manifest.append({
                    "task_id": codigo,
                    "legacy_step_code": codigo,
                    "order_index": idx,
                    "is_active": True,
                    "is_optional": False,
                    "status": "COMPLETED",
                    "revision_id": rev.pk,
                    "revision_no": rev.revision_no,
                    "content_md": rev.content_md,
                    "content_sha256": rev.content_sha256,
                    "revision_workflow_id": rev.workflow_id,
                    "revision_workflow_version_no": rev.workflow_version_no,
                    "prompt_text_used": rev.prompt_text_used,
                    "prompt_version_used": rev.prompt_version_used,
                    "context_snapshot": rev.context_snapshot,
                    "created_by_id": rev.created_by_id,
                    "output_json": progreso.output_json,
                    "evidence_links": evidencia,
                    "rendered_in_text": True,
                })
                if rev and rev.content_md.strip():
                    partes_contenido.append(rev.content_md.strip())

        if not any(seccion.get("status") == "COMPLETED" for seccion in sections_manifest):
            raise ErrorDominio("PREREQUISITE_LOCKED", "Completa al menos una tarea del capítulo antes de enviarlo")

        if document_revision:
            # La revisión del editor es el texto canónico. Las tareas siguen en el manifest como procedencia,
            # pero no se afirman como texto visible si no existe un mapeo explícito de bloques.
            for seccion in sections_manifest:
                seccion["rendered_in_text"] = False
            partes_contenido = [document_revision.content_md]

        document_artifacts_manifest = []
        if document_revision:
            from thesis.servicios.artefactos_documentales import validar_documento_artefactos
            document_artifacts_manifest = validar_documento_artefactos(proyecto, document_revision.content_tree)

        submitted_revision_ids = [
            seccion["revision_id"] for seccion in sections_manifest if seccion.get("revision_id") is not None
        ]
        last_revision = ChapterRevision.objects.filter(
            chapter=capitulo, pk__in=submitted_revision_ids
        ).order_by("-revision_no").first()

        ultima_instantanea = ChapterSnapshot.objects.filter(chapter=capitulo).order_by("-snapshot_no").first()
        siguiente_numero_instantanea = (ultima_instantanea.snapshot_no + 1) if ultima_instantanea else 1

        markdown_consolidado = "\n\n".join(partes_contenido)
        informe_calidad = construir_informe_calidad(
            project_title=proyecto.title or proyecto.name or "",
            content_md=markdown_consolidado,
            revision=document_revision,
        )
        if informe_calidad["blocking"]:
            raise ErrorDominio(
                "PREREQUISITE_LOCKED",
                "Corrige los bloqueos de calidad antes de enviar: "
                + "; ".join(item["message"] for item in informe_calidad["findings"]
                            if item["severity"] == "BLOCK")[:700],
            )

        carga_canonica = {
            "chapter_no": chapter_no,
            "content_md": markdown_consolidado,
            "format_version": (3 if document_revision and document_revision.schema_version >= 2
                               else 2 if document_revision else 1),
            "project_title": proyecto.title or proyecto.name or "",
            "sections_manifest": sections_manifest,
            "state_version": perfil.lock_version,
            "workflow_id": recorrido_activo.pk if recorrido_activo else None,
            "workflow_content_sha256": recorrido_activo.content_sha256 if recorrido_activo else "",
            "workflow_version_no": version_recorrido_no,
            "document_artifacts_manifest": document_artifacts_manifest,
            "quality_report": informe_calidad,
        }
        if document_revision:
            carga_canonica["document_revision_id"] = str(document_revision.id)
            carga_canonica["document_revision_sha256"] = document_revision.content_sha256
            carga_canonica["citation_manifest_sha256"] = document_revision.citation_manifest_sha256
        bytes_carga = json.dumps(carga_canonica, sort_keys=True, ensure_ascii=False).encode("utf-8")
        hash_carga_sha256 = hashlib.sha256(bytes_carga).hexdigest()

        instantanea = ChapterSnapshot.objects.create(
            chapter=capitulo,
            document_revision=document_revision,
            snapshot_no=siguiente_numero_instantanea,
            format_version=carga_canonica["format_version"],
            project_title=proyecto.title or proyecto.name or "",
            state_version=perfil.lock_version,
            workflow=recorrido_activo,
            workflow_version_no=version_recorrido_no,
            content_md=markdown_consolidado,
            sections_manifest=sections_manifest,
            document_artifacts_manifest=document_artifacts_manifest,
            quality_report=informe_calidad,
            payload_sha256=hash_carga_sha256,
            created_by=actor,
        )

        capitulo.submitted_snapshot = instantanea
        capitulo.enviar()
        capitulo.save(update_fields=["status", "submitted_snapshot", "updated_at"])
        ReviewEvent.objects.create(
            chapter=capitulo,
            revision=last_revision,
            snapshot=instantanea,
            actor=actor,
            action=ReviewEvent.Action.SUBMIT,
        )

    return {
        **obtener_capitulo(actor, project_id, chapter_no),
        "snapshot": _resumen_instantanea(instantanea),
    }
