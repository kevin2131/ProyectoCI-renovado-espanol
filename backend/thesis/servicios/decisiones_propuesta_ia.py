"""Revisión y decisión explícita de propuestas generadas con IA."""
import hashlib
import json
import re
import unicodedata
from typing import Any
from uuid import UUID
from django.db import transaction
from django.utils import timezone
from pydantic import ValidationError
from thesis.catalogo_pasos import CATALOGO_PASOS
from thesis.models import AIGenerationJob, Chapter, ChapterDocumentRevision, ResearchProfile
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.citas_ia import sanear_citas_para_guardar
from thesis.servicios.contexto_trabajo_ia import _contexto_trabajo_es_actual
from thesis.servicios.documentos_capitulo import (
    obtener_capitulo_documento,
    markdown_a_contenido_arbol,
    normalizar_contenido_arbol,
    guardar_capitulo_documento,
)
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.contratos_pasos import CONTRACTS
from thesis.servicios.pasos import guardar_paso
from thesis.servicios.recorridos import ejecutar_personalizado_recorrido_tarea

TAREAS_DE_CONTENIDO_TEXTUAL = frozenset({"P05", "P29"})
TAREAS_SIN_HOJA_DOCUMENTAL = frozenset({"P01", "P02", "P03", "P04"})
ENCABEZADOS_FORMALES_UTP: dict[str, str] = {
    "P05": "1.1 Realidad problemática",
    "P06": "1.2 Formulación del problema",
    "P07": "1.3 Justificación de la investigación",
    "P08": "1.4 Alcance y aporte esperado",
    "P09": "2.1 Objetivos de la investigación",
    "P10": "2.2 Preguntas específicas de investigación",
    "P11": "2.3 Hipótesis de investigación",
    "P12": "2.4 Operacionalización de variables",
    "P13": "3.1 Selección de antecedentes de investigación",
    "P14": "3.2 Criterios de inclusión y exclusión",
    "P15": "3.3 Registro del cribado PRISMA",
    "P16": "3.4 Matriz de revisión de literatura",
    "P17": "3.5 Síntesis crítica de ejes temáticos",
    "P18": "3.6 Identificación de la brecha científica",
    "P19": "3.7 Antecedentes de la investigación",
    "P20": "3.8 Referencias de antecedentes",
    "P21": "4.1 Bases teóricas",
    "P22": "4.2 Definiciones conceptuales",
    "P23": "4.3 Modelo conceptual",
    "P24": "4.4 Proposiciones teóricas",
    "P25": "5.1 Diseño metodológico",
    "P26": "5.2 Técnicas e instrumentos de recolección",
    "P27": "5.3 Validez y confiabilidad",
    "P28": "5.4 Aspectos éticos de la investigación",
    "P29": "5.5 Redacción metodológica integrada",
    "P30": "Anexo A. Banco de ítems del cuestionario",
    "P31": "Anexo B. Guía de entrevista semiestructurada",
    "P32": "Anexo C. Validación piloto del instrumento",
}


def encabezado_formal_paso(task_id: str) -> str:
    """Devuelve el subtítulo académico numerado UTP sin exponer códigos internos P0X."""
    formal = ENCABEZADOS_FORMALES_UTP.get(task_id)
    if formal:
        return formal
    info = CATALOGO_PASOS.get(task_id, {})
    return str(info.get("nombre") or "Sección metodológica").strip()
_ENCABEZADO_PEGADO_RE = re.compile(r"^(#{1,6}\s+)([A-Za-zÁÉÍÓÚáéíóúÑñ]+)(\d+(?:\.\d+)*)\b")
_NUMERO_PEGADO_TITULO_RE = re.compile(r"^(#{1,6}\s+)(\d+(?:\.\d+)*)([A-ZÁÉÍÓÚÑ])")
DIMENSIONES_JUSTIFICACION_ETIQUETAS = {
    "TEORICA": "Teórica",
    "PRACTICA": "Práctica",
    "METODOLOGICA": "Metodológica",
    "SOCIAL": "Social",
}
_ETIQUETAS_CATALOGO = {
    "APLICADA": "Aplicada",
    "BASICA": "Básica",
    "DESCRIPTIVA": "Descriptiva",
    "CORRELACIONAL": "Correlacional",
    "EXPLICATIVA": "Explicativa",
    "EXPLORATORIO": "Exploratorio",
    "DESCRIPTIVO": "Descriptivo",
    "EXPLICATIVO": "Explicativo",
    "CUANTITATIVO": "Cuantitativo",
    "CUALITATIVO": "Cualitativo",
    "MIXTO": "Mixto",
    "EXPERIMENTAL": "Experimental",
    "PREEXPERIMENTAL": "Preexperimental",
    "CUASIEXPERIMENTAL": "Cuasiexperimental",
    "NO_EXPERIMENTAL": "No experimental",
    "TRANSVERSAL": "Transversal",
    "LONGITUDINAL": "Longitudinal",
    "NOMINAL": "Nominal",
    "ORDINAL": "Ordinal",
    "INTERVALO": "Intervalo",
    "RAZON": "Razón",
    "JUICIO_EXPERTOS_AIKEN": "Juicio de expertos (V de Aiken)",
    "ANALISIS_FACTORIAL": "Análisis factorial",
    "VALIDEZ_CONTENIDO": "Validez de contenido",
    "ALFA_CRONBACH": "Alfa de Cronbach",
    "OMEGA_MCDONALD": "Omega de McDonald",
    "KR_20": "Kuder-Richardson (KR-20)",
    "TEST_RETEST": "Test-retest",
    "LIKERT_5": "Escala Likert de 5 puntos",
    "LIKERT_7": "Escala Likert de 7 puntos",
    "DICOTOMICA": "Dicotómica",
    "CALIBRADO": "Calibrado",
    "REQUIERE_REVISION": "Requiere revisión",
}


def _etiqueta_catalogo(valor: Any) -> str:
    clave = str(valor or "").strip().upper()
    if clave in _ETIQUETAS_CATALOGO:
        return _ETIQUETAS_CATALOGO[clave]
    return _etiqueta_clave_humana(str(valor or ""))


def _normalizar_texto_titulo(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", sin_tildes).strip().casefold()


def _limpiar_encabezados_duplicados_md(texto: str, titulo_seccion: str | None = None) -> str:
    """Suprime título redundante al inicio y encabezados Markdown consecutivos idénticos."""
    if not isinstance(texto, str) or not texto.strip():
        return ""
    lineas = texto.replace("\r\n", "\n").split("\n")
    objetivo = _normalizar_texto_titulo(titulo_seccion) if titulo_seccion else ""
    primer_no_vacio_procesado = False
    ultimo_encabezado = objetivo
    salida: list[str] = []

    for linea in lineas:
        stripped = linea.strip()
        if not stripped:
            salida.append("")
            continue
        coinc = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if coinc:
            linea_saneada = _ENCABEZADO_PEGADO_RE.sub(r"\1\2 \3", stripped)
            linea_saneada = _NUMERO_PEGADO_TITULO_RE.sub(r"\1\2 \3", linea_saneada)
            coinc_saneada = re.match(r"^(#{1,6})\s+(.+)$", linea_saneada)
            norm = _normalizar_texto_titulo(coinc_saneada.group(2) if coinc_saneada else coinc.group(2))
            if not primer_no_vacio_procesado and objetivo and norm == objetivo:
                primer_no_vacio_procesado = True
                continue
            if norm and norm == ultimo_encabezado:
                primer_no_vacio_procesado = True
                continue
            ultimo_encabezado = norm
            primer_no_vacio_procesado = True
            salida.append(linea_saneada)
            continue
        else:
            primer_no_vacio_procesado = True
            ultimo_encabezado = ""
        primer_no_vacio_procesado = True
        salida.append(linea.rstrip())

    return re.sub(r"\n{3,}", "\n\n", "\n".join(salida)).strip()


def _etiqueta_clave_humana(clave: str) -> str:
    return clave.replace("_", " ").strip().capitalize()


def _formatear_valor_generico_md(valor: Any, nivel_titulo: int = 3) -> list[str]:
    lineas: list[str] = []
    if isinstance(valor, dict):
        for k, v in valor.items():
            etiqueta = _etiqueta_clave_humana(str(k))
            if isinstance(v, (dict, list)):
                prefijo = "#" * min(nivel_titulo, 6)
                lineas.append(f"{prefijo} {etiqueta}")
                lineas.extend(_formatear_valor_generico_md(v, min(nivel_titulo + 1, 6)))
            elif v is not None and str(v).strip():
                lineas.append(f"**{etiqueta}:** {v}")
        return lineas
    if isinstance(valor, list):
        for idx, elemento in enumerate(valor, start=1):
            if isinstance(elemento, dict):
                titulo_item = (
                    elemento.get("titulo_tentativo")
                    or elemento.get("titulo")
                    or elemento.get("nombre_teoria")
                    or elemento.get("termino")
                    or elemento.get("variable")
                    or elemento.get("dimension")
                    or f"Elemento {idx}"
                )
                lineas.append(f"- **{titulo_item}**")
                for subk, subv in elemento.items():
                    if subk in {"titulo_tentativo", "titulo", "nombre_teoria", "termino", "variable", "dimension"}:
                        continue
                    if isinstance(subv, list):
                        lineas.append(f"  - {_etiqueta_clave_humana(str(subk))}: {', '.join(str(x) for x in subv)}")
                    elif isinstance(subv, dict):
                        pares = "; ".join(f"{_etiqueta_clave_humana(str(dk))}: {dv}" for dk, dv in subv.items())
                        lineas.append(f"  - {_etiqueta_clave_humana(str(subk))}: {pares}")
                    elif subv is not None and str(subv).strip():
                        lineas.append(f"  - {_etiqueta_clave_humana(str(subk))}: {subv}")
            elif str(elemento).strip():
                lineas.append(f"- {elemento}")
        return lineas
    if valor is not None and str(valor).strip():
        lineas.append(str(valor).strip())
    return lineas


def _agregar_lista_numerada(secciones: list[str], titulo: str, elementos: list[Any]) -> None:
    limpios = [str(e).strip() for e in (elementos or []) if str(e).strip()]
    if limpios:
        secciones.append(f"### {titulo}\n\n" + "\n".join(f"{i}. {e}" for i, e in enumerate(limpios, start=1)))


def _agregar_lista_vinetas(secciones: list[str], titulo: str, elementos: list[Any]) -> None:
    limpios = [str(e).strip() for e in (elementos or []) if str(e).strip()]
    if limpios:
        secciones.append(f"### {titulo}\n\n" + "\n".join(f"- {e}" for e in limpios))


def _formatear_p01(output_data: dict[str, Any], secciones: list[str]) -> None:
    temas = output_data.get("temas_propuestos") or []
    pre_id = output_data.get("tema_preseleccionado_id")
    pre = next((t for t in temas if t.get("id") == pre_id), None)
    if pre:
        secciones.append(f"**Tema preseleccionado:** {str(pre.get('titulo_tentativo', '')).strip()}")
    for idx, tema in enumerate(temas, start=1):
        titulo = str(tema.get("titulo_tentativo", f"Tema {idx}")).strip()
        marca = " (Preseleccionado)" if pre_id is not None and tema.get("id") == pre_id else ""
        viab = str(tema.get("viabilidad_preliminar", "")).strip().capitalize()
        pros = "; ".join(str(p).strip() for p in (tema.get("pros") or []) if str(p).strip())
        contras = "; ".join(str(c).strip() for c in (tema.get("contras") or []) if str(c).strip())
        lineas = [f"### {idx}. {titulo}{marca}"]
        if viab:
            lineas.append(f"**Viabilidad preliminar:** {viab}")
        if pros:
            lineas.append(f"**Ventajas:** {pros}")
        if contras:
            lineas.append(f"**Limitaciones:** {contras}")
        secciones.append("\n\n".join(lineas))


def _formatear_p02(output_data: dict[str, Any], secciones: list[str]) -> None:
    ganador = str(output_data.get("tema_ganador_titulo", "")).strip()
    if ganador:
        secciones.append(f"**Tema seleccionado por factibilidad:** {ganador}")
    for fila in output_data.get("matriz_comparativa") or []:
        titulo = str(fila.get("titulo", "Alternativa")).strip()
        total = fila.get("puntaje_total")
        puntajes = fila.get("puntajes") or {}
        desglose = (
            f"Acceso a datos: {puntajes.get('acceso_a_datos', '-')}/5, "
            f"relevancia profesional: {puntajes.get('relevancia_profesional', '-')}/5, "
            f"brecha de conocimiento: {puntajes.get('brecha_conocimiento', '-')}/5, "
            f"recursos disponibles: {puntajes.get('recursos_disponibles', '-')}/5"
        )
        just = str(fila.get("justificacion_eleccion", "")).strip()
        cuerpo = [f"### {titulo} ({total}/20)" if total is not None else f"### {titulo}"]
        cuerpo.append(f"**Desglose de criterios:** {desglose}.")
        if just:
            cuerpo.append(just)
        secciones.append("\n\n".join(cuerpo))


def _formatear_p03(output_data: dict[str, Any], secciones: list[str]) -> None:
    ods_num = output_data.get("ods_principal_numero")
    ods_nom = str(output_data.get("ods_principal_nombre", "")).strip()
    meta = str(output_data.get("meta_ods_especifica", "")).strip()
    linea = str(output_data.get("linea_utp_vinculada", "")).strip()
    ficha = []
    if ods_num or ods_nom:
        ficha.append(f"- **Objetivo de Desarrollo Sostenible:** ODS {ods_num}: {ods_nom}" + (f" (Meta {meta})" if meta else ""))
    if linea:
        ficha.append(f"- **Línea de investigación:** {linea}")
    if ficha:
        secciones.append("### Alineación Normativa\n\n" + "\n".join(ficha))
    arg = _limpiar_encabezados_duplicados_md(str(output_data.get("argumento_alineacion", "")), "Argumento de Alineación")
    if arg:
        secciones.append(f"### Argumento de Alineación\n\n{arg}")


def _formatear_p04(output_data: dict[str, Any], secciones: list[str]) -> None:
    titulo = str(output_data.get("titulo_oficial", "")).strip()
    vars_conf = [str(v).strip() for v in (output_data.get("variables_confirmadas") or []) if str(v).strip()]
    unidad = str(output_data.get("unidad_analisis_confirmada", "")).strip()
    lugar = str(output_data.get("lugar_confirmado", "")).strip()
    periodo = output_data.get("periodo_confirmado")
    ficha = []
    if titulo:
        ficha.append(f"- **Título oficial delimitado:** {titulo}")
    if vars_conf:
        ficha.append(f"- **Variables confirmadas:** {', '.join(vars_conf)}")
    if unidad:
        ficha.append(f"- **Unidad de análisis:** {unidad}")
    if lugar:
        ficha.append(f"- **Lugar:** {lugar}")
    if periodo:
        ficha.append(f"- **Periodo:** {periodo}")
    if ficha:
        secciones.append("\n".join(ficha))


def _formatear_p10(output_data: dict[str, Any], secciones: list[str]) -> None:
    preg = _limpiar_encabezados_duplicados_md(str(output_data.get("pregunta_general", "")), "Pregunta General")
    if preg:
        secciones.append(f"### Pregunta General\n\n{preg}")
    _agregar_lista_numerada(secciones, "Preguntas Específicas", output_data.get("preguntas_especificas") or [])


def _formatear_p11(output_data: dict[str, Any], secciones: list[str]) -> None:
    tipo = _etiqueta_catalogo(output_data.get("tipo_investigacion"))
    var_ind = str(output_data.get("variable_independiente", "")).strip()
    var_dep = str(output_data.get("variable_dependiente", "")).strip()
    ficha = []
    if tipo:
        ficha.append(f"- **Tipo de Investigación:** {tipo}")
    if var_ind:
        ficha.append(f"- **Variable Independiente:** {var_ind}")
    if var_dep:
        ficha.append(f"- **Variable Dependiente:** {var_dep}")
    if ficha:
        secciones.append("### Clasificación y Variables\n\n" + "\n".join(ficha))
    hip_gen = _limpiar_encabezados_duplicados_md(str(output_data.get("hipotesis_general", "")), "Hipótesis General")
    if hip_gen:
        secciones.append(f"### Hipótesis General\n\n{hip_gen}")
    _agregar_lista_numerada(secciones, "Hipótesis Específicas", output_data.get("hipotesis_especificas") or [])


def _formatear_p12(output_data: dict[str, Any], secciones: list[str]) -> None:
    for fila in output_data.get("matriz_operacionalizacion") or []:
        nombre_var = str(fila.get("variable", "Variable")).strip()
        bloques_var = [
            f"- **Escala de Medición:** {_etiqueta_catalogo(fila.get('escala_medicion'))}",
            f"- **Definición Conceptual:** {str(fila.get('definicion_conceptual', '')).strip()}",
            f"- **Definición Operacional:** {str(fila.get('definicion_operacional', '')).strip()}",
        ]
        dims = [str(d).strip() for d in (fila.get("dimensiones") or []) if str(d).strip()]
        inds = [str(ind).strip() for ind in (fila.get("indicadores") or []) if str(ind).strip()]
        if dims:
            bloques_var.append(f"- **Dimensiones:** {', '.join(dims)}")
        if inds:
            bloques_var.append(f"- **Indicadores:** {', '.join(inds)}")
        secciones.append(f"### Variable: {nombre_var}\n\n" + "\n".join(bloques_var))


def _formatear_p21(output_data: dict[str, Any], secciones: list[str]) -> None:
    for teoria in output_data.get("teorias") or []:
        nombre = str(teoria.get("nombre_teoria", "Teoría base")).strip()
        autores = str(teoria.get("autores_principales", "")).strip()
        anio = teoria.get("anio_origen")
        anio_str = str(anio).strip() if anio else ""
        if autores and anio_str and anio_str not in autores:
            meta = f" ({autores}, {anio_str})"
        elif autores:
            meta = f" ({autores})"
        elif anio_str:
            meta = f" ({anio_str})"
        else:
            meta = ""
        titulo_sec = f"{nombre}{meta}"
        postulado = _limpiar_encabezados_duplicados_md(str(teoria.get("postulado_central", "")), nombre)
        aplicabilidad = _limpiar_encabezados_duplicados_md(str(teoria.get("aplicabilidad_al_proyecto", "")), nombre)
        cuerpo = []
        if postulado:
            cuerpo.append(f"**Postulado central:** {postulado}")
        if aplicabilidad:
            cuerpo.append(f"**Aplicabilidad al proyecto:** {aplicabilidad}")
        secciones.append(f"### {titulo_sec}\n\n" + "\n\n".join(cuerpo))


def _formatear_p22(output_data: dict[str, Any], secciones: list[str]) -> None:
    for constructo in output_data.get("constructos") or []:
        termino = str(constructo.get("termino", "Constructo")).strip()
        definicion = _limpiar_encabezados_duplicados_md(str(constructo.get("definicion", "")), termino)
        fuente = str(constructo.get("cita_fuente", "")).strip()
        bloques = [b for b in [definicion, f"**Fuente de sustento:** {fuente}" if fuente else ""] if b]
        secciones.append(f"### {termino}\n\n" + "\n\n".join(bloques))


def _formatear_p23(output_data: dict[str, Any], secciones: list[str]) -> None:
    rel = _limpiar_encabezados_duplicados_md(
        str(output_data.get("descripcion_relaciones", "")),
        "Articulación entre Constructos",
    )
    if rel:
        secciones.append(f"### Articulación entre Constructos\n\n{rel}")
    diag = re.sub(r"^```(?:mermaid)?\s*|\s*```$", "", str(output_data.get("diagrama_mermaid", "")).strip()).strip()
    if diag:
        secciones.append(f"### Diagrama Relacional del Marco Teórico\n\n```mermaid\n{diag}\n```")


def _formatear_p24(output_data: dict[str, Any], secciones: list[str]) -> None:
    _agregar_lista_numerada(
        secciones,
        "Proposiciones Teóricas Derivadas",
        output_data.get("proposiciones_teoricas") or [],
    )


def _formatear_p25(output_data: dict[str, Any], secciones: list[str]) -> None:
    params = [
        f"- **Enfoque:** {_etiqueta_catalogo(output_data.get('enfoque'))}",
        f"- **Diseño:** {_etiqueta_catalogo(output_data.get('diseno'))}",
        f"- **Nivel de Alcance:** {_etiqueta_catalogo(output_data.get('nivel_alcance'))}",
        f"- **Corte Temporal:** {_etiqueta_catalogo(output_data.get('corte_temporal'))}",
    ]
    secciones.append("### Parámetros Metodológicos\n\n" + "\n".join(params))
    just = _limpiar_encabezados_duplicados_md(str(output_data.get("justificacion_diseno", "")), "Justificación del Diseño")
    if just:
        secciones.append(f"### Justificación del Diseño\n\n{just}")


def _formatear_p26(output_data: dict[str, Any], secciones: list[str]) -> None:
    _agregar_lista_vinetas(secciones, "Técnicas Seleccionadas", output_data.get("tecnicas_seleccionadas") or [])
    _agregar_lista_vinetas(secciones, "Instrumentos Previstos", output_data.get("instrumentos_previstos") or [])
    proc = _limpiar_encabezados_duplicados_md(
        str(output_data.get("procedimiento_recoleccion", "")),
        "Procedimiento de Recolección de Datos",
    )
    if proc:
        secciones.append(f"### Procedimiento de Recolección de Datos\n\n{proc}")


def _formatear_p27(output_data: dict[str, Any], secciones: list[str]) -> None:
    ficha = [
        f"- **Estrategia de Validez:** {_etiqueta_catalogo(output_data.get('validez_instrumento'))}",
        f"- **Método de Confiabilidad:** {_etiqueta_catalogo(output_data.get('confiabilidad_metodo'))}",
    ]
    secciones.append("### Criterios Psicométricos de Validez y Confiabilidad\n\n" + "\n".join(ficha))
    crit = _limpiar_encabezados_duplicados_md(str(output_data.get("criterio_aceptabilidad", "")), "Criterio de Aceptabilidad")
    if crit:
        secciones.append(f"### Criterio de Aceptabilidad\n\n{crit}")


def _formatear_p28(output_data: dict[str, Any], secciones: list[str]) -> None:
    requerido = "Sí" if output_data.get("consentimiento_informado_requerido") else "No"
    secciones.append(f"### Consentimiento Informado\n\n- **Consentimiento informado obligatorio:** {requerido}")
    _agregar_lista_vinetas(secciones, "Principios Éticos Aplicados", output_data.get("principios_eticos_aplicados") or [])
    pol = _limpiar_encabezados_duplicados_md(
        str(output_data.get("politica_confidencialidad_datos", "")),
        "Política de Confidencialidad y Protección de Datos",
    )
    if pol:
        secciones.append(f"### Política de Confidencialidad y Protección de Datos\n\n{pol}")


def _formatear_p30(output_data: dict[str, Any], secciones: list[str]) -> None:
    ficha = [
        f"- **Nombre del Instrumento:** {str(output_data.get('nombre_instrumento', '')).strip()}",
        f"- **Población Objetivo:** {str(output_data.get('poblacion_objetivo', '')).strip()}",
    ]
    secciones.append("### Ficha Técnica del Cuestionario\n\n" + "\n".join(ficha))
    items = sorted(output_data.get("banco_items") or [], key=lambda x: int(x.get("numero", 0)))
    if items:
        lineas = [
            f"{it['numero']}. **[{it.get('dimension_asociada', '')} · {it.get('indicador', '')} · "
            f"{_etiqueta_catalogo(it.get('tipo_escala', ''))}]** {str(it.get('enunciado_reactivo', '')).strip()}"
            for it in items
        ]
        secciones.append("### Banco de Ítems del Cuestionario\n\n" + "\n".join(lineas))


def _formatear_p31(output_data: dict[str, Any], secciones: list[str]) -> None:
    ficha = [
        f"- **Nombre de la Guía:** {str(output_data.get('nombre_guia', '')).strip()}",
        f"- **Perfil del Informante Clave:** {str(output_data.get('perfil_informante_clave', '')).strip()}",
    ]
    secciones.append("### Ficha de la Guía de Entrevista\n\n" + "\n".join(ficha))
    pregs = sorted(output_data.get("preguntas") or [], key=lambda x: int(x.get("numero", 0)))
    if pregs:
        lineas = [
            f"{q['numero']}. **[{q.get('eje_tematico', '')}]** {str(q.get('pregunta_principal', '')).strip()} "
            f"(Repregunta de profundización: {str(q.get('repregunta_profundizacion', '')).strip()})"
            for q in pregs
        ]
        secciones.append("### Banco de Preguntas de Entrevista\n\n" + "\n".join(lineas))


def _formatear_p32(output_data: dict[str, Any], secciones: list[str]) -> None:
    ficha = [
        f"- **Tamaño de Muestra Piloto:** {output_data.get('tamanio_muestra_piloto', 0)}",
        f"- **Coeficiente de Confiabilidad Obtenido:** {output_data.get('coeficiente_confiabilidad_obtenido', 0.0)}",
        f"- **Estado del Instrumento:** {_etiqueta_catalogo(output_data.get('estado_instrumento'))}",
    ]
    secciones.append("### Evaluación de Calibración Piloto\n\n" + "\n".join(ficha))
    _agregar_lista_numerada(
        secciones,
        "Ajustes y Observaciones Metodológicas",
        output_data.get("ajustes_redaccion_items") or [],
    )


def _formatear_p13(output_data: dict[str, Any], secciones: list[str]) -> None:
    ecuaciones = [
        f"- **Ecuación Scopus:** `{str(output_data.get('ecuacion_scopus', '')).strip()}`",
        f"- **Ecuación IEEE Xplore:** `{str(output_data.get('ecuacion_ieee', '')).strip()}`",
    ]
    secciones.append("### Ecuaciones de Búsqueda\n\n" + "\n".join(ecuaciones))
    pal_es = [str(k).strip() for k in (output_data.get("palabras_clave_es") or []) if str(k).strip()]
    pal_en = [str(k).strip() for k in (output_data.get("palabras_clave_en") or []) if str(k).strip()]
    lineas_pal = []
    if pal_es:
        lineas_pal.append(f"- **Español:** {', '.join(pal_es)}")
    if pal_en:
        lineas_pal.append(f"- **Inglés:** {', '.join(pal_en)}")
    if lineas_pal:
        secciones.append("### Palabras Clave\n\n" + "\n".join(lineas_pal))


def _formatear_p17(output_data: dict[str, Any], secciones: list[str]) -> None:
    _agregar_lista_numerada(secciones, "Ejes Temáticos Identificados", output_data.get("ejes_tematicos") or [])
    _agregar_lista_vinetas(secciones, "Consensos en la Literatura", output_data.get("consensos_literatura") or [])
    _agregar_lista_vinetas(secciones, "Discrepancias y Debates Abiertos", output_data.get("discrepancias_o_debates") or [])


def _formatear_p18(output_data: dict[str, Any], secciones: list[str]) -> None:
    vacio = _limpiar_encabezados_duplicados_md(
        str(output_data.get("vacio_conocimiento_identificado", "")),
        "Vacío de Conocimiento Identificado",
    )
    if vacio:
        secciones.append(f"### Vacío de Conocimiento Identificado\n\n{vacio}")
    just = _limpiar_encabezados_duplicados_md(
        str(output_data.get("justificacion_necesidad_estudio", "")),
        "Justificación de la Necesidad del Estudio",
    )
    if just:
        secciones.append(f"### Justificación de la Necesidad del Estudio\n\n{just}")


def _formatear_p14(output_data: dict[str, Any], secciones: list[str]) -> None:
    inicio = output_data.get("anio_inicio", "")
    fin = output_data.get("anio_fin", "")
    idiomas = ", ".join(str(x).strip() for x in (output_data.get("idiomas") or []) if str(x).strip())
    tipos = ", ".join(str(x).strip() for x in (output_data.get("tipos_documento") or []) if str(x).strip())
    par_alcance = (
        f"La ventana temporal de revisión bibliográfica se delimitó entre {inicio} y {fin}"
        + (f", contemplando publicaciones redactadas en {idiomas}" if idiomas else "")
        + (f" bajo las tipologías documentales de {tipos}." if tipos else ".")
    )
    secciones.append(f"### Delimitación de Criterios de Elegibilidad\n\n{par_alcance}")
    _agregar_lista_vinetas(secciones, "Criterios de Inclusión", output_data.get("criterios_inclusion") or [])
    _agregar_lista_vinetas(secciones, "Criterios de Exclusión", output_data.get("criterios_exclusion") or [])


def _formatear_p15(output_data: dict[str, Any], secciones: list[str]) -> None:
    ident = output_data.get("registros_identificados", 0)
    dups = output_data.get("registros_duplicados_eliminados", 0)
    crib = output_data.get("registros_cribados", 0)
    excl = output_data.get("registros_excluidos_titulo_resumen", 0)
    evals = output_data.get("textos_completos_evaluados", 0)
    incl = output_data.get("estudios_incluidos", 0)
    narrativa = (
        f"Siguiendo el protocolo de cribado PRISMA, la búsqueda inicial identificó {ident} registros en las bases académicas consultadas. "
        f"Tras depurar {dups} registros duplicados, se sometieron a cribado {crib} documentos mediante lectura de título y resumen, "
        f"excluyéndose {excl} por no ajustarse a los criterios de elegibilidad. Posteriormente se evaluaron {evals} textos completos "
        f"y se incorporaron finalmente {incl} estudios verificados para la síntesis de antecedentes."
    )
    secciones.append(f"### Flujo de Cribado PRISMA\n\n{narrativa}")
    mermaid = str(output_data.get("diagrama_mermaid_prisma") or "").strip()
    if mermaid:
        secciones.append(f"```mermaid\n{mermaid}\n```")


def _formatear_p16(output_data: dict[str, Any], secciones: list[str]) -> None:
    estudios = output_data.get("estudios") or []
    for idx, est in enumerate(estudios, start=1):
        autores = str(est.get("autores") or "Autor no registrado").strip()
        anio = est.get("anio", "s. f.")
        titulo = str(est.get("titulo") or f"Estudio {idx}").strip()
        metodo = str(est.get("metodologia") or "").strip()
        muestra = str(est.get("muestra") or "").strip()
        hallazgo = str(est.get("hallazgo_principal") or "").strip()
        cita = str(est.get("cita_textual_verificada") or "").strip()
        pagina = est.get("pagina_fisica")
        partes = [f"{autores} ({anio}), en su investigación titulada «{titulo}»"]
        if metodo:
            partes.append(f"emplearon una metodología basada en {metodo}")
        if muestra:
            partes.append(f"con una muestra o corpus conformado por {muestra}")
        oracion_base = ", ".join(partes) + "."
        if hallazgo:
            oracion_base += f" Entre los hallazgos principales se destaca que {hallazgo.rstrip('.')}."
        if cita:
            pag_txt = f" (p. {pagina})" if pagina else ""
            oracion_base += f" Evidencia textual verificada{pag_txt}: «{cita}»."
        secciones.append(f"### {idx}. {autores} ({anio})\n\n{oracion_base}")


_FORMATEADORES_PASO = {
    "P01": _formatear_p01,
    "P02": _formatear_p02,
    "P03": _formatear_p03,
    "P04": _formatear_p04,
    "P10": _formatear_p10,
    "P11": _formatear_p11,
    "P12": _formatear_p12,
    "P13": _formatear_p13,
    "P14": _formatear_p14,
    "P15": _formatear_p15,
    "P16": _formatear_p16,
    "P17": _formatear_p17,
    "P18": _formatear_p18,
    "P21": _formatear_p21,
    "P22": _formatear_p22,
    "P23": _formatear_p23,
    "P24": _formatear_p24,
    "P25": _formatear_p25,
    "P26": _formatear_p26,
    "P27": _formatear_p27,
    "P28": _formatear_p28,
    "P30": _formatear_p30,
    "P31": _formatear_p31,
    "P32": _formatear_p32,
}


def formatear_propuesta_markdown(task_id: str, output_data: dict[str, Any]) -> str:
    """Convierte cualquier salida estructurada validada en Markdown académico legible."""
    encabezado = f"## {encabezado_formal_paso(task_id)}"
    secciones: list[str] = [encabezado]

    if task_id in _FORMATEADORES_PASO:
        _FORMATEADORES_PASO[task_id](output_data, secciones)
        if len(secciones) == 1 and output_data:
            secciones.extend(_formatear_valor_generico_md(output_data, nivel_titulo=3))
        return "\n\n".join(s for s in secciones if str(s).strip())

    if task_id == "P06":
        prob = _limpiar_encabezados_duplicados_md(str(output_data.get("problema_central", "")), "Problema Central")
        secciones.append(f"### Problema Central\n\n{prob}")
        if output_data.get("causas_directas"):
            secciones.append("### Causas Directas\n\n" + "\n".join(f"- {c}" for c in output_data["causas_directas"]))
        if output_data.get("efectos_directos"):
            secciones.append("### Efectos Directos\n\n" + "\n".join(f"- {e}" for e in output_data["efectos_directos"]))
        preg = _limpiar_encabezados_duplicados_md(str(output_data.get("pregunta_general", "")), "Pregunta General")
        secciones.append(f"### Pregunta General\n\n{preg}")
        if output_data.get("preguntas_especificas"):
            secciones.append("### Preguntas Específicas\n\n" + "\n".join(
                f"{i}. {q}" for i, q in enumerate(output_data["preguntas_especificas"], start=1)
            ))
        return "\n\n".join(s for s in secciones if s.strip())

    if task_id == "P07":
        for just in output_data.get("justificaciones") or []:
            clave_dim = str(just.get("dimension", "")).strip().upper()
            dim = DIMENSIONES_JUSTIFICACION_ETIQUETAS.get(clave_dim) or _etiqueta_clave_humana(str(just.get("dimension", "Dimensión")))
            titulo_sec = f"Justificación {dim}"
            arg = _limpiar_encabezados_duplicados_md(str(just.get("argumento", "")), titulo_sec)
            secciones.append(f"### {titulo_sec}\n\n{arg}")
        if output_data.get("resumen_ejecutivo"):
            resumen = _limpiar_encabezados_duplicados_md(str(output_data["resumen_ejecutivo"]), "Síntesis de Justificación")
            secciones.append(f"### Síntesis de Justificación\n\n{resumen}")
        return "\n\n".join(secciones)

    if task_id == "P09":
        obj = _limpiar_encabezados_duplicados_md(str(output_data.get("objetivo_general", "")), "Objetivo General")
        secciones.append(f"### Objetivo General\n\n{obj}")
        if output_data.get("objetivos_especificos"):
            secciones.append("### Objetivos Específicos\n\n" + "\n".join(
                f"{i}. {o}" for i, o in enumerate(output_data["objetivos_especificos"], start=1)
            ))
        return "\n\n".join(secciones)

    if task_id == "P19":
        if output_data.get("antecedentes_internacionales"):
            ant_int = _limpiar_encabezados_duplicados_md(
                str(output_data["antecedentes_internacionales"]), "Antecedentes Internacionales",
            )
            secciones.append(f"### Antecedentes Internacionales\n\n{ant_int}")
        if output_data.get("antecedentes_nacionales"):
            ant_nac = _limpiar_encabezados_duplicados_md(
                str(output_data["antecedentes_nacionales"]), "Antecedentes Nacionales",
            )
            secciones.append(f"### Antecedentes Nacionales\n\n{ant_nac}")
        if output_data.get("sintesis_comparativa"):
            sintesis = _limpiar_encabezados_duplicados_md(
                str(output_data["sintesis_comparativa"]), "Síntesis Comparativa",
            )
            secciones.append(f"### Síntesis Comparativa\n\n{sintesis}")
        return "\n\n".join(secciones)

    if task_id == "P20":
        estilo = output_data.get("estilo_citacion", "IEEE")
        refs = output_data.get("referencias_formateadas") or []
        secciones.append(f"### Referencias Bibliográficas ({estilo})\n\n" + "\n".join(
            f"{i}. {r}" for i, r in enumerate(refs, start=1)
        ))
        return "\n\n".join(secciones)

    secciones.extend(_formatear_valor_generico_md(output_data, nivel_titulo=3))
    return "\n\n".join(s for s in secciones if str(s).strip())


def _contenido_md_propuesta_aceptada(task_id: str, output_data: dict[str, Any]) -> str:
    """Proyecta propuestas en Markdown académico legible; preserva prosa directa para P05/P29."""
    if task_id in TAREAS_DE_CONTENIDO_TEXTUAL:
        contenido = output_data.get("contenido_markdown")
        if not isinstance(contenido, str) or not contenido.strip():
            raise ErrorDominio(
                "OUTPUT_INVALID",
                f"La propuesta {task_id} requiere contenido_markdown no vacío para crear su revisión",
            )
        return _limpiar_encabezados_duplicados_md(contenido)
    return formatear_propuesta_markdown(task_id, output_data)

def _validated_trabajo_salida(job: AIGenerationJob) -> dict[str, Any]:
    """Verifica hash y contrato local antes de usar una salida persistida en un diff."""
    output_data = job.output_data
    if not isinstance(output_data, dict):
        raise ErrorDominio("OUTPUT_INVALID", "El trabajo no conserva una salida estructurada válida")
    hash_calculado = hashlib.sha256(
        json.dumps(output_data, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    if not job.output_sha256 or hash_calculado != job.output_sha256:
        raise ErrorDominio("OUTPUT_INVALID", "El hash de la salida persistida no coincide")
    contract = CONTRACTS.get(job.workflow_task_id)
    if contract is None:
        raise ErrorDominio("VALIDATION_ERROR", "La tarea no tiene un contrato de contenido de capítulo")
    try:
        return contract.model_validate(output_data).model_dump()
    except ValidationError as exc:
        raise ErrorDominio("OUTPUT_INVALID", "La salida persistida ya no cumple su contrato") from exc

def _combinar_bloques_seccion(
    actual_blocks: list[dict[str, Any]],
    proposed_blocks: list[dict[str, Any]],
    task_id: str,
) -> tuple[list[dict[str, Any]], str]:
    """Inserta o reemplaza en sitio una sección formal UTP (o legada P0X.) evitando duplicados."""
    prefijo_legado = f"{task_id}."
    titulo_formal_norm = _normalizar_texto_titulo(encabezado_formal_paso(task_id))
    inicio = None
    for idx, bloque in enumerate(actual_blocks):
        if bloque.get("type") == "heading" and bloque.get("level") == 2:
            texto = str(bloque.get("text") or "").strip()
            if texto.startswith(prefijo_legado) or _normalizar_texto_titulo(texto) == titulo_formal_norm:
                inicio = idx
                break
    if inicio is None:
        return [*actual_blocks, *proposed_blocks], "append_section"
    fin = len(actual_blocks)
    for idx in range(inicio + 1, len(actual_blocks)):
        b = actual_blocks[idx]
        if b.get("type") == "heading" and int(b.get("level") or 3) <= 2:
            fin = idx
            break
    return [*actual_blocks[:inicio], *proposed_blocks, *actual_blocks[fin:]], "replace_section"


def obtener_ia_documento_diff(actor: Any, project_id: UUID, job_id: UUID) -> dict[str, Any]:
    """Prepara el diff de manuscrito (reemplazo P05/P29 o sección legible del paso) sin persistir."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    trabajo = AIGenerationJob.objects.select_related("task", "workflow").filter(project=proyecto, pk=job_id).first()
    if not trabajo:
        raise ErrorDominio("NOT_FOUND", "Trabajo de generación no encontrado en el proyecto")
    if trabajo.workflow_task_id not in CONTRACTS:
        raise ErrorDominio("VALIDATION_ERROR", "La tarea no tiene un contrato académico de capítulo")
    if getattr(trabajo.task, "chapter_no", None) is None:
        raise ErrorDominio("VALIDATION_ERROR", "La tarea no está asociada a ningún capítulo")
    if trabajo.status != AIGenerationJob.Status.SUCCEEDED or trabajo.acceptance_status != AIGenerationJob.AcceptanceStatus.PENDING_ACCEPTANCE:
        raise ErrorDominio("VERSION_CONFLICT", "La propuesta debe estar completada y pendiente de aceptación")

    perfil = ResearchProfile.objects.get(project=proyecto)
    if not _contexto_trabajo_es_actual(trabajo, perfil):
        raise ErrorDominio("CONTEXT_STALE", "El contexto cambió desde la generación; vuelve a generar la propuesta")
    numero_capitulo = int(trabajo.task.chapter_no)
    capitulo = Chapter.objects.filter(project=proyecto, number=numero_capitulo).first()
    if capitulo and capitulo.status in (Chapter.Status.READY, Chapter.Status.APPROVED):
        raise ErrorDominio("VERSION_CONFLICT", "Reabre el capítulo antes de preparar una propuesta de edición")

    output_data = _validated_trabajo_salida(trabajo)
    actual = obtener_capitulo_documento(actor, proyecto.id, numero_capitulo)
    if trabajo.workflow_task_id in TAREAS_SIN_HOJA_DOCUMENTAL:
        datos_diferencia = {
            "job_id": str(trabajo.id),
            "task_id": trabajo.workflow_task_id,
            "chapter_no": numero_capitulo,
            "operation": "PROFILE_ONLY",
            "expected_state_version": trabajo.state_version_at_request,
            "expected_document_version": actual["document_version"],
            "before_content_sha256": actual["content_sha256"],
            "before_tree": actual["content_tree"],
            "before_content_md": actual["content_md"],
            "after_tree": actual["content_tree"],
            "after_content_md": actual["content_md"],
            "citations": actual.get("citations") or [],
            "operations": [],
            "source_output_sha256": trabajo.output_sha256,
        }
        datos_diferencia["proposal_sha256"] = hashlib.sha256(
            json.dumps(datos_diferencia, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return datos_diferencia

    proposed_markdown = _contenido_md_propuesta_aceptada(trabajo.workflow_task_id, output_data)
    proposed_tree_bruto, _ = markdown_a_contenido_arbol(
        proposed_markdown, f"ai-proposal:{trabajo.id}",
    )
    # El catálogo recibido por el modelo no está conservado de forma verificable.
    # No se puede inferir que [N] corresponda a la fuente N de la base actual.
    proposed_tree = proposed_tree_bruto
    citas_nuevas: list[dict[str, Any]] = []
    bloques_actuales = actual["content_tree"]["blocks"]
    if trabajo.workflow_task_id in TAREAS_DE_CONTENIDO_TEXTUAL:
        operacion = "REPLACE_DOCUMENT"
        after_tree = proposed_tree
        _, markdown_normalizado = normalizar_contenido_arbol(after_tree)
        citas_finales = citas_nuevas
        operations = [{
            "op": "replace_document",
            "before_block_ids": [bloque["id"] for bloque in bloques_actuales],
            "after_blocks": proposed_tree["blocks"],
        }]
    else:
        operacion = "APPEND_SECTION"
        bloques_combinados, op_bloque = _combinar_bloques_seccion(
            bloques_actuales, proposed_tree["blocks"], trabajo.workflow_task_id,
        )
        after_tree, markdown_normalizado = normalizar_contenido_arbol({
            "schema_version": actual["content_tree"]["schema_version"],
            "blocks": bloques_combinados,
        })
        ids_conservados = {str(b["id"]) for b in bloques_combinados} - {str(b["id"]) for b in proposed_tree["blocks"]}
        citas_previas = sanear_citas_para_guardar(actual.get("citations"), ids_conservados)
        citas_finales = [*citas_previas, *citas_nuevas]
        operations = [{
            "op": op_bloque,
            "before_block_ids": [bloque["id"] for bloque in bloques_actuales],
            "after_blocks": proposed_tree["blocks"],
        }]

    datos_diferencia = {
        "job_id": str(trabajo.id),
        "task_id": trabajo.workflow_task_id,
        "chapter_no": numero_capitulo,
        "operation": operacion,
        "expected_state_version": trabajo.state_version_at_request,
        "expected_document_version": actual["document_version"],
        "before_content_sha256": actual["content_sha256"],
        "before_tree": actual["content_tree"],
        "before_content_md": actual["content_md"],
        "after_tree": after_tree,
        "after_content_md": markdown_normalizado,
        "citations": citas_finales,
        "operations": operations,
        "source_output_sha256": trabajo.output_sha256,
    }
    datos_diferencia["proposal_sha256"] = hashlib.sha256(
        json.dumps(datos_diferencia, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return datos_diferencia

def aceptar_ia_propuesta(
    actor: Any,
    project_id: UUID,
    job_id: UUID,
    expected_state_version: int,
    decision_key: str | UUID,
    expected_document_version: int | None = None,
    proposal_sha256: str | None = None,
) -> dict[str, Any]:
    """Acepta explícitamente una propuesta y la incorpora mediante el caso de uso canónico."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    try:
        clave_decision = UUID(str(decision_key))
    except (ValueError, TypeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "decision_key debe ser un UUID válido") from exc

    with transaction.atomic():
        trabajo = AIGenerationJob.objects.select_for_update().filter(project=proyecto, pk=job_id).first()
        if not trabajo:
            raise ErrorDominio("NOT_FOUND", "Trabajo de generación no encontrado en el proyecto")

        # Idempotencia de aceptación
        if trabajo.acceptance_status == AIGenerationJob.AcceptanceStatus.ACCEPTED:
            if trabajo.decision_key != clave_decision:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La propuesta ya fue aceptada con otra decision_key")
            return {
                "job_id": str(trabajo.id),
                "acceptance_status": trabajo.acceptance_status,
                "result_revision_id": trabajo.result_revision_id,
                "result_execution_id": trabajo.result_execution_id,
                "result_document_revision_id": str(trabajo.result_document_revision_id) if trabajo.result_document_revision_id else None,
                "workflow_version_no": trabajo.workflow_version_no,
                "idempotent": True,
            }
        if trabajo.acceptance_status == AIGenerationJob.AcceptanceStatus.REJECTED:
            raise ErrorDominio(
                "VERSION_CONFLICT",
                "Esta propuesta ya fue rechazada explícitamente y no puede ser aceptada posteriormente",
            )

        if trabajo.status != AIGenerationJob.Status.SUCCEEDED:
            raise ErrorDominio(
                "VALIDATION_ERROR",
                f"Solo se pueden aceptar propuestas de trabajos completados con éxito (estado actual: {trabajo.status})",
            )

        # Revalidar frescura del contexto
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        if (
            perfil.lock_version != expected_state_version
            or trabajo.state_version_at_request != expected_state_version
            or not _contexto_trabajo_es_actual(trabajo, perfil)
        ):
            raise ErrorDominio(
                "CONTEXT_STALE",
                "El estado o contexto cambió desde que se generó la propuesta; vuelve a generarla antes de aceptarla",
            )

        document_diff = None
        es_punto_cero = trabajo.workflow_task_id in TAREAS_SIN_HOJA_DOCUMENTAL
        requiere_diff = trabajo.workflow_task_id in TAREAS_DE_CONTENIDO_TEXTUAL
        con_diff_opcional = (
            not requiere_diff
            and not es_punto_cero
            and expected_document_version is not None
            and bool(proposal_sha256)
            and trabajo.workflow_task_id in CONTRACTS
            and getattr(trabajo.task, "chapter_no", None) is not None
        )
        if requiere_diff and (expected_document_version is None or not proposal_sha256):
            raise ErrorDominio(
                "VALIDATION_ERROR",
                "P05/P29 requieren expected_document_version y proposal_sha256 del diff que el tesista revisó",
            )
        if requiere_diff or con_diff_opcional:
            document_diff = obtener_ia_documento_diff(actor, proyecto.id, trabajo.id)
            if document_diff["expected_document_version"] != expected_document_version:
                raise ErrorDominio("VERSION_CONFLICT", "El documento cambió desde que se preparó el diff")
            if document_diff["proposal_sha256"] != proposal_sha256:
                raise ErrorDominio("VERSION_CONFLICT", "El diff ya no coincide con la propuesta que se revisó")

        # Incorporación canónica
        if trabajo.workflow_task_id in CONTRACTS:
            contenido_md = _contenido_md_propuesta_aceptada(trabajo.workflow_task_id, trabajo.output_data or {})
            save_res = guardar_paso(
                actor=actor,
                project_id=proyecto.id,
                step_code=trabajo.workflow_task_id,
                content_md=contenido_md,
                output_data=trabajo.output_data,
                expected_version=expected_state_version,
                idempotency_key=str(clave_decision),
            )
            trabajo.result_revision_id = save_res["revision_id"]
            nueva_version_estado = save_res["state_version"]
            if document_diff:
                document_res = guardar_capitulo_documento(
                    actor=actor,
                    project_id=proyecto.id,
                    chapter_no=document_diff["chapter_no"],
                    content_tree=document_diff["after_tree"],
                    expected_version=expected_document_version,
                    idempotency_key=str(clave_decision),
                    citations=document_diff.get("citations") or [],
                    source=ChapterDocumentRevision.Source.AI_PROPOSAL,
                )
                trabajo.result_document_revision_id = document_res["revision_id"]
                nueva_version_estado = document_res["state_version"]
        else:
            custom_res = ejecutar_personalizado_recorrido_tarea(
                actor=actor,
                project_id=proyecto.id,
                task_id=trabajo.workflow_task_id,
                input_data=trabajo.input_data,
                output_data=trabajo.output_data,
                idempotency_key=clave_decision,
            )
            trabajo.result_execution_id = custom_res["execution_id"]
            perfil.lock_version += 1
            perfil.save(update_fields=["lock_version", "updated_at"])
            nueva_version_estado = perfil.lock_version

        trabajo.acceptance_status = AIGenerationJob.AcceptanceStatus.ACCEPTED
        trabajo.decision_by = actor
        trabajo.decision_at = timezone.now()
        trabajo.decision_key = clave_decision
        trabajo.save(
            update_fields=[
                "acceptance_status",
                "decision_by",
                "decision_at",
                "decision_key",
                "result_revision_id",
                "result_execution_id",
                "result_document_revision",
            ]
        )

    return {
        "job_id": str(trabajo.id),
        "acceptance_status": trabajo.acceptance_status,
        "result_revision_id": trabajo.result_revision_id,
        "result_execution_id": trabajo.result_execution_id,
        "result_document_revision_id": str(trabajo.result_document_revision_id) if trabajo.result_document_revision_id else None,
        "workflow_version_no": trabajo.workflow_version_no,
        "state_version": nueva_version_estado,
        "idempotent": False,
    }

def rechazar_ia_propuesta(
    actor: Any,
    project_id: UUID,
    job_id: UUID,
    decision_key: str | UUID,
    reason: str = "",
) -> dict[str, Any]:
    """Rechaza explícitamente una propuesta sin alterar el manuscrito canónico ni el perfil."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    try:
        clave_decision = UUID(str(decision_key))
    except (ValueError, TypeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "decision_key debe ser un UUID válido") from exc
    with transaction.atomic():
        trabajo = AIGenerationJob.objects.select_for_update().filter(project=proyecto, pk=job_id).first()
        if not trabajo:
            raise ErrorDominio("NOT_FOUND", "Trabajo de generación no encontrado en el proyecto")

        if trabajo.acceptance_status == AIGenerationJob.AcceptanceStatus.REJECTED:
            if trabajo.decision_key != clave_decision or trabajo.decision_reason != reason.strip()[:500]:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La propuesta ya fue rechazada con otros datos de decisión")
            return {
                "job_id": str(trabajo.id),
                "acceptance_status": trabajo.acceptance_status,
                "decision_reason": trabajo.decision_reason,
                "idempotent": True,
            }
        if trabajo.acceptance_status == AIGenerationJob.AcceptanceStatus.ACCEPTED:
            raise ErrorDominio(
                "VERSION_CONFLICT",
                "Esta propuesta ya fue aceptada e incorporada; no puede rechazarse posteriormente",
            )

        if trabajo.status != AIGenerationJob.Status.SUCCEEDED:
            raise ErrorDominio(
                "VALIDATION_ERROR",
                f"Solo se pueden rechazar propuestas de trabajos completados con éxito (estado actual: {trabajo.status})",
            )

        trabajo.acceptance_status = AIGenerationJob.AcceptanceStatus.REJECTED
        trabajo.decision_by = actor
        trabajo.decision_at = timezone.now()
        trabajo.decision_key = clave_decision
        trabajo.decision_reason = reason.strip()[:500]
        trabajo.save(update_fields=["acceptance_status", "decision_by", "decision_at", "decision_key", "decision_reason"])

    return {
        "job_id": str(trabajo.id),
        "acceptance_status": trabajo.acceptance_status,
        "decision_reason": trabajo.decision_reason,
        "idempotent": False,
    }
