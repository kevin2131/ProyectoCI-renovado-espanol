"""Rutas de sources; registradas en el router compartido."""

from uuid import UUID
from ninja import File, Form, Status, UploadedFile
from django.http import FileResponse
from thesis.servicios.fuentes import encolar_openalex_fuente, listar_extractos, listar_segmentos_fuente, listar_fuentes, obtener_pdf_original, subir_fuente_pendiente
from thesis.servicios.bibliografia import importar_bibliografia
from thesis.servicios.fuentes_descubrimiento import select_discovery_candidato
from thesis.servicios.decisiones_duplicado_fuente import decidir_fuente_duplicado, listar_fuente_duplicado_decisiones
from thesis.servicios.zotero import importar_zotero_elemento, listar_elementos_zotero
from .esquemas import ImportarFuenteEntrada, SeleccionarCandidatoDescubrimientoEntrada, DecisionDuplicadoFuenteEntrada, ImportarZoteroEntrada
from .enrutadores import router


@router.post("/{project_id}/sources", response={200: dict, 202: dict}, operation_id="thesis_api_projects_import_source")
def ruta_importar_fuente(request, project_id: UUID, payload: ImportarFuenteEntrada):
    resultado = encolar_openalex_fuente(request.user, project_id, payload.openalex_id)
    return Status(202, resultado) if "job" in resultado else resultado


@router.post("/{project_id}/sources/upload", response={200: dict, 202: dict}, operation_id="thesis_api_projects_upload_source")
def ruta_cargar_fuente(
    request, project_id: UUID, label: Form[str], file: File[UploadedFile],
    pdf_text_mode: Form[str] = "READING_ORDER", pdf_layout_pages: Form[str] = "",
):
    resultado = subir_fuente_pendiente(
        request.user, project_id, label, file,
        pdf_text_mode=pdf_text_mode, pdf_layout_pages=pdf_layout_pages,
    )
    return Status(202, resultado) if resultado["verification_status"] == "PENDING_EXTRACTION" else resultado


@router.post("/{project_id}/sources/import-bibliography", operation_id="thesis_api_projects_import_bibliographic_file")
def ruta_importar_archivo_bibliografico(request, project_id: UUID, provider: Form[str], file: File[UploadedFile],
                              execution_id: Form[str] = ""):
    return importar_bibliografia(request.user, project_id, file, provider, execution_id or None)


@router.get("/{project_id}/sources/zotero", operation_id="thesis_api_projects_zotero_library_items")
def ruta_listar_elementos_biblioteca_zotero(request, project_id: UUID, query: str = "", start: int = 0, limit: int = 25):
    return listar_elementos_zotero(request.user, project_id, query=query, start=start, limit=limit)


@router.post("/{project_id}/sources/import-zotero", operation_id="thesis_api_projects_import_zotero_bibliographic_item")
def ruta_importar_elemento_bibliografico_zotero(request, project_id: UUID, payload: ImportarZoteroEntrada):
    resultado = importar_zotero_elemento(request.user, project_id, payload.item_key)
    return Status(201, resultado) if resultado["created"] else resultado


@router.post("/{project_id}/sources/select-discovery", response={201: dict, 200: dict}, operation_id="thesis_api_projects_select_discovered_source")
def ruta_seleccionar_fuente_descubierta(request, project_id: UUID, payload: SeleccionarCandidatoDescubrimientoEntrada):
    resultado = select_discovery_candidato(request.user, project_id, payload.dict())
    return Status(201, resultado) if resultado["created"] else resultado


@router.post("/{project_id}/sources/duplicate-decisions", response={201: dict, 200: dict}, operation_id="thesis_api_projects_source_duplicate_decision")
def ruta_decidir_duplicado_fuente(request, project_id: UUID, payload: DecisionDuplicadoFuenteEntrada):
    resultado = decidir_fuente_duplicado(
        request.user, project_id, payload.source_id, payload.other_source_id,
        payload.decision, payload.note, payload.idempotency_key, payload.primary_source_id,
    )
    return Status(201, resultado) if resultado["created"] else resultado


@router.get("/{project_id}/sources/duplicate-decisions", operation_id="thesis_api_projects_source_duplicate_decisions")
def ruta_listar_decisiones_duplicados_fuente(request, project_id: UUID):
    return listar_fuente_duplicado_decisiones(request.user, project_id)


@router.get("/{project_id}/sources", operation_id="thesis_api_projects_sources")
def ruta_listar_fuentes(request, project_id: UUID):
    return listar_fuentes(request.user, project_id)


@router.get("/{project_id}/sources/{source_id}/file", operation_id="thesis_api_projects_download_original_source_pdf")
def ruta_descargar_pdf_original(request, project_id: UUID, source_id: UUID):
    archivo, nombre_archivo = obtener_pdf_original(request.user, project_id, source_id)
    response = FileResponse(
        archivo, as_attachment=False, filename=nombre_archivo, content_type="application/pdf",
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@router.get("/{project_id}/sources/{source_id}/excerpts", operation_id="thesis_api_projects_excerpts")
def ruta_listar_extractos_fuente(request, project_id: UUID, source_id: UUID, page_no: int | None = None, limit: int = 20):
    return listar_extractos(request.user, project_id, source_id, page_no=page_no, limit=limit)


@router.get("/{project_id}/sources/{source_id}/segments", operation_id="thesis_api_projects_source_segments")
def ruta_listar_segmentos_fuente(request, project_id: UUID, source_id: UUID, offset: int = 0, limit: int = 50):
    return listar_segmentos_fuente(request.user, project_id, source_id, offset=offset, limit=limit)
