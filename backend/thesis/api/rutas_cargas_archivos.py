"""Carga directa de archivos en storage privado compatible con S3."""

from uuid import UUID

from ninja import Status

from thesis.servicios.cargas_archivos import (
    confirmar_sesion_carga,
    iniciar_sesion_carga,
    renovar_url_carga,
)
from .enrutadores import router
from .esquemas import ConfirmarCargaArchivoEntrada, IniciarCargaArchivoEntrada


@router.post(
    "/{project_id}/uploads",
    response={201: dict},
    operation_id="thesis_api_projects_start_file_upload",
)
def ruta_iniciar_carga_archivo(request, project_id: UUID, payload: IniciarCargaArchivoEntrada):
    return Status(201, iniciar_sesion_carga(
        request.user,
        project_id,
        payload.purpose,
        payload.filename,
        payload.size_bytes,
        payload.content_type,
        payload.metadata,
    ))


@router.post(
    "/{project_id}/uploads/{upload_id}/refresh",
    response={200: dict},
    operation_id="thesis_api_projects_refresh_file_upload_url",
)
def ruta_renovar_url_carga(request, project_id: UUID, upload_id: UUID):
    return renovar_url_carga(request.user, project_id, upload_id)


@router.post(
    "/{project_id}/uploads/{upload_id}/confirm",
    response={200: dict},
    operation_id="thesis_api_projects_confirm_file_upload",
)
def ruta_confirmar_carga_archivo(
    request, project_id: UUID, upload_id: UUID, payload: ConfirmarCargaArchivoEntrada,
):
    return confirmar_sesion_carga(request.user, project_id, upload_id, payload.sha256)
