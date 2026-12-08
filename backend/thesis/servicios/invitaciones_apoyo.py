"""Invitaciones de apoyo por tarea y recurso, sin membresía global del proyecto."""

import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from thesis.models import (
    ProjectParticipant, ProjectSupportInvitation, ResearchProfile, DocumentoFuente,
    ExtractoFuente, SupportContribution, SupportInvitationSource, WorkflowTask,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.almacenamiento_archivos import abrir_archivo, hash_archivo


MAX_FUENTES_POR_INVITACION = 25
MAX_CONTRIBUTION_EXCERPTS = 30
MAX_INVITATION_TTL_HOURS = 24 * 30
HORAS_VIGENCIA_PREDETERMINADAS_INVITACION = 24 * 7


def _calcular_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _puede_gestionar_apoyo(actor: Any, project_id: UUID):
    proyecto = requerir_proyecto(actor, project_id)
    permitido = ProjectParticipant.objects.filter(
        project=proyecto, user=actor, active=True,
        role__in=[ProjectParticipant.Role.OWNER, ProjectParticipant.Role.ADVISOR],
    ).exists()
    if not permitido:
        raise ErrorDominio("NOT_FOUND", "Proyecto no encontrado")
    return proyecto


def _efectivo_estado(invitation: ProjectSupportInvitation) -> str:
    if (invitation.status in {
            ProjectSupportInvitation.Status.PENDING,
            ProjectSupportInvitation.Status.ACCEPTED,
        } and invitation.expires_at <= timezone.now()):
        return ProjectSupportInvitation.Status.EXPIRED
    return invitation.status


def _presentar_invitacion(invitation: ProjectSupportInvitation, *, token: str | None = None) -> dict:
    datos = {
        "invitation_id": str(invitation.id),
        "project_id": str(invitation.project_id),
        "workflow_version_no": invitation.workflow.version_no,
        "task_id": invitation.task.task_id,
        "task_title": invitation.task.title,
        "invited_email": invitation.invited_email,
        "invited_by_id": invitation.invited_by_id,
        "accepted_by_id": invitation.accepted_by_id,
        "task_instructions": invitation.task_instructions,
        "status": _efectivo_estado(invitation),
        "resource_count": invitation.resource_grants.count(),
        "expires_at": invitation.expires_at.isoformat(),
        "accepted_at": invitation.accepted_at.isoformat() if invitation.accepted_at else None,
        "revoked_at": invitation.revoked_at.isoformat() if invitation.revoked_at else None,
        "created_at": invitation.created_at.isoformat(),
    }
    if token is not None:
        # El token plano solo se devuelve una vez al crear; nunca se persiste ni se serializa después.
        datos["invite_token_once"] = token
    return datos


def crear_apoyo_invitacion(
    actor: Any,
    project_id: UUID,
    invited_email: str,
    task_id: str,
    task_instructions: str,
    source_ids: list[UUID],
    ttl_hours: int = HORAS_VIGENCIA_PREDETERMINADAS_INVITACION,
) -> dict:
    proyecto = _puede_gestionar_apoyo(actor, project_id)
    invited_email = invited_email.strip().lower()
    try:
        validate_email(invited_email)
    except ValidationError as exc:
        raise ErrorDominio("VALIDATION_ERROR", "invited_email no es una dirección válida") from exc
    if invited_email == actor.email.strip().lower():
        raise ErrorDominio("VALIDATION_ERROR", "No puedes invitar tu propia cuenta")
    if ProjectParticipant.objects.filter(project=proyecto, user__email=invited_email, active=True).exists():
        raise ErrorDominio("VERSION_CONFLICT", "La cuenta ya participa en este proyecto con acceso propio")
    if not get_user_model().objects.filter(email=invited_email, is_active=True).exists():
        raise ErrorDominio("NOT_FOUND", "No se encontró una cuenta activa para el correo invitado")
    if not isinstance(task_instructions, str) or not task_instructions.strip() or len(task_instructions.strip()) > 5000:
        raise ErrorDominio("VALIDATION_ERROR", "task_instructions debe tener entre 1 y 5000 caracteres")
    if not isinstance(source_ids, list) or len(source_ids) > MAX_FUENTES_POR_INVITACION or len(set(source_ids)) != len(source_ids):
        raise ErrorDominio("VALIDATION_ERROR", f"source_ids debe contener hasta {MAX_FUENTES_POR_INVITACION} IDs distintos")
    if not isinstance(ttl_hours, int) or not 1 <= ttl_hours <= MAX_INVITATION_TTL_HOURS:
        raise ErrorDominio("VALIDATION_ERROR", f"ttl_hours debe estar entre 1 y {MAX_INVITATION_TTL_HOURS}")

    perfil = ResearchProfile.objects.filter(project=proyecto).first()
    recorrido = perfil.active_workflow if perfil else None
    if recorrido is None:
        recorrido = proyecto.workflows.filter(status="PUBLISHED").order_by("-version_no").first()
    if recorrido is None:
        raise ErrorDominio("NOT_FOUND", "No existe un recorrido publicado para este proyecto")
    tarea = WorkflowTask.objects.filter(workflow=recorrido, task_id=task_id, is_active=True).first()
    if tarea is None:
        raise ErrorDominio("NOT_FOUND", "Tarea activa no encontrada en el recorrido publicado")

    fuentes = list(DocumentoFuente.objects.filter(project=proyecto, pk__in=source_ids).order_by("pk"))
    if len(fuentes) != len(source_ids):
        raise ErrorDominio("NOT_FOUND", "Una o más fuentes no pertenecen al proyecto")
    token = secrets.token_urlsafe(32)
    with transaction.atomic():
        duplicado = ProjectSupportInvitation.objects.select_for_update().filter(
            project=proyecto, task=tarea, invited_email=invited_email,
            status__in=[ProjectSupportInvitation.Status.PENDING, ProjectSupportInvitation.Status.ACCEPTED],
            expires_at__gt=timezone.now(),
        ).first()
        if duplicado and _efectivo_estado(duplicado) != ProjectSupportInvitation.Status.EXPIRED:
            raise ErrorDominio("VERSION_CONFLICT", "Ya existe una invitación vigente para este correo y tarea")
        invitation = ProjectSupportInvitation.objects.create(
            project=proyecto,
            workflow=recorrido,
            task=tarea,
            invited_by=actor,
            invited_email=invited_email,
            task_instructions=task_instructions.strip(),
            token_sha256=_calcular_hash(token),
            status=ProjectSupportInvitation.Status.PENDING,
            expires_at=timezone.now() + timedelta(hours=ttl_hours),
        )
        SupportInvitationSource.objects.bulk_create([
            SupportInvitationSource(invitation=invitation, source=fuente) for fuente in fuentes
        ])
    return _presentar_invitacion(invitation, token=token)


def listar_apoyo_invitaciones(actor: Any, project_id: UUID) -> list[dict]:
    proyecto = _puede_gestionar_apoyo(actor, project_id)
    return [
        _presentar_invitacion(elemento)
        for elemento in ProjectSupportInvitation.objects.filter(project=proyecto).select_related("workflow", "task")[:100]
    ]


def aceptar_apoyo_invitacion(actor: Any, invitation_id: UUID, invite_token: str) -> dict:
    if not actor.is_authenticated or not actor.is_active:
        raise ErrorDominio("NOT_FOUND", "Invitación no encontrada")
    if not isinstance(invite_token, str) or not 20 <= len(invite_token) <= 200:
        raise ErrorDominio("NOT_FOUND", "Invitación no encontrada")
    hash_token = _calcular_hash(invite_token)
    with transaction.atomic():
        invitation = ProjectSupportInvitation.objects.select_for_update().select_related(
            "workflow", "task",
        ).filter(pk=invitation_id).first()
        if invitation is None or not hmac.compare_digest(invitation.token_sha256, hash_token):
            raise ErrorDominio("NOT_FOUND", "Invitación no encontrada")
        if invitation.status == ProjectSupportInvitation.Status.ACCEPTED:
            if invitation.expires_at <= timezone.now():
                raise ErrorDominio("INVITATION_EXPIRED", "La invitación expiró")
            if invitation.accepted_by_id == actor.pk and actor.email.strip().lower() == invitation.invited_email:
                return _presentar_invitacion(invitation)
            raise ErrorDominio("NOT_FOUND", "Invitación no encontrada")
        if invitation.status != ProjectSupportInvitation.Status.PENDING:
            raise ErrorDominio("INVITATION_UNAVAILABLE", "La invitación ya no está disponible")
        if invitation.expires_at <= timezone.now():
            invitation.status = ProjectSupportInvitation.Status.EXPIRED
            invitation.save(update_fields=["status"])
            vencido = True
        else:
            vencido = False
        if not vencido and actor.email.strip().lower() != invitation.invited_email:
            raise ErrorDominio("NOT_FOUND", "Invitación no encontrada")
        if vencido:
            resultado = None
        else:
            invitation.status = ProjectSupportInvitation.Status.ACCEPTED
            invitation.accepted_by = actor
            invitation.accepted_at = timezone.now()
            invitation.save(update_fields=["status", "accepted_by", "accepted_at"])
            resultado = _presentar_invitacion(invitation)
    if vencido:
        raise ErrorDominio("INVITATION_EXPIRED", "La invitación expiró")
    return resultado


def revocar_apoyo_invitacion(actor: Any, project_id: UUID, invitation_id: UUID) -> dict:
    proyecto = _puede_gestionar_apoyo(actor, project_id)
    with transaction.atomic():
        invitation = ProjectSupportInvitation.objects.select_for_update().select_related("workflow", "task").filter(
            project=proyecto, pk=invitation_id,
        ).first()
        if invitation is None:
            raise ErrorDominio("NOT_FOUND", "Invitación no encontrada")
        if invitation.status == ProjectSupportInvitation.Status.REVOKED:
            return _presentar_invitacion(invitation)
        if _efectivo_estado(invitation) == ProjectSupportInvitation.Status.EXPIRED:
            if invitation.status == ProjectSupportInvitation.Status.PENDING:
                invitation.status = ProjectSupportInvitation.Status.EXPIRED
                invitation.save(update_fields=["status"])
            raise_expired = True
        else:
            raise_expired = False
            invitation.status = ProjectSupportInvitation.Status.REVOKED
            invitation.revoked_by = actor
            invitation.revoked_at = timezone.now()
            invitation.save(update_fields=["status", "revoked_by", "revoked_at"])
    if raise_expired:
        raise ErrorDominio("INVITATION_EXPIRED", "La invitación ya expiró")
    return _presentar_invitacion(invitation)


def _invitacion_aceptada_activa(
    actor: Any, invitation_id: UUID, *, lock: bool = False,
) -> ProjectSupportInvitation:
    consulta = ProjectSupportInvitation.objects.select_related("project", "workflow", "task")
    if lock:
        consulta = consulta.select_for_update()
    invitation = consulta.filter(
        pk=invitation_id, status=ProjectSupportInvitation.Status.ACCEPTED, accepted_by=actor,
    ).first()
    if invitation is None or not actor.is_active or invitation.expires_at <= timezone.now():
        raise ErrorDominio("NOT_FOUND", "Invitación aceptada no encontrada")
    if invitation.project.status != invitation.project.Status.ACTIVE:
        raise ErrorDominio("NOT_FOUND", "Invitación aceptada no encontrada")
    return invitation


def obtener_apoyo_invitacion_contexto(actor: Any, invitation_id: UUID) -> dict:
    invitation = _invitacion_aceptada_activa(actor, invitation_id)
    grants = list(
        SupportInvitationSource.objects.filter(invitation=invitation)
        .select_related("source").order_by("source__title", "source_id")
    )
    resources = []
    for grant in grants:
        fuente = grant.source
        espacios_extracto_restantes = max(0, 200 - sum(len(elemento["excerpts"]) for elemento in resources))
        excerpts = list(fuente.excerpts.order_by("page_no", "chunk_no")[:min(50, espacios_extracto_restantes)])
        resources.append({
            "source_id": str(fuente.id),
            "title": fuente.title,
            "record_provider": fuente.record_provider,
            "publication_year": fuente.publication_year,
            "doi": fuente.doi,
            "verification_status": fuente.verification_status,
            "sha256": fuente.sha256,
            "page_count": fuente.page_count,
            "download_available": bool(fuente.storage_key),
            "excerpts": [{
                "excerpt_id": str(extracto.id),
                "physical_page": extracto.page_no,
                "text": extracto.text,
                "text_sha256": extracto.text_sha256,
            } for extracto in excerpts],
            "excerpts_truncated": fuente.excerpts.count() > len(excerpts),
        })
    return {
        "invitation_id": str(invitation.id),
        "project_id": str(invitation.project_id),
        "task_id": invitation.task.task_id,
        "task_title": invitation.task.title,
        "task_description": invitation.task.description,
        "task_instructions": invitation.task_instructions,
        "workflow_version_no": invitation.workflow.version_no,
        "expires_at": invitation.expires_at.isoformat(),
        "resources": resources,
    }


def obtener_apoyo_fuente_archivo(actor: Any, invitation_id: UUID, source_id: UUID):
    invitation = _invitacion_aceptada_activa(actor, invitation_id)
    grant = SupportInvitationSource.objects.select_related("source").filter(
        invitation=invitation, source_id=source_id,
    ).first()
    if grant is None or not grant.source.storage_key:
        raise ErrorDominio("NOT_FOUND", "Archivo no disponible en los recursos compartidos")
    fuente = grant.source
    try:
        hash_guardado, _ = hash_archivo(fuente.storage_key)
    except (OSError, ValueError) as exc:
        raise ErrorDominio("PDF_UNREADABLE", "El archivo no está disponible o su integridad cambió") from exc
    if hash_guardado != fuente.sha256:
        raise ErrorDominio("PDF_UNREADABLE", "El archivo no está disponible o su integridad cambió")
    nombre_original = (fuente.original_filename or "").replace("\\", "/")
    nombre_archivo = Path(nombre_original).name if nombre_original else f"fuente-{fuente.id}.pdf"
    return abrir_archivo(fuente.storage_key), nombre_archivo


def enviar_contribucion_apoyo(
    actor: Any, invitation_id: UUID, response_text: str,
    source_excerpt_ids: list[int], idempotency_key: UUID,
) -> dict:
    response_text = response_text.strip() if isinstance(response_text, str) else ""
    if not response_text or len(response_text) > 10000:
        raise ErrorDominio("VALIDATION_ERROR", "response_text debe tener entre 1 y 10000 caracteres")
    if (not isinstance(source_excerpt_ids, list)
            or len(source_excerpt_ids) > MAX_CONTRIBUTION_EXCERPTS
            or len(set(source_excerpt_ids)) != len(source_excerpt_ids)):
        raise ErrorDominio("VALIDATION_ERROR", f"source_excerpt_ids debe contener hasta {MAX_CONTRIBUTION_EXCERPTS} IDs distintos")
    ids_extracto = [str(valor) for valor in source_excerpt_ids]
    hash_carga = _calcular_hash(json.dumps({
        "response_text": response_text, "source_excerpt_ids": ids_extracto,
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    with transaction.atomic():
        invitation = _invitacion_aceptada_activa(actor, invitation_id, lock=True)
        allowed_ids = set(SupportInvitationSource.objects.filter(
            invitation=invitation,
        ).values_list("source_id", flat=True))
        excerpts = list(ExtractoFuente.objects.filter(
            pk__in=source_excerpt_ids, source_id__in=allowed_ids,
        ))
        if len(excerpts) != len(source_excerpt_ids):
            raise ErrorDominio("NOT_FOUND", "Uno o más extractos no pertenecen a recursos compartidos")
        existente = SupportContribution.objects.filter(
            invitation=invitation, idempotency_key=idempotency_key,
        ).first()
        if existente:
            if existente.response_sha256 != hash_carga:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La clave ya fue usada para otro aporte")
            return _presentar_contribucion(existente)
        contribution = SupportContribution.objects.create(
            invitation=invitation, author=actor, idempotency_key=idempotency_key,
            response_text=response_text, source_excerpt_ids=ids_extracto,
            response_sha256=hash_carga,
        )
    return _presentar_contribucion(contribution)


def _presentar_contribucion(item: SupportContribution) -> dict:
    return {
        "contribution_id": str(item.id),
        "invitation_id": str(item.invitation_id),
        "author_id": item.author_id,
        "response_text": item.response_text,
        "source_excerpt_ids": item.source_excerpt_ids,
        "response_sha256": item.response_sha256,
        "created_at": item.created_at.isoformat(),
    }


def listar_contribuciones_apoyo(actor: Any, project_id: UUID, invitation_id: UUID) -> list[dict]:
    proyecto = _puede_gestionar_apoyo(actor, project_id)
    invitation = ProjectSupportInvitation.objects.filter(project=proyecto, pk=invitation_id).first()
    if invitation is None:
        raise ErrorDominio("NOT_FOUND", "Invitación no encontrada")
    return [
        _presentar_contribucion(elemento)
        for elemento in SupportContribution.objects.filter(invitation=invitation).select_related("author")
    ]


def listar_todas_contribuciones_proyecto(actor: Any, project_id: UUID) -> list[dict]:
    """Lista todas las contribuciones de ayudantes externos del proyecto para el Tesista/Asesor."""
    proyecto = _puede_gestionar_apoyo(actor, project_id)
    contribuciones = list(
        SupportContribution.objects.filter(invitation__project=proyecto)
        .select_related("author", "invitation", "invitation__task")
        .order_by("-created_at")
    )
    excerpt_ids = {
        eid
        for item in contribuciones
        for eid in (item.source_excerpt_ids or [])
        if isinstance(eid, int)
    }
    extractos_por_id: dict[int, dict[str, Any]] = {}
    if excerpt_ids:
        for ex in ExtractoFuente.objects.filter(id__in=excerpt_ids).select_related("source"):
            extractos_por_id[ex.id] = {
                "excerpt_id": ex.id,
                "source_id": str(ex.source_id),
                "source_title": ex.source.title or ex.source.original_filename or "Fuente",
                "page_no": ex.page_no,
                "text": ex.text[:400],
            }

    resultado: list[dict] = []
    for item in contribuciones:
        base = _presentar_contribucion(item)
        author = item.author
        base["author_name"] = (
            getattr(author, "display_name", "") or getattr(author, "email", "") or "Ayudante externo"
        )
        base["invited_email"] = item.invitation.invited_email
        base["task_id"] = item.invitation.task.task_id
        base["task_title"] = item.invitation.task.title
        base["source_excerpts"] = [
            extractos_por_id[eid]
            for eid in (item.source_excerpt_ids or [])
            if eid in extractos_por_id
        ]
        resultado.append(base)
    return resultado
