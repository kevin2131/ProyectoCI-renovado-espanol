"""Consultas autorizadas de capítulos e instantáneas."""
from uuid import UUID
from thesis.models import Chapter, ChapterSnapshot, ResearchProfile, StepProgress, WorkflowTaskExecution
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.serializacion_capitulo import _revision_datos, _resumen_instantanea, _detalle_instantanea
from thesis.servicios.errores import ErrorDominio
from thesis.catalogo_pasos import CATALOGO_PASOS

CHAPTER_STEPS = {
    chapter: [code for code, info in CATALOGO_PASOS.items() if info["capitulo"] == chapter]
    for chapter in sorted({info["capitulo"] for info in CATALOGO_PASOS.values()})
}


def _tareas_pendientes_envio(proyecto, perfil, chapter_no: int) -> list[dict] | None:
    """Refleja el control de tareas del envío, sin afirmar que el capítulo sea enviable."""
    if perfil and perfil.workflow_mode == ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH:
        recorrido = perfil.active_workflow
        if recorrido is None:
            return None
        tareas = list(recorrido.tasks.filter(
            chapter_no=chapter_no, is_active=True, is_optional=False,
        ).order_by("order_index", "task_id"))
        legados = {t.legacy_step_code for t in tareas if t.legacy_step_code}
        completados = set(StepProgress.objects.filter(
            project=proyecto, step_code__in=legados, workflow=recorrido,
            workflow_version_no=recorrido.version_no, status=StepProgress.Status.COMPLETED,
        ).values_list("step_code", flat=True))
        personalizados = [t.task_id for t in tareas if not t.legacy_step_code]
        completados.update(WorkflowTaskExecution.objects.filter(
            workflow=recorrido, task__task_id__in=personalizados,
        ).values_list("task__task_id", flat=True))
        return [{"task_id": t.task_id, "title": t.title} for t in tareas if t.task_id not in completados]

    codigos = CHAPTER_STEPS[chapter_no]
    completados = set(StepProgress.objects.filter(
        project=proyecto, step_code__in=codigos, workflow__isnull=True,
        workflow_version_no__isnull=True, status=StepProgress.Status.COMPLETED,
    ).values_list("step_code", flat=True))
    return [{"task_id": codigo, "title": CATALOGO_PASOS[codigo]["nombre"]}
            for codigo in codigos if codigo not in completados]


def obtener_capitulo(actor, project_id, chapter_no: int) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    if chapter_no not in CHAPTER_STEPS:
        raise ErrorDominio("NOT_FOUND", "Capítulo no disponible en la plataforma")
    capitulo = Chapter.objects.filter(project=proyecto, number=chapter_no).first()
    ultimo = capitulo.revisions.order_by("-revision_no").first() if capitulo else None
    consulta_progreso = StepProgress.objects.filter(project=proyecto, step_code__in=CHAPTER_STEPS[chapter_no])
    perfil = ResearchProfile.objects.filter(project=proyecto).first()
    if perfil and perfil.workflow_mode == ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH:
        if perfil.active_workflow:
            consulta_progreso = consulta_progreso.filter(
                workflow=perfil.active_workflow,
                workflow_version_no=perfil.active_workflow.version_no,
            )
        else:
            consulta_progreso = consulta_progreso.none()
    doc_canonico = getattr(capitulo, "canonical_document", None) if capitulo else None
    rev_canonica = doc_canonico.current_revision if doc_canonico else None
    return {
        "chapter_no": chapter_no,
        "status": capitulo.status if capitulo else Chapter.Status.DRAFT,
        "latest_revision": _revision_datos(ultimo) if ultimo else None,
        "canonical_document": (
            {
                "revision_id": str(rev_canonica.id),
                "revision_no": rev_canonica.revision_no,
                "content_md": rev_canonica.content_md,
                "content_sha256": rev_canonica.content_sha256,
                "created_at": rev_canonica.created_at.isoformat(),
            }
            if rev_canonica
            else None
        ),
        "approved_revision_id": capitulo.approved_revision_id if capitulo else None,
        "approved_snapshot_id": str(capitulo.approved_snapshot_id) if (capitulo and capitulo.approved_snapshot_id) else None,
        "submitted_snapshot_id": str(capitulo.submitted_snapshot_id) if (capitulo and capitulo.submitted_snapshot_id) else None,
        "steps": list(consulta_progreso.order_by("step_code").values("step_code", "status", "output_json")),
        "pending_submission_tasks": _tareas_pendientes_envio(proyecto, perfil, chapter_no),
    }

def listar_capitulo_instantaneas(actor, project_id, chapter_no: int) -> list[dict]:
    """Lista metadatos de las instantáneas históricas y vigentes de un capítulo."""
    proyecto = requerir_proyecto(actor, project_id)
    if chapter_no not in CHAPTER_STEPS:
        raise ErrorDominio("NOT_FOUND", "Capítulo no disponible en la plataforma")
    capitulo = Chapter.objects.filter(project=proyecto, number=chapter_no).first()
    if not capitulo:
        return []
    return [_resumen_instantanea(s) for s in capitulo.snapshots.select_related("document_revision").order_by("-snapshot_no")]

def obtener_capitulo_instantanea(actor, project_id, chapter_no: int, snapshot_id: UUID) -> dict:
    """Devuelve el detalle completo de una instantánea con su manifest y texto."""
    proyecto = requerir_proyecto(actor, project_id)
    if chapter_no not in CHAPTER_STEPS:
        raise ErrorDominio("NOT_FOUND", "Capítulo no disponible en la plataforma")
    instantanea = ChapterSnapshot.objects.filter(
        chapter__project=proyecto,
        chapter__number=chapter_no,
        pk=snapshot_id,
    ).select_related("chapter", "document_revision").first()
    if not instantanea:
        raise ErrorDominio("NOT_FOUND", "Instantánea de capítulo no encontrada")
    return _detalle_instantanea(instantanea)
