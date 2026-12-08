"""Edición versionada del árbol canónico de contenido por capítulo."""

import hashlib
import json
import re
from collections import defaultdict, deque
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from django.db import transaction

from thesis.models import (
    Chapter,
    ChapterDocument,
    ChapterDocumentRevision,
    ChapterRevision,
    ResearchProfile,
    StepProgress,
    WorkflowDependency,
    WorkflowTaskExecution,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.pasos import CHAPTER_STEPS
from thesis.catalogo_pasos import CATALOGO_PASOS
from thesis.servicios.apariciones_citas import listar_cita_marcas, normalizar_cita_marcas, persist_cita_marcas

VERSION_ESQUEMA_DOCUMENTO = 3
VERSION_ESQUEMA_ANTERIOR = 1
VERSION_ESQUEMA_INTERMEDIA = 2
MAX_BLOCKS = 1000
MAX_RANGOS_ESTILO_TEXTO = 2000
MAX_LONGITUD_TEXTO_DOCUMENTO = 200_000
MAX_LONGITUD_TEXTO_BLOQUE = 20_000
PASOS_SIN_HOJA_DOCUMENTAL = frozenset({"P01", "P02", "P03", "P04"})
_PREFIJOS_ENCABEZADO_PUNTO_CERO = (
    "p01.",
    "p02.",
    "p03.",
    "p04.",
    "mapa de temas viables",
    "matriz de factibilidad",
    "alineación ods",
    "alineacion ods",
    "delimitación final",
    "delimitacion final",
)
_PREFIJOS_CUERPO_PUNTO_CERO = (
    "tema preseleccionado:",
    "tema seleccionado por factibilidad:",
    "viabilidad preliminar:",
    "ventajas:",
    "limitaciones:",
    "desglose de criterios:",
    "título oficial delimitado:",
    "titulo oficial delimitado:",
    "variables confirmadas:",
    "unidad de análisis confirmada:",
    "unidad de analisis confirmada:",
    "lugar confirmado:",
    "periodo confirmado:",
    "objetivo de desarrollo sostenible:",
    "línea de investigación:",
    "linea de investigacion:",
)
_PREFIJOS_INICIO_INTRO = (
    "p05.",
    "introducción",
    "introduccion",
    "1. contexto",
    "1.1 ",
    "realidad problemática",
    "realidad problematica",
)


def _es_encabezado_punto_cero(bloque: dict) -> bool:
    tipo = bloque.get("type")
    if tipo not in {"heading", "paragraph"}:
        return False
    if tipo == "heading" and int(bloque.get("level") or 3) > 2:
        return False
    texto = str(bloque.get("text") or "").strip().casefold()
    if not texto or len(texto) > 160:
        return False
    return any(texto.startswith(prefijo) for prefijo in _PREFIJOS_ENCABEZADO_PUNTO_CERO)


def _es_bloque_cuerpo_punto_cero(bloque: dict) -> bool:
    if bloque.get("type") not in {"paragraph", "bullet_list", "ordered_list"}:
        return False
    texto = str(bloque.get("text") or "").strip().casefold()
    if texto and any(texto.startswith(p) for p in _PREFIJOS_CUERPO_PUNTO_CERO):
        return True
    items = bloque.get("items") or []
    if items and isinstance(items, list):
        primero = str(items[0] or "").strip().casefold()
        if any(primero.startswith(p) for p in _PREFIJOS_CUERPO_PUNTO_CERO):
            return True
    return False


def _es_inicio_introduccion_real(bloque: dict) -> bool:
    tipo = bloque.get("type")
    if tipo not in {"heading", "paragraph"}:
        return False
    texto = str(bloque.get("text") or "").strip().casefold()
    return any(texto.startswith(p) for p in _PREFIJOS_INICIO_INTRO)


def filtrar_bloques_sin_punto_cero(bloques: list[dict]) -> tuple[list[dict], int]:
    """Remueve secciones legadas de P01–P04 (tanto headings como párrafos aplanados) sin tocar la Introducción."""
    limpios: list[dict] = []
    omitidos = 0
    en_seccion_p0 = False
    for bloque in bloques or []:
        if _es_encabezado_punto_cero(bloque):
            en_seccion_p0 = True
            omitidos += 1
            continue
        if en_seccion_p0:
            if (bloque.get("type") == "heading" and int(bloque.get("level") or 3) <= 2) or _es_inicio_introduccion_real(bloque):
                en_seccion_p0 = False
            else:
                omitidos += 1
                continue
        if _es_bloque_cuerpo_punto_cero(bloque):
            omitidos += 1
            continue
        limpios.append(bloque)
    return limpios, omitidos


def contiene_bloques_punto_cero(bloques: list[dict]) -> bool:
    return any(_es_encabezado_punto_cero(b) or _es_bloque_cuerpo_punto_cero(b) for b in (bloques or []))


CAMPOS_POR_TIPO_BLOQUE = {
    "heading": {"type", "id", "level", "text"},
    "paragraph": {"type", "id", "text"},
    "blockquote": {"type", "id", "text"},
    "code_block": {"type", "id", "text"},
    "bullet_list": {"type", "id", "items"},
    "ordered_list": {"type", "id", "items"},
    "data_table": {"type", "id", "table_version_id", "result_sha256", "caption"},
    "figure": {"type", "id", "figure_version_id", "output_sha256", "caption"},
}


def _normalizar_estilos_texto(estilos, tipo: str, longitud_texto: int) -> list[dict]:
    if not isinstance(estilos, list) or len(estilos) > MAX_RANGOS_ESTILO_TEXTO:
        raise ErrorDominio("VALIDATION_ERROR", "text_styles debe contener una lista de rangos válidos")
    normalizados = []
    for rango in estilos:
        campos = {"start", "end", "font_family", "font_size_pt", "item_index"}
        if not isinstance(rango, dict) or not {"start", "end"}.issubset(rango) or not set(rango).issubset(campos):
            raise ErrorDominio("VALIDATION_ERROR", "Cada rango tipográfico tiene campos no admitidos")
        inicio, fin = rango["start"], rango["end"]
        if type(inicio) is not int or type(fin) is not int or inicio < 0 or fin <= inicio or fin > longitud_texto:
            raise ErrorDominio("VALIDATION_ERROR", "Los límites del rango tipográfico no son válidos")
        elemento = {"start": inicio, "end": fin}
        if tipo in {"bullet_list", "ordered_list"}:
            indice = rango.get("item_index")
            if type(indice) is not int or indice < 0:
                raise ErrorDominio("VALIDATION_ERROR", "item_index es obligatorio para los rangos de listas")
            elemento["item_index"] = indice
        elif "item_index" in rango:
            raise ErrorDominio("VALIDATION_ERROR", "item_index solo se admite en bloques de lista")
        if "font_family" in rango:
            familia = rango["font_family"]
            if (not isinstance(familia, str) or not familia.strip() or len(familia) > 120
                    or any(ord(caracter) < 32 or caracter in "<>;{}" for caracter in familia)):
                raise ErrorDominio("VALIDATION_ERROR", "font_family debe ser un nombre de fuente válido")
            elemento["font_family"] = familia.strip()
        if "font_size_pt" in rango:
            tamano = rango["font_size_pt"]
            if type(tamano) not in {int, float} or not 6 <= tamano <= 96:
                raise ErrorDominio("VALIDATION_ERROR", "font_size_pt debe estar entre 6 y 96")
            elemento["font_size_pt"] = tamano
        if not ({"font_family", "font_size_pt"} & set(elemento)):
            raise ErrorDominio("VALIDATION_ERROR", "Cada rango debe definir una familia o tamaño de fuente")
        normalizados.append(elemento)
    if normalizados != sorted(normalizados, key=lambda item: (item.get("item_index", -1), item["start"], item["end"])):
        raise ErrorDominio("VALIDATION_ERROR", "Los rangos tipográficos deben estar ordenados")
    anterior_por_elemento = {}
    for elemento in normalizados:
        clave = elemento.get("item_index", -1)
        if elemento["start"] < anterior_por_elemento.get(clave, 0):
            raise ErrorDominio("VALIDATION_ERROR", "Los rangos tipográficos no pueden superponerse")
        anterior_por_elemento[clave] = elemento["end"]
    return normalizados


def normalizar_contenido_arbol(value: dict) -> tuple[dict, str]:
    """Valida el árbol documental y devuelve una copia normalizada con su proyección Markdown."""
    if not isinstance(value, dict) or set(value) != {"schema_version", "blocks"}:
        raise ErrorDominio("VALIDATION_ERROR", "content_tree debe tener schema_version y blocks")
    version_esquema = value["schema_version"]
    if type(version_esquema) is not int or version_esquema not in {
        VERSION_ESQUEMA_ANTERIOR, VERSION_ESQUEMA_INTERMEDIA, VERSION_ESQUEMA_DOCUMENTO,
    }:
        raise ErrorDominio("VALIDATION_ERROR", "schema_version no está soportada")
    bloques = value["blocks"]
    if not isinstance(bloques, list) or len(bloques) > MAX_BLOCKS:
        raise ErrorDominio("VALIDATION_ERROR", f"blocks debe ser una lista de hasta {MAX_BLOCKS} elementos")

    bloques_normalizados = []
    seen_ids = set()
    texto_total = 0
    markdown_blocks = []
    for bloque in bloques:
        if not isinstance(bloque, dict):
            raise ErrorDominio("VALIDATION_ERROR", "Cada bloque debe ser un objeto JSON")
        tipo = bloque.get("type")
        campos_bloque = CAMPOS_POR_TIPO_BLOQUE.get(tipo, set()) if isinstance(tipo, str) else set()
        campos_aceptados = {frozenset(campos_bloque)}
        if version_esquema >= VERSION_ESQUEMA_DOCUMENTO and tipo in {
            "heading", "paragraph", "blockquote", "code_block", "bullet_list", "ordered_list",
        }:
            campos_aceptados.add(frozenset(campos_bloque | {"text_styles"}))
        if (not isinstance(tipo, str) or tipo not in CAMPOS_POR_TIPO_BLOQUE or frozenset(bloque) not in campos_aceptados
                or (version_esquema == VERSION_ESQUEMA_ANTERIOR and tipo in {"data_table", "figure"})):
            raise ErrorDominio("VALIDATION_ERROR", f"Tipo o campos de bloque no admitidos por schema_version {version_esquema}")
        try:
            block_id = str(UUID(bloque["id"]))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ErrorDominio("VALIDATION_ERROR", "Cada bloque requiere un id UUID válido") from exc
        if block_id != bloque["id"] or block_id in seen_ids:
            raise ErrorDominio("VALIDATION_ERROR", "Los id de bloque deben ser UUID canónicos y únicos")
        seen_ids.add(block_id)

        normalizado = {"type": tipo, "id": block_id}
        if tipo in {"data_table", "figure"}:
            campo_referencia, campo_hash = (("table_version_id", "result_sha256") if tipo == "data_table"
                                     else ("figure_version_id", "output_sha256"))
            try:
                artifact_id = str(UUID(bloque[campo_referencia]))
            except (ValueError, TypeError, AttributeError) as exc:
                raise ErrorDominio("VALIDATION_ERROR", f"{campo_referencia} debe ser un UUID canónico") from exc
            if artifact_id != bloque[campo_referencia]:
                raise ErrorDominio("VALIDATION_ERROR", f"{campo_referencia} debe ser un UUID canónico")
            resumen_hash = bloque[campo_hash]
            if not isinstance(resumen_hash, str) or len(resumen_hash) != 64 or any(c not in "0123456789abcdef" for c in resumen_hash):
                raise ErrorDominio("VALIDATION_ERROR", f"{campo_hash} debe ser SHA-256 hexadecimal minúsculo")
            pie = bloque["caption"]
            if not isinstance(pie, str) or not pie.strip() or len(pie.strip()) > 500:
                raise ErrorDominio("VALIDATION_ERROR", "caption es obligatorio y admite hasta 500 caracteres")
            normalizado.update({campo_referencia: artifact_id, campo_hash: resumen_hash, "caption": pie.strip()})
            texto_total += len(pie)
            markdown_blocks.append(f"[{'Tabla' if tipo == 'data_table' else 'Figura'}: {pie.strip()}]")
        elif tipo in {"bullet_list", "ordered_list"}:
            elementos = bloque["items"]
            if (not isinstance(elementos, list) or not elementos or len(elementos) > 500
                    or any(not isinstance(elemento, str) or not elemento.strip() or len(elemento) > MAX_LONGITUD_TEXTO_BLOQUE for elemento in elementos)):
                raise ErrorDominio("VALIDATION_ERROR", "items debe contener entre 1 y 500 textos no vacíos")
            normalizado["items"] = elementos
            texto_total += sum(len(elemento) for elemento in elementos)
            marker = "- " if tipo == "bullet_list" else None
            markdown_blocks.append("\n".join(
                f"- {elemento}" if marker else f"{indice}. {elemento}"
                for indice, elemento in enumerate(elementos, start=1)
            ))
        else:
            texto = bloque["text"]
            if not isinstance(texto, str) or len(texto) > MAX_LONGITUD_TEXTO_BLOQUE:
                raise ErrorDominio("VALIDATION_ERROR", "text debe ser una cadena de hasta 20000 caracteres")
            if tipo != "code_block" and not texto.strip():
                raise ErrorDominio("VALIDATION_ERROR", "El texto del bloque no puede estar vacío")
            normalizado["text"] = texto
            texto_total += len(texto)
            if tipo == "heading":
                level = bloque["level"]
                if type(level) is not int or not 1 <= level <= 6:
                    raise ErrorDominio("VALIDATION_ERROR", "heading.level debe estar entre 1 y 6")
                normalizado["level"] = level
                markdown_blocks.append(f"{'#' * level} {texto}")
            elif tipo == "blockquote":
                markdown_blocks.append("\n".join(f"> {linea}" for linea in texto.splitlines()))
            elif tipo == "code_block":
                markdown_blocks.append(f"```\n{texto}\n```")
            else:
                markdown_blocks.append(texto)
        if "text_styles" in bloque:
            if tipo in {"bullet_list", "ordered_list"}:
                estilos_normalizados = _normalizar_estilos_texto(
                    bloque["text_styles"], tipo,
                    max((len(elemento) for elemento in bloque["items"]), default=0),
                )
                if any(rango["item_index"] >= len(bloque["items"]) for rango in estilos_normalizados):
                    raise ErrorDominio("VALIDATION_ERROR", "item_index no corresponde a un elemento de la lista")
                if any(rango["end"] > len(bloque["items"][rango["item_index"]]) for rango in estilos_normalizados):
                    raise ErrorDominio("VALIDATION_ERROR", "Un rango tipográfico excede el texto del elemento")
            else:
                estilos_normalizados = _normalizar_estilos_texto(
                    bloque["text_styles"], tipo, len(bloque["text"]),
                )
            if estilos_normalizados:
                normalizado["text_styles"] = estilos_normalizados
        bloques_normalizados.append(normalizado)

    if texto_total > MAX_LONGITUD_TEXTO_DOCUMENTO:
        raise ErrorDominio("VALIDATION_ERROR", f"El documento supera {MAX_LONGITUD_TEXTO_DOCUMENTO} caracteres")
    arbol_normalizado = {"schema_version": version_esquema, "blocks": bloques_normalizados}
    contenido_md = "\n\n".join(markdown_blocks)
    if len(contenido_md) > MAX_LONGITUD_TEXTO_DOCUMENTO:
        raise ErrorDominio("VALIDATION_ERROR", f"La proyección Markdown supera {MAX_LONGITUD_TEXTO_DOCUMENTO} caracteres")
    return arbol_normalizado, contenido_md


def _presentar(document: ChapterDocument, revision: ChapterDocumentRevision, *, is_legacy=False, is_stale=False) -> dict:
    return {
        "chapter_no": document.chapter.number,
        "document_version": document.lock_version,
        "revision_id": str(revision.id) if revision else None,
        "revision_no": revision.revision_no if revision else None,
        "schema_version": revision.schema_version if revision else VERSION_ESQUEMA_DOCUMENTO,
        "content_tree": revision.content_tree if revision else {"schema_version": VERSION_ESQUEMA_DOCUMENTO, "blocks": []},
        "content_md": revision.content_md if revision else "",
        "content_sha256": revision.content_sha256 if revision else "",
        "citation_manifest_sha256": revision.citation_manifest_sha256 if revision else "",
        "citations": listar_cita_marcas(revision) if revision else [],
        "state_version": revision.state_version if revision else None,
        "source": revision.source if revision else None,
        "is_legacy_projection": is_legacy,
        "is_stale": is_stale,
        "has_legacy_punto_cero": (
            document.chapter.number == 1
            and contiene_bloques_punto_cero((revision.content_tree or {}).get("blocks", []))
        ) if revision else False,
    }


_SUBTITULO_NUMERADO_MULTINIVEL_RE = re.compile(
    r"^(\d+(?:\.\d+)+)\.?\s+[A-ZÁÉÍÓÚÑ0-9].{1,115}$"
)
_SUBTITULO_NUMERADO_SIMPLE_RE = re.compile(
    r"^(\d+)\.\s+(Contexto|Diagn[oó]stico|Propuesta|Prop[oó]sito|Planteamiento|Formulaci[oó]n|Justificaci[oó]n|Objetivos|Hip[oó]tesis|Antecedentes|Bases|Marco|Dise[nñ]o|Metodolog[ií]a|T[eé]cnicas|Validez|[EÉ]tica|Alcance|Cap[ií]tulo)\b.{0,95}$",
    re.IGNORECASE,
)


def _detectar_nivel_subtitulo_numerado(linea: str) -> int | None:
    """Detecta subtítulos académicos numerados (1.1, 2.1.1, 2. Contexto...) para preservarlos como heading."""
    limpia = linea.strip()
    if not limpia or len(limpia) > 120 or limpia.endswith((".", ";", "?", "!")):
        return None
    coinc_multi = _SUBTITULO_NUMERADO_MULTINIVEL_RE.match(limpia)
    if coinc_multi:
        profundidad = coinc_multi.group(1).count(".")
        return 2 if profundidad == 1 else 3
    if _SUBTITULO_NUMERADO_SIMPLE_RE.match(limpia):
        return 2
    return None


def markdown_a_bloques(content: str, stable_key: str) -> list[dict]:
    """Convierte un subconjunto Markdown a bloques v1 con IDs deterministas."""
    resultado = []
    lineas_parrafo = []
    elementos_lista = []
    tipo_lista = None
    en_codigo = False
    lineas_codigo = []

    def id_bloque(indice: int) -> str:
        return str(uuid5(NAMESPACE_URL, f"tesismcp:{stable_key}:block:{indice}"))

    def volcar_parrafo():
        if lineas_parrafo:
            resultado.append({"type": "paragraph", "id": id_bloque(len(resultado)), "text": "\n".join(lineas_parrafo)})
            lineas_parrafo.clear()

    def vaciar_lista():
        nonlocal tipo_lista
        if elementos_lista:
            resultado.append({"type": tipo_lista, "id": id_bloque(len(resultado)), "items": list(elementos_lista)})
            elementos_lista.clear()
            tipo_lista = None

    for linea_cruda in content.splitlines():
        linea = linea_cruda.strip()
        if linea.startswith("```"):
            volcar_parrafo()
            vaciar_lista()
            if en_codigo:
                resultado.append({"type": "code_block", "id": id_bloque(len(resultado)), "text": "\n".join(lineas_codigo)})
                lineas_codigo.clear()
            en_codigo = not en_codigo
            continue
        if en_codigo:
            lineas_codigo.append(linea_cruda)
            continue
        if not linea:
            volcar_parrafo()
            vaciar_lista()
            continue
        if linea in {"---", "***", "___"} or (len(linea) >= 3 and set(linea) <= {"-", "*", "_"}):
            volcar_parrafo()
            vaciar_lista()
            continue
        if linea.startswith("#"):
            nivel = len(linea) - len(linea.lstrip("#"))
            if 1 <= nivel <= 6 and len(linea) > nivel and linea[nivel] == " " and linea[nivel:].strip():
                volcar_parrafo()
                vaciar_lista()
                resultado.append({"type": "heading", "id": id_bloque(len(resultado)), "level": nivel,
                               "text": linea[nivel:].strip()})
                continue
        nivel_subtitulo = _detectar_nivel_subtitulo_numerado(linea)
        if nivel_subtitulo is not None and not lineas_parrafo and tipo_lista is None:
            volcar_parrafo()
            vaciar_lista()
            resultado.append({"type": "heading", "id": id_bloque(len(resultado)), "level": nivel_subtitulo,
                           "text": linea})
            continue
        if linea.startswith(("- ", "* ")):
            volcar_parrafo()
            if tipo_lista not in (None, "bullet_list"):
                vaciar_lista()
            tipo_lista = "bullet_list"
            elementos_lista.append(linea[2:].strip())
            continue
        if linea[:1].isdigit() and ". " in linea[:5]:
            volcar_parrafo()
            if tipo_lista not in (None, "ordered_list"):
                vaciar_lista()
            tipo_lista = "ordered_list"
            elementos_lista.append(linea.split(". ", 1)[1].strip())
            continue
        if linea.startswith("> "):
            volcar_parrafo()
            vaciar_lista()
            resultado.append({"type": "blockquote", "id": id_bloque(len(resultado)), "text": linea[2:]})
            continue
        vaciar_lista()
        lineas_parrafo.append(linea)
    volcar_parrafo()
    vaciar_lista()
    if en_codigo:
        resultado.append({"type": "code_block", "id": id_bloque(len(resultado)), "text": "\n".join(lineas_codigo)})
    return resultado


def markdown_a_contenido_arbol(content: str, stable_key: str) -> tuple[dict, str]:
    """Convierte Markdown textual explícito a árbol v1 y valida límites/esquema."""
    if not isinstance(content, str) or not content.strip():
        raise ErrorDominio("VALIDATION_ERROR", "El contenido Markdown debe ser texto no vacío")
    arbol = {"schema_version": VERSION_ESQUEMA_ANTERIOR, "blocks": markdown_a_bloques(content, stable_key)}
    return normalizar_contenido_arbol(arbol)


def _bloques_anteriores(content: str, revision: ChapterRevision) -> list[dict]:
    """Proyecta una revisión heredada a bloques estables de solo lectura."""
    return markdown_a_bloques(content, f"legacy-revision:{revision.pk}")


def _pasos_relevantes_para_capitulo(perfil: ResearchProfile, chapter_no: int) -> tuple[set[str], set[str], Any]:
    codigos_capitulo = set(CHAPTER_STEPS.get(chapter_no, ()))
    if perfil.workflow_mode != ResearchProfile.WorkflowMode.CONFIGURABLE_GRAPH or not perfil.active_workflow:
        codigos_hasta_cap = {
            codigo
            for cap_n, pasos in CHAPTER_STEPS.items()
            if cap_n <= chapter_no
            for codigo in pasos
        }
        return codigos_hasta_cap, codigos_hasta_cap, None

    wf = perfil.active_workflow
    tareas = list(wf.tasks.values_list("task_id", "legacy_step_code", "chapter_no"))
    task_a_legacy = {tid: leg for tid, leg, _ in tareas if leg}
    semillas = {tid for tid, _, cap in tareas if cap == chapter_no} | codigos_capitulo

    prereqs: dict[str, list[str]] = defaultdict(list)
    for dep in WorkflowDependency.objects.filter(workflow=wf).select_related("source_task", "target_task"):
        prereqs[dep.source_task.task_id].append(dep.target_task.task_id)

    visitados = set(semillas)
    cola = deque(semillas)
    while cola:
        actual_tid = cola.popleft()
        for prev_tid in prereqs.get(actual_tid, ()):
            if prev_tid not in visitados:
                visitados.add(prev_tid)
                cola.append(prev_tid)

    codigos_legados = set(codigos_capitulo) | {
        task_a_legacy[tid] for tid in visitados if tid in task_a_legacy
    }
    return visitados, codigos_legados, wf


def documento_capitulo_desactualizado(
    proyecto,
    perfil: ResearchProfile,
    chapter_no: int,
    revision: ChapterDocumentRevision | None,
) -> bool:
    """Determina si el capítulo quedó desactualizado respecto de sus propias tareas o prerrequisitos."""
    if revision is None or revision.state_version == perfil.lock_version:
        return False
    ts_rev = revision.created_at
    tareas_relevantes, codigos_legados, wf = _pasos_relevantes_para_capitulo(perfil, chapter_no)
    if wf is not None:
        if wf.created_at > ts_rev:
            return True
        if WorkflowTaskExecution.objects.filter(
            workflow=wf, task__task_id__in=tareas_relevantes, created_at__gt=ts_rev,
        ).exists():
            return True
        if StepProgress.objects.filter(
            project=proyecto, step_code__in=codigos_legados,
            workflow=wf, workflow_version_no=wf.version_no, updated_at__gt=ts_rev,
        ).exists():
            return True
    elif StepProgress.objects.filter(
        project=proyecto, step_code__in=codigos_legados, updated_at__gt=ts_rev,
    ).exists():
        return True

    return ChapterRevision.objects.filter(
        chapter__project=proyecto, step_code__in=codigos_legados, created_at__gt=ts_rev,
    ).exists()


def obtener_capitulo_documento(actor, project_id, chapter_no: int) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    if chapter_no not in CHAPTER_STEPS:
        raise ErrorDominio("NOT_FOUND", "Capítulo no disponible en la plataforma")
    documento = ChapterDocument.objects.filter(chapter__project=proyecto, chapter__number=chapter_no).select_related(
        "chapter", "current_revision",
    ).first()
    if documento and documento.current_revision:
        perfil = ResearchProfile.objects.get(project=proyecto)
        revision = documento.current_revision
        return _presentar(
            documento,
            revision,
            is_stale=documento_capitulo_desactualizado(proyecto, perfil, chapter_no, revision),
        )

    latest_by_step = {}
    revisions = ChapterRevision.objects.filter(
        chapter__project=proyecto, chapter__number=chapter_no, step_code__in=CHAPTER_STEPS[chapter_no],
    ).order_by("step_code", "-revision_no")
    for revision in revisions:
        latest_by_step.setdefault(revision.step_code, revision)
    bloques = []
    for step_code in CHAPTER_STEPS[chapter_no]:
        if chapter_no == 1 and step_code in PASOS_SIN_HOJA_DOCUMENTAL:
            continue
        revision = latest_by_step.get(step_code)
        if revision is None:
            continue
        heading_id = str(uuid5(NAMESPACE_URL, f"tesismcp:legacy-step:{revision.pk}:heading"))
        bloques.append({"type": "heading", "id": heading_id, "level": 2,
                       "text": f"{step_code}. {CATALOGO_PASOS[step_code]['nombre']}"})
        bloques.extend(_bloques_anteriores(revision.content_md, revision))
    arbol = {"schema_version": VERSION_ESQUEMA_DOCUMENTO, "blocks": bloques}
    _, contenido_md = normalizar_contenido_arbol(arbol)
    version_perfil = ResearchProfile.objects.filter(project=proyecto).values_list("lock_version", flat=True).first()
    return {
        "chapter_no": chapter_no,
        "document_version": documento.lock_version if documento else 0,
        "revision_id": None,
        "revision_no": None,
        "schema_version": VERSION_ESQUEMA_DOCUMENTO,
        "content_tree": arbol,
        "content_md": contenido_md,
        "content_sha256": hashlib.sha256(contenido_md.encode("utf-8")).hexdigest() if contenido_md else "",
        "state_version": version_perfil,
        "is_legacy_projection": bool(bloques),
        "is_stale": False,
        "has_legacy_punto_cero": False,
    }


def _cita_identidad(rows: list[dict]) -> list[dict]:
    """Compara un reintento con anclas y fuentes; ignora metadatos congelados del catálogo."""
    return [
        {
            "group_id": str(fila["group_id"]),
            "block_id": str(fila["block_id"]),
            "position": fila["position"],
            "sources": [
                {"source_id": str(fuente["source_id"]), "locator": fuente["locator"]}
                for fuente in fila["sources"]
            ],
        }
        for fila in rows
    ]


def guardar_capitulo_documento(actor, project_id, chapter_no: int, content_tree: dict,
                          expected_version: int, idempotency_key: str, *,
                          citations: list[dict] | None = None,
                          source: str = ChapterDocumentRevision.Source.USER_EDIT) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if chapter_no not in CHAPTER_STEPS:
        raise ErrorDominio("NOT_FOUND", "Capítulo no disponible en la plataforma")
    if source not in ChapterDocumentRevision.Source.values:
        raise ErrorDominio("VALIDATION_ERROR", "Origen de revisión documental no admitido")
    try:
        clave = UUID(str(idempotency_key))
    except (ValueError, TypeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc
    arbol_normalizado, contenido_md = normalizar_contenido_arbol(content_tree)
    from thesis.servicios.artefactos_documentales import validar_documento_artefactos
    validar_documento_artefactos(proyecto, arbol_normalizado)
    filas_cita, hash_manifiesto_citas_sha256 = normalizar_cita_marcas(proyecto, arbol_normalizado, citations or [])
    tree_bytes = json.dumps(arbol_normalizado, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    hash_contenido_sha256 = hashlib.sha256(tree_bytes).hexdigest()

    with transaction.atomic():
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        capitulo, _ = Chapter.objects.get_or_create(project=proyecto, number=chapter_no)
        capitulo = Chapter.objects.select_for_update().get(pk=capitulo.pk)
        documento = ChapterDocument.objects.select_for_update().filter(chapter=capitulo).first()
        if documento is None:
            documento = ChapterDocument.objects.create(chapter=capitulo, updated_by=actor)

        existente = ChapterDocumentRevision.objects.filter(document=documento, idempotency_key=clave).first()
        if existente:
            if (existente.content_sha256 != hash_contenido_sha256 or existente.source != source
                    or _cita_identidad(filas_cita) != _cita_identidad(listar_cita_marcas(existente))):
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "idempotency_key ya se usó con otro documento")
            return _presentar(
                documento,
                existente,
                is_stale=documento_capitulo_desactualizado(proyecto, perfil, chapter_no, existente),
            ) | {
                "document_version": existente.revision_no,
                "current_document_version": documento.lock_version,
                "is_current": documento.current_revision_id == existente.id,
                "idempotent": True,
            }

        if documento.lock_version != expected_version:
            raise ErrorDominio("VERSION_CONFLICT", "El documento cambió; carga su versión vigente antes de guardar")
        if capitulo.status in (Chapter.Status.READY, Chapter.Status.APPROVED):
            raise ErrorDominio("VERSION_CONFLICT", "El capítulo debe volver a borrador antes de editar el documento")

        if capitulo.status == Chapter.Status.CHANGES_REQUESTED:
            capitulo.reanudar_edicion()
            capitulo.save(update_fields=["status", "updated_at"])
        perfil.lock_version += 1
        perfil.save(update_fields=["lock_version", "updated_at"])
        revision_no = documento.lock_version + 1
        revision = ChapterDocumentRevision.objects.create(
            document=documento,
            revision_no=revision_no,
            schema_version=arbol_normalizado["schema_version"],
            content_tree=arbol_normalizado,
            content_md=contenido_md,
            content_sha256=hash_contenido_sha256,
            citation_manifest_sha256=hash_manifiesto_citas_sha256,
            state_version=perfil.lock_version,
            idempotency_key=clave,
            source=source,
            created_by=actor,
        )
        persist_cita_marcas(revision, actor, filas_cita)
        documento.current_revision = revision
        documento.lock_version = revision_no
        documento.updated_by = actor
        documento.save(update_fields=["current_revision", "lock_version", "updated_by", "updated_at"])
    return _presentar(documento, revision, is_stale=False) | {"idempotent": False}


def limpiar_bloques_punto_cero_capitulo_1(actor, project_id, idempotency_key: str) -> dict:
    """Remueve bloques legados de P01–P04 del Capítulo 1 creando una revisión reversible."""
    actual = obtener_capitulo_documento(actor, project_id, 1)
    bloques_actuales = list((actual.get("content_tree") or {}).get("blocks") or [])
    bloques_limpios, omitidos = filtrar_bloques_sin_punto_cero(bloques_actuales)
    if omitidos == 0:
        return actual | {"removed_blocks": 0, "idempotent": True}
    ids_conservados = {str(b["id"]) for b in bloques_limpios}
    from thesis.servicios.citas_ia import sanear_citas_para_guardar
    citas_conservadas = sanear_citas_para_guardar(actual.get("citations"), ids_conservados)
    guardado = guardar_capitulo_documento(
        actor=actor,
        project_id=project_id,
        chapter_no=1,
        content_tree={
            "schema_version": actual.get("schema_version") or VERSION_ESQUEMA_DOCUMENTO,
            "blocks": bloques_limpios,
        },
        expected_version=int(actual.get("document_version") or 0),
        idempotency_key=idempotency_key,
        citations=citas_conservadas,
        source=ChapterDocumentRevision.Source.USER_EDIT,
    )
    return guardado | {"removed_blocks": omitidos}
