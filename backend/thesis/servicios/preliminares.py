"""Gestión de secciones preliminares oficiales UTP (Carátula, Resumen, Abstract, Dedicatoria)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from thesis.integraciones.llm import ErrorLLM, MensajeLLM, obtener_adaptador_llm
from thesis.models import (
    ChapterDocument,
    ConsistencyRow,
    ProjectParticipant,
    ResearchProfile,
    ResearchVariable,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.credenciales_llm import obtener_config_llm_usuario
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.materializadores_pasos.registro import _obtener_salida_paso_completado

DEFAULTS_PRELIMINARES_UTP: dict[str, Any] = {
    "universidad": "Universidad Tecnológica del Perú",
    "facultad": "Facultad de Ingeniería",
    "carrera": "Ingeniería de Sistemas e Informática",
    "grado_optar": "Para optar el Título Profesional de Ingeniero de Sistemas e Informática",
    "tipo_documento": "Tesis",
    "autor_nombre": "",
    "asesor_nombre": "",
    "ciudad": "Lima",
    "pais": "Perú",
    "anio": str(datetime.now().year),
    "dedicatoria": "",
    "agradecimiento": "",
    "resumen": "",
    "palabras_clave": [],
    "abstract": "",
    "keywords": [],
}

_CAMPOS_TEXTO_PRELIMINARES: dict[str, int] = {
    "universidad": 200,
    "facultad": 200,
    "carrera": 200,
    "grado_optar": 260,
    "tipo_documento": 100,
    "autor_nombre": 200,
    "asesor_nombre": 200,
    "ciudad": 100,
    "pais": 100,
    "anio": 16,
    "dedicatoria": 3000,
    "agradecimiento": 3000,
    "resumen": 5000,
    "abstract": 5000,
}


class ResumenAbstractIAOutput(BaseModel):
    resumen: str = Field(min_length=80, max_length=4500)
    palabras_clave: list[str] = Field(min_length=3, max_length=7)
    abstract: str = Field(min_length=80, max_length=4500)
    keywords: list[str] = Field(min_length=3, max_length=7)


def _nombre_usuario(user) -> str:
    if user is None:
        return ""
    display = str(getattr(user, "display_name", "") or "").strip()
    if display:
        return display
    full = f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}".strip()
    if full:
        return full
    return str(getattr(user, "email", "") or "").strip()


def _fusionar_preliminares(proyecto, perfil: ResearchProfile) -> dict[str, Any]:
    guardado = perfil.preliminaries_json if isinstance(perfil.preliminaries_json, dict) else {}
    resultado = dict(DEFAULTS_PRELIMINARES_UTP)
    resultado.update({k: v for k, v in guardado.items() if v is not None})

    if not str(resultado.get("autor_nombre") or "").strip():
        owner = (
            ProjectParticipant.objects.select_related("user")
            .filter(project=proyecto, role=ProjectParticipant.Role.OWNER, active=True)
            .first()
        )
        if owner:
            resultado["autor_nombre"] = _nombre_usuario(owner.user)
    if not str(resultado.get("asesor_nombre") or "").strip():
        advisor = (
            ProjectParticipant.objects.select_related("user")
            .filter(project=proyecto, role=ProjectParticipant.Role.ADVISOR, active=True)
            .first()
        )
        if advisor:
            resultado["asesor_nombre"] = _nombre_usuario(advisor.user)

    for lista_key in ("palabras_clave", "keywords"):
        crudo = resultado.get(lista_key)
        if isinstance(crudo, str):
            resultado[lista_key] = [x.strip() for x in crudo.split(",") if x.strip()]
        elif isinstance(crudo, list):
            resultado[lista_key] = [str(x).strip() for x in crudo if str(x).strip()]
        else:
            resultado[lista_key] = []

    resultado["titulo_tesis"] = proyecto.title or proyecto.name
    return resultado


def obtener_preliminares(actor: Any, project_id: UUID) -> dict[str, Any]:
    proyecto = requerir_proyecto(actor, project_id)
    perfil = ResearchProfile.objects.get(project=proyecto)
    return _fusionar_preliminares(proyecto, perfil)


def actualizar_preliminares(actor: Any, project_id: UUID, datos: dict[str, Any]) -> dict[str, Any]:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    perfil = ResearchProfile.objects.get(project=proyecto)
    actual = dict(perfil.preliminaries_json) if isinstance(perfil.preliminaries_json, dict) else {}

    for campo, max_len in _CAMPOS_TEXTO_PRELIMINARES.items():
        if campo in datos and datos[campo] is not None:
            actual[campo] = str(datos[campo]).strip()[:max_len]

    for campo_lista in ("palabras_clave", "keywords"):
        if campo_lista in datos and datos[campo_lista] is not None:
            crudo = datos[campo_lista]
            if isinstance(crudo, str):
                items = [x.strip()[:80] for x in crudo.split(",") if x.strip()]
            elif isinstance(crudo, list):
                items = [str(x).strip()[:80] for x in crudo if str(x).strip()]
            else:
                raise ErrorDominio("VALIDATION_ERROR", f"{campo_lista} debe ser una lista de términos")
            actual[campo_lista] = items[:10]

    perfil.preliminaries_json = actual
    perfil.save(update_fields=["preliminaries_json", "updated_at"])
    return _fusionar_preliminares(proyecto, perfil)


def generar_resumen_abstract_ia(actor: Any, project_id: UUID, *, guardar: bool = False) -> dict[str, Any]:
    """Genera Resumen (español) y Abstract (inglés) fieles al estado real del proyecto."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    perfil = ResearchProfile.objects.get(project=proyecto)

    variables = list(
        ResearchVariable.objects.filter(project=proyecto)
        .order_by("ordinal")
        .values_list("name", flat=True)
    )
    fila_general = ConsistencyRow.objects.filter(project=proyecto, ordinal=0).first()
    p04 = _obtener_salida_paso_completado(proyecto, "P04")
    p06 = _obtener_salida_paso_completado(proyecto, "P06")
    p09 = _obtener_salida_paso_completado(proyecto, "P09")
    p11 = _obtener_salida_paso_completado(proyecto, "P11")
    p25 = _obtener_salida_paso_completado(proyecto, "P25")

    extractos_caps: list[str] = []
    for doc in (
        ChapterDocument.objects.select_related("chapter", "current_revision")
        .filter(chapter__project=proyecto)
        .order_by("chapter__number")
    ):
        if doc.current_revision and doc.current_revision.content_md:
            extractos_caps.append(
                f"Capítulo {doc.chapter.number}: {doc.current_revision.content_md[:700]}"
            )

    contexto_lineas = [
        f"Título de la tesis: {p04.get('titulo_oficial') or proyecto.title or proyecto.name}",
        f"Carrera: Ingeniería de Sistemas e Informática (UTP)",
    ]
    if perfil.unit_of_analysis:
        contexto_lineas.append(f"Unidad de análisis: {perfil.unit_of_analysis}")
    if perfil.place:
        contexto_lineas.append(f"Lugar: {perfil.place}")
    if perfil.period_text:
        contexto_lineas.append(f"Periodo: {perfil.period_text}")
    if variables:
        contexto_lineas.append(f"Variables confirmadas: {', '.join(variables)}")
    if fila_general and fila_general.question_text:
        contexto_lineas.append(f"Problema general: {fila_general.question_text}")
    elif p06.get("pregunta_general"):
        contexto_lineas.append(f"Problema general: {p06['pregunta_general']}")
    if fila_general and fila_general.objective_text:
        contexto_lineas.append(f"Objetivo general: {fila_general.objective_text}")
    elif p09.get("objetivo_general"):
        contexto_lineas.append(f"Objetivo general: {p09['objetivo_general']}")
    if fila_general and fila_general.hypothesis_text:
        contexto_lineas.append(f"Hipótesis general: {fila_general.hypothesis_text}")
    elif p11.get("hipotesis_general"):
        contexto_lineas.append(f"Hipótesis general: {p11['hipotesis_general']}")
    if p25:
        contexto_lineas.append(
            f"Diseño metodológico (P25): enfoque={p25.get('enfoque', '')}, tipo={p25.get('tipo_investigacion', '')}, "
            f"nivel={p25.get('nivel_alcance', '')}, diseño={p25.get('diseno_investigacion', '')}"
        )
    if extractos_caps:
        contexto_lineas.append("Extractos reales de capítulos redactados:\n" + "\n---\n".join(extractos_caps[:4]))

    prompt_sistema = (
        "Eres redactor académico especialista en tesis de Ingeniería de Sistemas e Informática (UTP, Perú). "
        "Devuelve únicamente un objeto JSON válido con `resumen`, `palabras_clave`, `abstract` y `keywords`.\n"
        "Reglas estrictas de veracidad (CERO ALUCINACIONES):\n"
        "1. El `resumen` debe tener entre 150 y 250 palabras en un solo bloque coherente en español formal: "
        "contexto del problema, objetivo general, enfoque/diseño metodológico y alcance o aporte esperado.\n"
        "2. Si el proyecto es un anteproyecto o aún no cuenta con resultados de campo ejecutados, declara "
        "explícitamente el alcance metodológico y los resultados esperados; JAMÁS inventes porcentajes, muestras "
        "ejecutadas, p-valores ni métricas empíricas que no figuren literalmente en el contexto.\n"
        "3. El `abstract` debe ser la traducción académica fiel al inglés del `resumen`.\n"
        "4. Incluye entre 4 y 5 `palabras_clave` en español y sus equivalentes exactos en inglés en `keywords`."
    )
    prompt_usuario = (
        "Contexto verificado del proyecto de tesis:\n"
        + "\n".join(contexto_lineas)
        + "\n\nGenera el Resumen, Palabras clave, Abstract y Keywords en formato JSON:"
    )

    config_usuario = obtener_config_llm_usuario(actor)
    if config_usuario is not None:
        prov_u, mod_u, clave_u, base_url_u = config_usuario
        adapter = obtener_adaptador_llm(prov_u, api_key=clave_u, model=mod_u, base_url=base_url_u)
    else:
        adapter = obtener_adaptador_llm()

    try:
        resultado = adapter.generar_estructurado(
            messages=[
                MensajeLLM(role="system", content=prompt_sistema),
                MensajeLLM(role="user", content=prompt_usuario),
            ],
            output_schema=ResumenAbstractIAOutput.model_json_schema(),
            model_config={"max_tokens": 1800, "temperature": 0.25},
            timeout=60.0,
        )
        validado = ResumenAbstractIAOutput.model_validate(resultado.content_json).model_dump()
    except ErrorLLM as exc:
        raise ErrorDominio("LLM_ERROR", str(exc) or "No se pudo generar el Resumen/Abstract con IA") from exc
    except Exception as exc:
        raise ErrorDominio("OUTPUT_INVALID", f"La salida del Resumen/Abstract no cumplió el formato esperado: {exc}") from exc

    if guardar:
        actualizar_preliminares(actor, project_id, validado)

    return validado | {
        "provider": getattr(resultado, "provider", "") or "",
        "model": getattr(resultado, "model", "") or "",
    }
