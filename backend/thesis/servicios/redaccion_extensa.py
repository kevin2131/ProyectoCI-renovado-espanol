"""Orquestador CogWriter multi-pasada con RAG dedicado para redacción extensa de tesis."""

import json
import logging
import time
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from thesis.integraciones.llm import (
    AdaptadorProveedorLLM,
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorSalidaLLMInvalida,
    ErrorTiempoAgotadoProveedorLLM,
    MensajeLLM,
    ResultadoLLM,
    ResultadoTextoLLM,
)
from thesis.catalogo_pasos import TITULOS_CAPITULO
from thesis.models import AIGenerationJob
from thesis.servicios.contexto_trabajo_ia import construir_evidencia_fuentes_prompt
from thesis.servicios.decisiones_propuesta_ia import _limpiar_encabezados_duplicados_md
from thesis.servicios.materializadores_pasos.registro import _obtener_salida_paso_completado

logger = logging.getLogger(__name__)

MODO_GENERACION_ESTANDAR = "STANDARD"
MODO_GENERACION_EXTENSO = "EXTENDED"
PASOS_REDACCION_EXTENSA = frozenset({"P05", "P06", "P07", "P08", "P19", "P29"})

_CAMPOS_USAGE_ACUMULABLES = (
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "prompt_token_count",
    "candidates_token_count",
    "total_token_count",
    "input_tokens",
    "output_tokens",
)

_ESQUEMA_PLAN_P06: dict[str, Any] = {
    "type": "object",
    "properties": {
        "causas_directas": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 6},
        "efectos_directos": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 6},
        "pregunta_general": {"type": "string", "minLength": 20, "maxLength": 600},
        "preguntas_especificas": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 6},
    },
    "required": ["causas_directas", "efectos_directos", "pregunta_general", "preguntas_especificas"],
    "additionalProperties": False,
}

_SECCIONES_P05: list[dict[str, Any]] = [
    {
        "titulo": "Contexto Internacional y Estado del Arte",
        "meta_palabras": "Profundidad guiada por la evidencia internacional verificada disponible (sin relleno)",
        "consulta_rag": "contexto internacional estado del arte hallazgos empíricos limitaciones metodológicas",
        "objetivo": "Analiza el panorama internacional del problema abordado a partir de las fuentes internacionales verificadas del proyecto, contrastando hallazgos empíricos y limitaciones metodológicas reales.",
    },
    {
        "titulo": "Contexto Nacional y Realidad del Sector",
        "meta_palabras": "Profundidad guiada por la evidencia nacional/regional verificada disponible (sin relleno)",
        "consulta_rag": "contexto nacional Perú Latinoamérica brechas sector reportes antecedentes",
        "objetivo": "Examina la realidad nacional o sectorial a partir de los estudios y reportes verificados disponibles; si faltan fuentes nacionales en Biblioteca, decláralo con [REQUIERE FUENTE VERIFICADA EN BIBLIOTECA].",
    },
    {
        "titulo": "Diagnóstico de la Realidad Local y Problemática Observada",
        "meta_palabras": "Profundidad guiada por la delimitación y datos reales del proyecto (sin relleno)",
        "consulta_rag": "diagnóstico local problema causas efectos unidad de análisis indicadores",
        "objetivo": "Delimita la problemática en la unidad de análisis, lugar y periodo del proyecto vinculando las variables confirmadas; ante ausencia de métricas locales de campo usa literalmente [COMPLETAR CON DATO EMPÍRICO LOCAL].",
    },
    {
        "titulo": "Propuesta de Solución y Fundamentación Técnica",
        "meta_palabras": "Profundidad guiada por las fuentes técnicas verificadas y variables del proyecto",
        "consulta_rag": "arquitectura propuesta solución técnica metodología validación métricas",
        "objetivo": "Presenta los fundamentos técnicos y metodológicos de la intervención propuesta y cómo opera sobre las variables e indicadores del estudio según las fuentes verificadas.",
    },
    {
        "titulo": "Propósito, Alcance y Estructura de la Tesis",
        "meta_palabras": "Extensión clara y proporcional al alcance delimitado del estudio",
        "consulta_rag": "propósito objetivo alcance delimitación estructura capítulos metodología",
        "objetivo": "Sintetiza el propósito central del estudio, su alcance delimitado según P04/P03 y la organización lógica de los capítulos posteriores de la tesis.",
    },
]

_SECCIONES_P06: list[dict[str, Any]] = [
    {
        "titulo": "Dimensión Internacional del Problema",
        "meta_palabras": "Profundidad guiada por evidencia internacional verificada (sin relleno)",
        "consulta_rag": "problema internacional brecha empírica limitaciones fallas documentadas",
        "objetivo": "Fundamenta la dimensión global del problema científico o tecnológico citando evidencia internacional verificada y sus limitaciones empíricas documentadas.",
    },
    {
        "titulo": "Realidad Nacional y Diagnóstico Local",
        "meta_palabras": "Profundidad guiada por evidencia nacional y delimitación local (sin relleno)",
        "consulta_rag": "problemática nacional diagnóstico local contexto operativo indicadores",
        "objetivo": "Contextualiza las manifestaciones del problema en el entorno nacional y local del proyecto, insertando [COMPLETAR CON DATO EMPÍRICO LOCAL] si faltan cifras de campo.",
    },
    {
        "titulo": "Brecha Detectada, Delimitación y Formulación Crítica",
        "meta_palabras": "Profundidad guiada por causas, efectos y variables confirmadas",
        "consulta_rag": "causas efectos problema central variables delimitación formulación crítica",
        "objetivo": "Integra de manera narrativa las causas directas, efectos directos y pregunta general del árbol del problema con las variables confirmadas del proyecto.",
    },
]

_DIMENSIONES_P07: list[dict[str, Any]] = [
    {
        "dimension": "TEORICA",
        "etiqueta": "Justificación Teórica",
        "meta_palabras": "Profundidad guiada por marcos teóricos y vacíos verificados en las fuentes",
        "consulta_rag": "fundamento teórico modelos conceptuales vacío conocimiento literatura",
        "objetivo": "Argumenta cómo el estudio profundiza o contrasta marcos teóricos y principios técnicos frente a vacíos identificados en la literatura verificada.",
    },
    {
        "dimension": "PRACTICA",
        "etiqueta": "Justificación Práctica",
        "meta_palabras": "Profundidad guiada por utilidad operativa concreta sin inventar métricas",
        "consulta_rag": "aplicación práctica impacto operativo procesos desempeño eficiencia",
        "objetivo": "Sustenta la utilidad operativa concreta para la unidad de análisis del proyecto, evitando inventar porcentajes de mejora y colocando [COMPLETAR CON DATO EMPÍRICO LOCAL] donde falte línea base.",
    },
    {
        "dimension": "METODOLOGICA",
        "etiqueta": "Justificación Metodológica",
        "meta_palabras": "Profundidad guiada por instrumentos, procedimientos y reproducibilidad",
        "consulta_rag": "metodología diseño validación instrumentos reproducibilidad medición",
        "objetivo": "Explica el valor de los procedimientos, métricas e instrumentos verificables propuestos para futuras investigaciones en el mismo dominio.",
    },
    {
        "dimension": "SOCIAL",
        "etiqueta": "Justificación Social",
        "meta_palabras": "Profundidad guiada por beneficiarios, ética e impacto alineado al ODS",
        "consulta_rag": "impacto social beneficiarios ética sostenibilidad ODS calidad",
        "objetivo": "Analiza las implicancias éticas, económicas y sociales sobre los beneficiarios directos e indirectos en alineación con el ODS del proyecto.",
    },
]

_SECCIONES_P29: list[dict[str, Any]] = [
    {
        "titulo": "Enfoque, Tipo y Diseño de Investigación",
        "meta_palabras": "Profundidad guiada por las decisiones metodológicas de P25 y fuentes metodológicas",
        "consulta_rag": "enfoque tipo alcance diseño investigación metodología validez interna",
        "objetivo": "Desarrolla y fundamenta el enfoque, tipo, alcance y diseño de investigación definidos en P25, explicando también sus alcances y limitaciones de control interno.",
    },
    {
        "titulo": "Población, Muestra y Unidad de Análisis",
        "meta_palabras": "Profundidad guiada por la delimitación confirmada en P04",
        "consulta_rag": "población muestra muestreo unidad análisis criterios inclusión exclusión",
        "objetivo": "Describe la unidad de análisis, lugar y periodo confirmados en P04, criterios de selección e inclusión y marca [COMPLETAR CON DATO EMPÍRICO LOCAL] si falta tamaño poblacional o muestral exacto.",
    },
    {
        "titulo": "Técnicas, Instrumentos y Procedimiento de Recolección",
        "meta_palabras": "Profundidad guiada por técnicas e instrumentos acordados en P26",
        "consulta_rag": "técnicas instrumentos recolección datos métricas procedimiento medición",
        "objetivo": "Detalla paso a paso las técnicas, instrumentos y secuencia operativa de recolección de datos acordados en P26 en fases de línea base, intervención y medición.",
    },
    {
        "titulo": "Validez, Confiabilidad y Plan de Análisis de Datos",
        "meta_palabras": "Profundidad guiada por procedimientos psicométricos y estadísticos de P27",
        "consulta_rag": "validez confiabilidad pruebas estadísticas análisis datos",
        "objetivo": "Expone los procedimientos de validez y confiabilidad acordados en P27 y la ruta de análisis estadístico descriptivo e inferencial prevista.",
    },
    {
        "titulo": "Consideraciones Éticas y Confidencialidad",
        "meta_palabras": "Profundidad guiada por principios éticos y protección de datos de P28",
        "consulta_rag": "ética consentimiento informado anonimización confidencialidad protección datos",
        "objetivo": "Integra la política de consentimiento informado, anonimización, protección de datos personales y principios éticos definidos en P28.",
    },
]


def _construir_consulta_rag_dinamica(job: AIGenerationJob, eje_tematico: str) -> str:
    """Construye una consulta RAG anclada en el tema, variables y dimensiones reales del proyecto."""
    from thesis.models import ResearchVariable, VariableDimension

    partes: list[str] = []
    titulo = str(getattr(job.project, "title", "") or getattr(job.project, "name", "") or "").strip()
    if titulo:
        partes.append(titulo)
    vars_nombres = list(
        ResearchVariable.objects.filter(project_id=job.project_id)
        .order_by("ordinal")
        .values_list("name", flat=True)[:4]
    )
    if vars_nombres:
        partes.extend(vars_nombres)
    dims_nombres = list(
        VariableDimension.objects.filter(variable__project_id=job.project_id)
        .order_by("variable__ordinal", "ordinal")
        .values_list("name", flat=True)[:6]
    )
    if dims_nombres:
        partes.extend(dims_nombres)
    eje = str(eje_tematico or "").strip()
    if eje:
        partes.append(eje)
    return " ".join(partes).strip()


class TrabajoInterrumpidoEnCurso(Exception):
    """Se lanza cuando un trabajo EXTENDED deja de estar RUNNING por cancelación cooperativa."""


class _PlanP06(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    causas_directas: list[str] = Field(min_length=2, max_length=6)
    efectos_directos: list[str] = Field(min_length=2, max_length=6)
    pregunta_general: str = Field(min_length=20, max_length=600)
    preguntas_especificas: list[str] = Field(min_length=2, max_length=6)


def _verificar_trabajo_en_ejecucion(job_id: Any) -> None:
    estado = AIGenerationJob.objects.filter(pk=job_id).values_list("status", flat=True).first()
    if estado != AIGenerationJob.Status.RUNNING:
        raise TrabajoInterrumpidoEnCurso("El trabajo dejó de estar en ejecución.")


def _acumular_usage(acumulado: dict[str, Any], nuevo: dict[str, Any] | None) -> dict[str, Any]:
    res = dict(acumulado)
    res["llamadas_llm"] = int(res.get("llamadas_llm", 0)) + 1
    if not isinstance(nuevo, dict):
        return res
    for clave in _CAMPOS_USAGE_ACUMULABLES:
        val = nuevo.get(clave)
        if isinstance(val, (int, float)):
            res[clave] = int(res.get(clave, 0)) + int(val)
    detalles = nuevo.get("completion_tokens_details")
    if isinstance(detalles, dict) and isinstance(detalles.get("reasoning_tokens"), (int, float)):
        res["reasoning_tokens"] = int(res.get("reasoning_tokens", 0)) + int(detalles["reasoning_tokens"])
    return res


def _persistir_progreso(
    job: AIGenerationJob,
    *,
    etapa: str,
    paso_actual: int,
    total_pasos: int,
    palabras_acumuladas: int,
    usage_acumulado: dict[str, Any],
) -> dict[str, Any]:
    usage_con_progreso = {
        **usage_acumulado,
        "generation_depth": MODO_GENERACION_EXTENSO,
        "progreso": {
            "etapa": etapa,
            "paso_actual": paso_actual,
            "total_pasos": total_pasos,
            "palabras_acumuladas": palabras_acumuladas,
        },
    }
    AIGenerationJob.objects.filter(pk=job.pk, status=AIGenerationJob.Status.RUNNING).update(
        usage_data=usage_con_progreso
    )
    job.usage_data = usage_con_progreso
    return usage_con_progreso


def _llamar_con_reintento(
    fn: Callable[[], Any],
    *,
    max_reintentos: int = 2,
    esperas: tuple[float, ...] = (4.0, 10.0),
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Any:
    for intento in range(max_reintentos + 1):
        try:
            return fn()
        except (ErrorLimiteSolicitudesProveedorLLM, ErrorTiempoAgotadoProveedorLLM):
            if intento >= max_reintentos:
                raise
            demora = esperas[min(intento, len(esperas) - 1)]
            if demora > 0:
                sleep_fn(demora)


def _recortar_limite_parrafos(texto: str, max_chars: int) -> str:
    limpio = (texto or "").strip()
    if len(limpio) <= max_chars:
        return limpio
    parrafos = [p.strip() for p in limpio.split("\n\n") if p.strip()]
    acumulados: list[str] = []
    largo = 0
    for par in parrafos:
        extra = len(par) + (2 if acumulados else 0)
        if largo + extra <= max_chars:
            acumulados.append(par)
            largo += extra
        else:
            break
    if acumulados:
        return "\n\n".join(acumulados)
    corte = limpio[:max_chars]
    punto = corte.rfind(". ")
    if punto > int(max_chars * 0.6):
        return corte[:punto + 1].strip()
    return corte.rsplit(" ", 1)[0].strip() if " " in corte else corte


def _cola_continuidad(texto_previo: str, max_palabras: int = 150) -> str:
    palabras = (texto_previo or "").split()
    if not palabras:
        return ""
    if len(palabras) <= max_palabras:
        return " ".join(palabras)
    return " ".join(palabras[-max_palabras:])


def _sistema_redaccion_academica() -> str:
    return (
        "Eres el redactor académico sénior de TesisMCP para tesis de ingeniería universitaria en español.\n"
        "Debes redactar ÚNICAMENTE prosa académica en Markdown limpio (NO devuelvas JSON, llaves '{}', ni preámbulos conversacionales).\n"
        "Reglas estrictas de calidad y grounded truth:\n"
        "1. Desarrolla párrafos profundos, continuos y argumentativos de 130 a 220 palabras cada uno, separados por doble salto de línea (\\n\\n).\n"
        "2. Cita fuentes reales del catálogo usando [N] o [N, p. X] basándote exclusivamente en los documentos y páginas físicas provistas en el contexto.\n"
        "3. Está terminantemente prohibido inventar autores, años, DOI, porcentajes, tamaños muestrales, estadísticos (p, t, r) o resultados futuros no medidos.\n"
        "4. Si para sostener una afirmación empírica sobre la sede o población local faltan datos levantados en campo dentro del contexto, inserta literalmente el marcador `[COMPLETAR CON DATO EMPÍRICO LOCAL]` en lugar de fabricar cifras.\n"
        "5. CERO DERIVA TECNOLÓGICA O NORMATIVA: está estrictamente prohibido atribuir al proyecto o mencionar frameworks, esquemas criptográficos, software o normas externas no presentes en `problem_statement`, `input_data` ni en las fuentes verificadas (por ejemplo Blockchain, Hyperledger Fabric, firmas XAdES, DSpace o normas ISO 9001/27001/30300). Redacta íntegramente en español académico formal sin intercalar palabras en otro idioma salvo nombres propios o citas literales."
    )


def _construir_guia_estructura_tesis(job: AIGenerationJob) -> str:
    if job.workflow_id:
        caps = sorted({
            int(c)
            for c in job.workflow.tasks.filter(is_active=True, chapter_no__isnull=False).values_list("chapter_no", flat=True)
        }) or sorted(TITULOS_CAPITULO.keys())
    else:
        caps = sorted(TITULOS_CAPITULO.keys())
    detalle = "; ".join(
        f"Capítulo {cap}: {TITULOS_CAPITULO.get(cap, f'Etapa {cap}')}"
        for cap in caps
    )
    return (
        f"ESTRUCTURA OFICIAL VERIFICADA DE ESTA TESIS ({len(caps)} CAPÍTULOS): {detalle}. "
        "Respeta exactamente este número de capítulos; está prohibido afirmar que la tesis tiene cinco o seis capítulos."
    )


def _redactar_subseccion(
    job: AIGenerationJob,
    adapter: AdaptadorProveedorLLM,
    *,
    titulo_subseccion: str,
    objetivo_subseccion: str,
    meta_palabras: str,
    consulta_rag: str,
    texto_previo: str = "",
    memoria_acumulada: str = "",
    contexto_extra: str = "",
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[str, ResultadoTextoLLM]:
    _verificar_trabajo_en_ejecucion(job.pk)
    evidencia = construir_evidencia_fuentes_prompt(
        job,
        consulta_personalizada=_construir_consulta_rag_dinamica(job, consulta_rag),
        max_pasajes_por_fuente=8,
        max_chars_pasaje=950,
    )
    cola = _cola_continuidad(texto_previo)
    bloques_user = [
        f"TAREA: {job.workflow_task_id} · SUBSECCIÓN OBLIGATORIA: {titulo_subseccion}",
        f"EXTENSIÓN OBJETIVO PARA ESTA SUBSECCIÓN: {meta_palabras}.",
        f"PROPÓSITO DE ESTA SUBSECCIÓN:\n{objetivo_subseccion}",
        f"INSTRUCCIONES DEL TESISTA:\n{json.dumps(job.input_data, ensure_ascii=False)}",
        f"DEPENDENCIAS Y PERFIL VERIFICADO DEL PROYECTO:\n{json.dumps(job.context_snapshot, ensure_ascii=False)}",
    ]
    if contexto_extra:
        bloques_user.append(f"INSUMOS YA ACORDADOS EN ESTA ETAPA:\n{contexto_extra}")
    if memoria_acumulada:
        bloques_user.append(
            "SUBSECCIONES YA REDACTADAS (PROHIBIDO repetir estas ideas, ejemplos o secuencias de citas; aporta análisis nuevo específico de esta subsección):\n"
            f"{memoria_acumulada}"
        )
    if cola:
        bloques_user.append(
            "TRAMO FINAL DE LA SUBSECCIÓN ANTERIOR (continúa con coherencia sin repetir sus ideas ni abrir con fórmulas redundantes):\n"
            f"«{cola}»"
        )
    bloques_user.append(f"EVIDENCIA DOCUMENTAL VERIFICADA (RAG FOCALIZADO):\n{evidencia}")
    bloques_user.append(
        f"Entrega directamente los párrafos académicos de '{titulo_subseccion}' en español formal sin repetir el encabezado principal."
    )

    messages = [
        MensajeLLM(role="system", content=_sistema_redaccion_academica()),
        MensajeLLM(role="user", content="\n\n".join(bloques_user)),
    ]
    resultado: ResultadoTextoLLM = _llamar_con_reintento(
        lambda: adapter.generar_texto(
            messages=messages,
            model_config={"max_tokens": 4096, "reasoning_effort": "low"},
            timeout=150.0,
        ),
        sleep_fn=sleep_fn,
    )
    cuerpo = _limpiar_encabezados_duplicados_md(resultado.text, titulo_subseccion)
    return cuerpo, resultado


def _construir_contexto_etapas_previas(job: AIGenerationJob, task_ids: tuple[str, ...]) -> str:
    """Recupera salidas aceptadas de pasos previos de la etapa para redacción cohesiva."""
    ordenados = {
        tid: salida
        for tid in task_ids
        if (salida := _obtener_salida_paso_completado(job.project, tid))
    }
    if not ordenados:
        return ""
    return json.dumps(ordenados, ensure_ascii=False)


def _ejecutar_secciones_markdown(
    job: AIGenerationJob,
    adapter: AdaptadorProveedorLLM,
    *,
    titulo_capitulo: str,
    secciones: list[dict[str, Any]],
    campo_parrafos: bool,
    contexto_extra: str = "",
    max_palabras_totales: int = 11500,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    total = len(secciones)
    usage: dict[str, Any] = {}
    partes_md: list[str] = [f"## {titulo_capitulo}"]
    resumenes_previos: list[str] = []
    texto_previo = ""
    palabras_acumuladas = 0
    prov_usado = ""
    mod_usado = ""

    for indice, sec in enumerate(secciones, start=1):
        _persistir_progreso(
            job,
            etapa=f"Redactando {sec['titulo']} ({indice}/{total})...",
            paso_actual=indice - 1,
            total_pasos=total,
            palabras_acumuladas=palabras_acumuladas,
            usage_acumulado=usage,
        )
        cuerpo, res = _redactar_subseccion(
            job,
            adapter,
            titulo_subseccion=sec["titulo"],
            objetivo_subseccion=sec["objetivo"],
            meta_palabras=sec["meta_palabras"],
            consulta_rag=sec["consulta_rag"],
            texto_previo=texto_previo,
            memoria_acumulada="\n".join(resumenes_previos),
            contexto_extra=contexto_extra,
            sleep_fn=sleep_fn,
        )
        prov_usado = res.provider or prov_usado
        mod_usado = res.model or mod_usado
        usage = _acumular_usage(usage, res.usage)
        partes_md.append(f"### {sec['titulo']}\n\n{cuerpo}")
        palabras_cuerpo = cuerpo.split()
        extracto_resumen = " ".join(palabras_cuerpo[:45]) + ("..." if len(palabras_cuerpo) > 45 else "")
        resumenes_previos.append(f"- {sec['titulo']}: {extracto_resumen}")
        texto_previo = cuerpo
        palabras_acumuladas = len("\n\n".join(partes_md).split())
        _persistir_progreso(
            job,
            etapa=f"Subsección {indice}/{total} completada: {sec['titulo']}",
            paso_actual=indice,
            total_pasos=total,
            palabras_acumuladas=palabras_acumuladas,
            usage_acumulado=usage,
        )

    md_final = _limpiar_encabezados_duplicados_md("\n\n".join(partes_md))
    palabras_lista = md_final.split()
    if len(palabras_lista) > max_palabras_totales:
        md_final = " ".join(palabras_lista[:max_palabras_totales]).strip()

    parrafos = [p for p in md_final.split("\n\n") if p.strip()]
    salida: dict[str, Any] = {
        "contenido_markdown": md_final,
        "palabras_totales": len(md_final.split()),
    }
    if campo_parrafos:
        salida["num_parrafos"] = len(parrafos)
    return salida, prov_usado, mod_usado, usage


def _validar_plan_p06(raw: dict[str, Any], variables_p04: list[str]) -> _PlanP06:
    plan = _PlanP06.model_validate(raw)
    preg = plan.pregunta_general.strip()
    if not preg.startswith("¿") or not preg.endswith("?"):
        raise ValueError("pregunta_general debe iniciar con '¿' y terminar con '?'")
    faltantes = [v for v in variables_p04 if v.casefold() not in preg.casefold()]
    if faltantes:
        raise ValueError(f"pregunta_general omitió variables confirmadas de P04: {', '.join(faltantes)}")
    return plan


def _ejecutar_p06_extenso(
    job: AIGenerationJob,
    adapter: AdaptadorProveedorLLM,
    *,
    sleep_fn: Callable[[float], None],
) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    total = 1 + len(_SECCIONES_P06)
    usage: dict[str, Any] = {}
    _persistir_progreso(
        job,
        etapa="Estructurando árbol del problema y preguntas (1/4)...",
        paso_actual=0,
        total_pasos=total,
        palabras_acumuladas=0,
        usage_acumulado=usage,
    )
    _verificar_trabajo_en_ejecucion(job.pk)
    deps = (job.context_snapshot or {}).get("dependency_outputs", {}) if isinstance(job.context_snapshot, dict) else {}
    datos_p04 = deps.get("P04", {}) if isinstance(deps, dict) else {}
    variables_p04 = [str(v).strip() for v in (datos_p04.get("variables_confirmadas") or []) if str(v).strip()]
    evidencia_plan = construir_evidencia_fuentes_prompt(job, max_pasajes_por_fuente=4, max_chars_pasaje=650)

    nota_vars = (
        f"OBLIGATORIO: `pregunta_general` debe empezar con '¿', terminar con '?' e incluir literalmente TODAS estas variables de P04: {variables_p04}."
        if variables_p04
        else "OBLIGATORIO: `pregunta_general` debe empezar con '¿' y terminar con '?'."
    )
    mensajes_plan = [
        MensajeLLM(
            role="system",
            content=(
                "Eres un metodólogo experto de TesisMCP. Devuelve únicamente JSON válido para el árbol del problema "
                "y preguntas de investigación (sin incluir prosa larga del problema central)."
            ),
        ),
        MensajeLLM(
            role="user",
            content=(
                f"{nota_vars}\n"
                f"Genera `causas_directas` (2-5), `efectos_directos` (2-5), `pregunta_general` y `preguntas_especificas` (2-4).\n\n"
                f"DELIMITACIÓN P04 Y PERFIL:\n{json.dumps(job.context_snapshot, ensure_ascii=False)}\n\n"
                f"INSTRUCCIONES DEL TESISTA:\n{json.dumps(job.input_data, ensure_ascii=False)}\n\n"
                f"{evidencia_plan}"
            ),
        ),
    ]

    res_plan = _llamar_con_reintento(
        lambda: adapter.generar_estructurado(
            messages=mensajes_plan,
            output_schema=_ESQUEMA_PLAN_P06,
            model_config={"max_tokens": 2048, "reasoning_effort": "low"},
            timeout=120.0,
        ),
        sleep_fn=sleep_fn,
    )
    prov_usado = res_plan.provider
    mod_usado = res_plan.model
    usage = _acumular_usage(usage, res_plan.usage)

    try:
        plan = _validar_plan_p06(res_plan.content_json, variables_p04)
    except (ValidationError, ValueError) as exc:
        _verificar_trabajo_en_ejecucion(job.pk)
        mensajes_correccion = [
            *mensajes_plan,
            MensajeLLM(role="assistant", content=json.dumps(res_plan.content_json, ensure_ascii=False)),
            MensajeLLM(
                role="user",
                content=(
                    f"Corrige el JSON anterior porque incumplió esta regla: {exc}. "
                    f"{nota_vars}"
                ),
            ),
        ]
        res_corr = _llamar_con_reintento(
            lambda: adapter.generar_estructurado(
                messages=mensajes_correccion,
                output_schema=_ESQUEMA_PLAN_P06,
                model_config={"max_tokens": 2048, "reasoning_effort": "low"},
                timeout=120.0,
            ),
            sleep_fn=sleep_fn,
        )
        prov_usado = res_corr.provider or prov_usado
        mod_usado = res_corr.model or mod_usado
        usage = _acumular_usage(usage, res_corr.usage)
        try:
            plan = _validar_plan_p06(res_corr.content_json, variables_p04)
        except (ValidationError, ValueError) as exc_final:
            raise ErrorSalidaLLMInvalida(f"El plan estructurado P06 no cumple el esquema o variables P04: {exc_final}") from exc_final

    palabras_acumuladas = len(plan.pregunta_general.split())
    contexto_arbol = json.dumps(plan.model_dump(), ensure_ascii=False)
    partes_problema: list[str] = []
    texto_previo = ""

    for idx, sec in enumerate(_SECCIONES_P06, start=2):
        _persistir_progreso(
            job,
            etapa=f"Redactando {sec['titulo']} ({idx}/{total})...",
            paso_actual=idx - 1,
            total_pasos=total,
            palabras_acumuladas=palabras_acumuladas,
            usage_acumulado=usage,
        )
        cuerpo, res_sec = _redactar_subseccion(
            job,
            adapter,
            titulo_subseccion=sec["titulo"],
            objetivo_subseccion=sec["objetivo"],
            meta_palabras=sec["meta_palabras"],
            consulta_rag=sec["consulta_rag"],
            texto_previo=texto_previo,
            contexto_extra=contexto_arbol if idx == total else "",
            sleep_fn=sleep_fn,
        )
        prov_usado = res_sec.provider or prov_usado
        mod_usado = res_sec.model or mod_usado
        usage = _acumular_usage(usage, res_sec.usage)
        partes_problema.append(f"#### {sec['titulo']}\n\n{cuerpo}")
        texto_previo = cuerpo
        palabras_acumuladas = len("\n\n".join(partes_problema).split())
        _persistir_progreso(
            job,
            etapa=f"Subsección {idx}/{total} completada: {sec['titulo']}",
            paso_actual=idx,
            total_pasos=total,
            palabras_acumuladas=palabras_acumuladas,
            usage_acumulado=usage,
        )

    problema_central = _recortar_limite_parrafos("\n\n".join(partes_problema), 14800)
    salida = {
        "problema_central": problema_central,
        "causas_directas": plan.causas_directas,
        "efectos_directos": plan.efectos_directos,
        "pregunta_general": plan.pregunta_general,
        "preguntas_especificas": plan.preguntas_especificas,
    }
    return salida, prov_usado, mod_usado, usage


def _ejecutar_p07_extenso(
    job: AIGenerationJob,
    adapter: AdaptadorProveedorLLM,
    *,
    sleep_fn: Callable[[float], None],
) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    total = len(_DIMENSIONES_P07) + 1
    usage: dict[str, Any] = {}
    justificaciones: list[dict[str, str]] = []
    texto_previo = ""
    palabras_acumuladas = 0
    prov_usado = ""
    mod_usado = ""

    for idx, item in enumerate(_DIMENSIONES_P07, start=1):
        _persistir_progreso(
            job,
            etapa=f"Redactando {item['etiqueta']} ({idx}/{total})...",
            paso_actual=idx - 1,
            total_pasos=total,
            palabras_acumuladas=palabras_acumuladas,
            usage_acumulado=usage,
        )
        cuerpo, res = _redactar_subseccion(
            job,
            adapter,
            titulo_subseccion=item["etiqueta"],
            objetivo_subseccion=item["objetivo"],
            meta_palabras=item["meta_palabras"],
            consulta_rag=item["consulta_rag"],
            texto_previo=texto_previo,
            sleep_fn=sleep_fn,
        )
        prov_usado = res.provider or prov_usado
        mod_usado = res.model or mod_usado
        usage = _acumular_usage(usage, res.usage)
        argumento = _recortar_limite_parrafos(cuerpo, 5800)
        justificaciones.append({"dimension": item["dimension"], "argumento": argumento})
        texto_previo = argumento
        palabras_acumuladas += len(argumento.split())

    _persistir_progreso(
        job,
        etapa=f"Redactando Síntesis Ejecutiva ({total}/{total})...",
        paso_actual=total - 1,
        total_pasos=total,
        palabras_acumuladas=palabras_acumuladas,
        usage_acumulado=usage,
    )
    resumen_dims = "\n".join(f"- {j['dimension']}: {_cola_continuidad(j['argumento'], 80)}" for j in justificaciones)
    cuerpo_res, res_final = _redactar_subseccion(
        job,
        adapter,
        titulo_subseccion="Síntesis de Justificación",
        objetivo_subseccion="Integra en prosa continua ejecutiva las cuatro dimensiones de justificación demostrando la coherencia del estudio sin exceder ni inventar hallazgos.",
        meta_palabras="300 a 450 palabras (2 a 3 párrafos)",
        consulta_rag="síntesis justificación aporte teórico práctico metodológico social",
        contexto_extra=resumen_dims,
        sleep_fn=sleep_fn,
    )
    prov_usado = res_final.provider or prov_usado
    mod_usado = res_final.model or mod_usado
    usage = _acumular_usage(usage, res_final.usage)
    resumen_ejecutivo = _recortar_limite_parrafos(cuerpo_res, 3800)
    palabras_acumuladas += len(resumen_ejecutivo.split())
    _persistir_progreso(
        job,
        etapa=f"Subsección {total}/{total} completada: Síntesis Ejecutiva",
        paso_actual=total,
        total_pasos=total,
        palabras_acumuladas=palabras_acumuladas,
        usage_acumulado=usage,
    )
    return {"justificaciones": justificaciones, "resumen_ejecutivo": resumen_ejecutivo}, prov_usado, mod_usado, usage


def _ejecutar_p08_extenso(
    job: AIGenerationJob,
    adapter: AdaptadorProveedorLLM,
    *,
    sleep_fn: Callable[[float], None],
) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    etapas = [
        {
            "clave": "brecha_detectada",
            "titulo": "Brecha de Conocimiento Detectada",
            "meta_palabras": "550 a 780 palabras (3 a 4 párrafos extensos)",
            "consulta_rag": "brecha conocimiento limitaciones repositorios IA alucinación falta trazabilidad",
            "objetivo": "Argumenta con profundidad qué limitaciones empíricas y técnicas no resuelven los sistemas de gestión de tesis ni las herramientas de IA actuales, citando las fuentes verificadas.",
        },
        {
            "clave": "aporte_propuesto",
            "titulo": "Aporte Propuesto y Alcance Preliminar",
            "meta_palabras": "550 a 780 palabras (3 a 4 párrafos extensos)",
            "consulta_rag": "aporte propuesto arquitectura Zero-LLM MCP contratos validación trazabilidad",
            "objetivo": "Explica cómo la arquitectura y flujo de la solución propuesta cubre de forma verificable la brecha identificada, evitando presentar beneficios futuros como resultados ya medidos e insertando [COMPLETAR CON DATO EMPÍRICO LOCAL] si falta medición local.",
        },
    ]
    return _ejecutar_campos_extensos(job, adapter, etapas=etapas, extra={"estado_evidencia": "PENDING_EVIDENCE"}, limite_chars=7800, sleep_fn=sleep_fn)


def _ejecutar_p19_extenso(
    job: AIGenerationJob,
    adapter: AdaptadorProveedorLLM,
    *,
    sleep_fn: Callable[[float], None],
) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    etapas = [
        {
            "clave": "antecedentes_internacionales",
            "titulo": "Antecedentes Internacionales",
            "meta_palabras": "850 a 1,150 palabras (5 a 7 párrafos extensos)",
            "consulta_rag": "estudio internacional multi-agente PaperOrchestrator LLM benchmark precisión alucinación referencias",
            "objetivo": "Desarrolla los antecedentes internacionales presentes en el catálogo de fuentes detallando para cada estudio: autor, año, objetivo, diseño metodológico, muestra verificada, resultados exactos y limitaciones críticas con citas [N] / pág. física.",
            "max_chars": 24500,
        },
        {
            "clave": "antecedentes_nacionales",
            "titulo": "Antecedentes Nacionales",
            "meta_palabras": "850 a 1,150 palabras (5 a 7 párrafos extensos)",
            "consulta_rag": "tesis peruana nacional universidad UNJBG Tacna Perú muestra pretest postest T-Student sistema tesis",
            "objetivo": "Desarrolla extensamente las investigaciones y tesis peruanas del catálogo verificando autores reales, institución, diseño, muestra, resultados empíricos de página interior (evitando notas de actas de jurado) y distinguiendo propuestas cualitativas sin resultados medidos.",
            "max_chars": 24500,
        },
        {
            "clave": "sintesis_comparativa",
            "titulo": "Síntesis Comparativa y Vacío de Investigación",
            "meta_palabras": "550 a 800 palabras (3 a 4 párrafos extensos)",
            "consulta_rag": "comparación transversal brecha metodológica trazabilidad antecedentes síntesis",
            "objetivo": "Articula una comparación crítica entre los antecedentes internacionales y nacionales respecto de la solución propuesta en la tesis, insertando [COMPLETAR CON DATO EMPÍRICO LOCAL] si falta evidencia institucional local.",
            "max_chars": 11800,
        },
    ]
    return _ejecutar_campos_extensos(job, adapter, etapas=etapas, extra={}, limite_chars=24500, sleep_fn=sleep_fn)


def _ejecutar_campos_extensos(
    job: AIGenerationJob,
    adapter: AdaptadorProveedorLLM,
    *,
    etapas: list[dict[str, Any]],
    extra: dict[str, Any],
    limite_chars: int,
    sleep_fn: Callable[[float], None],
) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    total = len(etapas)
    usage: dict[str, Any] = {}
    salida: dict[str, Any] = dict(extra)
    texto_previo = ""
    palabras_acumuladas = 0
    prov_usado = ""
    mod_usado = ""

    for idx, etapa in enumerate(etapas, start=1):
        _persistir_progreso(
            job,
            etapa=f"Redactando {etapa['titulo']} ({idx}/{total})...",
            paso_actual=idx - 1,
            total_pasos=total,
            palabras_acumuladas=palabras_acumuladas,
            usage_acumulado=usage,
        )
        cuerpo, res = _redactar_subseccion(
            job,
            adapter,
            titulo_subseccion=etapa["titulo"],
            objetivo_subseccion=etapa["objetivo"],
            meta_palabras=etapa["meta_palabras"],
            consulta_rag=etapa["consulta_rag"],
            texto_previo=texto_previo,
            sleep_fn=sleep_fn,
        )
        prov_usado = res.provider or prov_usado
        mod_usado = res.model or mod_usado
        usage = _acumular_usage(usage, res.usage)
        tope = int(etapa.get("max_chars", limite_chars))
        valor_limpio = _recortar_limite_parrafos(cuerpo, tope)
        salida[etapa["clave"]] = valor_limpio
        texto_previo = valor_limpio
        palabras_acumuladas += len(valor_limpio.split())
        _persistir_progreso(
            job,
            etapa=f"Subsección {idx}/{total} completada: {etapa['titulo']}",
            paso_actual=idx,
            total_pasos=total,
            palabras_acumuladas=palabras_acumuladas,
            usage_acumulado=usage,
        )
    return salida, prov_usado, mod_usado, usage


def ejecutar_redaccion_extensa(
    job: AIGenerationJob,
    adapter: AdaptadorProveedorLLM,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> ResultadoLLM:
    """Ejecuta generación multi-pasada CogWriter en prosa libre y ensambla contrato estructurado."""
    task_id = job.workflow_task_id
    if task_id == "P05":
        salida, prov, mod, usage = _ejecutar_secciones_markdown(
            job,
            adapter,
            titulo_capitulo="Introducción",
            secciones=_SECCIONES_P05,
            campo_parrafos=True,
            contexto_extra=_construir_guia_estructura_tesis(job),
            sleep_fn=sleep_fn,
        )
    elif task_id == "P29":
        contexto_p25_p28 = _construir_contexto_etapas_previas(
            job, ("P11", "P12", "P25", "P26", "P27", "P28"),
        )
        salida, prov, mod, usage = _ejecutar_secciones_markdown(
            job,
            adapter,
            titulo_capitulo="Metodología",
            secciones=_SECCIONES_P29,
            campo_parrafos=False,
            contexto_extra=contexto_p25_p28,
            sleep_fn=sleep_fn,
        )
    elif task_id == "P06":
        salida, prov, mod, usage = _ejecutar_p06_extenso(job, adapter, sleep_fn=sleep_fn)
    elif task_id == "P07":
        salida, prov, mod, usage = _ejecutar_p07_extenso(job, adapter, sleep_fn=sleep_fn)
    elif task_id == "P08":
        salida, prov, mod, usage = _ejecutar_p08_extenso(job, adapter, sleep_fn=sleep_fn)
    elif task_id == "P19":
        salida, prov, mod, usage = _ejecutar_p19_extenso(job, adapter, sleep_fn=sleep_fn)
    else:
        raise ErrorSalidaLLMInvalida(f"La tarea '{task_id}' no soporta redacción extensa multi-pasada.")

    palabras_totales = sum(
        len(v.split())
        for v in salida.values()
        if isinstance(v, str)
    ) + sum(len(str(j.get("argumento", "")).split()) for j in (salida.get("justificaciones") or []) if isinstance(j, dict))
    total_pasos = int(((job.usage_data or {}).get("progreso") or {}).get("total_pasos", 1))
    usage_final = _persistir_progreso(
        job,
        etapa="Validando contrato académico final...",
        paso_actual=total_pasos,
        total_pasos=total_pasos,
        palabras_acumuladas=palabras_totales,
        usage_acumulado=usage,
    )
    return ResultadoLLM(
        content_json=salida,
        raw_text=json.dumps(salida, ensure_ascii=False),
        provider=prov,
        model=mod,
        usage=usage_final,
    )
