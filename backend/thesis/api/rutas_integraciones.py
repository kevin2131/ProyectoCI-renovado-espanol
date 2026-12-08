"""Rutas de integrations; registradas en el router compartido."""

from uuid import UUID

from django.http import JsonResponse

from thesis.servicios.conexiones_agente import (
    agent_connection_bearer, crear_agente_conexion, listar_agente_conexiones, revocar_agente_conexion,
)
from ninja import Schema
from thesis.servicios.mcp_remoto import ejecutar_herramienta_mcp_remota, mcp_token_bearer
from thesis.servicios.trabajos_byoa import (
    agregar_evento_byoa, reclamar_siguiente_trabajo_byoa, completar_byoa_trabajo, fallar_byoa_trabajo, heartbeat_byoa_trabajo,
)
from thesis.servicios.zotero import (
    completar_zotero_oauth,
    conectar_zotero_api_key,
    desconectar_zotero,
    obtener_zotero_conexion_estado,
    iniciar_zotero_oauth,
)
from .esquemas import (
    CompletarAgenteEntrada,
    ConectarZoteroApiKeyEntrada,
    CrearConexionAgenteEntrada,
    EventoAgenteEntrada,
    FallarAgenteEntrada,
)
from .enrutadores import integrations_router


@integrations_router.get("/zotero", operation_id="thesis_api_projects_zotero_status")
def ruta_estado_zotero(request):
    return obtener_zotero_conexion_estado(request.user)


@integrations_router.get("/zotero/connect", operation_id="thesis_api_projects_zotero_connect")
def ruta_conectar_zotero(request):
    return iniciar_zotero_oauth(request.user, request)


@integrations_router.get("/zotero/callback", operation_id="thesis_api_projects_zotero_oauth_callback")
def ruta_retorno_oauth_zotero(request):
    return completar_zotero_oauth(request.user, request)


@integrations_router.post("/zotero/connect-key", operation_id="thesis_api_projects_zotero_connect_key")
def ruta_conectar_zotero_api_key(request, payload: ConectarZoteroApiKeyEntrada):
    return conectar_zotero_api_key(
        request.user,
        api_key=payload.api_key,
        zotero_user_id=payload.zotero_user_id,
    )


@integrations_router.delete("/zotero", operation_id="thesis_api_projects_zotero_disconnect")
def ruta_zotero_desconectar(request):
    return desconectar_zotero(request.user)


@integrations_router.post("/agents", operation_id="thesis_api_create_agent_connection")
def ruta_crear_ruta_conexion_agente(request, payload: CrearConexionAgenteEntrada):
    resultado = crear_agente_conexion(
        request.user, payload.project_id, name=payload.name, runtime=payload.runtime,
    )
    return JsonResponse(resultado, status=201, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})


@integrations_router.get("/agents", operation_id="thesis_api_list_agent_connections")
def ruta_listar_conexiones_agente(request, project_id: UUID):
    return {"items": listar_agente_conexiones(request.user, project_id)}


@integrations_router.delete("/agents/{connection_id}", operation_id="thesis_api_revoke_agent_connection")
def ruta_revocar_ruta_conexion_agente(request, connection_id: UUID):
    return revocar_agente_conexion(request.user, connection_id)


@integrations_router.post("/agents/connector/claim", auth=agent_connection_bearer,
                          operation_id="thesis_api_agent_connector_claim")
def ruta_reclamar_trabajo_conector_agente(request):
    return {"job": reclamar_siguiente_trabajo_byoa(request.auth)}


@integrations_router.post("/agents/connector/jobs/{job_id}/heartbeat", auth=agent_connection_bearer,
                          operation_id="thesis_api_agent_connector_heartbeat")
def ruta_latido_conector_agente(request, job_id: UUID):
    return heartbeat_byoa_trabajo(request.auth, job_id)


@integrations_router.post("/agents/connector/jobs/{job_id}/events", auth=agent_connection_bearer,
                          operation_id="thesis_api_agent_connector_events")
def ruta_evento_conector_agente(request, job_id: UUID, payload: EventoAgenteEntrada):
    return agregar_evento_byoa(request.auth, job_id, event_type=payload.type, payload=payload.payload)


@integrations_router.post("/agents/connector/jobs/{job_id}/complete", auth=agent_connection_bearer,
                          operation_id="thesis_api_agent_connector_complete")
def ruta_completar_trabajo_conector_agente(request, job_id: UUID, payload: CompletarAgenteEntrada):
    return completar_byoa_trabajo(
        request.auth, job_id, output_data=payload.output_data,
        provenance=payload.provenance, usage_data=payload.usage_data,
    )


@integrations_router.post("/agents/connector/jobs/{job_id}/fail", auth=agent_connection_bearer,
                          operation_id="thesis_api_agent_connector_fail")
def ruta_fallar_trabajo_conector_agente(request, job_id: UUID, payload: FallarAgenteEntrada):
    return fallar_byoa_trabajo(
        request.auth, job_id, error_code=payload.error_code, message=payload.message,
    )


class LlamadaMCPEntrada(Schema):
    tool: str
    arguments: dict = {}


@integrations_router.post("/agents/mcp/call", auth=mcp_token_bearer,
                          operation_id="thesis_api_agent_mcp_call")
def ruta_llamar_mcp_remoto(request, payload: LlamadaMCPEntrada):
    return {"result": ejecutar_herramienta_mcp_remota(request.auth, payload.tool, payload.arguments)}
