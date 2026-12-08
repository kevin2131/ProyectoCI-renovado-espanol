from django.db import transaction
from django.db.models import Count, F, Prefetch
from django.utils import timezone

from thesis.models import Indicator, Project, ProjectParticipant, ResearchProfile, VariableDimension
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.almacenamiento_archivos import almacenamiento_s3
from thesis.servicios.errores import ErrorDominio


def _limpiar_texto(value: str, name: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_length:
        raise ErrorDominio("VALIDATION_ERROR", f"{name} debe tener entre 1 y {max_length} caracteres")
    return cleaned


@transaction.atomic
def crear_proyecto(actor, name: str, title: str | None = None) -> Project:
    if getattr(actor, "_tesismcp_agent_connection_id", None) is not None:
        raise ErrorDominio("PERMISSION_DENIED", "Una conexión BYOA limitada a un proyecto no puede crear proyectos")
    proyecto = Project.objects.create(
        name=_limpiar_texto(name, "name", 160),
        title=_limpiar_texto(title, "title", 300) if title else "Título por definir",
    )
    ProjectParticipant.objects.create(project=proyecto, user=actor, role=ProjectParticipant.Role.OWNER)
    ResearchProfile.objects.create(project=proyecto)
    return proyecto


def listar_usuario_proyectos(actor, *, offset: int = 0, limit: int = 50) -> dict:
    """Lista solo proyectos activos con membresía vigente del usuario autenticado."""
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ErrorDominio("VALIDATION_ERROR", "offset debe ser no negativo y limit debe estar entre 1 y 100")
    memberships = list(
        ProjectParticipant.objects.select_related("project")
        .filter(user=actor, active=True, project__status=Project.Status.ACTIVE)
        .order_by("project__name", "project_id")[offset:offset + limit + 1]
    )
    projects = []
    for membresia in memberships[:limit]:
        owner = membresia.role == ProjectParticipant.Role.OWNER
        projects.append({
            "project_id": str(membresia.project_id),
            "name": membresia.project.name,
            "title": membresia.project.title,
            "status": membresia.project.status,
            "role": membresia.role,
            "permissions": {
                "can_read_project": True,
                "can_edit_document": owner,
                "can_manage_workflow": owner,
                "can_review_chapters": membresia.role == ProjectParticipant.Role.ADVISOR,
            },
        })
    return {"projects": projects, "offset": offset, "limit": limit, "has_more": len(memberships) > limit}


def obtener_estado_proyecto(actor, project_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    perfil = proyecto.profile
    filas_consistencia = [
        {
            "ordinal": fila.ordinal,
            "objective_text": fila.objective_text,
            "question_text": fila.question_text,
            "hypothesis_text": fila.hypothesis_text,
        }
        for fila in proyecto.consistency_rows.order_by("ordinal")
    ]
    # Los tres niveles conservan el orden del contrato sin una consulta por
    # variable o dimensión al construir la respuesta.
    variables_proyecto = proyecto.variables.order_by("ordinal").prefetch_related(
        Prefetch(
            "dimensions",
            queryset=VariableDimension.objects.order_by("ordinal").prefetch_related(
                Prefetch("indicators", queryset=Indicator.objects.order_by("ordinal")),
            ),
        ),
    )
    variables = [
        {
            "ordinal": var.ordinal,
            "role": var.role,
            "name": var.name,
            "conceptual_definition": var.conceptual_definition,
            "operational_definition": var.operational_definition,
            "dimensions": [
                {
                    "ordinal": dim.ordinal,
                    "name": dim.name,
                    "indicators": [
                        {
                            "ordinal": ind.ordinal,
                            "name": ind.name,
                            "measurement_scale": ind.measurement_scale,
                        }
                        for ind in dim.indicators.all()
                    ],
                }
                for dim in var.dimensions.all()
            ],
        }
        for var in variables_proyecto
    ]
    instruments = [
        {
            "id": str(inst.id),
            "name": inst.name,
            "kind": inst.kind,
            "version_no": inst.version_no,
            "status": inst.status,
            "items_count": inst.items_count,
        }
        for inst in proyecto.instruments.order_by("created_at").annotate(items_count=Count("items"))
    ]
    asesor = (
        ProjectParticipant.objects.filter(
            project=proyecto, role=ProjectParticipant.Role.ADVISOR, active=True,
        )
        .select_related("user")
        .first()
    )
    try:
        almacenamiento_s3()
        carga_directa = True
    except (RuntimeError, ImportError):
        carga_directa = False
    return {
        "project_id": str(proyecto.id),
        "name": proyecto.name,
        "title": proyecto.title,
        "status": proyecto.status,
        "advisor_email": asesor.user.email if asesor else None,
        "direct_upload_enabled": carga_directa,
        "idea_provisional": perfil.topic,
        "problem_statement": perfil.problem_statement,
        "ods_code": perfil.ods_code,
        "unit_of_analysis": perfil.unit_of_analysis,
        "place": perfil.place,
        "period_text": perfil.period_text,
        "approach": perfil.approach,
        "consistency_matrix": filas_consistencia,
        "variables": variables,
        "instruments": instruments,
        "state_version": perfil.lock_version,
    }


@transaction.atomic
def registrar_idea(actor, project_id, description: str, expected_version: int) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    idea = _limpiar_texto(description, "description", 2000)
    updated = ResearchProfile.objects.filter(
        project=proyecto, lock_version=expected_version,
    ).update(topic=idea, lock_version=F("lock_version") + 1, updated_at=timezone.now())
    if not updated:
        raise ErrorDominio("VERSION_CONFLICT", "La idea cambió; consulta el estado actual antes de guardar")
    return obtener_estado_proyecto(actor, proyecto.id)
