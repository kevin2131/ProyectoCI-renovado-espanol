"""Rutas de overview; registradas en el router compartido."""

from uuid import UUID
from django.http import FileResponse
from ninja import Status
from thesis.servicios.descubrimiento import busqueda_semantic_scholar
from thesis.servicios.descubrimiento_peru import busqueda_peru_antecedents
from thesis.servicios.descubrimiento_unificado import buscar_fuentes_unificadas
from thesis.servicios.exploracion import explorar_idea
from thesis.servicios.exportaciones import exportar_instantanea_aprobada_docx, exportar_borrador_docx
from thesis.servicios.preliminares import actualizar_preliminares, generar_resumen_abstract_ia, obtener_preliminares
from thesis.servicios.proyectos import crear_proyecto, obtener_estado_proyecto, listar_usuario_proyectos, registrar_idea
from thesis.servicios.fuentes_descubrimiento import listar_busqueda_ejecucion_fuentes
from thesis.servicios.estrategias_busqueda import crear_busqueda_estrategia, obtener_busqueda_estrategia_historial, listar_ejecuciones_busqueda_manual, listar_estrategias_busqueda, registrar_ejecucion_busqueda_manual, revise_busqueda_estrategia
from .esquemas import (
    ActualizarPreliminaresEntrada,
    CrearProyectoEntrada,
    EjecucionBusquedaManualEntrada,
    EstrategiaBusquedaEntrada,
    GenerarResumenAbstractEntrada,
    ListaProyectosSalida,
    RegistrarIdeaEntrada,
    RevisionEstrategiaBusquedaEntrada,
)
from .enrutadores import router


@router.get("", response=ListaProyectosSalida, operation_id="thesis_api_projects_list")
def ruta_listar_proyectos(request, offset: int = 0, limit: int = 50):
    return listar_usuario_proyectos(request.user, offset=offset, limit=limit)


@router.post("", operation_id="thesis_api_projects_create")
def ruta_crear_proyecto(request, payload: CrearProyectoEntrada):
    proyecto = crear_proyecto(request.user, payload.name, payload.title)
    return obtener_estado_proyecto(request.user, proyecto.id)


@router.get("/{project_id}", operation_id="thesis_api_projects_state")
def ruta_obtener_estado_proyecto(request, project_id: UUID):
    return obtener_estado_proyecto(request.user, project_id)


@router.get("/{project_id}/export/draft.docx", operation_id="thesis_api_projects_export_draft")
def ruta_exportar_borrador(
    request,
    project_id: UUID,
    style: str | None = None,
    format_profile: str = "TRABAJO",
):
    flujo = exportar_borrador_docx(request.user, project_id, style, format_profile=format_profile)
    style_slug = "ieee" if style == "IEEE" else "apa-7"
    prefijo = "tesis-utp" if str(format_profile).upper() == "UTP_SISTEMAS" else "tesis-borrador"
    nombre_archivo = f"{prefijo}-{style_slug}.docx" if style else f"{prefijo}.docx"
    return FileResponse(
        flujo,
        as_attachment=True,
        filename=nombre_archivo,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.get("/{project_id}/preliminaries", operation_id="thesis_api_projects_get_preliminaries")
def ruta_obtener_preliminares(request, project_id: UUID):
    return obtener_preliminares(request.user, project_id)


@router.patch("/{project_id}/preliminaries", operation_id="thesis_api_projects_update_preliminaries")
def ruta_actualizar_preliminares(request, project_id: UUID, payload: ActualizarPreliminaresEntrada):
    return actualizar_preliminares(request.user, project_id, payload.model_dump(exclude_unset=True))


@router.post("/{project_id}/preliminaries/generate-abstract", operation_id="thesis_api_projects_generate_abstract")
def ruta_generar_resumen_abstract(request, project_id: UUID, payload: GenerarResumenAbstractEntrada | None = None):
    guardar = bool(payload.guardar) if payload else False
    return generar_resumen_abstract_ia(request.user, project_id, guardar=guardar)


@router.get("/{project_id}/chapters/{chapter_no}/export/approved.docx", operation_id="thesis_api_projects_export_approved_chapter")
def ruta_exportar_capitulo_aprobado(request, project_id: UUID, chapter_no: int, style: str | None = None):
    flujo = exportar_instantanea_aprobada_docx(request.user, project_id, chapter_no, style)
    style_slug = "ieee" if style == "IEEE" else "apa-7"
    nombre_archivo = f"capitulo-{chapter_no}-aprobado-{style_slug}.docx" if style else f"capitulo-{chapter_no}-aprobado.docx"
    return FileResponse(
        flujo,
        as_attachment=True,
        filename=nombre_archivo,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.put("/{project_id}/idea", operation_id="thesis_api_projects_idea")
def ruta_registrar_idea(request, project_id: UUID, payload: RegistrarIdeaEntrada):
    return registrar_idea(request.user, project_id, payload.description, payload.expected_version)


@router.get("/{project_id}/idea/explore", operation_id="thesis_api_projects_explore")
def ruta_explorar_idea(request, project_id: UUID):
    return explorar_idea(request.user, project_id)


@router.get("/{project_id}/discovery/semantic-scholar", operation_id="thesis_api_projects_semantic_scholar")
def ruta_buscar_semantic_scholar(request, project_id: UUID, query: str, limit: int = 5):
    return busqueda_semantic_scholar(request.user, project_id, query, limit)


@router.get("/{project_id}/discovery/peru", operation_id="thesis_api_projects_peru_discovery")
def ruta_buscar_descubrimiento_peru(request, project_id: UUID, query: str, scope_filter: str = "todos",
                   include_articles: bool = True, limit: int = 5):
    return busqueda_peru_antecedents(request.user, project_id, query, scope_filter, include_articles, limit)


@router.get("/{project_id}/discovery/unified", operation_id="thesis_api_projects_unified_discovery")
def ruta_buscar_descubrimiento_unificado(
    request,
    project_id: UUID,
    query: str,
    providers: str = "OPENALEX,OPEN_LIBRARY,ARXIV",
    year_from: int | None = None,
    year_to: int | None = None,
    only_open_pdf: bool = False,
    limit_per_provider: int = 6,
):
    lista_proveedores = [p.strip() for p in providers.split(",") if p.strip()]
    return buscar_fuentes_unificadas(
        request.user,
        project_id,
        query=query,
        providers=lista_proveedores,
        year_from=year_from,
        year_to=year_to,
        only_open_pdf=only_open_pdf,
        limit_per_provider=limit_per_provider,
    )


@router.post("/{project_id}/search-strategies", response={201: dict}, operation_id="thesis_api_projects_create_project_search_strategy")
def ruta_crear_estrategia_busqueda_proyecto(request, project_id: UUID, payload: EstrategiaBusquedaEntrada):
    resultado = crear_busqueda_estrategia(request.user, project_id, payload.dict())
    return Status(201, resultado)


@router.get("/{project_id}/search-strategies", operation_id="thesis_api_projects_search_strategies")
def ruta_listar_estrategias_busqueda(request, project_id: UUID):
    return {"strategies": listar_estrategias_busqueda(request.user, project_id)}


@router.get("/{project_id}/search-strategies/{strategy_id}", operation_id="thesis_api_projects_search_strategy_history")
def ruta_historial_estrategia_busqueda(request, project_id: UUID, strategy_id: UUID):
    return {"versions": obtener_busqueda_estrategia_historial(request.user, project_id, strategy_id)}


@router.post("/{project_id}/search-strategies/{strategy_id}/revisions", response={201: dict}, operation_id="thesis_api_projects_create_search_strategy_revision")
def ruta_crear_revision_estrategia_busqueda(request, project_id: UUID, strategy_id: UUID, payload: RevisionEstrategiaBusquedaEntrada):
    resultado = revise_busqueda_estrategia(request.user, project_id, strategy_id, payload.expected_version, payload.dict())
    return Status(201, resultado)


@router.post("/{project_id}/search-strategies/{strategy_id}/executions/manual", response={201: dict}, operation_id="thesis_api_projects_register_manual_search_execution")
def ruta_registrar_ejecucion_busqueda_manual(request, project_id: UUID, strategy_id: UUID, payload: EjecucionBusquedaManualEntrada):
    resultado = registrar_ejecucion_busqueda_manual(
        request.user, project_id, strategy_id, payload.execution_date,
        payload.reported_result_count, payload.notes, payload.idempotency_key,
    )
    return Status(201, resultado)


@router.get("/{project_id}/search-strategies/{strategy_id}/executions", operation_id="thesis_api_projects_manual_search_executions")
def ruta_listar_ejecuciones_busqueda_manual(request, project_id: UUID, strategy_id: UUID):
    return {"executions": listar_ejecuciones_busqueda_manual(request.user, project_id, strategy_id)}


@router.get("/{project_id}/search-strategies/{strategy_id}/executions/{execution_id}/sources", operation_id="thesis_api_projects_manual_search_execution_sources")
def ruta_fuentes_ejecucion_busqueda_manual(request, project_id: UUID, strategy_id: UUID, execution_id: UUID):
    return listar_busqueda_ejecucion_fuentes(request.user, project_id, strategy_id, execution_id)
