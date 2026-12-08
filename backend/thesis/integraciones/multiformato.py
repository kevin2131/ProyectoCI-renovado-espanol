"""Extracción estructural acotada para DOCX, PPTX y XLSX de fuentes del corpus.

No calcula fórmulas, no verifica afirmaciones y no convierte imágenes en texto.
El archivo original y su SHA-256 permanecen como artefacto canónico.
"""

import hashlib
import importlib.metadata
import zipfile
from pathlib import Path

from thesis.models.fuentes import SegmentoFuente
from thesis.servicios.errores import ErrorDominio


MAX_ARCHIVE_MEMBERS = 10_000
MAX_EXPANDED_BYTES = 500 * 1024 * 1024
MAX_MEMBER_BYTES = 100 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200


def _version(package: str) -> str:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _validar_paquete(path: Path, expected_main: str) -> None:
    try:
        with zipfile.ZipFile(path) as archivo_comprimido:
            infos = archivo_comprimido.infolist()
            if len(infos) > MAX_ARCHIVE_MEMBERS:
                raise ErrorDominio("DOCUMENT_LIMIT", "El paquete contiene demasiados elementos")
            if sum(elemento_en_curso.file_size for elemento_en_curso in infos) > MAX_EXPANDED_BYTES:
                raise ErrorDominio("DOCUMENT_LIMIT", "El tamaño expandido supera el límite")
            for elemento in infos:
                if elemento.file_size > MAX_MEMBER_BYTES or (elemento.compress_size == 0 and elemento.file_size > 0):
                    raise ErrorDominio("DOCUMENT_LIMIT", "Un elemento interno supera el límite permitido")
                if elemento.compress_size and elemento.file_size / elemento.compress_size > MAX_COMPRESSION_RATIO:
                    raise ErrorDominio("DOCUMENT_LIMIT", "El paquete excede la razón de compresión permitida")
            requerido = {"[Content_Types].xml", "_rels/.rels", expected_main}
            if not requerido.issubset(set(archivo_comprimido.namelist())):
                raise ErrorDominio("INVALID_DOCUMENT", "El archivo no tiene una estructura Office Open XML válida")
    except zipfile.BadZipFile as exc:
        raise ErrorDominio("INVALID_DOCUMENT", "El archivo Office no es un paquete ZIP válido") from exc


def _segmento(sequence: int, kind: str, locator: dict, text: str = "", *, method: str,
             version: str, metadata: dict | None = None) -> dict:
    return {
        "sequence_no": sequence, "kind": kind, "locator_json": locator, "text": text,
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "extraction_method": method, "extraction_version": version,
        "metadata_json": metadata or {},
    }


def _docx(path: Path) -> tuple[list[dict], dict]:
    _validar_paquete(path, "word/document.xml")
    from docx import Document

    version_local = _version("python-docx")
    doc = Document(path)
    segmentos: list[dict] = []
    numero_parrafo = 0
    numero_tabla = 0
    # python-docx exposes body children in original order through iter_inner_content.
    for elemento in doc.iter_inner_content():
        if hasattr(elemento, "text") and elemento.__class__.__name__ == "Paragraph":
            numero_parrafo += 1
            valor = elemento.text.strip()
            if valor:
                segmentos.append(_segmento(len(segmentos) + 1, SegmentoFuente.Kind.PARAGRAPH,
                                         {"paragraph": numero_parrafo, "style": elemento.style.name}, valor,
                                         method="PYTHON_DOCX", version=version_local))
    # Detectar imágenes incrustadas en este párrafo sin afirmar que se aplicó OCR.
            picture_nodes = elemento._p.xpath(".//wp:docPr")
            for indice_imagen, node in enumerate(picture_nodes, start=1):
                segmentos.append(_segmento(len(segmentos) + 1, SegmentoFuente.Kind.IMAGE_REFERENCE,
                                         {"paragraph": numero_parrafo, "image_in_paragraph": indice_imagen},
                                         method="PYTHON_DOCX", version=version_local,
                                         metadata={"image_name": node.get("name", ""), "ocr_performed": False}))
        else:
            numero_tabla += 1
            for numero_fila, fila in enumerate(elemento.rows, start=1):
                valores = [celda.text.strip() for celda in fila.cells]
                texto = " | ".join(valores).strip(" |")
                if texto:
                    segmentos.append(_segmento(len(segmentos) + 1, SegmentoFuente.Kind.TABLE,
                                             {"table": numero_tabla, "row": numero_fila,
                                              "cell_count": len(valores)}, texto,
                                             method="PYTHON_DOCX", version=version_local,
                                             metadata={"cells": valores}))
    return segmentos, {"paragraphs_seen": numero_parrafo, "tables_seen": numero_tabla,
                      "images_ocr": False, "parser": "python-docx", "parser_version": version_local}


def _pptx(path: Path) -> tuple[list[dict], dict]:
    _validar_paquete(path, "ppt/presentation.xml")
    from pptx import Presentation

    version_local = _version("python-pptx")
    presentation = Presentation(path)
    segmentos: list[dict] = []
    for slide_no, slide in enumerate(presentation.slides, start=1):
        for shape_no, shape in enumerate(slide.shapes, start=1):
            if shape.shape_type == 13:  # MSO_SHAPE_TYPE.PICTURE; avoid enum-version coupling.
                segmentos.append(_segmento(len(segmentos) + 1, SegmentoFuente.Kind.IMAGE_REFERENCE,
                                         {"slide": slide_no, "shape": shape_no}, method="PYTHON_PPTX",
                                         version=version_local, metadata={"image_name": shape.name, "ocr_performed": False}))
            if getattr(shape, "has_table", False):
                for numero_fila, fila in enumerate(shape.table.rows, start=1):
                    valores = [celda.text.strip() for celda in fila.cells]
                    texto = " | ".join(valores).strip(" |")
                    if texto:
                        segmentos.append(_segmento(len(segmentos) + 1, SegmentoFuente.Kind.TABLE,
                                                 {"slide": slide_no, "shape": shape_no, "row": numero_fila,
                                                  "cell_count": len(valores)}, texto,
                                                 method="PYTHON_PPTX", version=version_local,
                                                 metadata={"cells": valores}))
            elif getattr(shape, "has_text_frame", False):
                texto = shape.text.strip()
                if texto:
                    segmentos.append(_segmento(len(segmentos) + 1, SegmentoFuente.Kind.SLIDE_TEXT,
                                             {"slide": slide_no, "shape": shape_no,
                                              "shape_name": shape.name}, texto,
                                             method="PYTHON_PPTX", version=version_local))
    return segmentos, {"slides_seen": len(presentation.slides), "parser": "python-pptx",
                      "parser_version": version_local, "images_ocr": False}


def _xlsx(path: Path) -> tuple[list[dict], dict]:
    _validar_paquete(path, "xl/workbook.xml")
    import openpyxl

    version_local = _version("openpyxl")
    formulas_book = openpyxl.load_workbook(path, read_only=False, data_only=False, keep_links=False)
    valores_libro = openpyxl.load_workbook(path, read_only=False, data_only=True, keep_links=False)
    segmentos: list[dict] = []
    formulas_seen = 0
    images_seen = 0
    try:
        for hoja in formulas_book.worksheets:
            valores_hoja = valores_libro[hoja.title]
            for fila in hoja.iter_rows():
                valores = []
                celdas = []
                for celda in fila:
                    formula_o_valor = celda.value
                    if formula_o_valor is None:
                        continue
                    valor_en_cache = valores_hoja[celda.coordinate].value
                    is_formula = isinstance(formula_o_valor, str) and formula_o_valor.startswith("=")
                    formulas_seen += int(is_formula)
                    valores.append(f"{celda.coordinate}: {formula_o_valor}")
                    celdas.append({"cell": celda.coordinate, "value_or_formula": formula_o_valor,
                                  "is_formula": is_formula,
                                  "cached_value": valor_en_cache if is_formula else None,
                                  "cached_value_available": valor_en_cache is not None if is_formula else None})
                if valores:
                    segmentos.append(_segmento(len(segmentos) + 1, SegmentoFuente.Kind.SPREADSHEET_ROW,
                                             {"sheet": hoja.title, "row": fila[0].row,
                                              "cell_range": f"{fila[0].coordinate}:{fila[-1].coordinate}"},
                                             " | ".join(valores), method="OPENPYXL", version=version_local,
                                             metadata={"cells": celdas, "formula_values_recalculated": False}))
            for numero_imagen, imagen in enumerate(getattr(hoja, "_images", []), start=1):
                images_seen += 1
                anclaje = getattr(imagen, "anchor", None)
                marker = getattr(anclaje, "_from", None)
                localizador = {"sheet": hoja.title, "image": numero_imagen}
                if marker is not None:
                    localizador.update({"cell_anchor": f"{openpyxl.utils.get_column_letter(marker.col + 1)}{marker.row + 1}"})
                segmentos.append(_segmento(len(segmentos) + 1, SegmentoFuente.Kind.IMAGE_REFERENCE,
                                         localizador, method="OPENPYXL", version=version_local,
                                         metadata={"image_format": getattr(imagen, "format", None), "ocr_performed": False}))
    finally:
        formulas_book.close()
        valores_libro.close()
    return segmentos, {"sheets_seen": len(formulas_book.worksheets), "formulas_seen": formulas_seen,
                      "images_seen": images_seen, "formula_values_recalculated": False,
                      "parser": "openpyxl", "parser_version": version_local, "images_ocr": False}


def extraer_documento_ofimatica(path: Path, extension: str) -> tuple[list[dict], dict]:
    parsers = {".docx": _docx, ".pptx": _pptx, ".xlsx": _xlsx}
    parser = parsers.get(extension.lower())
    if parser is None:
        raise ErrorDominio("UNSUPPORTED_FORMAT", "Formato no admitido")
    segmentos, details = parser(path)
    if not any(segmento["text"].strip() for segmento in segmentos):
        details["extraction_state"] = "NO_TEXT"
    else:
        details["extraction_state"] = "EXTRACTED"
    details["segments_count"] = len(segmentos)
    return segmentos, details
