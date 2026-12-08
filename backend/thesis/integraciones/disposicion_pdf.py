"""Extracción estructural opcional de páginas PDF digitales con Docling."""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import os
from functools import lru_cache
from pathlib import Path
from typing import Callable

from thesis.servicios.errores import ErrorDominio


MAX_PAGINAS_MAQUETACION_POR_TRABAJO = int(os.getenv("TESISMCP_MAX_PDF_LAYOUT_PAGES_PER_JOB", "50"))
PDF_LAYOUT_ENABLED = os.getenv("TESISMCP_PDF_LAYOUT_ENABLED", "1").strip().lower() in {"1", "true", "yes", "on"}
PDF_LAYOUT_THREADS = int(os.getenv("TESISMCP_PDF_LAYOUT_THREADS", "2"))
if MAX_PAGINAS_MAQUETACION_POR_TRABAJO <= 0 or PDF_LAYOUT_THREADS <= 0:
    raise RuntimeError("El límite de páginas y los hilos de Docling deben ser positivos")


def disposicion_pdf_disponible() -> bool:
    # La API puede aceptar el trabajo aunque el motor solo esté instalado en
# el proceso trabajador. La comprobación del paquete se hace al ejecutar la tarea.
    return PDF_LAYOUT_ENABLED


def _version_docling() -> str:
    for paquete in ("docling", "docling-slim"):
        try:
            return importlib.metadata.version(paquete)
        except importlib.metadata.PackageNotFoundError:
            continue
    return "unknown"


@lru_cache(maxsize=1)
def _convertidor():
    if not disposicion_pdf_disponible():
        raise ErrorDominio(
            "PDF_LAYOUT_UNAVAILABLE",
            "El análisis estructural requiere habilitar el motor Docling en el worker documental",
        )
    try:
        if importlib.util.find_spec("docling") is None or importlib.util.find_spec("docling_parse") is None:
            raise ImportError("Docling o docling-parse no está instalado en este proceso")
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import (
            AcceleratorDevice,
            AcceleratorOptions,
            PdfPipelineOptions,
            TableFormerMode,
        )
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except (ImportError, RuntimeError) as exc:
        raise ErrorDominio(
            "PDF_LAYOUT_UNAVAILABLE",
            "El motor estructural Docling/docling-parse no está disponible en este entorno. Reintenta la extracción en modo rápido Poppler (READING_ORDER).",
        ) from exc

    options = PdfPipelineOptions(
        do_ocr=False,
        do_table_structure=True,
        generate_page_images=False,
        generate_picture_images=False,
    )
    options.accelerator_options = AcceleratorOptions(
        device=AcceleratorDevice.CPU,
        num_threads=PDF_LAYOUT_THREADS,
    )
    options.table_structure_options.mode = TableFormerMode.ACCURATE
    # Sin artifacts_path, Docling descarga/lee sus modelos desde HF_HOME. Ese
    # directorio debe ser un volumen persistente del worker en Compose.
    return DocumentConverter(format_options={
        InputFormat.PDF: PdfFormatOption(pipeline_options=options),
    })


def _matriz_tabla(item, document) -> tuple[list[list[str]], list[dict], bool]:
    frame = item.export_to_dataframe(doc=document)
    grid = item.data.grid
    tiene_encabezado_columna = any(celda_actual.column_header for fila_en_curso in grid for celda_actual in fila_en_curso)
    encabezados_detectados = [str(valor or "") for valor in frame.columns] if tiene_encabezado_columna else []
    filas = [[str(valor or "") for valor in fila_en_curso] for fila_en_curso in frame.fillna("").itertuples(index=False, name=None)]
    tiene_encabezados_detectados = bool(encabezados_detectados and any(encabezados_detectados))
    cantidad_columnas = max([len(fila_en_curso) for fila_en_curso in filas] + [len(frame.columns)])
    encabezados = encabezados_detectados if tiene_encabezados_detectados else [f"Columna {indice + 1}" for indice in range(cantidad_columnas)]
    matrix = [encabezados] + filas if encabezados else filas
    estructura_celda = []
    for fila in grid:
        for celda in fila:
            box = celda.bbox.model_dump(mode="json") if celda.bbox else None
            estructura_celda.append({
                "text": celda.text,
                "row": celda.start_row_offset_idx,
                "column": celda.start_col_offset_idx,
                "row_span": celda.row_span,
                "column_span": celda.col_span,
                "column_header": celda.column_header,
                "row_header": celda.row_header,
                "bbox": box,
            })
    return matrix, estructura_celda, tiene_encabezados_detectados


def _tabla_markdown(matrix: list[list[str]]) -> str:
    if not matrix:
        return ""
    columnas = max(len(fila) for fila in matrix)
    filas = [fila + [""] * (columnas - len(fila)) for fila in matrix]
    limpio = [[celda.replace("|", "\\|").replace("\n", "<br>").strip() for celda in fila] for fila in filas]
    if len(limpio) == 1:
        return "| " + " | ".join(limpio[0]) + " |"
    divider = ["---"] * columnas
    return "\n".join(
        ["| " + " | ".join(limpio[0]) + " |", "| " + " | ".join(divider) + " |"]
        + ["| " + " | ".join(fila) + " |" for fila in limpio[1:]]
    )


def _titulo_tabla(item, document) -> str:
    pie = getattr(item, "caption", None)
    if pie is None:
        return ""
    if getattr(pie, "text", None):
        return pie.text.strip()
    resolve = getattr(pie, "resolve", None)
    if callable(resolve):
        resuelto = resolve(doc=document)
        return (getattr(resuelto, "text", "") or "").strip()
    return ""


def _html_tabla(item, document) -> str:
    export_html = getattr(item, "export_to_html", None)
    if not callable(export_html):
        return ""
    try:
        html = export_html(doc=document)
    except TypeError:
        try:
            html = export_html(document)
        except Exception:
            return ""
    except Exception:
        return ""
    return (html or "").strip()


def _contenido_pagina(document, page_no: int, first_sequence: int):
    from docling_core.types.doc import TableItem, TextItem

    bloques: list[str] = []
    segmentos: list[dict] = []
    numero_tabla = 0
    leyendas_tabla = {
        caption for item in document.tables
        if (getattr(item, "prov", None) or [None])[0]
        and item.prov[0].page_no == page_no
        and (caption := _titulo_tabla(item, document))
    }
    for elemento, _level in document.iterate_items(page_no=page_no):
        if isinstance(elemento, TableItem):
            numero_tabla += 1
            matrix, celdas, encabezados_columnas_detectados = _matriz_tabla(elemento, document)
            markdown = _tabla_markdown(matrix)
            pie = _titulo_tabla(elemento, document)
            if pie:
                bloques.append(pie)
            if markdown:
                bloques.append(markdown)
            provenance = (getattr(elemento, "prov", None) or [None])[0]
            bbox = provenance.bbox.model_dump(mode="json") if provenance and provenance.bbox else None
            texto = "\n".join(([pie] if pie else []) + ([markdown] if markdown else []))
            if texto:
                segmentos.append({
                    "sequence_no": first_sequence + len(segmentos),
                    "kind": "TABLE",
                    "locator_json": {"physical_page": page_no, "table_index": numero_tabla, "bounding_box": bbox},
                    "text": texto,
                    "text_sha256": hashlib.sha256(texto.encode("utf-8")).hexdigest(),
                    "extraction_method": "DOCLING",
                    "extraction_version": _version_docling(),
                    "metadata_json": {
                        "caption": pie,
                        "columns": matrix[0] if matrix else [],
                        "rows": matrix[1:] if len(matrix) > 1 else [],
                        "column_headers_detected": encabezados_columnas_detectados,
                        "cell_structure": celdas,
                        "table_html": _html_tabla(elemento, document),
                        "indexed_in_excerpt": True,
                        "requires_visual_review": True,
                        "semantic_support_verified": False,
                    },
                })
        elif isinstance(elemento, TextItem):
            texto = (elemento.text or "").strip()
            if texto and texto not in leyendas_tabla:
                bloques.append(texto)
    return "\n\n".join(bloques), segmentos


def _rangos_contiguos(pages: list[int]) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for pagina in pages:
        if ranges and pagina == ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], pagina)
        else:
            ranges.append((pagina, pagina))
    return ranges


def extraer_paginas_pdf_estructuradas(
    path: Path,
    pages: list[int],
    *,
    max_document_pages: int,
    on_progress: Callable[[dict], None] | None = None,
) -> dict:
    seleccionado = sorted(set(pages))
    if not seleccionado or len(seleccionado) > MAX_PAGINAS_MAQUETACION_POR_TRABAJO:
        raise ErrorDominio("VALIDATION_ERROR", f"El análisis estructural admite entre 1 y {MAX_PAGINAS_MAQUETACION_POR_TRABAJO} páginas por solicitud")
    if any(pagina < 1 for pagina in seleccionado):
        raise ErrorDominio("VALIDATION_ERROR", "La selección estructural contiene una página física inválida")
    texto_pagina: dict[int, str] = {}
    segmentos_tabla: list[dict] = []
    failures: list[dict] = []
    completado = 0
    fase = "INITIALIZING_MODELS"

    def informar(stage: str, **extra):
        if on_progress:
            on_progress({
                "stage": stage,
                "requested_pages": seleccionado,
                "requested_count": len(seleccionado),
                "completed_count": completado,
                "table_count": len(segmentos_tabla),
                "page_limit": MAX_PAGINAS_MAQUETACION_POR_TRABAJO,
                "engine": "Docling CPU",
                "requires_visual_review": True,
                **extra,
            })

    # Persistir el estado antes de cargar pesos: la primera inicialización en
    # el procesamiento puede tardar y no debe parecer un trabajo congelado en QUEUED.
    informar(fase)
    try:
        converter = _convertidor()
    except ErrorDominio as exc:
        if exc.code == "PDF_LAYOUT_UNAVAILABLE":
            raise
        raise ErrorDominio(
            "PDF_LAYOUT_UNAVAILABLE",
            exc.message or "El motor estructural PDF (Docling) no está disponible. Reintenta en modo rápido Poppler (READING_ORDER).",
        ) from exc
    except ImportError as exc:
        raise ErrorDominio(
            "PDF_LAYOUT_UNAVAILABLE",
            "El motor estructural PDF (Docling/docling-parse) no está disponible. Reintenta en modo rápido Poppler (READING_ORDER).",
        ) from exc
    for inicio, fin in _rangos_contiguos(seleccionado):
        def progreso(event):
            nonlocal completado, fase
            tipo = getattr(getattr(event, "kind", None), "value", "")
            if tipo == "phase_started":
                fase_evento = getattr(getattr(event, "phase", None), "value", "")
                fase = "INITIALIZING_MODELS" if fase_evento == "initialize" else "STRUCTURING_PAGES"
                informar(fase)
            elif tipo == "page_completed":
                completado += 1
                if not getattr(event, "success", False):
                    failures.append({"page": event.page_no, "reason": "DOCLING_PAGE_FAILED"})
                informar("STRUCTURING_PAGES", current_page=event.page_no)

        try:
            resultado = converter.convert(
                path,
                page_range=(inicio, fin),
                max_num_pages=max_document_pages,
                progress_callback=progreso,
            )
            for numero_pagina in range(inicio, fin + 1):
                texto, segmentos = _contenido_pagina(resultado.document, numero_pagina, len(segmentos_tabla) + 1)
                if texto:
                    texto_pagina[numero_pagina] = texto
                segmentos_tabla.extend(segmentos)
        except ErrorDominio as exc:
            if exc.code == "PDF_LAYOUT_UNAVAILABLE":
                raise
            raise ErrorDominio(
                "PDF_LAYOUT_UNAVAILABLE",
                exc.message or "El motor estructural PDF (Docling) no está disponible. Reintenta en modo rápido Poppler (READING_ORDER).",
            ) from exc
        except ImportError as exc:
            raise ErrorDominio(
                "PDF_LAYOUT_UNAVAILABLE",
                "Faltan dependencias de Docling en este entorno. Reintenta en modo rápido Poppler (READING_ORDER).",
            ) from exc
        except Exception as exc:
            failures.extend({"page": pagina, "reason": "DOCLING_CONVERSION_FAILED"} for pagina in range(inicio, fin + 1))
            informar("PARTIAL", error_type=type(exc).__name__)
            continue
    informar("PARTIAL" if failures else "COMPLETED")
    return {
        "pages": texto_pagina,
        "table_segments": segmentos_tabla,
        "failed_pages": sorted({elemento["page"] for elemento in failures}),
        "progress": {
            "stage": "PARTIAL" if failures else "COMPLETED",
            "requested_pages": seleccionado,
            "requested_count": len(seleccionado),
            "completed_count": completado,
            "table_count": len(segmentos_tabla),
            "failed_pages": sorted({elemento["page"] for elemento in failures}),
            "page_limit": MAX_PAGINAS_MAQUETACION_POR_TRABAJO,
            "engine": "Docling CPU",
            "requires_visual_review": True,
        },
    }
