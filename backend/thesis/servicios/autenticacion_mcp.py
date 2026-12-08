import hashlib
import secrets
from datetime import timedelta

from django.utils import timezone

from thesis.models import McpAccessToken
from thesis.servicios.errores import ErrorDominio


def emitir_token(user, *, lifetime_hours: int = 24, agent_connection=None) -> str:
    if lifetime_hours < 1 or lifetime_hours > 720:
        raise ValueError("lifetime_hours fuera de rango")
    if agent_connection is not None and (agent_connection.user_id != user.pk or not agent_connection.esta_activa):
        raise ValueError("La conexión BYOA no pertenece al usuario o está inactiva")
    original = secrets.token_urlsafe(48)
    McpAccessToken.objects.create(
        user=user,
        agent_connection=agent_connection,
        token_hash=hashlib.sha256(original.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(hours=lifetime_hours),
    )
    return original


def actor_desde_token(raw: str):
    if not raw:
        raise ErrorDominio("UNAUTHENTICATED", "Configura TESISMCP_MCP_TOKEN")
    resumen_hash = hashlib.sha256(raw.encode()).hexdigest()
    token = McpAccessToken.objects.select_related("user", "agent_connection").filter(
        token_hash=resumen_hash,
        revoked_at__isnull=True,
        expires_at__gt=timezone.now(),
        user__is_active=True,
    ).first()
    if token is None:
        raise ErrorDominio("UNAUTHENTICATED", "Token MCP inválido, vencido o revocado")
    actor = token.user
    conexion = token.agent_connection
    if conexion is not None:
        if not conexion.esta_activa or conexion.project.status != "ACTIVE":
            raise ErrorDominio("UNAUTHENTICATED", "La conexión BYOA está revocada, vencida o inactiva")
        conexion.last_seen_at = timezone.now()
        conexion.save(update_fields=["last_seen_at"])
        actor._tesismcp_agent_connection_id = conexion.pk
        actor._tesismcp_agent_project_id = conexion.project_id
    return actor
