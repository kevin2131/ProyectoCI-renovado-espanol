"""Auditoría determinista de cumplimiento del prompt y calidad básica de propuestas IA."""

import re
from typing import Any

from thesis.models import AIGenerationJob

_PLACEHOLDER_PATTERNS = (
    "[COMPLETAR",
    "TÍTULO POR DEFINIR",
    "NUEVO TEXTO",
    "TBD",
)
_PASOS_EXTENSOS = frozenset({"P05", "P06", "P07", "P08", "P19", "P29"})
_CITA_NUMERICA_RE = re.compile(r"\[(\d{1,3})(?:\s*,\s*p\.\s*[^\]]+)?\]")
_STOPWORDS = frozenset({
    "para", "como", "sobre", "entre", "desde", "hasta", "según", "segun",
    "donde", "cuando", "cual", "cuales", "estos", "estas", "todos", "todas",
    "debe", "deben", "paso", "tesis", "proyecto", "fuentes", "texto",
    "redacta", "redactar", "academico", "académico", "academica", "académica",
    "obligatorio", "obligatoria", "formato", "seccion", "sección", "secciones",
    "parrafo", "párrafo", "parrafos", "párrafos", "citar", "citacion", "citación",
    "citas", "estrictamente", "exclusivamente", "esquema", "estructura", "markdown",
    "siguiente", "siguientes", "usando", "utilizando", "incluir", "incluye",
    "presentar", "presenta", "desarrollar", "desarrolla", "elaborar", "elabora",
    "generar", "genera", "contenido", "campo", "campos", "salida", "objeto",
    "valido", "válido", "reglas", "contexto", "verificado", "verificadas",
    "verificados", "evidencia", "pasaje", "pasajes", "extracto", "extractos",
    "numero", "número", "orden", "estilo", "norma", "normas", "minimo", "mínimo",
    "maximo", "máximo", "elementos", "ejemplo", "cuando", "mientras", "ademas",
    "además", "tambien", "también", "dentro", "fuera", "hacia", "mediante",
    "respecto", "acerca", "partir", "forma", "manera", "nivel", "claro", "clara",
})


def _extraer_keywords_tematicas(job: AIGenerationJob, limite: int = 15) -> list[str]:
    """Extrae términos temáticos reales sin sesgo alfabético, priorizando instrucción y título."""
    fuentes_texto: list[str] = [
        str((job.input_data or {}).get("user_instruction") or ""),
        str(getattr(getattr(job, "project", None), "title", "") or ""),
        str(job.prompt_text_used or ""),
    ]
    vistos: set[str] = set()
    keywords: list[str] = []
    for bloque in fuentes_texto:
        for palabra in re.findall(r"[a-záéíóúüñ]{5,}", bloque.lower()):
            if palabra in _STOPWORDS or palabra in vistos:
                continue
            vistos.add(palabra)
            keywords.append(palabra)
            if len(keywords) >= limite:
                return keywords
    return keywords


def _calcular_cobertura_estructura(output_data: Any, output_schema: Any) -> int | None:
    """Mide el porcentaje de propiedades esperadas del esquema cubiertas con valor no vacío."""
    if not isinstance(output_data, dict) or not isinstance(output_schema, dict):
        return None
    props = output_schema.get("properties")
    if not isinstance(props, dict) or not props:
        return None
    cubiertas = 0
    for nombre in props.keys():
        valor = output_data.get(nombre)
        if isinstance(valor, str) and valor.strip():
            cubiertas += 1
        elif isinstance(valor, (list, dict)) and len(valor) > 0:
            cubiertas += 1
        elif isinstance(valor, (int, float, bool)):
            cubiertas += 1
    return round((cubiertas / len(props)) * 100)


def _extraer_cadenas(valor: Any) -> list[str]:
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, list):
        salida: list[str] = []
        for el in valor:
            salida.extend(_extraer_cadenas(el))
        return salida
    if isinstance(valor, dict):
        salida = []
        for v in valor.values():
            salida.extend(_extraer_cadenas(v))
        return salida
    return []


def construir_diagnostico_concordancia(
    proyecto,
    texto_completo: str,
    *,
    num_fuentes_autorizadas: int | None = None,
    task_id: str | None = None,
) -> dict[str, Any]:
    """Evalúa determinísticamente la concordancia con fuentes verificadas y cobertura de variables."""
    from thesis.models import ResearchVariable, SourceDocument

    texto_str = str(texto_completo or "")
    texto_lower = texto_str.lower()
    texto_upper = texto_str.upper()

    verified_sources_total = SourceDocument.objects.filter(project=proyecto).count() if proyecto is not None else 0
    limite_fuentes = max(verified_sources_total, int(num_fuentes_autorizadas or 0))

    indices_brutos = [int(m.group(1)) for m in _CITA_NUMERICA_RE.finditer(texto_str)]
    invalid_citation_indices = sorted({
        idx for idx in indices_brutos
        if idx < 1 or (limite_fuentes > 0 and idx > limite_fuentes)
    })
    cited_source_indices = sorted({
        idx for idx in indices_brutos
        if idx >= 1 and (limite_fuentes == 0 or idx <= limite_fuentes)
    })

    variables = (
        list(
            ResearchVariable.objects.filter(project=proyecto)
            .order_by("ordinal")
            .values_list("name", flat=True)
        )
        if proyecto is not None
        else []
    )
    variables_covered: list[str] = []
    variables_missing: list[str] = []
    for var_name in variables:
        limpio = str(var_name or "").strip()
        if not limpio:
            continue
        if limpio.lower() in texto_lower:
            variables_covered.append(limpio)
        else:
            tokens = [t for t in re.findall(r"[a-záéíóúüñ]{4,}", limpio.lower()) if t not in _STOPWORDS]
            if tokens and sum(1 for t in tokens if t in texto_lower) >= max(1, (len(tokens) + 1) // 2):
                variables_covered.append(limpio)
            else:
                variables_missing.append(limpio)

    evidence_gaps: list[str] = []
    if verified_sources_total == 0:
        evidence_gaps.append(
            "El proyecto no tiene fuentes cargadas en Biblioteca; importa artículos o tesis verificadas para sustentar el texto."
        )
    elif verified_sources_total < 4:
        evidence_gaps.append(
            f"El proyecto solo cuenta con {verified_sources_total} fuente(s) en Biblioteca; incorporar más fuentes enriquecerá el contraste teórico y empírico."
        )
    if invalid_citation_indices:
        evidence_gaps.append(
            f"Se detectaron citas numéricas fuera del catálogo autorizado: {invalid_citation_indices}."
        )
    elif verified_sources_total > 0 and not cited_source_indices and (task_id is None or task_id in _PASOS_EXTENSOS):
        evidence_gaps.append(
            "Hay fuentes cargadas en el proyecto pero el texto aún no incluye citas [N] que las respalden."
        )
    if variables_missing and (task_id is None or task_id in {"P05", "P06", "P07", "P08", "P09", "P11", "P19", "P21", "P25", "P29"}):
        evidence_gaps.append(
            f"Variables confirmadas aún poco reflejadas en este borrador: {', '.join(variables_missing)}."
        )
    if "[REQUIERE FUENTE" in texto_upper:
        evidence_gaps.append(
            "El borrador declaró subtemas que requieren fuentes verificadas adicionales en la Biblioteca."
        )

    needs_more_sources = (
        verified_sources_total < 4
        or "[REQUIERE FUENTE" in texto_upper
        or (verified_sources_total > 0 and not cited_source_indices and (task_id is None or task_id in _PASOS_EXTENSOS))
    )
    return {
        "verified_sources_total": verified_sources_total,
        "cited_source_indices": cited_source_indices,
        "invalid_citation_indices": invalid_citation_indices,
        "variables_total": len(variables),
        "variables_covered": variables_covered,
        "variables_missing": variables_missing,
        "evidence_gaps": evidence_gaps,
        "needs_more_sources": needs_more_sources,
    }


def evaluar_cumplimiento_propuesta(job: AIGenerationJob) -> dict[str, Any] | None:
    """Evalúa determinísticamente si una propuesta IA (SERVER o BYOA) cumple el prompt e integridad."""
    if job.status != AIGenerationJob.Status.SUCCEEDED or not job.output_data:
        return None

    cadenas = _extraer_cadenas(job.output_data)
    texto_completo = "\n".join(cadenas)
    texto_upper = texto_completo.upper()
    palabras = texto_completo.split()
    word_count = len(palabras)

    placeholder_hits = [p for p in _PLACEHOLDER_PATTERNS if p in texto_upper]

    fuentes_ctx = list((job.input_data or {}).get("source_ids") or [])
    extractos_ctx = list((job.input_data or {}).get("source_excerpts") or [])
    refs_ctx = list((job.context_snapshot or {}).get("sources") or [])
    num_fuentes_autorizadas = max(len(fuentes_ctx), len(extractos_ctx), len(refs_ctx))

    indices_citados = [int(m.group(1)) for m in _CITA_NUMERICA_RE.finditer(texto_completo)]
    invalid_citation_indices = sorted({
        idx for idx in indices_citados
        if idx < 1 or (num_fuentes_autorizadas > 0 and idx > num_fuentes_autorizadas)
    })
    has_citations = bool(indices_citados)

    keywords = _extraer_keywords_tematicas(job, limite=15)
    texto_lower = texto_completo.lower()
    if keywords:
        coincidencias = sum(1 for kw in keywords if kw in texto_lower)
        cobertura_tematica = round((coincidencias / len(keywords)) * 100)
    else:
        cobertura_tematica = None

    cobertura_estructura = _calcular_cobertura_estructura(job.output_data, job.output_schema_used)
    if cobertura_estructura is not None and cobertura_tematica is not None:
        prompt_keyword_coverage = round(0.6 * cobertura_estructura + 0.4 * cobertura_tematica)
    elif cobertura_estructura is not None:
        prompt_keyword_coverage = cobertura_estructura
    elif cobertura_tematica is not None:
        prompt_keyword_coverage = cobertura_tematica
    else:
        prompt_keyword_coverage = 100

    min_palabras = 150 if job.workflow_task_id in _PASOS_EXTENSOS else 30
    checks: list[dict[str, str]] = []
    status = "PASS"

    if placeholder_hits:
        status = "WARN"
        checks.append({
            "code": "PLACEHOLDERS_PRESENT",
            "severity": "WARN",
            "message": f"Contiene marcadores por completar: {', '.join(placeholder_hits)}",
        })

    if word_count < min_palabras:
        status = "WARN"
        checks.append({
            "code": "LOW_WORD_COUNT",
            "severity": "WARN",
            "message": f"Extensión baja ({word_count} palabras; esperado >= {min_palabras} para {job.workflow_task_id}).",
        })

    if invalid_citation_indices:
        status = "BLOCK"
        checks.append({
            "code": "OUT_OF_RANGE_CITATIONS",
            "severity": "BLOCK",
            "message": f"Citas numéricas fuera de rango respecto al catálogo ({invalid_citation_indices}).",
        })
    elif num_fuentes_autorizadas > 0 and not has_citations and job.workflow_task_id in _PASOS_EXTENSOS:
        if status == "PASS":
            status = "WARN"
        checks.append({
            "code": "MISSING_SOURCE_CITATIONS",
            "severity": "WARN",
            "message": "Se enviaron fuentes verificadas pero la redacción no incluye citas [N].",
        })

    if prompt_keyword_coverage < 30 and keywords:
        if status == "PASS":
            status = "WARN"
        checks.append({
            "code": "LOW_PROMPT_COVERAGE",
            "severity": "WARN",
            "message": f"Baja coincidencia con términos clave del prompt ({prompt_keyword_coverage}%).",
        })

    if not checks:
        checks.append({
            "code": "ALL_CHECKS_PASSED",
            "severity": "PASS",
            "message": f"Cumple extensión ({word_count} pal.), cobertura del prompt ({prompt_keyword_coverage}%) e integridad de citas.",
        })

    evidence_concordance = construir_diagnostico_concordancia(
        getattr(job, "project", None),
        texto_completo,
        num_fuentes_autorizadas=num_fuentes_autorizadas,
        task_id=job.workflow_task_id,
    )

    return {
        "status": status,
        "word_count": word_count,
        "placeholder_hits": placeholder_hits,
        "invalid_citation_indices": invalid_citation_indices,
        "has_citations": has_citations,
        "prompt_keyword_coverage": prompt_keyword_coverage,
        "checks": checks,
        "evidence_concordance": evidence_concordance,
    }
