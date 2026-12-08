"""Registro y despacho de reglas relacionales de los pasos."""

from collections.abc import Callable
from dataclasses import dataclass

from thesis.models import Project, ResearchProfile, StepProgress


@dataclass(frozen=True)
class ContextoEjecucionPaso:
    """Contexto inmutable inyectado a cada estrategia de materialización."""

    proyecto: Project
    perfil: ResearchProfile
    codigo_paso: str
    salida_validada: dict


ManejadorPaso = Callable[[ContextoEjecucionPaso], None]
MANEJADORES_PASO: dict[str, ManejadorPaso] = {}


def registrar_paso_manejador(*codigos_paso: str):
    """Decorador del registro de estrategias por código de paso."""
    def decorador(funcion: ManejadorPaso) -> ManejadorPaso:
        for codigo in codigos_paso:
            MANEJADORES_PASO[codigo] = funcion
        return funcion
    return decorador


def _obtener_salida_paso_completado(proyecto: Project, codigo_paso: str) -> dict:
    consulta = StepProgress.objects.filter(
        project=proyecto, step_code=codigo_paso, status=StepProgress.Status.COMPLETED
    )
    perfil = ResearchProfile.objects.filter(project=proyecto).first()
    if perfil and perfil.workflow_mode == ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH:
        if not perfil.active_workflow:
            return {}
        consulta = consulta.filter(
            workflow=perfil.active_workflow,
            workflow_version_no=perfil.active_workflow.version_no,
        )
    progreso = consulta.first()
    return progreso.output_json if progreso and progreso.output_json else {}


def ejecutar_materializador_paso(proyecto: Project, perfil: ResearchProfile, codigo_paso: str, salida_validada: dict) -> None:
    """Despacha la estrategia registrada para el código de paso sin cadenas condicionales."""
    manejador = MANEJADORES_PASO.get(codigo_paso)
    if manejador is not None:
        manejador(ContextoEjecucionPaso(proyecto=proyecto, perfil=perfil, codigo_paso=codigo_paso, salida_validada=salida_validada))
