"""Registro, autenticación y revocación de conectores BYOA locales."""

import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from ninja.security import HttpBearer

from thesis.models import AgentConnection, AIGenerationJob, ProjectParticipant
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.autenticacion_mcp import emitir_token

CONNECTION_LIFETIME_HOURS = 720


def _huella(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def presentar_conexion(connection: AgentConnection) -> dict:
    return {
        "id": str(connection.pk),
        "project_id": str(connection.project_id),
        "name": connection.name,
        "runtime": connection.runtime,
        "created_at": connection.created_at.isoformat(),
        "expires_at": connection.expires_at.isoformat(),
        "last_seen_at": connection.last_seen_at.isoformat() if connection.last_seen_at else None,
        "revoked_at": connection.revoked_at.isoformat() if connection.revoked_at else None,
        "active": connection.esta_activa,
    }


@transaction.atomic
def crear_agente_conexion(actor, project_id, *, name: str, runtime: str) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    nombre_limpio = name.strip() if isinstance(name, str) else ""
    if not nombre_limpio or len(nombre_limpio) > 100:
        raise ErrorDominio("VALIDATION_ERROR", "name debe tener entre 1 y 100 caracteres")
    supported_runtimes = {valor for valor, _label in AgentConnection.Runtime.choices}
    if runtime not in supported_runtimes:
        raise ErrorDominio("VALIDATION_ERROR", "runtime no soportado")
    token_conector_original = secrets.token_urlsafe(48)
    conexion = AgentConnection.objects.create(
        user=actor,
        project=proyecto,
        name=nombre_limpio,
        runtime=runtime,
        connector_token_hash=_huella(token_conector_original),
        expires_at=timezone.now() + timedelta(hours=CONNECTION_LIFETIME_HOURS),
    )
    token_mcp_original = emitir_token(
        actor,
        lifetime_hours=CONNECTION_LIFETIME_HOURS,
        agent_connection=conexion,
    )
    return {
        **presentar_conexion(conexion),
        "connector_token": token_conector_original,
        "mcp_token": token_mcp_original,
        "credentials_shown_once": True,
    }


def listar_agente_conexiones(actor, project_id) -> list[dict]:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    return [presentar_conexion(c) for c in AgentConnection.objects.filter(user=actor, project=proyecto)]


@transaction.atomic
def revocar_agente_conexion(actor, connection_id) -> dict:
    conexion = AgentConnection.objects.select_for_update().filter(user=actor, pk=connection_id).first()
    if conexion is None:
        raise ErrorDominio("NOT_FOUND", "Conexión BYOA no encontrada")
    if conexion.revoked_at is None:
        conexion.revoked_at = timezone.now()
        conexion.save(update_fields=["revoked_at"])
        conexion.mcp_tokens.filter(revoked_at__isnull=True).update(revoked_at=timezone.now())
        AIGenerationJob.objects.filter(
            agent_connection=conexion,
            status__in=[AIGenerationJob.Status.QUEUED, AIGenerationJob.Status.RUNNING],
        ).update(
            status=AIGenerationJob.Status.CANCELLED,
            finished_at=timezone.now(),
            lease_expires_at=None,
            error_code="CONNECTION_REVOKED",
            error_message="La conexión del agente fue revocada",
        )
    return presentar_conexion(conexion)


class AgentConnectionBearer(HttpBearer):
    def authenticate(self, request, token):
        if not token:
            return None
        conexion = AgentConnection.objects.select_related("user", "project").filter(
            connector_token_hash=_huella(token),
            revoked_at__isnull=True,
            expires_at__gt=timezone.now(),
            user__is_active=True,
            project__status="ACTIVE",
        ).first()
        if conexion is None or not ProjectParticipant.objects.filter(
            project=conexion.project, user=conexion.user,
            role=ProjectParticipant.Role.OWNER, active=True,
        ).exists():
            return None
        AgentConnection.objects.filter(pk=conexion.pk).update(last_seen_at=timezone.now())
        conexion.last_seen_at = timezone.now()
        return conexion


agent_connection_bearer = AgentConnectionBearer()
