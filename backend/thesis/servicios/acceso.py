from thesis.models import Project, ProjectParticipant
from thesis.servicios.errores import ErrorDominio


def requerir_proyecto(actor, project_id, *, owner_only=False) -> Project:
    id_proyecto_acotado = getattr(actor, "_tesismcp_agent_project_id", None)
    if id_proyecto_acotado is not None and str(id_proyecto_acotado) != str(project_id):
        raise ErrorDominio("NOT_FOUND", "Proyecto no encontrado")
    membresia = ProjectParticipant.objects.select_related("project").filter(
        project_id=project_id, user=actor, active=True,
    )
    if owner_only:
        membresia = membresia.filter(role=ProjectParticipant.Role.OWNER)
    participant = membresia.first()
    if participant is None:
        # No revela si existe un proyecto ajeno.
        raise ErrorDominio("NOT_FOUND", "Proyecto no encontrado")
    if participant.project.status != Project.Status.ACTIVE:
        raise ErrorDominio("PROJECT_ARCHIVED", "El proyecto está archivado")
    return participant.project
