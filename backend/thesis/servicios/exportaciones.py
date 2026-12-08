"""Exportación editable de las revisiones existentes del proyecto."""

from io import BytesIO
import re
from docx import Document
from docx.enum.section import WD_SECTION
from docx.shared import Cm, Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from thesis.models import (
    Chapter,
    ChapterDocument,
    ChapterRevision,
    ConsistencyRow,
    ResearchFigureVersion,
    ResearchProfile,
    ResearchTableRecipeVersion,
    ResearchVariable,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.decisiones_propuesta_ia import ENCABEZADOS_FORMALES_UTP, encabezado_formal_paso
from thesis.servicios.documentos_capitulo import PASOS_SIN_HOJA_DOCUMENTAL, filtrar_bloques_sin_punto_cero
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.citas_ieee import _referencia_texto, construir_ieee_cita_view
from thesis.servicios.pasos import CHAPTER_STEPS
from thesis.servicios.preliminares import _fusionar_preliminares
from thesis.catalogo_pasos import CATALOGO_PASOS, TITULOS_CAPITULO
from thesis.servicios.almacenamiento_archivos import ErrorIntegridadArchivo, materializar_archivo


EXPORT_STYLES = {"APA_7", "IEEE"}
EXPORT_PROFILES = {"TRABAJO", "UTP_SISTEMAS"}
_PREFIJO_PASO_INTERNO_RE = re.compile(r"^(P\d{2})\.\s*(.*)$")


def _sanear_encabezado_docx(texto: str) -> str:
    """Reemplaza cualquier prefijo interno P0X. legado por su subtítulo formal UTP."""
    limpio = str(texto or "").strip()
    coinc = _PREFIJO_PASO_INTERNO_RE.match(limpio)
    if not coinc:
        return limpio
    codigo = coinc.group(1)
    if codigo in ENCABEZADOS_FORMALES_UTP:
        return ENCABEZADOS_FORMALES_UTP[codigo]
    resto = coinc.group(2).strip()
    return resto or limpio
_INLINE_MD_RE = re.compile(r"\*\*([^*\n]+)\*\*|(?<!\*)\*([^*\n]+)\*(?!\*)|`([^`\n]+)`|==([^=\n]+)==")
_MERMAID_PREFIJO_RE = re.compile(
    r"^(graph|flowchart|sequenceDiagram|classDiagram|stateDiagram(?:-v2)?|erDiagram|mindmap|gantt|journey|pie)\b",
    re.IGNORECASE,
)
_MERMAID_NODO_RE = re.compile(
    r'([A-Za-z_][A-Za-z0-9_-]*)\s*(?:\(\(([^)]+)\)\)|\[(?:"([^"]+)"|([^\]]+))\]|\(([^)]+)\)|\{([^}]+)\})'
)
_MERMAID_FLECHA_RE = re.compile(
    r"\s*(?:-->\|([^|]+)\||-\.->\|([^|]+)\||==+>\|([^|]+)\||--+\|([^|]+)\|-->|--\s+([^-][^>\n]+?)\s+-->|-\.\s+([^\n]+?)\s+\.->|-->|-.->|==>)\s*"
)


def _configurar_estilo(document: Document, style: str | None) -> None:
    """Aplica APA/IEEE explícitos o conserva el perfil legado si se omite estilo."""
    if style is not None and style not in EXPORT_STYLES:
        raise ErrorDominio("VALIDATION_ERROR", "El estilo debe ser APA_7 o IEEE")
    seccion = document.sections[0]
    seccion.page_width = Cm(21)
    seccion.page_height = Cm(29.7)
    if style is None:
        seccion.left_margin = Cm(3)
        seccion.right_margin = Cm(2.5)
        seccion.top_margin = Cm(2.5)
        seccion.bottom_margin = Cm(3)
        for nombre_estilo in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3", "Heading 4",
                           "Heading 5", "Heading 6", "List Bullet", "List Number", "Quote"):
            try:
                paragraph_style = document.styles[nombre_estilo]
            except KeyError:
                continue
            paragraph_style.font.name = "Arial"
            paragraph_style.font.size = Pt(11)
            paragraph_style.paragraph_format.line_spacing = 2
        return
    if style == "APA_7":
        seccion.left_margin = seccion.right_margin = Cm(2.54)
        seccion.top_margin = seccion.bottom_margin = Cm(2.54)
        nombre_fuente, tamano_fuente, spacing, first_indent = "Times New Roman", 12, 2, Cm(1.27)
    else:
        seccion.left_margin = seccion.right_margin = Cm(1.6)
        seccion.top_margin = seccion.bottom_margin = Cm(1.9)
        nombre_fuente, tamano_fuente, spacing, first_indent = "Times New Roman", 10, 1, Cm(0)
    for nombre_estilo in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3", "Heading 4",
                       "Heading 5", "Heading 6", "List Bullet", "List Number", "Quote"):
        try:
            paragraph_style = document.styles[nombre_estilo]
        except KeyError:
            continue
        paragraph_style.font.name = nombre_fuente
        paragraph_style.font.size = Pt(tamano_fuente)
        paragraph_style.paragraph_format.line_spacing = spacing
        paragraph_style.paragraph_format.space_after = Pt(0 if style == "APA_7" else 4)
        paragraph_style.paragraph_format.keep_with_next = nombre_estilo.startswith("Heading")
        if style == "APA_7" and nombre_estilo == "Normal":
            paragraph_style.paragraph_format.first_line_indent = first_indent
        elif style == "IEEE" and nombre_estilo == "Normal":
            paragraph_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    estilo_titulo = document.styles["Title"]
    estilo_titulo.font.size = Pt(24 if style == "IEEE" else 12)
    estilo_titulo.font.bold = True
    estilo_titulo.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if style == "IEEE":
        for nombre_encabezado in ("Heading 1", "Heading 2", "Heading 3"):
            heading_style = document.styles[nombre_encabezado]
            heading_style.font.size = Pt(10)
            heading_style.font.bold = True
            heading_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER if nombre_encabezado == "Heading 1" else WD_ALIGN_PARAGRAPH.LEFT
    else:
        document.styles["Heading 1"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        document.styles["Heading 2"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if style == "APA_7":
        encabezado = seccion.header.paragraphs[0]
        encabezado.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run = encabezado.add_run()
        campo = OxmlElement("w:fldSimple")
        campo.set("instr", "PAGE")
        run._r.addnext(campo)


def _iniciar_columnas_ieee(document: Document) -> None:
    """Starts the two-column body after the full-width chapter heading."""
    seccion = document.add_section(WD_SECTION.CONTINUOUS)
    seccion.page_width = Cm(21)
    seccion.page_height = Cm(29.7)
    seccion.left_margin = seccion.right_margin = Cm(1.6)
    seccion.top_margin = seccion.bottom_margin = Cm(1.9)
    existente = seccion._sectPr.xpath("./w:cols")
    columnas = existente[0] if existente else OxmlElement("w:cols")
    columnas.set("num", "2")
    columnas.set("space", "360")
    if not existente:
        seccion._sectPr.append(columnas)


def _apa_autor_anio(reference: dict) -> str:
    autores = reference.get("authors")
    if not isinstance(autores, list):
        autores = []
    nombres = [str(autor).strip() for autor in autores if str(autor).strip()]
    anio = str(reference.get("publication_year") or "s. f.")
    surnames = [_apellido_apa(autor) for autor in nombres]
    if not nombres:
        texto_autor = str(reference.get("title") or "Autor no identificado")
    elif len(nombres) == 1:
        texto_autor = surnames[0]
    elif len(nombres) == 2:
        texto_autor = f"{surnames[0]} & {surnames[1]}"
    else:
        texto_autor = f"{surnames[0]} et al."
    return f"({texto_autor}, {anio})"


_PARTICULAS_APELLIDO = {"de", "del", "la", "las", "los", "da", "do", "dos", "das", "van", "von"}
_CONECTORES_ORG = {"of", "for", "and", "the", "in", "on", "to", "para", "por", "el", "en"}


def _es_inicial(token: str) -> bool:
    return token.endswith(".") or len(token) == 1


def _apellido_apa(author: str) -> str:
    limpio = author.strip()
    if not limpio:
        return ""
    if "," in limpio:
        return limpio.split(",", 1)[0].strip()
    partes = limpio.split()
    if len(partes) <= 1:
        return limpio
    if (
        len(partes) == 4
        and all(not _es_inicial(p) for p in partes)
        and all(p.lower() not in (_PARTICULAS_APELLIDO | _CONECTORES_ORG | {"y"}) for p in partes)
        and all(p[0].isupper() for p in partes)
    ):
        return f"{partes[2]} {partes[3]}"
    idx = len(partes) - 1
    if idx >= 2 and partes[idx - 1].lower() == "y":
        idx -= 2
    while idx > 1 and partes[idx - 1].lower() in _PARTICULAS_APELLIDO:
        idx -= 1
    return " ".join(partes[idx:])


def _apa_referencia(reference: dict) -> tuple[str, list[str]]:
    autores = reference.get("authors")
    nombres = [str(autor).strip() for autor in autores if str(autor).strip()] if isinstance(autores, list) else []
    titulo = str(reference.get("title") or "").strip()
    medio_publicacion = str(reference.get("publication_venue") or "").strip()
    anio = str(reference.get("publication_year") or "s. f.")
    doi = str(reference.get("doi") or "").strip()
    url = str(reference.get("url") or "").strip()
    faltantes = [campo for campo, valor in (("authors", nombres), ("title", titulo), ("publication_venue", medio_publicacion)) if not valor]
    texto_autor = ", ".join(nombres) if nombres else "Autor no identificado"
    texto_fuente = medio_publicacion or "Fuente o publicación no registrada"
    localizador = (doi if doi.startswith("https://doi.org/") else f"https://doi.org/{doi}") if doi else url
    return f"{texto_autor} ({anio}). {titulo or '[Título no registrado]'}. {texto_fuente}. {localizador}".strip(), faltantes


def _resolver_revision_artefactos(project, revision) -> dict:
    from thesis.servicios.artefactos_documentales import (
        _cargar_versiones_artefactos, validar_documento_artefactos,
    )

    manifiesto = validar_documento_artefactos(project, revision.content_tree)
    table_ids = [
        elemento["artifact_version_id"] for elemento in manifiesto if elemento["type"] == "data_table"
    ]
    figure_ids = [
        elemento["artifact_version_id"] for elemento in manifiesto if elemento["type"] == "figure"
    ]
    tablas, figuras = _cargar_versiones_artefactos(project.pk, table_ids, figure_ids)
    resultado = {}
    for elemento in manifiesto:
        if elemento["type"] == "data_table":
            version_local = tablas[str(elemento["artifact_version_id"])]
            resultado[elemento["block_id"]] = {"result": version_local.result_json}
        else:
            version_local = figuras[str(elemento["artifact_version_id"])]
            resultado[elemento["block_id"]] = {
                "storage_key": version_local.storage_key,
                "output_sha256": version_local.output_sha256,
                "size_bytes": version_local.size_bytes,
                "accessibility": version_local.accessibility_json,
            }
    return resultado


def _agregar_markdown(document: Document, content: str) -> None:
    """Conserva el texto redactado; solo interpreta encabezados y listas simples."""
    for linea_cruda in content.splitlines():
        linea = linea_cruda.strip()
        if not linea:
            continue
        if linea.startswith("# "):
            document.add_heading(linea[2:].strip(), level=3)
        elif linea.startswith("## "):
            document.add_heading(linea[3:].strip(), level=4)
        elif linea.startswith(("- ", "* ")):
            document.add_paragraph(linea[2:].strip(), style="List Bullet")
        else:
            document.add_paragraph(linea)


def _agregar_artefacto(document: Document, block: dict, artifacts: dict, figure_width=Inches(6.0), style="APA_7") -> None:
    resuelto = artifacts.get(block["id"])
    if resuelto is None:
        raise ErrorDominio("ARTIFACT_MANIFEST_INVALID", "El bloque no cuenta con un artefacto congelado")
    if style is None:
        document.add_paragraph(block["caption"])
    if block["type"] == "data_table":
        if style is not None:
            pie = document.add_paragraph(f"Tabla. {block['caption']}", style="Caption")
            pie.paragraph_format.keep_with_next = True
        resultado = resuelto["result"]
        columnas, filas = resultado["columns"], resultado["rows"]
        tabla = document.add_table(rows=1, cols=len(columnas))
        tabla.style = "Table Grid"
        for celda, etiqueta in zip(tabla.rows[0].cells, columnas):
            celda.text = str(etiqueta)
        for fila in filas:
            celdas = tabla.add_row().cells
            for celda, columna in zip(celdas, columnas):
                valor = fila.get(columna)
                celda.text = "" if valor is None else str(valor)
        if resultado.get("truncated"):
            document.add_paragraph(
                f"Nota: la receta coincidió con {resultado.get('matched_row_count')} filas; "
                f"se muestran {resultado.get('row_count')} filas congeladas."
            )
    else:
        if style == "APA_7":
            pie = document.add_paragraph(f"Figura. {block['caption']}", style="Caption")
            pie.paragraph_format.keep_with_next = True
        parrafo = document.add_paragraph()
        run = parrafo.add_run()
        try:
            with materializar_archivo(
                resuelto["storage_key"], sha256_esperado=resuelto["output_sha256"],
                tamano_esperado=resuelto["size_bytes"],
            ) as ruta_png:
                picture = run.add_picture(str(ruta_png), width=figure_width)
        except (ErrorIntegridadArchivo, OSError, ValueError) as exc:
            raise ErrorDominio("ARTIFACT_HASH_MISMATCH", "Los bytes de figura del export no coinciden") from exc
        picture._inline.docPr.set("descr", resuelto.get("accessibility", {}).get("alt_text", block["caption"]))
        if style == "IEEE":
            document.add_paragraph(f"Fig.: {block['caption']}", style="Caption")


def _aplicar_fuente_docx(run, estilo: dict | None) -> None:
    if not estilo:
        return
    familia = estilo.get("font_family")
    if familia:
        run.font.name = familia
        run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), familia)
    if estilo.get("font_size_pt") is not None:
        run.font.size = Pt(estilo["font_size_pt"])


def _agregar_fragmento_docx(parrafo, texto: str, estilos: list[dict], offset: int,
                            *, negrita=False, cursiva=False, codigo=False, resaltar=False) -> None:
    if not texto:
        return
    limites = {0, len(texto)}
    for estilo in estilos:
        inicio = max(0, estilo["start"] - offset)
        fin = min(len(texto), estilo["end"] - offset)
        if inicio < fin:
            limites.update((inicio, fin))
    cortes = sorted(limites)
    for inicio, fin in zip(cortes, cortes[1:]):
        if inicio == fin:
            continue
        posicion = offset + inicio
        estilo_activo = next(
            (estilo for estilo in estilos if estilo["start"] <= posicion < estilo["end"]),
            None,
        )
        run = parrafo.add_run(texto[inicio:fin])
        run.bold = negrita
        run.italic = cursiva
        if codigo:
            run.font.name = "Courier New"
        if resaltar:
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
        _aplicar_fuente_docx(run, estilo_activo)


def _agregar_runs_markdown(parrafo, texto: str, estilos: list[dict] | None = None, offset: int = 0) -> None:
    """Convierte **negrita**, *cursiva* y `código` en runs reales de Word sin dejar sintaxis cruda."""
    if not texto:
        return
    estilos = estilos or []
    cursor = 0
    cursor_visible = offset
    for coincidencia in _INLINE_MD_RE.finditer(texto):
        inicio, fin = coincidencia.span()
        if inicio > cursor:
            fragmento = texto[cursor:inicio]
            _agregar_fragmento_docx(parrafo, fragmento, estilos, cursor_visible)
            cursor_visible += len(fragmento)
        if coincidencia.group(1) is not None:
            fragmento = coincidencia.group(1)
            _agregar_fragmento_docx(parrafo, fragmento, estilos, cursor_visible, negrita=True)
        elif coincidencia.group(2) is not None:
            fragmento = coincidencia.group(2)
            _agregar_fragmento_docx(parrafo, fragmento, estilos, cursor_visible, cursiva=True)
        elif coincidencia.group(3) is not None:
            fragmento = coincidencia.group(3)
            _agregar_fragmento_docx(parrafo, fragmento, estilos, cursor_visible, codigo=True)
        elif coincidencia.group(4) is not None:
            fragmento = coincidencia.group(4)
            _agregar_fragmento_docx(parrafo, fragmento, estilos, cursor_visible, resaltar=True)
        cursor_visible += len(fragmento)
        cursor = fin
    if cursor < len(texto):
        _agregar_fragmento_docx(parrafo, texto[cursor:], estilos, cursor_visible)


def _estilos_para_elemento(bloque: dict, indice: int | None = None) -> list[dict]:
    if indice is None:
        return bloque.get("text_styles", [])
    return [
        {clave: valor for clave, valor in estilo.items() if clave != "item_index"}
        for estilo in bloque.get("text_styles", [])
        if estilo.get("item_index") == indice
    ]


def _agregar_encabezado_con_estilos(document, bloque: dict) -> None:
    texto = _sanear_encabezado_docx(bloque["text"])
    parrafo = document.add_paragraph(style=f"Heading {bloque['level']}")
    _agregar_runs_markdown(parrafo, texto, bloque.get("text_styles", []))


def _es_codigo_mermaid(texto: str) -> bool:
    return bool(_MERMAID_PREFIJO_RE.match((texto or "").strip()))


def _limpiar_etiqueta_mermaid(crudo: str) -> str:
    return " ".join(str(crudo or "").replace("<br/>", " ").replace("<br>", " ").split()).strip().strip('"')


def _registrar_nodos_mermaid(segmento: str, nodos: dict[str, str], grupo_actual: str | None, grupos: dict[str, list[str]]) -> str:
    encontrado_id = None
    for match in _MERMAID_NODO_RE.finditer(segmento):
        nid = match.group(1)
        etiqueta = next((g for g in match.groups()[1:] if g is not None), nid)
        etiqueta_limpia = _limpiar_etiqueta_mermaid(etiqueta)
        if etiqueta_limpia:
            nodos[nid] = etiqueta_limpia
        encontrado_id = encontrado_id or nid
        if grupo_actual:
            lista = grupos.setdefault(grupo_actual, [])
            if nid not in lista:
                lista.append(nid)
    if encontrado_id:
        return encontrado_id
    limpio = _limpiar_etiqueta_mermaid(segmento)
    if limpio:
        if grupo_actual and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", limpio):
            lista = grupos.setdefault(grupo_actual, [])
            if limpio not in lista:
                lista.append(limpio)
        return limpio
    return ""


def _agregar_bloque_mermaid_docx(document: Document, codigo: str) -> None:
    """Renderiza bloques Mermaid como figura conceptual estructurada sin volcar sintaxis cruda."""
    lineas = [ln.strip() for ln in (codigo or "").splitlines() if ln.strip() and not ln.strip().startswith("%%")]
    tipo = lineas[0] if lineas else "Diagrama conceptual"
    nodos: dict[str, str] = {}
    grupos: dict[str, list[str]] = {}
    relaciones: list[tuple[str, str, str]] = []
    grupo_actual: str | None = None

    for linea in lineas[1:]:
        if linea.lower().startswith("subgraph "):
            cab = linea[9:].strip()
            bracket = re.search(r'\[(?:"([^"]+)"|([^\]]+))\]', cab)
            nombre_grupo = _limpiar_etiqueta_mermaid((bracket.group(1) or bracket.group(2)) if bracket else cab)
            grupo_actual = nombre_grupo or "Bloque"
            grupos.setdefault(grupo_actual, [])
            continue
        if linea.lower() == "end":
            grupo_actual = None
            continue
        if linea.lower().startswith(("style ", "classdef ", "class ", "linkstyle ", "direction ")):
            continue
        flecha = _MERMAID_FLECHA_RE.search(linea)
        if flecha:
            izq = linea[:flecha.start()].strip()
            der = linea[flecha.end():].strip()
            etq = _limpiar_etiqueta_mermaid(next((g for g in flecha.groups() if g), ""))
            id_izq = _registrar_nodos_mermaid(izq, nodos, grupo_actual, grupos)
            id_der = _registrar_nodos_mermaid(der, nodos, grupo_actual, grupos)
            if id_izq and id_der:
                relaciones.append((id_izq, etq, id_der))
        else:
            _registrar_nodos_mermaid(linea, nodos, grupo_actual, grupos)

    tabla = document.add_table(rows=2, cols=1)
    tabla.style = "Table Grid"
    celda_cab = tabla.rows[0].cells[0]
    p_cab = celda_cab.paragraphs[0]
    run_cab = p_cab.add_run(f"Figura · Diagrama conceptual ({tipo.split()[0]})")
    run_cab.bold = True

    celda_cuerpo = tabla.rows[1].cells[0]
    p_intro = celda_cuerpo.paragraphs[0]
    if grupos:
        r_g = p_intro.add_run("Componentes del modelo:")
        r_g.bold = True
        for nombre_g, ids in grupos.items():
            etiquetas = [nodos.get(i, i) for i in ids if nodos.get(i, i)]
            if etiquetas:
                celda_cuerpo.add_paragraph(f"• {nombre_g}: {'; '.join(etiquetas)}")
    elif nodos:
        r_n = p_intro.add_run("Nodos principales: ")
        r_n.bold = True
        p_intro.add_run("; ".join(nodos.values()))

    if relaciones:
        p_rel_tit = celda_cuerpo.add_paragraph() if (grupos or nodos) else p_intro
        r_rel = p_rel_tit.add_run("Relaciones estructurales:")
        r_rel.bold = True
        for src_id, lbl, dst_id in relaciones[:24]:
            src_txt = nodos.get(src_id, src_id)
            dst_txt = nodos.get(dst_id, dst_id)
            flecha_txt = f" —({lbl})→ " if lbl else " → "
            celda_cuerpo.add_paragraph(f"• {src_txt}{flecha_txt}{dst_txt}")
    elif not grupos and not nodos:
        p_intro.add_run("Diagrama conceptual registrado en el proyecto.")

    p_nota = celda_cuerpo.add_paragraph()
    r_nota = p_nota.add_run(
        "Nota: Representación estructural generada automáticamente; la versión vectorial SVG/PNG puede descargarse desde el editor."
    )
    r_nota.italic = True


def _agregar_contenido_arbol(document: Document, content_tree: dict, artifacts: dict | None = None,
                         figure_width=Inches(6.0), style="APA_7") -> None:
    """Renderiza el árbol v1 congelado sin reinterpretar texto plano como sintaxis Markdown."""
    for bloque in content_tree.get("blocks", []):
        tipo = bloque["type"]
        if tipo == "heading":
            _agregar_encabezado_con_estilos(document, bloque)
        elif tipo == "paragraph":
            parrafo = document.add_paragraph()
            _agregar_runs_markdown(parrafo, bloque["text"], _estilos_para_elemento(bloque))
        elif tipo == "blockquote":
            parrafo = document.add_paragraph(style="Quote")
            _agregar_runs_markdown(parrafo, bloque["text"], _estilos_para_elemento(bloque))
        elif tipo == "code_block":
            if _es_codigo_mermaid(bloque["text"]):
                _agregar_bloque_mermaid_docx(document, bloque["text"])
            else:
                parrafo = document.add_paragraph()
                _agregar_fragmento_docx(
                    parrafo, bloque["text"], bloque.get("text_styles", []), 0, codigo=True,
                )
        elif tipo == "bullet_list":
            for indice, elemento in enumerate(bloque["items"]):
                parrafo = document.add_paragraph(style="List Bullet")
                _agregar_runs_markdown(parrafo, elemento, _estilos_para_elemento(bloque, indice))
        elif tipo == "ordered_list":
            for indice, elemento in enumerate(bloque["items"]):
                parrafo = document.add_paragraph(style="List Number")
                _agregar_runs_markdown(parrafo, elemento, _estilos_para_elemento(bloque, indice))
        elif tipo in {"data_table", "figure"}:
            _agregar_artefacto(document, bloque, artifacts or {}, figure_width, style)


def _espacio_previo_cita(texto: str, cursor_local: int, posicion: int) -> str:
    if posicion <= 0 or posicion > len(texto):
        return ""
    anterior = texto[posicion - 1]
    if anterior.isspace() or anterior in "([¿¡":
        return ""
    if posicion > cursor_local:
        return " "
    return ""


def _espacio_posterior_cita(texto: str, posicion: int) -> str:
    if posicion < 0 or posicion >= len(texto):
        return ""
    siguiente = texto[posicion]
    if siguiente.isspace() or siguiente in ".,;:)?!\"'":
        return ""
    return " "


def _render_referencias_ieee(document: Document, referencias_ordenadas: list[dict], notice: str | None = None) -> None:
    if not referencias_ordenadas:
        return
    document.add_heading("Referencias", level=1)
    if notice:
        document.add_paragraph(notice)
    for item in referencias_ordenadas:
        texto_ref, faltantes = _referencia_texto(item["number"], item["reference"])
        parrafo = document.add_paragraph(texto_ref)
        if faltantes:
            parrafo.add_run(f" [Metadatos incompletos: {', '.join(faltantes)}]")


def _render_referencias_apa(document: Document, referencias_dict: dict[str, dict]) -> None:
    if not referencias_dict:
        return
    document.add_heading("Referencias", level=1)
    referencias = sorted(referencias_dict.values(), key=lambda ref: (
        ", ".join(str(autor) for autor in ref.get("authors", []))
        if isinstance(ref.get("authors"), list) else "",
        str(ref.get("publication_year") or ""),
        str(ref.get("title") or "").casefold(),
    ))
    for ref in referencias:
        texto, faltantes = _apa_referencia(ref)
        parrafo = document.add_paragraph(texto)
        parrafo.paragraph_format.left_indent = Cm(1.27)
        parrafo.paragraph_format.first_line_indent = Cm(-1.27)
        if faltantes:
            parrafo.add_run(f" [Metadatos por completar: {', '.join(faltantes)}]")


def _agregar_contenido_arbol_con_ieee(
    document: Document,
    content_tree: dict,
    citation_view: dict,
    artifacts: dict | None = None,
    figure_width=Inches(6.0),
    *,
    incluir_referencias: bool = True,
    mapa_numeros_ieee: dict[str, int] | None = None,
    referencias_globales: dict[str, dict] | None = None,
) -> None:
    """Inserta marcadores IEEE en párrafos y listas, añadiendo referencias desde metadatos congelados."""
    referencias_locales = {item["source_id"]: item["reference"] for item in citation_view.get("references", [])}
    mapa_efectivo = (
        mapa_numeros_ieee
        if mapa_numeros_ieee is not None
        else {item["source_id"]: item["number"] for item in citation_view.get("references", [])}
    )
    marcas_por_bloque = {}
    for marca in citation_view["marks"]:
        marcas_por_bloque.setdefault(marca["block_id"], []).append(marca)
    for marcas in marcas_por_bloque.values():
        marcas.sort(key=lambda marca: marca["position"])

    for bloque in content_tree.get("blocks", []):
        tipo = bloque["type"]
        if tipo == "paragraph" and marcas_por_bloque.get(bloque["id"]):
            parrafo = document.add_paragraph()
            texto = bloque["text"]
            cursor_local = 0
            for marca in marcas_por_bloque[bloque["id"]]:
                posicion = marca["position"]
                _agregar_runs_markdown(
                    parrafo, texto[cursor_local:posicion],
                    _estilos_para_elemento(bloque), cursor_local,
                )
                nums = []
                for sid in marca.get("source_ids", []):
                    if sid not in mapa_efectivo:
                        mapa_efectivo[sid] = len(mapa_efectivo) + 1
                    if referencias_globales is not None and sid in referencias_locales:
                        referencias_globales.setdefault(sid, referencias_locales[sid])
                    nums.append(mapa_efectivo[sid])
                etiqueta = ", ".join(f"[{n}]" for n in nums) if mapa_numeros_ieee is not None else marca["citation_text"]
                prefijo = _espacio_previo_cita(texto, cursor_local, posicion)
                sufijo = _espacio_posterior_cita(texto, posicion)
                parrafo.add_run(f"{prefijo}{etiqueta}{sufijo}")
                cursor_local = posicion
            _agregar_runs_markdown(
                parrafo, texto[cursor_local:], _estilos_para_elemento(bloque), cursor_local,
            )
        elif tipo == "paragraph":
            parrafo = document.add_paragraph()
            _agregar_runs_markdown(parrafo, bloque["text"], _estilos_para_elemento(bloque))
        elif tipo == "heading":
            _agregar_encabezado_con_estilos(document, bloque)
        elif tipo == "blockquote":
            parrafo = document.add_paragraph(style="Quote")
            _agregar_runs_markdown(parrafo, bloque["text"], _estilos_para_elemento(bloque))
        elif tipo == "code_block":
            if _es_codigo_mermaid(bloque["text"]):
                _agregar_bloque_mermaid_docx(document, bloque["text"])
            else:
                parrafo = document.add_paragraph()
                _agregar_fragmento_docx(
                    parrafo, bloque["text"], bloque.get("text_styles", []), 0, codigo=True,
                )
        elif tipo == "bullet_list":
            for indice, elemento in enumerate(bloque["items"]):
                parrafo = document.add_paragraph(style="List Bullet")
                _agregar_runs_markdown(parrafo, elemento, _estilos_para_elemento(bloque, indice))
        elif tipo == "ordered_list":
            for indice, elemento in enumerate(bloque["items"]):
                parrafo = document.add_paragraph(style="List Number")
                _agregar_runs_markdown(parrafo, elemento, _estilos_para_elemento(bloque, indice))
        elif tipo in {"data_table", "figure"}:
            _agregar_artefacto(document, bloque, artifacts or {}, figure_width, "IEEE")

    if incluir_referencias and (citation_view["references"] or (mapa_efectivo and referencias_locales)):
        refs_para_pintar = [
            {"number": num, "reference": referencias_locales[sid]}
            for sid, num in sorted(mapa_efectivo.items(), key=lambda par: par[1])
            if sid in referencias_locales
        ]
        notice = citation_view.get("notice") or "La numeración y el formato se generan desde metadatos congelados; revise el tipo documental y la referencia antes de entregar."
        _render_referencias_ieee(document, refs_para_pintar, notice=notice)


def _agregar_contenido_arbol_con_apa(
    document: Document,
    content_tree: dict,
    citation_view: dict,
    artifacts: dict | None = None,
    figure_width=Inches(6.0),
    *,
    incluir_referencias: bool = True,
    referencias_globales: dict[str, dict] | None = None,
) -> None:
    referencias_por_fuente = {item["source_id"]: item["reference"] for item in citation_view["references"]}
    if referencias_globales is not None:
        for sid, ref in referencias_por_fuente.items():
            referencias_globales.setdefault(sid, ref)
    marcas_por_bloque = {}
    for marca in citation_view["marks"]:
        marcas_por_bloque.setdefault(marca["block_id"], []).append(marca)
    for marcas in marcas_por_bloque.values():
        marcas.sort(key=lambda item: item["position"])
    for bloque in content_tree.get("blocks", []):
        tipo = bloque["type"]
        if tipo == "paragraph":
            parrafo = document.add_paragraph()
            cursor_local = 0
            texto = bloque["text"]
            for marca in marcas_por_bloque.get(bloque["id"], []):
                posicion = marca["position"]
                _agregar_runs_markdown(
                    parrafo, texto[cursor_local:posicion],
                    _estilos_para_elemento(bloque), cursor_local,
                )
                citas = []
                locators = marca.get("locators", [])
                for indice, id_fuente in enumerate(marca["source_ids"]):
                    reference = referencias_por_fuente.get(id_fuente, {})
                    cita = _apa_autor_anio(reference).strip("()")
                    localizador = locators[indice].strip() if indice < len(locators) else ""
                    if localizador:
                        texto_localizador = localizador if localizador.startswith(("p.", "pp.", "pág", "§", "tabla", "figura")) else f"p. {localizador}"
                        cita = f"{cita}, {texto_localizador}"
                    citas.append(cita)
                citas.sort(key=str.casefold)
                prefijo = _espacio_previo_cita(texto, cursor_local, posicion)
                sufijo = _espacio_posterior_cita(texto, posicion)
                parrafo.add_run(f"{prefijo}({'; '.join(citas)}){sufijo}")
                cursor_local = posicion
            _agregar_runs_markdown(
                parrafo, texto[cursor_local:], _estilos_para_elemento(bloque), cursor_local,
            )
        elif tipo == "heading":
            _agregar_encabezado_con_estilos(document, bloque)
        elif tipo == "blockquote":
            parrafo = document.add_paragraph(style="Quote")
            _agregar_runs_markdown(parrafo, bloque["text"], _estilos_para_elemento(bloque))
        elif tipo == "code_block":
            if _es_codigo_mermaid(bloque["text"]):
                _agregar_bloque_mermaid_docx(document, bloque["text"])
            else:
                parrafo = document.add_paragraph()
                _agregar_fragmento_docx(
                    parrafo, bloque["text"], bloque.get("text_styles", []), 0, codigo=True,
                )
        elif tipo == "bullet_list":
            for indice, elemento in enumerate(bloque["items"]):
                parrafo = document.add_paragraph(style="List Bullet")
                _agregar_runs_markdown(parrafo, elemento, _estilos_para_elemento(bloque, indice))
        elif tipo == "ordered_list":
            for indice, elemento in enumerate(bloque["items"]):
                parrafo = document.add_paragraph(style="List Number")
                _agregar_runs_markdown(parrafo, elemento, _estilos_para_elemento(bloque, indice))
        elif tipo in {"data_table", "figure"}:
            _agregar_artefacto(document, bloque, artifacts or {}, figure_width, "APA_7")
    if incluir_referencias and referencias_por_fuente:
        _render_referencias_apa(document, referencias_por_fuente)


def exportar_capitulo_documento_docx(actor, project_id, chapter_no: int, style: str = "APA_7") -> BytesIO:
    """Exporta la revisión canónica vigente con el perfil de estilo solicitado."""
    proyecto = requerir_proyecto(actor, project_id)
    if style not in EXPORT_STYLES:
        raise ErrorDominio("VALIDATION_ERROR", "El estilo debe ser APA_7 o IEEE")
    capitulo = Chapter.objects.filter(project=proyecto, number=chapter_no).first()
    if capitulo is None:
        raise ErrorDominio("NOT_FOUND", "Capítulo no encontrado")
    fila_documento = ChapterDocument.objects.select_related("current_revision").filter(chapter=capitulo).first()
    revision = fila_documento.current_revision if fila_documento else None
    if revision is None:
        raise ErrorDominio("VERSION_CONFLICT", "Guarda una versión del capítulo antes de exportarlo")
    documento = Document()
    _configurar_estilo(documento, style)
    documento.add_heading(proyecto.title or proyecto.name, level=0)
    titulo_cap = TITULOS_CAPITULO.get(chapter_no, "")
    encabezado_cap = f"Capítulo {chapter_no}. {titulo_cap}" if titulo_cap else f"Capítulo {chapter_no}"
    documento.add_heading(encabezado_cap, level=1)
    if style == "IEEE":
        _iniciar_columnas_ieee(documento)
    citation_view = construir_ieee_cita_view(revision)
    artifacts = _resolver_revision_artefactos(proyecto, revision)

    figure_width = Inches(3.15 if style == "IEEE" else 6.0)
    if style == "IEEE":
        _agregar_contenido_arbol_con_ieee(
            documento, revision.content_tree, citation_view, artifacts, figure_width,
        )
    else:
        _agregar_contenido_arbol_con_apa(
            documento, revision.content_tree, citation_view, artifacts, figure_width,
        )
    flujo = BytesIO()
    documento.save(flujo)
    flujo.seek(0)
    return flujo


def _habilitar_actualizacion_campos_word(document: Document) -> None:
    """Solicita a Microsoft Word / LibreOffice actualizar automáticamente los índices (TOC/LOT/LOF) al abrir."""
    settings_el = document.settings.element
    if not settings_el.xpath("./w:updateFields"):
        update_el = OxmlElement("w:updateFields")
        update_el.set(qn("w:val"), "true")
        settings_el.append(update_el)


def _agregar_campo_indice_word(document: Document, instruccion: str, texto_ayuda: str) -> None:
    parrafo = document.add_paragraph()
    parrafo.paragraph_format.first_line_indent = Cm(0)
    run_begin = parrafo.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(fld_begin)

    run_instr = parrafo.add_run()
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = f" {instruccion} "
    run_instr._r.append(instr_el)

    run_sep = parrafo.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run_sep._r.append(fld_sep)

    run_hint = parrafo.add_run(texto_ayuda)
    run_hint.italic = True

    run_end = parrafo.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def _agregar_caratula_utp(document: Document, prelim: dict) -> None:
    """Inserta carátula oficial UTP (Facultad de Ingeniería — Ingeniería de Sistemas e Informática)."""
    def linea_centrada(texto: str, *, bold: bool = False, size_pt: int = 12, space_after_pt: int = 8) -> None:
        if not texto:
            return
        p = document.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.space_after = Pt(space_after_pt)
        r = p.add_run(texto)
        r.bold = bold
        r.font.size = Pt(size_pt)

    linea_centrada(str(prelim.get("universidad") or "UNIVERSIDAD TECNOLÓGICA DEL PERÚ").upper(), bold=True, size_pt=16, space_after_pt=6)
    linea_centrada(str(prelim.get("facultad") or "Facultad de Ingeniería"), bold=True, size_pt=13, space_after_pt=4)
    linea_centrada(f"Carrera Profesional de {prelim.get('carrera') or 'Ingeniería de Sistemas e Informática'}", bold=True, size_pt=12, space_after_pt=36)
    linea_centrada(str(prelim.get("tipo_documento") or "TESIS").upper(), bold=True, size_pt=13, space_after_pt=14)
    linea_centrada(str(prelim.get("titulo_tesis") or ""), bold=True, size_pt=14, space_after_pt=32)

    autor = str(prelim.get("autor_nombre") or "").strip() or "[Nombre completo del tesista]"
    asesor = str(prelim.get("asesor_nombre") or "").strip() or "[Nombre completo del asesor]"
    linea_centrada("Autor:", bold=True, size_pt=11, space_after_pt=2)
    linea_centrada(autor, bold=False, size_pt=12, space_after_pt=14)
    linea_centrada("Asesor:", bold=True, size_pt=11, space_after_pt=2)
    linea_centrada(asesor, bold=False, size_pt=12, space_after_pt=28)
    linea_centrada(
        str(prelim.get("grado_optar") or "Para optar el Título Profesional de Ingeniero de Sistemas e Informática"),
        bold=False,
        size_pt=11,
        space_after_pt=36,
    )
    ciudad = str(prelim.get("ciudad") or "Lima").strip()
    pais = str(prelim.get("pais") or "Perú").strip()
    anio = str(prelim.get("anio") or "").strip()
    linea_centrada(f"{ciudad} – {pais}", bold=True, size_pt=12, space_after_pt=2)
    if anio:
        linea_centrada(anio, bold=True, size_pt=12, space_after_pt=0)
    document.add_page_break()


def _agregar_preliminares_utp(document: Document, prelim: dict) -> None:
    """Agrega Dedicatoria, Agradecimiento, Índices Word, Resumen y Abstract."""
    _habilitar_actualizacion_campos_word(document)
    _agregar_caratula_utp(document, prelim)

    dedicatoria = str(prelim.get("dedicatoria") or "").strip()
    if dedicatoria:
        document.add_heading("DEDICATORIA", level=1)
        p_ded = document.add_paragraph(dedicatoria)
        p_ded.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_ded.paragraph_format.first_line_indent = Cm(0)
        for run in p_ded.runs:
            run.italic = True
        document.add_page_break()

    agradecimiento = str(prelim.get("agradecimiento") or "").strip()
    if agradecimiento:
        document.add_heading("AGRADECIMIENTO", level=1)
        p_agr = document.add_paragraph(agradecimiento)
        p_agr.paragraph_format.first_line_indent = Cm(0)
        document.add_page_break()

    document.add_heading("ÍNDICE GENERAL", level=1)
    _agregar_campo_indice_word(
        document,
        'TOC \\o "1-3" \\h \\z \\u',
        "[Actualice este campo en Word (clic derecho → Actualizar campos) para generar la numeración de páginas.]",
    )
    document.add_page_break()

    document.add_heading("ÍNDICE DE TABLAS", level=1)
    _agregar_campo_indice_word(
        document,
        'TOC \\h \\z \\c "Tabla"',
        "[Actualice este campo en Word para listar las tablas numeradas del documento.]",
    )
    document.add_heading("ÍNDICE DE FIGURAS", level=1)
    _agregar_campo_indice_word(
        document,
        'TOC \\h \\z \\c "Figura"',
        "[Actualice este campo en Word para listar las figuras numeradas del documento.]",
    )
    document.add_page_break()

    document.add_heading("RESUMEN", level=1)
    resumen = str(prelim.get("resumen") or "").strip()
    p_res = document.add_paragraph(
        resumen or "[Pendiente de redactar en Preliminares UTP: síntesis del problema, objetivo, metodología y alcance del estudio.]"
    )
    p_res.paragraph_format.first_line_indent = Cm(0)
    palabras_clave = [str(x).strip() for x in (prelim.get("palabras_clave") or []) if str(x).strip()]
    p_kw_es = document.add_paragraph()
    p_kw_es.paragraph_format.first_line_indent = Cm(0)
    r_lbl_es = p_kw_es.add_run("Palabras clave: ")
    r_lbl_es.bold = True
    p_kw_es.add_run(", ".join(palabras_clave) if palabras_clave else "[Pendiente de registrar palabras clave]")
    document.add_page_break()

    document.add_heading("ABSTRACT", level=1)
    abstract = str(prelim.get("abstract") or "").strip()
    p_abs = document.add_paragraph(
        abstract or "[Pending in UTP Preliminaries: English academic translation of the thesis abstract.]"
    )
    p_abs.paragraph_format.first_line_indent = Cm(0)
    keywords = [str(x).strip() for x in (prelim.get("keywords") or []) if str(x).strip()]
    p_kw_en = document.add_paragraph()
    p_kw_en.paragraph_format.first_line_indent = Cm(0)
    r_lbl_en = p_kw_en.add_run("Keywords: ")
    r_lbl_en.bold = True
    p_kw_en.add_run(", ".join(keywords) if keywords else "[Pending English keywords]")
    document.add_page_break()


def _agregar_matriz_consistencia_anexo(document: Document, proyecto) -> None:
    filas = list(ConsistencyRow.objects.filter(project=proyecto).order_by("ordinal"))
    variables = list(ResearchVariable.objects.filter(project=proyecto).order_by("ordinal"))
    if not filas and not variables:
        return
    document.add_heading("Anexo 1. Matriz de Consistencia", level=2)
    if variables:
        p_vars = document.add_paragraph()
        p_vars.paragraph_format.first_line_indent = Cm(0)
        r_v = p_vars.add_run("Variables de estudio: ")
        r_v.bold = True
        p_vars.add_run("; ".join(f"{v.name} ({v.get_role_display()})" for v in variables))
    if filas:
        tabla = document.add_table(rows=1, cols=4)
        tabla.style = "Table Grid"
        encabezados = ["Nivel", "Problema de Investigación", "Objetivo", "Hipótesis"]
        for celda, titulo in zip(tabla.rows[0].cells, encabezados):
            celda.text = titulo
        for fila in filas:
            celdas = tabla.add_row().cells
            celdas[0].text = "General" if fila.ordinal == 0 else f"Específico {fila.ordinal}"
            celdas[1].text = str(fila.question_text or "—")
            celdas[2].text = str(fila.objective_text or "—")
            celdas[3].text = str(fila.hypothesis_text or "—")


def _emitir_contenido_capitulo_en_docx(
    documento: Document,
    proyecto,
    numero_capitulo: int,
    *,
    docs_por_capitulo: dict,
    ultimo: dict,
    style: str | None,
    figure_width,
    mapa_numeros_ieee: dict,
    referencias_ieee_globales: dict,
    referencias_apa_globales: dict,
    limpiar_punto_cero: bool = False,
) -> tuple[bool, str | None]:
    """Inserta el cuerpo de un capítulo de trabajo y devuelve (emitio_algo, notice_ieee)."""
    notice_ieee = None
    doc_canonico = docs_por_capitulo.get(numero_capitulo)
    if doc_canonico is not None:
        rev = doc_canonico.current_revision
        content_tree = rev.content_tree
        if limpiar_punto_cero and numero_capitulo == 1:
            bloques_filtrados, _ = filtrar_bloques_sin_punto_cero(list((content_tree or {}).get("blocks") or []))
            if not bloques_filtrados:
                return False, None
            content_tree = {**(content_tree or {}), "blocks": bloques_filtrados}
        artifacts = _resolver_revision_artefactos(proyecto, rev)
        if style is None:
            _agregar_contenido_arbol(documento, content_tree, artifacts, figure_width, None)
        elif style == "IEEE":
            citation_view = construir_ieee_cita_view(rev)
            if citation_view.get("notice"):
                notice_ieee = citation_view["notice"]
            _agregar_contenido_arbol_con_ieee(
                documento,
                content_tree,
                citation_view,
                artifacts,
                figure_width,
                incluir_referencias=False,
                mapa_numeros_ieee=mapa_numeros_ieee,
                referencias_globales=referencias_ieee_globales,
            )
        else:
            citation_view = construir_ieee_cita_view(rev)
            _agregar_contenido_arbol_con_apa(
                documento,
                content_tree,
                citation_view,
                artifacts,
                figure_width,
                incluir_referencias=False,
                referencias_globales=referencias_apa_globales,
            )
        return True, notice_ieee

    codes = CHAPTER_STEPS.get(numero_capitulo, ())
    present = [
        codigo for codigo in codes
        if codigo in ultimo and not (limpiar_punto_cero and numero_capitulo == 1 and codigo in PASOS_SIN_HOJA_DOCUMENTAL)
    ]
    if not present:
        return False, None
    for codigo in present:
        documento.add_heading(encabezado_formal_paso(codigo), level=2)
        _agregar_markdown(documento, ultimo[codigo].content_md)
    return True, None


def exportar_borrador_docx(
    actor,
    project_id,
    style: str | None = None,
    format_profile: str = "TRABAJO",
) -> BytesIO:
    """Exporta el borrador en perfil TRABAJO (capítulos 1–7) o UTP_SISTEMAS (estructura oficial UTP)."""
    perfil_formato = str(format_profile or "TRABAJO").strip().upper()
    if perfil_formato not in EXPORT_PROFILES:
        raise ErrorDominio("VALIDATION_ERROR", "format_profile debe ser TRABAJO o UTP_SISTEMAS")
    proyecto = requerir_proyecto(actor, project_id)
    docs_por_capitulo = {
        doc.chapter.number: doc
        for doc in ChapterDocument.objects.select_related("chapter", "current_revision").filter(
            chapter__project=proyecto,
        )
        if doc.current_revision and (doc.current_revision.content_tree or {}).get("blocks")
    }
    revisions = ChapterRevision.objects.filter(chapter__project=proyecto).select_related("chapter").order_by(
        "chapter__number", "step_code", "-revision_no"
    )
    ultimo = {}
    for revision in revisions:
        ultimo.setdefault(revision.step_code, revision)

    documento = Document()
    _configurar_estilo(documento, style)

    mapa_numeros_ieee: dict[str, int] = {}
    referencias_ieee_globales: dict[str, dict] = {}
    referencias_apa_globales: dict[str, dict] = {}
    notice_ieee: str | None = None
    figure_width = Inches(3.15 if style == "IEEE" else 6.0)

    if perfil_formato == "UTP_SISTEMAS":
        perfil_inv = ResearchProfile.objects.get(project=proyecto)
        prelim = _fusionar_preliminares(proyecto, perfil_inv)
        _agregar_preliminares_utp(documento, prelim)
        if style == "IEEE":
            _iniciar_columnas_ieee(documento)

        # 1. Introducción (Cap. 1 limpio, excluyendo Punto 0 P01–P04)
        documento.add_heading("INTRODUCCIÓN", level=1)
        emitio_intro, notice = _emitir_contenido_capitulo_en_docx(
            documento, proyecto, 1,
            docs_por_capitulo=docs_por_capitulo, ultimo=ultimo, style=style,
            figure_width=figure_width, mapa_numeros_ieee=mapa_numeros_ieee,
            referencias_ieee_globales=referencias_ieee_globales,
            referencias_apa_globales=referencias_apa_globales,
            limpiar_punto_cero=True,
        )
        if notice and notice_ieee is None:
            notice_ieee = notice
        if not emitio_intro:
            documento.add_paragraph("[Pendiente de redactar en el paso P05 — Introducción.]")
        documento.add_page_break()

        bloques_utp = [
            ("CAPÍTULO I: PLANTEAMIENTO DEL PROBLEMA", [(2, "1.1 Planteamiento, Justificación y Aporte"), (3, "1.2 Objetivos, Preguntas e Hipótesis")]),
            ("CAPÍTULO II: MARCO TEÓRICO", [(4, "2.1 Antecedentes de la Investigación"), (5, "2.2 Bases Teóricas y Modelo Conceptual")]),
            ("CAPÍTULO III: METODOLOGÍA DE LA INVESTIGACIÓN", [(6, "")]),
        ]
        for titulo_utp, subcapitulos in bloques_utp:
            documento.add_heading(titulo_utp, level=1)
            emitio_bloque = False
            for num_cap, subtitulo in subcapitulos:
                tiene_contenido = num_cap in docs_por_capitulo or any(c in ultimo for c in CHAPTER_STEPS.get(num_cap, ()))
                if not tiene_contenido:
                    continue
                if subtitulo:
                    documento.add_heading(subtitulo, level=2)
                emitio, notice = _emitir_contenido_capitulo_en_docx(
                    documento, proyecto, num_cap,
                    docs_por_capitulo=docs_por_capitulo, ultimo=ultimo, style=style,
                    figure_width=figure_width, mapa_numeros_ieee=mapa_numeros_ieee,
                    referencias_ieee_globales=referencias_ieee_globales,
                    referencias_apa_globales=referencias_apa_globales,
                )
                if notice and notice_ieee is None:
                    notice_ieee = notice
                emitio_bloque = emitio_bloque or emitio
            if not emitio_bloque:
                documento.add_paragraph(f"[Sección en desarrollo: {titulo_utp}.]")
            documento.add_page_break()

        if style == "IEEE" and mapa_numeros_ieee:
            refs_ordenadas = [
                {"number": num, "reference": referencias_ieee_globales.get(sid, {})}
                for sid, num in sorted(mapa_numeros_ieee.items(), key=lambda par: par[1])
                if sid in referencias_ieee_globales
            ]
            _render_referencias_ieee(documento, refs_ordenadas, notice=notice_ieee)
            documento.add_page_break()
        elif style != "IEEE" and referencias_apa_globales:
            _render_referencias_apa(documento, referencias_apa_globales)
            documento.add_page_break()

        documento.add_heading("ANEXOS", level=1)
        _agregar_matriz_consistencia_anexo(documento, proyecto)
        if 7 in docs_por_capitulo or any(c in ultimo for c in CHAPTER_STEPS.get(7, ())):
            documento.add_heading("Anexo 2. Instrumentos de Recolección de Datos", level=2)
            _emitir_contenido_capitulo_en_docx(
                documento, proyecto, 7,
                docs_por_capitulo=docs_por_capitulo, ultimo=ultimo, style=style,
                figure_width=figure_width, mapa_numeros_ieee=mapa_numeros_ieee,
                referencias_ieee_globales=referencias_ieee_globales,
                referencias_apa_globales=referencias_apa_globales,
            )

        flujo = BytesIO()
        documento.save(flujo)
        flujo.seek(0)
        return flujo

    documento.add_heading(proyecto.title or proyecto.name, level=0)
    documento.add_paragraph("Borrador de trabajo generado a partir de los capítulos canónicos y revisiones guardadas.")
    documento.add_paragraph(
        "Revise las fuentes, citas, contenido y formato exigido por su institución antes de presentar este documento."
    )
    if style == "IEEE":
        _iniciar_columnas_ieee(documento)

    for numero_capitulo, codes in CHAPTER_STEPS.items():
        doc_canonico = docs_por_capitulo.get(numero_capitulo)
        if doc_canonico is not None:
            titulo_cap = TITULOS_CAPITULO.get(numero_capitulo, "")
            encabezado_cap = f"Capítulo {numero_capitulo}. {titulo_cap}" if titulo_cap else f"Capítulo {numero_capitulo}"
            documento.add_heading(encabezado_cap, level=1)
            _, notice = _emitir_contenido_capitulo_en_docx(
                documento, proyecto, numero_capitulo,
                docs_por_capitulo=docs_por_capitulo, ultimo=ultimo, style=style,
                figure_width=figure_width, mapa_numeros_ieee=mapa_numeros_ieee,
                referencias_ieee_globales=referencias_ieee_globales,
                referencias_apa_globales=referencias_apa_globales,
            )
            if notice and notice_ieee is None:
                notice_ieee = notice
            continue

        present = [codigo for codigo in codes if codigo in ultimo]
        if not present:
            continue
        documento.add_heading(f"Capítulo {numero_capitulo}", level=1)
        for codigo in present:
            documento.add_heading(encabezado_formal_paso(codigo), level=2)
            _agregar_markdown(documento, ultimo[codigo].content_md)

    if style == "IEEE" and mapa_numeros_ieee:
        refs_ordenadas = [
            {"number": num, "reference": referencias_ieee_globales.get(sid, {})}
            for sid, num in sorted(mapa_numeros_ieee.items(), key=lambda par: par[1])
            if sid in referencias_ieee_globales
        ]
        _render_referencias_ieee(documento, refs_ordenadas, notice=notice_ieee)
    elif style == "APA_7" and referencias_apa_globales:
        _render_referencias_apa(documento, referencias_apa_globales)

    flujo = BytesIO()
    documento.save(flujo)
    flujo.seek(0)
    return flujo


def exportar_instantanea_aprobada_docx(actor, project_id, chapter_no: int, style: str | None = None) -> BytesIO:
    """Genera un DOCX desde el snapshot exacto aprobado; nunca usa revisiones actuales."""
    proyecto = requerir_proyecto(actor, project_id)
    capitulo = Chapter.objects.select_related("approved_snapshot__document_revision").filter(
        project=proyecto, number=chapter_no,
    ).first()
    if capitulo is None:
        raise ErrorDominio("NOT_FOUND", "Capítulo no encontrado")
    instantanea = capitulo.approved_snapshot
    if capitulo.status != Chapter.Status.APPROVED or instantanea is None:
        raise ErrorDominio(
            "VERSION_CONFLICT",
            "El capítulo no tiene una aprobación vinculada a un snapshot exportable",
        )
    if instantanea.chapter_id != capitulo.pk:
        raise ErrorDominio("VERSION_CONFLICT", "El snapshot aprobado no pertenece al capítulo")
    if style is not None and style not in EXPORT_STYLES:
        raise ErrorDominio("VALIDATION_ERROR", "El estilo debe ser APA_7 o IEEE")

    documento = Document()
    _configurar_estilo(documento, style)

    documento.add_heading(instantanea.project_title or "Proyecto sin título registrado en el snapshot", level=0)
    documento.add_heading(f"Capítulo {capitulo.number}", level=1)
    documento.add_paragraph("Exportación congelada del snapshot aprobado.")
    documento.add_paragraph(f"Snapshot: {instantanea.id} (n.º {instantanea.snapshot_no})")
    documento.add_paragraph(f"SHA-256 del payload: {instantanea.payload_sha256}")
    if instantanea.document_revision_id:
        documento.add_paragraph(f"Revisión del documento: {instantanea.document_revision_id}")
    if capitulo.approved_at:
        documento.add_paragraph(f"Aprobado en: {capitulo.approved_at.isoformat()}")
    documento.add_paragraph(
        "El texto exportado corresponde al contenido congelado del snapshot. "
        "Los outputs estructurados del manifest no se convierten automáticamente en prosa."
    )
    if style == "IEEE":
        _iniciar_columnas_ieee(documento)
    artifacts = {}
    if instantanea.document_revision_id and instantanea.document_artifacts_manifest:
        from thesis.servicios.artefactos_documentales import verificar_artefactos_instantanea
        artifacts = verificar_artefactos_instantanea(instantanea)
    if instantanea.document_revision_id:
        citation_view = construir_ieee_cita_view(instantanea.document_revision)

        figure_width = Inches(3.15 if style == "IEEE" else 6.0)
        if style == "IEEE":
            _agregar_contenido_arbol_con_ieee(
                documento, instantanea.document_revision.content_tree, citation_view, artifacts, figure_width,
            )
        elif style == "APA_7":
            _agregar_contenido_arbol_con_apa(
                documento, instantanea.document_revision.content_tree, citation_view, artifacts, figure_width,
            )
        elif style is None and citation_view["marks"]:
            _agregar_contenido_arbol_con_ieee(
                documento, instantanea.document_revision.content_tree, citation_view, artifacts, figure_width,
            )
        else:
            _agregar_contenido_arbol(documento, instantanea.document_revision.content_tree, artifacts, figure_width, style)
    else:
        _agregar_markdown(documento, instantanea.content_md)

    flujo = BytesIO()
    documento.save(flujo)
    flujo.seek(0)
    return flujo
