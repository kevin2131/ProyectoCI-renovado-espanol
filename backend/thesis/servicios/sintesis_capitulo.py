"""Síntesis de capítulos en prosa académica continua y mejora puntual de párrafos con IA."""

from __future__ import annotations

import logging
import re
from typing import Any
from uuid import UUID

from thesis.catalogo_pasos import TITULOS_CAPITULO
from thesis.integraciones.llm import (
    ErrorLLM,
    MensajeLLM,
    obtener_adaptador_llm,
)
from thesis.models import (
    ConsistencyRow,
    ExtractoFuente,
    ResearchProfile,
    ResearchVariable,
    SourceDocument,
    SourcePassage,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.auditoria_propuestas_ia import construir_diagnostico_concordancia
from thesis.servicios.credenciales_llm import obtener_config_llm_usuario
from thesis.servicios.documentos_capitulo import (
    markdown_a_contenido_arbol,
    obtener_capitulo_documento,
)
from thesis.servicios.errores import ErrorDominio

logger = logging.getLogger(__name__)

_MODOS_MEJORA_PARRAFO = frozenset({"expand", "polish"})
_PREFIJO_CODIGO_INTERNO_RE = re.compile(r"^(#{1,6}\s+)P\d{2}\.\s*", re.MULTILINE)


def _contar_palabras(texto: str) -> int:
    return len(re.findall(r"\S+", str(texto or "").strip()))


def _resolver_adaptador_usuario(actor: Any):
    config_usuario = obtener_config_llm_usuario(actor)
    if config_usuario is not None:
        prov_u, mod_u, clave_u, base_url_u = config_usuario
        return obtener_adaptador_llm(prov_u, api_key=clave_u, model=mod_u, base_url=base_url_u)
    return obtener_adaptador_llm()


def _resumen_contexto_proyecto(proyecto) -> str:
    perfil = ResearchProfile.objects.filter(project=proyecto).first()
    vars_qs = list(
        ResearchVariable.objects.filter(project=proyecto)
        .order_by("ordinal")
        .values_list("name", flat=True)
    )
    fila_gen = ConsistencyRow.objects.filter(project=proyecto, ordinal=0).first()
    fuentes = list(
        SourceDocument.objects.filter(project=proyecto)
        .order_by("created_at")
        .values("id", "title", "publication_year", "authors_json", "abstract")[:15]
    )

    lineas = [f"- Título oficial: {proyecto.title or proyecto.name}"]
    if vars_qs:
        lineas.append(f"- Variables confirmadas: {', '.join(vars_qs)}")
    if perfil:
        delims = [x for x in (perfil.unit_of_analysis, perfil.place, perfil.period_text) if str(x or "").strip()]
        if delims:
            lineas.append(f"- Delimitación: {' | '.join(str(x).strip() for x in delims)}")
    if fila_gen:
        if fila_gen.question_text:
            lineas.append(f"- Problema general: {fila_gen.question_text}")
        if fila_gen.objective_text:
            lineas.append(f"- Objetivo general: {fila_gen.objective_text}")
        if fila_gen.hypothesis_text:
            lineas.append(f"- Hipótesis general: {fila_gen.hypothesis_text}")
    if fuentes:
        ids_fuentes = [f["id"] for f in fuentes]
        pasajes_por_fuente: dict[Any, list[str]] = {}
        for p in (
            SourcePassage.objects.filter(excerpt__source_id__in=ids_fuentes)
            .order_by("excerpt__source_id", "excerpt__page_no", "id")
            .values("excerpt__source_id", "excerpt__page_no", "text")[:60]
        ):
            sid = p["excerpt__source_id"]
            lista = pasajes_por_fuente.setdefault(sid, [])
            if len(lista) < 4:
                pag = f"p. {p['excerpt__page_no']}" if p.get("excerpt__page_no") else "pasaje"
                lista.append(f"({pag}) {str(p['text'] or '').strip()[:420]}")
        for ex in (
            ExtractoFuente.objects.filter(source_id__in=ids_fuentes)
            .order_by("source_id", "page_no", "id")
            .values("source_id", "page_no", "text")[:40]
        ):
            lista = pasajes_por_fuente.setdefault(ex["source_id"], [])
            if len(lista) < 4:
                pag = f"p. {ex['page_no']}" if ex.get("page_no") else "extracto"
                lista.append(f"({pag}) {str(ex['text'] or '').strip()[:420]}")

        catalogo = []
        for idx, f in enumerate(fuentes, start=1):
            autores = f.get("authors_json")
            aut = ", ".join(autores[:2]) if isinstance(autores, list) and autores else str(autores or "Autor verificado")
            bloque_f = f"[{idx}] {aut} ({f.get('publication_year') or 's.f.'}). {f.get('title') or 'Sin título'}"
            pasajes = pasajes_por_fuente.get(f["id"]) or []
            if not pasajes and f.get("abstract"):
                pasajes = [f"(resumen) {str(f['abstract']).strip()[:420]}"]
            if pasajes:
                bloque_f += "\n    Pasajes verificados:\n    - " + "\n    - ".join(pasajes)
            catalogo.append(bloque_f)
        lineas.append("- Catálogo y evidencia verificada del proyecto:\n  " + "\n  ".join(catalogo))
    return "\n".join(lineas)


def sintetizar_capitulo_prosa(
    actor: Any,
    project_id: UUID,
    chapter_no: int,
    *,
    focus: str = "",
) -> dict[str, Any]:
    """Consolida el contenido de un capítulo en prosa académica continua de nivel jurado UTP."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    doc_actual = obtener_capitulo_documento(actor, proyecto.id, chapter_no)
    contenido_actual = str(doc_actual.get("content_md") or "").strip()
    if not contenido_actual:
        raise ErrorDominio(
            "VALIDATION_ERROR",
            "El capítulo aún no tiene contenido redactado para sintetizar en prosa continua.",
        )

    bloques_actuales = (doc_actual.get("content_tree") or {}).get("blocks") or []
    bloques_preservar = [
        b for b in bloques_actuales
        if b.get("type") in {"data_table", "figure"}
        or (b.get("type") == "code_block" and str(b.get("text") or "").strip().lower().startswith(("graph", "flowchart", "sequencediagram", "classdiagram", "erdiagram", "mindmap")))
    ]

    titulo_cap = TITULOS_CAPITULO.get(chapter_no, f"Capítulo {chapter_no}")
    contexto = _resumen_contexto_proyecto(proyecto)
    foco_limpio = str(focus or "").strip()
    bloque_foco = f"\nFoco adicional del tesista: {foco_limpio}" if foco_limpio else ""

    esquema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["contenido_markdown", "resumen_cambios"],
        "properties": {
            "contenido_markdown": {"type": "string", "minLength": 200},
            "resumen_cambios": {"type": "string", "minLength": 10},
        },
    }

    mensajes = [
        MensajeLLM(
            role="system",
            content=(
                "Eres el editor académico senior de TesisMCP (estándar UTP Ingeniería de Sistemas e Informática, APA 7). "
                "Tu tarea es consolidar el borrador fragmentado de un capítulo en prosa académica continua, cohesionada y lista para jurado.\n"
                "REGLAS ESTRICTAS:\n"
                "1. NUMERACIÓN FORMAL UTP: usa encabezados Markdown `##` y `###` con numeración académica limpia (`## 1.1 ...`, `## 2.1 ...`), "
                "ELIMINANDO por completo cualquier código interno de paso como `P06.`, `P09.`, `P13.`, `P21.`.\n"
                "2. PROFUNDIDAD GUIADA POR EVIDENCIA Y COHERENCIA (SIN RELLENO ARTIFICIAL): desarrolla y articula los argumentos "
                "aprovechando los pasajes verificados `[N]` del catálogo del proyecto, contrastando enfoques y vinculando explícitamente "
                "las variables, dimensiones, objetivos e hipótesis confirmadas. Dale a cada subcapítulo la extensión natural que respalda "
                "la evidencia real sin acortar información valiosa ni inflar con frases genéricas; si un subtema carece de respaldo "
                "documental en las fuentes cargadas, decláralo con `[REQUIERE FUENTE VERIFICADA EN BIBLIOTECA]`.\n"
                "3. CERO ALUCINACIONES: conserva exactamente las variables, indicadores, cifras verificadas y citas `[N]` existentes; "
                "JAMÁS inventes estadísticas, autores, años, DOI ni tecnologías que no estén en el texto base o en el contexto del proyecto.\n"
                "4. ESTILO IMPERSONAL: redacta íntegramente en tercera persona / voz impersonal formal en español académico, "
                "convirtiendo listas sueltas de fichas en prosa discursiva continua donde corresponda (manteniendo listas numeradas solo para objetivos, preguntas o hipótesis)."
            ),
        ),
        MensajeLLM(
            role="user",
            content=(
                f"Capítulo {chapter_no}: {titulo_cap}\n\n"
                f"CONTEXTO VERIFICADO DEL PROYECTO:\n{contexto}{bloque_foco}\n\n"
                f"BORRADOR ACTUAL DEL CAPÍTULO:\n{contenido_actual[:24000]}\n\n"
                "Devuelve únicamente el objeto JSON con `contenido_markdown` (prosa consolidada completa) y `resumen_cambios` (breve resumen de mejoras aplicadas)."
            ),
        ),
    ]

    adapter = _resolver_adaptador_usuario(actor)
    try:
        resultado = adapter.generar_estructurado(
            messages=mensajes,
            output_schema=esquema,
            model_config={"max_tokens": 8192, "temperature": 0.25},
            timeout=120.0,
        )
    except ErrorLLM as exc:
        raise ErrorDominio("PROVIDER_UNAVAILABLE", f"No se pudo sintetizar el capítulo con IA: {exc}") from exc

    datos = resultado.content_json if isinstance(resultado.content_json, dict) else {}
    contenido_nuevo = str(datos.get("contenido_markdown") or "").strip()
    if not contenido_nuevo:
        raise ErrorDominio("OUTPUT_INVALID", "El modelo no devolvió contenido Markdown válido para la síntesis.")
    contenido_nuevo = _PREFIJO_CODIGO_INTERNO_RE.sub(r"\1", contenido_nuevo)

    arbol_nuevo, md_normalizado = markdown_a_contenido_arbol(
        contenido_nuevo, f"chapter-synthesis:{proyecto.id}:{chapter_no}",
    )
    if bloques_preservar:
        bloques_finales = [*arbol_nuevo["blocks"], *bloques_preservar]
        arbol_nuevo = {"schema_version": arbol_nuevo["schema_version"], "blocks": bloques_finales}

    concordancia = construir_diagnostico_concordancia(proyecto, md_normalizado)
    return {
        "chapter_no": chapter_no,
        "document_version": doc_actual["document_version"],
        "before_content_md": contenido_actual,
        "after_content_md": md_normalizado,
        "after_tree": arbol_nuevo,
        "summary": str(datos.get("resumen_cambios") or "Capítulo consolidado en prosa académica continua.").strip(),
        "word_count_before": _contar_palabras(contenido_actual),
        "word_count_after": _contar_palabras(md_normalizado),
        "evidence_concordance": concordancia,
    }


def mejorar_parrafo_capitulo(
    actor: Any,
    project_id: UUID,
    chapter_no: int,
    *,
    block_id: str,
    text: str,
    mode: str = "expand",
    instruction: str = "",
) -> dict[str, Any]:
    """Expande o pule puntualmente un párrafo individual del capítulo sin recargar la hoja."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    modo = str(mode or "expand").strip().lower()
    if modo not in _MODOS_MEJORA_PARRAFO:
        raise ErrorDominio("VALIDATION_ERROR", "mode debe ser 'expand' o 'polish'")
    texto_limpio = str(text or "").strip()
    if len(texto_limpio) < 12:
        raise ErrorDominio("VALIDATION_ERROR", "El párrafo debe contener al menos 12 caracteres para mejorarlo con IA.")

    titulo_cap = TITULOS_CAPITULO.get(chapter_no, f"Capítulo {chapter_no}")
    contexto = _resumen_contexto_proyecto(proyecto)
    inst_extra = str(instruction or "").strip()
    bloque_inst = f"\nIndicación puntual del tesista: {inst_extra}" if inst_extra else ""

    if modo == "expand":
        objetivo_modo = (
            "PROFUNDIZA Y FUNDAMENTA este párrafo en prosa académica continua (sin viñetas ni encabezados) aprovechando los "
            "pasajes verificados del proyecto: incluye oración tópica clara, contraste con las fuentes verificadas `[N]` cuando "
            "aplique, análisis crítico vinculado a las variables confirmadas y cierre con transición fluida, sin relleno ni datos inventados."
        )
    else:
        objetivo_modo = (
            "PULE la redacción académica de este párrafo en español formal impersonal (APA 7): mejora cohesión, precisión "
            "terminológica, fluidez sintáctica y claridad argumentativa sin perder datos ni acortarlo drásticamente."
        )

    esquema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["enhanced_text"],
        "properties": {
            "enhanced_text": {"type": "string", "minLength": 40},
        },
    }

    mensajes = [
        MensajeLLM(
            role="system",
            content=(
                "Eres el asistente de redacción académica de TesisMCP (estándar UTP Ingeniería de Sistemas e Informática). "
                "Devuelve únicamente un JSON válido con el campo `enhanced_text` conteniendo un solo párrafo académico limpio "
                "(sin encabezados Markdown, sin viñetas y sin notas explicativas). "
                "PROHIBIDO inventar cifras, estadísticas, autores, años o citas `[N]` que no aparezcan en el párrafo original "
                "o en el catálogo de fuentes verificadas del proyecto."
            ),
        ),
        MensajeLLM(
            role="user",
            content=(
                f"Capítulo {chapter_no}: {titulo_cap}\n"
                f"CONTEXTO DEL PROYECTO:\n{contexto}{bloque_inst}\n\n"
                f"TAREA: {objetivo_modo}\n\n"
                f"PÁRRAFO ORIGINAL:\n{texto_limpio}"
            ),
        ),
    ]

    adapter = _resolver_adaptador_usuario(actor)
    try:
        resultado = adapter.generar_estructurado(
            messages=mensajes,
            output_schema=esquema,
            model_config={"max_tokens": 1200, "temperature": 0.25},
            timeout=60.0,
        )
    except ErrorLLM as exc:
        raise ErrorDominio("PROVIDER_UNAVAILABLE", f"No se pudo mejorar el párrafo con IA: {exc}") from exc

    datos = resultado.content_json if isinstance(resultado.content_json, dict) else {}
    texto_mejorado = str(datos.get("enhanced_text") or "").strip()
    if not texto_mejorado:
        raise ErrorDominio("OUTPUT_INVALID", "El modelo no devolvió texto mejorado válido.")
    # Garantizar párrafo único limpio
    texto_mejorado = " ".join(line.strip() for line in texto_mejorado.splitlines() if line.strip())

    return {
        "block_id": str(block_id),
        "mode": modo,
        "original_text": texto_limpio,
        "enhanced_text": texto_mejorado,
        "word_count_before": _contar_palabras(texto_limpio),
        "word_count_after": _contar_palabras(texto_mejorado),
    }
