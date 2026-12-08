import hashlib
from uuid import uuid4
import pytest
from django.contrib.auth import get_user_model
from thesis.models import Chapter, ChapterRevision, ResearchProfile, StepProgress, DocumentoFuente, ExtractoFuente
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.pasos import guardar_paso, enviar_capitulo, obtener_capitulo
from thesis.servicios.recorridos import obtener_estado_recorrido, crear_o_actualizar_borrador, publicar_recorrido_borrador
from thesis.servicios.errores import ErrorDominio


@pytest.fixture
def flex_context(db):
    User = get_user_model()
    owner = User.objects.create_user(email="flex-owner@example.org", password="pass")
    advisor = User.objects.create_user(email="flex-advisor@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Tesis Flexible")
    from thesis.servicios.revisiones import asignar_asesor
    asignar_asesor(owner, proyecto.id, advisor.email)
    return owner, advisor, proyecto


def get_p01_data():
    candidates = [
        {"id": i, "titulo_tentativo": f"Tema candidato número {i}", "pros": ["Acceso"],
         "contras": ["Tiempo"], "viabilidad_preliminar": "MEDIA"} for i in range(1, 6)
    ]
    return {"temas_propuestos": candidates, "tema_preseleccionado_id": 1}


def get_p04_data():
    return {
        "titulo_oficial": "Uso de herramientas digitales en estudiantes de Piura durante 2026",
        "conteo_palabras": 10,
        "variables_confirmadas": ["herramientas digitales"],
        "unidad_analisis_confirmada": "estudiantes",
        "lugar_confirmado": "Piura",
        "periodo_confirmado": 2026,
    }


def get_p14_data():
    return {
        "criterios_inclusion": ["Artículos empíricos indexados", "Publicaciones con revisión por pares"],
        "criterios_exclusion": ["Ensayos de opinión no contrastados", "Resúmenes de congresos sin datos"],
        "anio_inicio": 2020,
        "anio_fin": 2026,
        "idiomas_admitidos": ["Español", "Inglés"],
    }


def test_legacy_mode_enforces_strict_sequence(flex_context):
    owner, _, proyecto = flex_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    assert perfil.workflow_mode == "LEGACY_SEQUENTIAL"

# El paso P01 se completa.
    guardar_paso(owner, proyecto.id, "P01", "Contenido P01", get_p01_data(), 0, str(uuid4()))

# Intentar P03 sin P02 falla con PREREQUISITE_LOCKED.
    p03_data = {
        "ods_principal_numero": 4, "ods_principal_nombre": "Educación de calidad",
        "meta_ods_especifica": "4.4",
        "argumento_alineacion": "Texto de alineación con longitud suficiente de más de cincuenta caracteres para validar el contrato Pydantic.",
        "linea_utp_vinculada": "Tecnología educativa",
    }
    with pytest.raises(ErrorDominio) as exc:
        guardar_paso(owner, proyecto.id, "P03", "Contenido P03", p03_data, 1, str(uuid4()))
    assert exc.value.code == "PREREQUISITE_LOCKED"
    assert "Completa P02 antes de P03" in exc.value.message


def test_progress_from_legacy_mode_is_not_reused_after_workflow_publication(flex_context):
    owner, _, proyecto = flex_context
    guardar_paso(owner, proyecto.id, "P01", "Temas anteriores a configurar el recorrido", get_p01_data(), 0, str(uuid4()))
    obtener_estado_recorrido(owner, proyecto.id)
    crear_o_actualizar_borrador(owner, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(owner, proyecto.id, "Activar ejecución versionada", expected_version=1)

    p02_data = {
        "matriz_comparativa": [
            {"tema_id": i, "titulo": f"Tema candidato número {i}",
             "puntajes": {"acceso_a_datos": 4, "relevancia_profesional": 4,
                          "brecha_conocimiento": 4, "recursos_disponibles": 4},
             "puntaje_total": 16, "justificacion_eleccion": "Se dispone de datos y tiempo suficiente."}
            for i in range(1, 4)
        ],
        "tema_ganador_id": 1,
        "tema_ganador_titulo": "Tema candidato número 1",
    }
    with pytest.raises(ErrorDominio) as exc:
        guardar_paso(owner, proyecto.id, "P02", "No reutilizar salida de versión anterior", p02_data, 1, str(uuid4()))
    assert exc.value.code == "PREREQUISITE_LOCKED"
    assert "P01" in exc.value.message


def test_configurable_mode_allows_independent_advancement_and_blocks_unmet_dependencies(flex_context):
    owner, advisor, proyecto = flex_context

# Activar el modo de grafo configurable al publicar un recorrido.
    obtener_estado_recorrido(owner, proyecto.id)
    crear_o_actualizar_borrador(owner, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(owner, proyecto.id, "Activar grafo configurable", expected_version=1)

    perfil = ResearchProfile.objects.get(project=proyecto)
    assert perfil.workflow_mode == "CONFIGURABLE_GRAPH"
    assert perfil.active_workflow is not None

# Paso 1: ejecutar P01 (sin requisitos previos).
    res_p01 = guardar_paso(owner, proyecto.id, "P01", "Contenido P01", get_p01_data(), 0, str(uuid4()))
    assert res_p01["revision_no"] == 1
    rev1 = ChapterRevision.objects.get(pk=res_p01["revision_id"])
    assert rev1.workflow_version_no == perfil.active_workflow.version_no
    assert "temas" in rev1.prompt_text_used.lower() or "p01" in rev1.prompt_text_used.lower()
    assert rev1.context_snapshot is not None

# Paso 2: intentar P06 sin P04 (P06 depende de P04) -> BLOCKED.
    p06_data = {
        "problema_central": "Limitada adopción de herramientas digitales en la enseñanza universitaria",
        "causas_directas": ["Falta de capacitación técnica", "Infraestructura tecnológica insuficiente"],
        "efectos_directos": ["Bajo rendimiento académico", "Desmotivación estudiantil temprana"],
        "pregunta_general": "¿Cómo influyen las herramientas digitales en el rendimiento estudiantil?",
        "preguntas_especificas": ["¿Cuál es el nivel inicial?", "¿Cuál es el impacto final?"],
    }
    with pytest.raises(ErrorDominio) as blocked:
        guardar_paso(owner, proyecto.id, "P06", "Contenido P06", p06_data, 1, str(uuid4()))
    assert blocked.value.code == "PREREQUISITE_LOCKED"
    assert "P04" in blocked.value.message

# Paso 3: completar P04 al cumplir las dependencias P01 -> P02 -> P03 -> P04.
    p02_data = {
        "matriz_comparativa": [
            {"tema_id": i, "titulo": f"Tema candidato número {i}",
             "puntajes": {"acceso_a_datos": 4, "relevancia_profesional": 4, "brecha_conocimiento": 4, "recursos_disponibles": 4},
             "puntaje_total": 16, "justificacion_eleccion": "Se dispone de datos y tiempo suficiente."}
            for i in range(1, 4)
        ],
        "tema_ganador_id": 1,
        "tema_ganador_titulo": "Tema candidato número 1",
    }
    guardar_paso(owner, proyecto.id, "P02", "Contenido P02", p02_data, 1, str(uuid4()))

    p03_data = {
        "ods_principal_numero": 4, "ods_principal_nombre": "Educación de calidad",
        "meta_ods_especifica": "4.4",
        "argumento_alineacion": "Texto de alineación con longitud suficiente de más de cincuenta caracteres para validar el contrato Pydantic.",
        "linea_utp_vinculada": "Tecnología educativa",
    }
    guardar_paso(owner, proyecto.id, "P03", "Contenido P03", p03_data, 2, str(uuid4()))

    guardar_paso(owner, proyecto.id, "P04", "Contenido P04", get_p04_data(), 3, str(uuid4()))

# Paso 4: avanzar P14 (capítulo 4) ANTES de completar P05 (capítulo 1).
    # In legacy mode, P14 requires P13, P12, P11, ... P05 sequentially.
# En el modo configurable, P14 solo requiere P04 (delimitación confirmada).
    # Thus, P14 can be advanced independently!
    res_p14 = guardar_paso(owner, proyecto.id, "P14", "Criterios de inclusión", get_p14_data(), 4, str(uuid4()))
    assert res_p14["step_code"] == "P14"
    assert StepProgress.objects.filter(project=proyecto, step_code="P14", status="COMPLETED").exists()


def test_submit_chapter_with_deactivated_optional_task(flex_context):
    owner, _, proyecto = flex_context

# Crear un borrador donde P05 figure como opcional y desactivado.
    obtener_estado_recorrido(owner, proyecto.id)
    crear_o_actualizar_borrador(owner, proyecto.id, {
        "tasks": [
            {"task_id": "P05", "is_active": False, "is_optional": True}
        ]
    }, expected_version=0)
    publicar_recorrido_borrador(owner, proyecto.id, "Publicar sin P05", expected_version=1)

    # Complete P01, P02, P03
    guardar_paso(owner, proyecto.id, "P01", "Contenido P01", get_p01_data(), 0, str(uuid4()))

    p02_data = {
        "matriz_comparativa": [
            {"tema_id": i, "titulo": f"Tema candidato número {i}",
             "puntajes": {"acceso_a_datos": 4, "relevancia_profesional": 4, "brecha_conocimiento": 4, "recursos_disponibles": 4},
             "puntaje_total": 16, "justificacion_eleccion": "Se dispone de datos y tiempo suficiente."}
            for i in range(1, 4)
        ],
        "tema_ganador_id": 1,
        "tema_ganador_titulo": "Tema candidato número 1",
    }
    guardar_paso(owner, proyecto.id, "P02", "Contenido P02", p02_data, 1, str(uuid4()))

    p03_data = {
        "ods_principal_numero": 4, "ods_principal_nombre": "Educación de calidad",
        "meta_ods_especifica": "4.4",
        "argumento_alineacion": "Texto de alineación con longitud suficiente de más de cincuenta caracteres para validar el contrato Pydantic.",
        "linea_utp_vinculada": "Tecnología educativa",
    }
    guardar_paso(owner, proyecto.id, "P03", "Contenido P03", p03_data, 2, str(uuid4()))

# El envío del capítulo 1 debe bloquearse porque falta P04, que es obligatorio y está protegido.
    with pytest.raises(ErrorDominio) as blocked:
        enviar_capitulo(owner, proyecto.id, 1)
    assert blocked.value.code == "PREREQUISITE_LOCKED"
    assert "P04" in blocked.value.message

    # Complete P04
    guardar_paso(owner, proyecto.id, "P04", "Contenido P04", get_p04_data(), 3, str(uuid4()))

# Ahora el capítulo 1 tiene completos todos sus pasos obligatorios activos (P01, P02, P03 y P04).
# P05 está desactivado y es opcional, por lo que submit_capitulo se completa.
    res = enviar_capitulo(owner, proyecto.id, 1)
    assert res["status"] == Chapter.Status.READY
