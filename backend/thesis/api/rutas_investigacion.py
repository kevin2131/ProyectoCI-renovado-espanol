"""Rutas de investigación registradas en el enrutador compartido."""

from uuid import UUID
from django.http import FileResponse
from ninja import File, Form, Status, UploadedFile
from thesis.servicios.datos_investigacion import agregar_version_conjunto_datos, crear_conjunto_datos, obtener_conjunto_datos_archivo, obtener_version_conjunto_datos, listar_conjunto_datos_versiones, listar_conjuntos_datos
from thesis.servicios.tablas_investigacion import crear_tabla_receta, obtener_version_receta_tabla, listar_tabla_receta_versiones, listar_recetas_tabla
from thesis.servicios.figuras_investigacion import crear_figura, obtener_figura_vista_previa, obtener_version_figura, listar_figura_versiones, listar_figuras
from thesis.servicios.artefactos_desde_fuentes import materializar_tabla_desde_propuesta, proponer_artefacto_desde_fuentes
from .esquemas import (
    FiguraInvestigacionEntrada,
    MaterializarTablaFuentesEntrada,
    ProponerArtefactoFuentesEntrada,
    RecetaTablaEntrada,
)
from .enrutadores import router


@router.post("/{project_id}/datasets", response={201: dict}, operation_id="thesis_api_projects_create_research_dataset")
def ruta_crear_conjunto_datos_investigacion(request, project_id: UUID, name: Form[str], file: File[UploadedFile],
                            idempotency_key: Form[str], description: Form[str] = "",
                            sheet_name: Form[str] = ""):
    resultado = crear_conjunto_datos(request.user, project_id, name, file, idempotency_key,
                            description=description, sheet_name=sheet_name or None)
    return Status(201 if resultado["created"] else 200, resultado)


@router.get("/{project_id}/datasets", operation_id="thesis_api_projects_research_datasets")
def ruta_listar_conjuntos_datos_investigacion(request, project_id: UUID):
    return listar_conjuntos_datos(request.user, project_id)


@router.post("/{project_id}/datasets/{dataset_id}/versions", response={201: dict}, operation_id="thesis_api_projects_add_research_dataset_version")
def ruta_agregar_version_conjunto_datos(request, project_id: UUID, dataset_id: UUID,
                                 expected_version: Form[int], idempotency_key: Form[str],
                                 file: File[UploadedFile], sheet_name: Form[str] = ""):
    resultado = agregar_version_conjunto_datos(request.user, project_id, dataset_id, file, idempotency_key,
                                 expected_version, sheet_name=sheet_name or None)
    return Status(201 if resultado["created"] else 200, resultado)


@router.get("/{project_id}/datasets/{dataset_id}/versions", operation_id="thesis_api_projects_research_dataset_versions")
def ruta_listar_versiones_conjunto_datos(request, project_id: UUID, dataset_id: UUID):
    return listar_conjunto_datos_versiones(request.user, project_id, dataset_id)


@router.get("/{project_id}/datasets/{dataset_id}/versions/{version_no}", operation_id="thesis_api_projects_research_dataset_version")
def ruta_obtener_version_conjunto_datos(request, project_id: UUID, dataset_id: UUID, version_no: int):
    return obtener_version_conjunto_datos(request.user, project_id, dataset_id, version_no)


@router.get("/{project_id}/datasets/{dataset_id}/versions/{version_no}/download", operation_id="thesis_api_projects_download_research_dataset_version")
def ruta_descargar_version_conjunto_datos(request, project_id: UUID, dataset_id: UUID, version_no: int):
    version_local, archivo = obtener_conjunto_datos_archivo(request.user, project_id, dataset_id, version_no)
    return FileResponse(archivo, as_attachment=True, filename=version_local.original_filename)


@router.post("/{project_id}/datasets/{dataset_id}/versions/{version_no}/table-recipes",
             response={201: dict, 200: dict}, operation_id="thesis_api_projects_create_research_table_recipe")
def ruta_crear_receta_tabla_investigacion(request, project_id: UUID, dataset_id: UUID, version_no: int,
                                 payload: RecetaTablaEntrada):
    resultado = crear_tabla_receta(
        request.user, project_id, dataset_id, version_no, payload.name, payload.spec,
        payload.idempotency_key, payload.expected_version,
    )
    return Status(201 if resultado["created"] else 200, resultado)


@router.get("/{project_id}/datasets/{dataset_id}/versions/{version_no}/table-recipes", operation_id="thesis_api_projects_research_table_recipes")
def ruta_listar_recetas_tabla_investigacion(request, project_id: UUID, dataset_id: UUID, version_no: int):
    return listar_recetas_tabla(request.user, project_id, dataset_id, version_no)


@router.get("/{project_id}/datasets/{dataset_id}/table-recipes/{recipe_id}/versions", operation_id="thesis_api_projects_research_table_recipe_versions")
def ruta_listar_versiones_receta_tabla(request, project_id: UUID, dataset_id: UUID, recipe_id: UUID):
    return listar_tabla_receta_versiones(request.user, project_id, dataset_id, recipe_id)


@router.get("/{project_id}/datasets/{dataset_id}/table-recipes/{recipe_id}/versions/{version_no}", operation_id="thesis_api_projects_research_table_recipe_version")
def ruta_obtener_version_receta_tabla(request, project_id: UUID, dataset_id: UUID, recipe_id: UUID,
                                  version_no: int):
    return obtener_version_receta_tabla(request.user, project_id, dataset_id, recipe_id, version_no)


@router.post("/{project_id}/datasets/{dataset_id}/table-recipes/{recipe_id}/versions/{table_version_no}/figures",
             response={201: dict, 200: dict}, operation_id="thesis_api_projects_create_research_figure")
def ruta_crear_investigacion_figura(request, project_id: UUID, dataset_id: UUID, recipe_id: UUID,
                           table_version_no: int, payload: FiguraInvestigacionEntrada):
    resultado = crear_figura(
        request.user, project_id, dataset_id, recipe_id, table_version_no, payload.name,
        payload.spec, payload.idempotency_key, payload.expected_version, payload.accept_truncated_input,
    )
    return Status(201 if resultado["created"] else 200, resultado)


@router.get("/{project_id}/datasets/{dataset_id}/table-recipes/{recipe_id}/versions/{table_version_no}/figures", operation_id="thesis_api_projects_research_figures")
def ruta_listar_figuras_investigacion(request, project_id: UUID, dataset_id: UUID, recipe_id: UUID, table_version_no: int):
    return listar_figuras(request.user, project_id, dataset_id, recipe_id, table_version_no)


@router.get("/{project_id}/datasets/{dataset_id}/figures/{figure_id}/versions", operation_id="thesis_api_projects_research_figure_versions")
def ruta_listar_versiones_figura_investigacion(request, project_id: UUID, dataset_id: UUID, figure_id: UUID):
    return listar_figura_versiones(request.user, project_id, dataset_id, figure_id)


@router.get("/{project_id}/datasets/{dataset_id}/figures/{figure_id}/versions/{version_no}", operation_id="thesis_api_projects_research_figure_version")
def ruta_obtener_version_figura_investigacion(request, project_id: UUID, dataset_id: UUID, figure_id: UUID, version_no: int):
    return obtener_version_figura(request.user, project_id, dataset_id, figure_id, version_no)


@router.get("/{project_id}/datasets/{dataset_id}/figures/{figure_id}/versions/{version_no}/preview.png", operation_id="thesis_api_projects_research_figure_preview")
def ruta_vista_previa_figura_investigacion(request, project_id: UUID, dataset_id: UUID, figure_id: UUID, version_no: int):
    archivo = obtener_figura_vista_previa(request.user, project_id, dataset_id, figure_id, version_no)
    return FileResponse(archivo, content_type="image/png", filename=f"figura-{figure_id}-v{version_no}.png")


@router.post("/{project_id}/artifacts/propose-from-sources", operation_id="thesis_api_projects_artifacts_propose_from_sources")
def ruta_proponer_artefacto_fuentes(request, project_id: UUID, payload: ProponerArtefactoFuentesEntrada):
    return proponer_artefacto_desde_fuentes(
        request.user,
        project_id,
        source_ids=payload.source_ids,
        prompt_text=payload.prompt_text,
        artifact_kind=payload.artifact_kind,
    )


@router.post("/{project_id}/artifacts/materialize-table", response={201: dict}, operation_id="thesis_api_projects_artifacts_materialize_table")
def ruta_materializar_tabla_fuentes(request, project_id: UUID, payload: MaterializarTablaFuentesEntrada):
    resultado = materializar_tabla_desde_propuesta(
        request.user,
        project_id,
        name=payload.name,
        columns=payload.columns,
        rows=payload.rows,
        idempotency_key=payload.idempotency_key,
        description=payload.description,
        chart_spec=payload.chart_spec,
        accept_truncated_input=payload.accept_truncated_input,
    )
    return Status(201, resultado)
