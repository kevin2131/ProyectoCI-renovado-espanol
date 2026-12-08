"""Observaciones y decisiones del asesor sobre revisiones concretas."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from thesis.models import (
    AdvisorChapterNote, Chapter, ChapterSnapshot, ProjectParticipant, ReviewComment, ReviewEvent,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.pasos import CHAPTER_STEPS, obtener_capitulo


def _asesor(actor, project_id):
    proyecto = requerir_proyecto(actor, project_id)
    if not ProjectParticipant.objects.filter(project=proyecto, user=actor, active=True,
                                             role=ProjectParticipant.Role.ADVISOR).exists():
        raise ErrorDominio("NOT_FOUND", "Proyecto no encontrado")
    return proyecto


def asignar_asesor(actor, project_id, email: str) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    email = email.strip().lower()
    advisor = get_user_model().objects.filter(email=email, is_active=True).first()
    if advisor is None or advisor == actor:
        raise ErrorDominio("NOT_FOUND", "Asesor activo no encontrado")
    with transaction.atomic():
        existente = ProjectParticipant.objects.select_for_update().filter(
            project=proyecto, role=ProjectParticipant.Role.ADVISOR, active=True,
        ).first()
        if existente and existente.user_id != advisor.pk:
            raise ErrorDominio("VERSION_CONFLICT", "El proyecto ya tiene un asesor activo")
        if not existente:
            membresia, creado = ProjectParticipant.objects.get_or_create(project=proyecto, user=advisor, defaults={
                "role": ProjectParticipant.Role.ADVISOR,
            })
            if not creado:
                if membresia.role != ProjectParticipant.Role.ADVISOR:
                    raise ErrorDominio("VERSION_CONFLICT", "La persona ya tiene otro rol en el proyecto")
                membresia.active = True
                membresia.left_at = None
                membresia.save(update_fields=["active", "left_at"])
    return {"project_id": str(proyecto.id), "advisor_id": advisor.pk, "advisor_email": advisor.email}


def _actual_capitulo(project, chapter_no: int):
    if chapter_no not in CHAPTER_STEPS:
        raise ErrorDominio("NOT_FOUND", "Capítulo no disponible en el MVP")
    capitulo = Chapter.objects.select_for_update().filter(project=project, number=chapter_no).first()
    if capitulo is None:
        raise ErrorDominio("NOT_FOUND", "Capítulo no encontrado")
    return capitulo


def _texto_ancla_instantanea(snapshot, block_id, segment_index):
    revision = snapshot.document_revision
    arbol = revision.content_tree if revision else None
    if not isinstance(arbol, dict) or not isinstance(arbol.get("blocks"), list):
        raise ErrorDominio("VALIDATION_ERROR", "El snapshot no contiene un árbol de bloques compatible")
    bloque = next((elemento for elemento in arbol["blocks"]
                  if isinstance(elemento, dict) and str(elemento.get("id")) == str(block_id)), None)
    if bloque is None or type(segment_index) is not int or segment_index < 0:
        raise ErrorDominio("VALIDATION_ERROR", "El bloque seleccionado no pertenece al snapshot")
    tipo = bloque.get("type")
    if tipo in {"heading", "paragraph", "blockquote", "code_block"}:
        texto = bloque.get("text") if segment_index == 0 else None
    elif tipo in {"bullet_list", "ordered_list"}:
        elementos = bloque.get("items")
        texto = elementos[segment_index] if isinstance(elementos, list) and segment_index < len(elementos) else None
    elif tipo in {"data_table", "figure"}:
        texto = bloque.get("caption") if segment_index == 0 else None
    else:
        texto = None
    if not isinstance(texto, str):
        raise ErrorDominio("VALIDATION_ERROR", "El fragmento debe pertenecer a texto de un bloque del snapshot")
    return texto


def agregar_comentario(actor, project_id, chapter_no: int, start_cp: int, end_cp: int,
                selected_text: str, body: str, snapshot_id=None, anchor_block_id=None,
                anchor_segment_index=None, anchor_start_cp=None, anchor_end_cp=None) -> dict:
    proyecto = _asesor(actor, project_id)
    body = body.strip()
    if not body or len(body) > 5000:
        raise ErrorDominio("VALIDATION_ERROR", "La observación debe tener entre 1 y 5000 caracteres")
    with transaction.atomic():
        capitulo = _actual_capitulo(proyecto, chapter_no)
        if capitulo.status != Chapter.Status.READY:
            raise ErrorDominio("VERSION_CONFLICT", "El capítulo no está en revisión")
        instantanea = capitulo.submitted_snapshot
        revision = None
        if instantanea is not None:
            if snapshot_id is None:
                raise ErrorDominio("VALIDATION_ERROR", "snapshot_id es obligatorio para comentar la versión enviada")
            if str(instantanea.id) != str(snapshot_id):
                raise ErrorDominio("VERSION_CONFLICT", "El capítulo cambió; vuelve a cargar el snapshot vigente")
            texto_ancla = instantanea.content_md
        else:
            if snapshot_id is not None:
                raise ErrorDominio("VERSION_CONFLICT", "El capítulo no tiene un snapshot vigente para ese comentario")
            revision = capitulo.revisions.order_by("-revision_no").first()
            texto_ancla = revision.content_md if revision else ""
        if revision is None and instantanea is None:
            raise ErrorDominio("NOT_FOUND", "No hay una versión textual que pueda recibir observaciones")
        if start_cp < 0 or end_cp <= start_cp or texto_ancla[start_cp:end_cp] != selected_text:
            raise ErrorDominio("VALIDATION_ERROR", "El fragmento no coincide con la revisión vigente")
        ancla_bloque = (anchor_block_id, anchor_segment_index, anchor_start_cp, anchor_end_cp)
        if any(valor is not None for valor in ancla_bloque):
            if any(valor is None for valor in ancla_bloque) or instantanea is None:
                raise ErrorDominio("VALIDATION_ERROR", "La referencia por bloque está incompleta")
            if type(anchor_segment_index) is not int or type(anchor_start_cp) is not int or type(anchor_end_cp) is not int:
                raise ErrorDominio("VALIDATION_ERROR", "Los offsets del bloque deben ser enteros")
            texto_bloque = _texto_ancla_instantanea(instantanea, anchor_block_id, anchor_segment_index)
            if anchor_start_cp < 0 or anchor_end_cp <= anchor_start_cp or texto_bloque[anchor_start_cp:anchor_end_cp] != selected_text:
                raise ErrorDominio("VALIDATION_ERROR", "El fragmento no coincide con el bloque y versión seleccionados")
        elif instantanea is not None and instantanea.document_revision_id:
            raise ErrorDominio("VALIDATION_ERROR", "Este capítulo requiere una observación anclada a bloque; actualiza la interfaz")
        comment = ReviewComment.objects.create(
            revision=revision,
            snapshot=instantanea,
            author=actor,
            start_cp=start_cp,
            end_cp=end_cp,
            selected_text=selected_text,
            body=body,
            anchor_block_id=anchor_block_id,
            anchor_segment_index=anchor_segment_index,
            anchor_start_cp=anchor_start_cp,
            anchor_end_cp=anchor_end_cp,
        )
    return _serializar_comentario(comment)


def _serializar_comentario(item: ReviewComment) -> dict:
    instantanea = item.snapshot
    return {
        "comment_id": item.pk,
        "revision_id": item.revision_id,
        "snapshot_id": str(instantanea.id) if instantanea else None,
        "snapshot_no": instantanea.snapshot_no if instantanea else None,
        "snapshot_sha256": instantanea.payload_sha256 if instantanea else None,
        "start_cp": item.start_cp,
        "end_cp": item.end_cp,
        "anchor_block_id": str(item.anchor_block_id) if item.anchor_block_id else None,
        "anchor_segment_index": item.anchor_segment_index,
        "anchor_start_cp": item.anchor_start_cp,
        "anchor_end_cp": item.anchor_end_cp,
        "selected_text": item.selected_text,
        "body": item.body,
        "status": item.status,
        "author_id": item.author_id,
        "author": item.author.email,
        "created_at": item.created_at.isoformat(),
        "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
    }


def listar_comentarios(actor, project_id, chapter_no: int, snapshot_id=None) -> list[dict]:
    proyecto = requerir_proyecto(actor, project_id)
    capitulo = Chapter.objects.filter(project=proyecto, number=chapter_no).first()
    if capitulo is None:
        return []
    comments = ReviewComment.objects.filter(
        Q(revision__chapter=capitulo) | Q(snapshot__chapter=capitulo)
    ).select_related("snapshot", "revision", "author")
    if snapshot_id is not None:
        instantanea = ChapterSnapshot.objects.filter(chapter=capitulo, pk=snapshot_id).first()
        if instantanea is None:
            raise ErrorDominio("NOT_FOUND", "Snapshot no encontrado en este capítulo")
        comments = comments.filter(snapshot=instantanea)
    return [_serializar_comentario(elemento) for elemento in comments.order_by("created_at", "pk")]


def resolver_comentario(actor, project_id, comment_id: int) -> dict:
    proyecto = _asesor(actor, project_id)
    with transaction.atomic():
        elemento = ReviewComment.objects.select_for_update().filter(pk=comment_id).first()
        pertenece_al_proyecto = bool(
            elemento
            and (
                (elemento.revision_id and elemento.revision.chapter.project_id == proyecto.pk)
                or (elemento.snapshot_id and elemento.snapshot.chapter.project_id == proyecto.pk)
            )
        )
        if not pertenece_al_proyecto:
            raise ErrorDominio("NOT_FOUND", "Observación no encontrada")
        if elemento.status == ReviewComment.Status.OPEN:
            elemento.status = ReviewComment.Status.RESOLVED
            elemento.resolved_by = actor
            elemento.resolved_at = timezone.now()
            elemento.save(update_fields=["status", "resolved_by", "resolved_at"])
    return {"comment_id": elemento.pk, "status": elemento.status}


def decidir_capitulo(actor, project_id, chapter_no: int, action: str, reason: str = "") -> dict:
    proyecto = _asesor(actor, project_id)
    with transaction.atomic():
        capitulo = _actual_capitulo(proyecto, chapter_no)
        instantanea = capitulo.submitted_snapshot
        revision = None if instantanea else capitulo.revisions.order_by("-revision_no").first()
        if action == ReviewEvent.Action.REQUEST_CHANGES:
            if capitulo.status != Chapter.Status.READY or (instantanea is None and revision is None):
                raise ErrorDominio("VERSION_CONFLICT", "El capítulo no está en revisión")
            destino = {"snapshot": instantanea} if instantanea else {"revision": revision}
            if not ReviewComment.objects.filter(**destino, status=ReviewComment.Status.OPEN).exists():
                raise ErrorDominio("VALIDATION_ERROR", "Registra al menos una observación abierta")
            capitulo.solicitar_cambios()
        elif action == ReviewEvent.Action.APPROVE:
            if capitulo.status != Chapter.Status.READY or (instantanea is None and revision is None):
                raise ErrorDominio("VERSION_CONFLICT", "El capítulo no está en revisión")
            # La corrección y el reenvío crean una instantánea nueva, pero no
            # resuelven por sí solos observaciones de versiones anteriores.
            abiertas = ReviewComment.objects.filter(
                Q(snapshot__chapter=capitulo) | Q(revision__chapter=capitulo),
                status=ReviewComment.Status.OPEN,
            )
            if abiertas.exists():
                raise ErrorDominio("ADVISOR_UNRESOLVED_COMMENTS", "Resuelve las observaciones abiertas de todas las versiones del capítulo antes de aprobar")
            capitulo.aprobar()
            capitulo.approved_snapshot = instantanea
            capitulo.approved_revision = revision
            capitulo.approved_at = timezone.now()
        elif action == ReviewEvent.Action.REOPEN:
            if capitulo.status != Chapter.Status.APPROVED or not reason.strip():
                raise ErrorDominio("VERSION_CONFLICT", "Reabrir exige un capítulo aprobado y un motivo")
            instantanea = capitulo.approved_snapshot
            revision = None if instantanea else capitulo.approved_revision
            capitulo.reabrir()
            capitulo.approved_revision = None
            capitulo.approved_snapshot = None
            capitulo.approved_at = None
        else:
            raise ErrorDominio("VALIDATION_ERROR", "Decisión inválida")
        capitulo.save(update_fields=[
            "status", "approved_revision", "approved_snapshot", "approved_at", "updated_at",
        ])
        ReviewEvent.objects.create(
            chapter=capitulo,
            revision=revision,
            snapshot=instantanea,
            actor=actor,
            action=action,
            reason=reason.strip(),
        )
    return obtener_capitulo(actor, project_id, chapter_no)


def resumen_proyectos_asesor(actor) -> list[dict]:
    projects = (ProjectParticipant.objects.filter(user=actor, active=True, role=ProjectParticipant.Role.ADVISOR)
                .select_related("project").order_by("project__name"))
    return [{"project_id": str(fila.project_id), "project_name": fila.project.name,
             "chapters": [{"chapter_no": no, "status": Chapter.objects.filter(
                 project=fila.project, number=no).values_list("status", flat=True).first() or Chapter.Status.DRAFT}
                 for no in CHAPTER_STEPS]} for fila in projects]


_RUBRICA_DEFECTO = {
    "rigor": False,
    "citas": False,
    "redaccion": False,
    "sin_placeholders": False,
}


def _normalizar_rubrica(raw: dict | None) -> dict[str, bool]:
    base = dict(_RUBRICA_DEFECTO)
    if isinstance(raw, dict):
        for clave in _RUBRICA_DEFECTO:
            if clave in raw:
                base[clave] = bool(raw[clave])
    return base


def _requerir_asesor_nota(actor, project_id, chapter_no: int):
    proyecto = requerir_proyecto(actor, project_id)
    if not ProjectParticipant.objects.filter(
        project=proyecto,
        user=actor,
        active=True,
        role=ProjectParticipant.Role.ADVISOR,
    ).exists():
        raise ErrorDominio("FORBIDDEN", "Solo el asesor asignado puede consultar o editar notas privadas.")
    if chapter_no not in CHAPTER_STEPS:
        raise ErrorDominio("VALIDATION_ERROR", "Número de capítulo inválido.")
    return proyecto


def obtener_nota_asesor_capitulo(actor, project_id, chapter_no: int) -> dict:
    proyecto = _requerir_asesor_nota(actor, project_id, chapter_no)
    registro = AdvisorChapterNote.objects.filter(
        project=proyecto,
        chapter_no=chapter_no,
        advisor=actor,
    ).first()
    if registro is None:
        return {
            "chapter_no": chapter_no,
            "rubric": dict(_RUBRICA_DEFECTO),
            "private_note": "",
            "updated_at": None,
        }
    return {
        "chapter_no": chapter_no,
        "rubric": _normalizar_rubrica(registro.rubric),
        "private_note": registro.private_note,
        "updated_at": registro.updated_at.isoformat() if registro.updated_at else None,
    }


def guardar_nota_asesor_capitulo(
    actor,
    project_id,
    chapter_no: int,
    rubric: dict,
    private_note: str,
) -> dict:
    proyecto = _requerir_asesor_nota(actor, project_id, chapter_no)
    rubrica_limpia = _normalizar_rubrica(rubric)
    nota_limpia = (private_note or "").strip()
    registro, _ = AdvisorChapterNote.objects.update_or_create(
        project=proyecto,
        chapter_no=chapter_no,
        advisor=actor,
        defaults={
            "rubric": rubrica_limpia,
            "private_note": nota_limpia,
        },
    )
    return {
        "chapter_no": chapter_no,
        "rubric": _normalizar_rubrica(registro.rubric),
        "private_note": registro.private_note,
        "updated_at": registro.updated_at.isoformat() if registro.updated_at else None,
    }
