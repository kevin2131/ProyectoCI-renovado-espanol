"""Rutas de support; registradas en el router compartido."""

import mimetypes
from uuid import UUID
from django.http import FileResponse
from thesis.servicios.invitaciones_apoyo import (
    aceptar_apoyo_invitacion,
    crear_apoyo_invitacion,
    obtener_apoyo_invitacion_contexto,
    obtener_apoyo_fuente_archivo,
    listar_contribuciones_apoyo,
    listar_todas_contribuciones_proyecto,
    listar_apoyo_invitaciones,
    revocar_apoyo_invitacion,
    enviar_contribucion_apoyo,
)
from .esquemas import AceptarInvitacionApoyoEntrada, CrearInvitacionApoyoEntrada, ContribucionApoyoEntrada
from .enrutadores import router


@router.post("/{project_id}/support-invitations", operation_id="thesis_api_projects_create_project_support_invitation")
def ruta_crear_proyecto_apoyo_invitacion(request, project_id: UUID, payload: CrearInvitacionApoyoEntrada):
    return crear_apoyo_invitacion(
        request.user, project_id, payload.invited_email, payload.task_id,
        payload.task_instructions, payload.source_ids, payload.ttl_hours,
    )


@router.get("/{project_id}/support-invitations", operation_id="thesis_api_projects_get_project_support_invitations")
def ruta_listar_invitaciones_apoyo_proyecto(request, project_id: UUID):
    return {"items": listar_apoyo_invitaciones(request.user, project_id)}


@router.post("/{project_id}/support-invitations/{invitation_id}/revoke", operation_id="thesis_api_projects_revoke_project_support_invitation")
def ruta_revocar_invitacion_apoyo_proyecto(request, project_id: UUID, invitation_id: UUID):
    return revocar_apoyo_invitacion(request.user, project_id, invitation_id)


@router.get("/{project_id}/support-invitations/{invitation_id}/contributions", operation_id="thesis_api_projects_get_project_support_contributions")
def ruta_listar_contribuciones_apoyo_proyecto(request, project_id: UUID, invitation_id: UUID):
    return {"items": listar_contribuciones_apoyo(request.user, project_id, invitation_id)}


@router.get("/{project_id}/support-contributions", operation_id="thesis_api_projects_list_all_support_contributions")
def ruta_listar_todas_contribuciones_proyecto(request, project_id: UUID):
    return {"items": listar_todas_contribuciones_proyecto(request.user, project_id)}


@router.post("/support-invitations/{invitation_id}/accept", operation_id="thesis_api_projects_accept_project_support_invitation")
def ruta_aceptar_invitacion_apoyo_proyecto(request, invitation_id: UUID, payload: AceptarInvitacionApoyoEntrada):
    return aceptar_apoyo_invitacion(request.user, invitation_id, payload.invite_token)


@router.get("/support-invitations/{invitation_id}/workspace", operation_id="thesis_api_projects_get_support_workspace")
def ruta_obtener_espacio_apoyo(request, invitation_id: UUID):
    return obtener_apoyo_invitacion_contexto(request.user, invitation_id)


@router.get("/support-invitations/{invitation_id}/sources/{source_id}/file", operation_id="thesis_api_projects_download_support_source")
def ruta_descargar_apoyo_fuente(request, invitation_id: UUID, source_id: UUID):
    archivo, nombre_archivo = obtener_apoyo_fuente_archivo(request.user, invitation_id, source_id)
    tipo_contenido = mimetypes.guess_type(nombre_archivo)[0] or "application/octet-stream"
    return FileResponse(archivo, as_attachment=True, filename=nombre_archivo, content_type=tipo_contenido)


@router.post("/support-invitations/{invitation_id}/contributions", operation_id="thesis_api_projects_submit_project_support_contribution")
def ruta_enviar_contribucion_apoyo_proyecto(request, invitation_id: UUID, payload: ContribucionApoyoEntrada):
    return enviar_contribucion_apoyo(
        request.user, invitation_id, payload.response_text,
        payload.source_excerpt_ids, payload.idempotency_key,
    )
