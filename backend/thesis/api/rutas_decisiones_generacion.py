"""Rutas de generation_decisions; registradas en el router compartido."""

from uuid import UUID
from thesis.servicios.trabajos_ia import aceptar_ia_propuesta, cancelar_ia_trabajo, obtener_ia_documento_diff, rechazar_ia_propuesta
from .esquemas import AceptarPropuestaIAEntrada, RechazarPropuestaIAEntrada
from .enrutadores import router


@router.get("/{project_id}/ai-jobs/{job_id}/document-diff", operation_id="thesis_api_projects_get_generation_document_diff")
def ruta_obtener_diferencias_documento_generado(request, project_id: UUID, job_id: UUID):
    return obtener_ia_documento_diff(request.user, project_id, job_id)


@router.post("/{project_id}/ai-jobs/{job_id}/cancel", operation_id="thesis_api_projects_cancel_generation_job")
def ruta_cancelar_generacion_trabajo(request, project_id: UUID, job_id: UUID):
    return cancelar_ia_trabajo(request.user, project_id, job_id)


@router.post("/{project_id}/ai-jobs/{job_id}/accept", operation_id="thesis_api_projects_accept_proposal")
def ruta_aceptar_propuesta(request, project_id: UUID, job_id: UUID, payload: AceptarPropuestaIAEntrada):
    return aceptar_ia_propuesta(
        actor=request.user,
        project_id=project_id,
        job_id=job_id,
        expected_state_version=payload.expected_state_version,
        decision_key=payload.decision_key,
        expected_document_version=payload.expected_document_version,
        proposal_sha256=payload.proposal_sha256,
    )


@router.post("/{project_id}/ai-jobs/{job_id}/reject", operation_id="thesis_api_projects_reject_proposal")
def ruta_rechazar_propuesta(request, project_id: UUID, job_id: UUID, payload: RechazarPropuestaIAEntrada):
    return rechazar_ia_propuesta(
        actor=request.user,
        project_id=project_id,
        job_id=job_id,
        decision_key=payload.decision_key,
        reason=payload.reason,
    )
