"""Conversión DOCX y lectura conservadora de campos de cita OOXML."""

import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from thesis.servicios.errores import ErrorDominio


MAX_DOCX_BYTES = 20 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_PART_BYTES = 25 * 1024 * 1024
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PARTS = ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml")


def _cita(code: str, display: str, part: str, paragraph: int) -> dict | None:
    code = code.strip()
    if re.match(r"^CITATION\s", code, re.I):
        return {"kind": "WORD", "part_name": part, "paragraph_index": paragraph,
                "display_text": display, "field_code": code[:10000], "citation_items": []}
    if not re.match(r"^ADDIN\s+ZOTERO_ITEM\s+CSL_CITATION\b", code, re.I):
        return None
    elementos = []
    inicio = code.find("{")
    if inicio >= 0:
        try:
            datos, _ = json.JSONDecoder().raw_decode(code[inicio:])
            if isinstance(datos, dict) and isinstance(datos.get("citationItems"), list):
                elementos = [
                    {clave: elemento[clave] for clave in ("id", "locator", "label", "prefix", "suffix") if clave in elemento}
                    for elemento in datos["citationItems"] if isinstance(elemento, dict)
                ]
        except (ValueError, TypeError):
            pass
    return {"kind": "ZOTERO", "part_name": part, "paragraph_index": paragraph,
            "display_text": display, "field_code": code[:10000], "citation_items": elementos}


def _texto(node) -> str:
    return "".join(element.text or "" for element in node.iter(W + "t"))


def _citas_parrafo(paragraph, part: str, index: int) -> list[dict]:
    encontrado = []
    # Complex fields have begin/instruction/separate/result/end. Preserve their displayed text.
    stack = []
    for element in paragraph.iter():
        if element.tag == W + "fldSimple":
            cita = _cita(element.get(W + "instr", ""), _texto(element), part, index)
            if cita:
                encontrado.append(cita)
        elif element.tag == W + "fldChar":
            tipo_campo = element.get(W + "fldCharType")
            if tipo_campo == "begin":
                stack.append({"code": "", "display": "", "result": False})
            elif tipo_campo == "separate" and stack:
                stack[-1]["result"] = True
            elif tipo_campo == "end" and stack:
                campo = stack.pop()
                cita = _cita(campo["code"], campo["display"], part, index)
                if cita:
                    encontrado.append(cita)
        elif element.tag == W + "instrText" and stack:
            stack[-1]["code"] += element.text or ""
        elif element.tag == W + "t" and stack and stack[-1]["result"]:
            stack[-1]["display"] += element.text or ""
    return encontrado


def inspeccionar_docx(path: Path) -> list[dict]:
    try:
        with ZipFile(path) as archivo_comprimido:
            nombres = {entrada.filename: entrada for entrada in archivo_comprimido.infolist()}
            if "word/document.xml" not in nombres or "[Content_Types].xml" not in nombres:
                raise ErrorDominio("DOCX_UNREADABLE", "El archivo no contiene un documento Word OOXML")
            if (len(nombres) > 3000 or sum(entrada.file_size for entrada in nombres.values()) > MAX_UNCOMPRESSED_BYTES
                    or any(entrada.file_size > MAX_PART_BYTES for entrada in nombres.values())):
                raise ErrorDominio("DOCX_UNREADABLE", "El DOCX excede los límites de descompresión")
            citas = []
            for parte in PARTS:
                if parte not in nombres:
                    continue
                raiz = ET.fromstring(archivo_comprimido.read(parte))
                for indice, parrafo in enumerate(raiz.iter(W + "p"), start=1):
                    citas.extend(_citas_parrafo(parrafo, parte, indice))
            return citas
    except (BadZipFile, ET.ParseError, OSError, RuntimeError) as exc:
        raise ErrorDominio("DOCX_UNREADABLE", "No se pudo leer la estructura DOCX") from exc


def convertir_docx(path: Path) -> str:
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.document_converter import DocumentConverter

        documento = DocumentConverter(allowed_formats=[InputFormat.DOCX]).convert(path).document
        markdown = documento.export_to_markdown()
        if not markdown.strip():
            raise ValueError("Documento sin texto convertible")
        return markdown
    except (ImportError, ModuleNotFoundError) as exc:
        # La lectura del manuscrito no debe quedar bloqueada si la instalación
        # slim de Docling carece de su extra Office. Usa el extractor estructural
        # ligero ya requerido por el proyecto y marca imágenes sin simular OCR.
        try:
            return _convertir_docx_python(path)
        except Exception as fallback_exc:
            raise ErrorDominio("DOCX_UNAVAILABLE", "No hay un extractor DOCX funcional") from fallback_exc
    except Exception as exc:
        raise ErrorDominio("DOCX_UNREADABLE", "Docling no pudo convertir el DOCX") from exc


def _convertir_docx_python(path: Path) -> str:
    """Proyección Markdown conservadora de párrafos/tablas con python-docx."""
    from docx import Document

    documento = Document(path)
    bloques = []
    for elemento in documento.iter_inner_content():
        if elemento.__class__.__name__ == "Paragraph":
            texto = elemento.text.strip()
            nombre_estilo = elemento.style.name if elemento.style else ""
            if texto:
                if nombre_estilo == "Title":
                    texto = f"# {texto}"
                elif nombre_estilo.startswith("Heading ") and nombre_estilo.split()[-1].isdigit():
                    level = min(6, int(nombre_estilo.split()[-1]))
                    texto = f"{'#' * level} {texto}"
                elif nombre_estilo.startswith("List Bullet"):
                    texto = f"- {texto}"
                elif nombre_estilo.startswith("List Number"):
                    texto = f"1. {texto}"
                bloques.append(texto)
            nodos_imagen = elemento._p.xpath(".//wp:docPr")
            for imagen in nodos_imagen:
                etiqueta = imagen.get("name", "Imagen incorporada").replace("[", "(").replace("]", ")")
                bloques.append(f"[Imagen incorporada: {etiqueta}; texto de imagen no extraído]")
        else:
            filas = []
            for fila in elemento.rows:
                celdas = [celda.text.strip().replace("|", "\\|").replace("\n", "<br>") for celda in fila.cells]
                filas.append("| " + " | ".join(celdas) + " |")
            if filas:
                separator = "| " + " | ".join("---" for _ in elemento.rows[0].cells) + " |"
                filas.insert(1, separator)
                bloques.append("\n".join(filas))
    markdown = "\n\n".join(bloque for bloque in bloques if bloque.strip())
    if not markdown.strip():
        raise ErrorDominio("DOCX_UNREADABLE", "El documento no contiene texto o tablas convertibles")
    return markdown
