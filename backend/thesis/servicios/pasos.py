"""Guardado de pasos y revisiones académicas del MVP."""

import hashlib
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from pydantic import ValidationError

from thesis.models import (
    Chapter,
    ChapterRevision,
    EvidenceLink,
    ResearchProfile,
    StepProgress,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.serializacion_capitulo import _revision_datos
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.contratos_pasos import CONTRACTS
from thesis.servicios.materializadores_pasos import ejecutar_materializador_paso


from thesis.servicios.consultas_capitulo import CHAPTER_STEPS, obtener_capitulo, listar_capitulo_instantaneas, obtener_capitulo_instantanea
from thesis.servicios.envio_capitulo import enviar_capitulo
from thesis.servicios.plantilla_recorrido import resolver_campo_requerido_dependencia












def guardar_paso(actor, project_id, step_code: str, content_md: str, output_data: dict,
              expected_version: int, idempotency_key: str) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if step_code not in CONTRACTS:
        raise ErrorDominio("VALIDATION_ERROR", f"Paso {step_code} no disponible en el catálogo de pasos")
    numero_capitulo = next((ch for ch, steps in CHAPTER_STEPS.items() if step_code in steps), None)
    if numero_capitulo is None:
        raise ErrorDominio("VALIDATION_ERROR", f"Capítulo no encontrado para {step_code}")
    try:
        clave = UUID(str(idempotency_key))
    except (ValueError, TypeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc
    content_md = content_md.strip()
    if not content_md or len(content_md) > 200000:
        raise ErrorDominio("VALIDATION_ERROR", "El contenido de la revisión debe tener entre 1 y 200000 caracteres")
    if step_code == "P04" and len(str(output_data.get("titulo_oficial", "")).split()) > 20:
        raise ErrorDominio("RULE_WORD_COUNT_EXCEEDED", "El título supera el máximo de 20 palabras")
    if step_code == "P06":
        question = str(output_data.get("pregunta_general", "")).strip()
        if not question.startswith("¿") or not question.endswith("?"):
            raise ErrorDominio("RULE_QUESTION_FORMAT", "La pregunta general requiere signos ¿?")
    try:
        validated = CONTRACTS[step_code].model_validate(output_data).model_dump()
    except ValidationError as exc:
        raise ErrorDominio("VALIDATION_SCHEMA_ERROR", str(exc)[:1000]) from exc
    with transaction.atomic():
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        capitulo, _ = Chapter.objects.get_or_create(project=proyecto, number=numero_capitulo)
        capitulo = Chapter.objects.select_for_update().get(pk=capitulo.pk)
        existente = ChapterRevision.objects.filter(chapter=capitulo, idempotency_key=clave).first()
        if existente:
            if (
                existente.step_code != step_code
                or existente.content_md != content_md
                or existente.workflow_id != perfil.active_workflow_id
                or existente.workflow_version_no != (
                    perfil.active_workflow.version_no if perfil.active_workflow_id else None
                )
            ):
                raise ErrorDominio("VERSION_CONFLICT", "La clave de idempotencia ya corresponde a otra revisión")
            return {**_revision_datos(existente), "state_version": perfil.lock_version, "idempotent": True}
        if perfil.lock_version != expected_version:
            raise ErrorDominio("VERSION_CONFLICT", "El perfil cambió; consulta la versión actual")
        if capitulo.status not in (Chapter.Status.DRAFT, Chapter.Status.CHANGES_REQUESTED):
            raise ErrorDominio("VERSION_CONFLICT", "El capítulo debe volver a borrador antes de editarse")

        recorrido_activo = None
        texto_prompt_usado = ""
        version_prompt_usada = None
        instantanea_contexto = {
            "approach": perfil.approach,
            "ods_code": perfil.ods_code,
            "unit_of_analysis": perfil.unit_of_analysis,
            "place": perfil.place,
            "period_text": perfil.period_text,
        }

        if perfil.workflow_mode == ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH:
            recorrido_activo = perfil.active_workflow
            if not recorrido_activo:
                raise ErrorDominio("CONFIG_ERROR", "No hay un recorrido activo publicado para el proyecto")
            tarea_recorrido = recorrido_activo.tasks.filter(task_id=step_code).first()
            if not tarea_recorrido:
                raise ErrorDominio("NOT_FOUND", f"La tarea {step_code} no existe en el recorrido publicado")
            if not tarea_recorrido.is_active:
                raise ErrorDominio("PREREQUISITE_LOCKED", f"La tarea {step_code} no está activa en el recorrido publicado")

            faltantes = []
            for dependencia in tarea_recorrido.prerequisite_dependencies.filter(is_blocking=True).select_related("target_task"):
                destino = dependencia.target_task
                id_destino = destino.task_id
                if destino.is_active:
                    if destino.legacy_step_code:
                        progreso = StepProgress.objects.filter(
                            project=proyecto, step_code=destino.legacy_step_code,
                            workflow=recorrido_activo, workflow_version_no=recorrido_activo.version_no,
                            status=StepProgress.Status.COMPLETED,
                        ).first()
                        salida_destino = progreso.output_json if progreso else None
                    else:
                        ejecucion_anterior = destino.executions.filter(workflow=recorrido_activo).order_by("-revision_no").first()
                        salida_destino = ejecucion_anterior.output_json if ejecucion_anterior else None
                    if salida_destino is None:
                        motivo = f" ({dependencia.reason})" if dependencia.reason else ""
                        faltantes.append(f"{id_destino}{motivo}")
                    elif dependencia.required_field:
                        valor = resolver_campo_requerido_dependencia(
                            id_destino, dependencia.required_field, salida_destino
                        )
                        if valor in (None, "", [], {}):
                            faltantes.append(f"{id_destino}.{dependencia.required_field}")
            if faltantes:
                raise ErrorDominio(
                    "PREREQUISITE_LOCKED",
                    f"Dependencias no satisfechas para {step_code}: completa {', '.join(faltantes)} antes de continuar"
                )

            objeto_prompt = getattr(tarea_recorrido, "prompt", None)
            texto_prompt_usado = objeto_prompt.prompt_text if objeto_prompt else ""
            version_prompt_usada = objeto_prompt.prompt_version if objeto_prompt else None
            instantanea_contexto = {
                "approach": perfil.approach,
                "ods_code": perfil.ods_code,
                "unit_of_analysis": perfil.unit_of_analysis,
                "place": perfil.place,
                "period_text": perfil.period_text,
            }
        else:
            sequence = [paso for steps in CHAPTER_STEPS.values() for paso in steps]
            if step_code != "P01":
                anterior = sequence[sequence.index(step_code) - 1]
                if not StepProgress.objects.filter(project=proyecto, step_code=anterior, status=StepProgress.Status.COMPLETED).exists():
                    raise ErrorDominio("PREREQUISITE_LOCKED", f"Completa {anterior} antes de {step_code}")

        ejecutar_materializador_paso(proyecto, perfil, step_code, validated)
        if capitulo.status == Chapter.Status.CHANGES_REQUESTED:
            capitulo.reanudar_edicion()
            capitulo.save(update_fields=["status", "updated_at"])
        revision_anterior = capitulo.revisions.order_by("-revision_no").first()
        revision = ChapterRevision.objects.create(
            chapter=capitulo,
            revision_no=(revision_anterior.revision_no + 1 if revision_anterior else 1),
            step_code=step_code,
            idempotency_key=clave,
            content_md=content_md,
            content_sha256=hashlib.sha256(content_md.encode("utf-8")).hexdigest(),
            created_by=actor,
            workflow=recorrido_activo,
            workflow_version_no=(recorrido_activo.version_no if recorrido_activo else None),
            prompt_text_used=texto_prompt_usado,
            prompt_version_used=version_prompt_usada,
            context_snapshot=instantanea_contexto,
        )
        StepProgress.objects.update_or_create(
            project=proyecto,
            step_code=step_code,
            defaults={
                "status": StepProgress.Status.COMPLETED,
                "output_json": validated,
                "completed_at": timezone.now(),
                "task_id": step_code,
                "workflow": recorrido_activo,
                "workflow_version_no": (recorrido_activo.version_no if recorrido_activo else None),
            },
        )
        perfil.lock_version += 1
        perfil.save(update_fields=[
            "lock_version", "problem_statement", "ods_code",
            "unit_of_analysis", "place", "period_text", "approach", "updated_at",
        ])
        return {**_revision_datos(revision), "state_version": perfil.lock_version, "idempotent": False}






