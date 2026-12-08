"""Pruebas integrales de Punto 0 desacoplado, Preliminares UTP, DOCX UTP, Prompt Master y auto-reparación JSON."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from docx import Document

from thesis.integraciones.llm.base import ResultadoLLM
from thesis.integraciones.llm.desarrollo import AdaptadorProveedorSimuladoDesarrollo
from thesis.models import AIGenerationJob, ChapterDocument, ResearchProfile, StepProgress
from thesis.servicios.decisiones_propuesta_ia import aceptar_ia_propuesta, obtener_ia_documento_diff
from thesis.servicios.documentos_capitulo import (
    guardar_capitulo_documento,
    limpiar_bloques_punto_cero_capitulo_1,
    markdown_a_contenido_arbol,
    obtener_capitulo_documento,
)
from thesis.servicios.exportaciones import exportar_borrador_docx
from thesis.servicios.pasos import guardar_paso
from thesis.servicios.preliminares import actualizar_preliminares, obtener_preliminares
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.recorridos import actualizar_prompt_tarea_recorrido, obtener_efectivo_prompt, obtener_estado_recorrido
from thesis.servicios.trabajos_ia import procesar_trabajo_generacion_ia, solicitar_generacion_tarea

User = get_user_model()
pytestmark = pytest.mark.django_db


def _usuario_y_proyecto():
    sufijo = uuid4().hex[:8]
    owner = User.objects.create_user(
        email=f"tesista_utp_{sufijo}@utp.edu.pe",
        password="PasswordSegura123!",
        display_name="Lucía Mendoza",
    )
    proyecto = crear_proyecto(owner, f"Tesis UTP {sufijo}", "Arquitectura web asistida para gestión de tesis en UTP")
    obtener_estado_recorrido(owner, proyecto.id)
    return owner, proyecto


def test_punto_cero_no_se_pega_en_hoja_capitulo_1_y_limpieza_legada_funciona(settings):
    settings.DEBUG = True
    settings.TESISMCP_SYNC_AI_GENERATION = True
    settings.TESISMCP_LLM_PROVIDER = "DEVELOPMENT_MOCK"
    owner, proyecto = _usuario_y_proyecto()

    salida_p01 = {
        "temas_propuestos": [
            {
                "id": i,
                "titulo_tentativo": f"Arquitectura web modular de apoyo metodológico #{i}",
                "pros": ["Acceso a datos verificados"],
                "contras": ["Requiere validación docente"],
                "viabilidad_preliminar": "ALTA",
            }
            for i in range(1, 6)
        ],
        "tema_preseleccionado_id": 1,
    }
    with patch(
        "thesis.servicios.trabajos_ia.obtener_adaptador_llm",
        return_value=AdaptadorProveedorSimuladoDesarrollo(default_response=salida_p01),
    ):
        trabajo = solicitar_generacion_tarea(
            actor=owner,
            project_id=proyecto.id,
            task_id="P01",
            input_data={"user_instruction": "Sistemas web para ingeniería"},
            idempotency_key=uuid4(),
        )
    assert trabajo["status"] == "SUCCEEDED"

    diff = obtener_ia_documento_diff(owner, proyecto.id, trabajo["job_id"])
    assert diff["operation"] == "PROFILE_ONLY"
    assert diff["operations"] == []

    res_aceptar = aceptar_ia_propuesta(
        actor=owner,
        project_id=proyecto.id,
        job_id=trabajo["job_id"],
        expected_state_version=diff["expected_state_version"],
        decision_key=uuid4(),
        expected_document_version=diff["expected_document_version"],
        proposal_sha256=diff["proposal_sha256"],
    )
    assert res_aceptar["acceptance_status"] == "ACCEPTED"
    assert res_aceptar["result_document_revision_id"] is None
    assert StepProgress.objects.filter(project=proyecto, step_code="P01", status=StepProgress.Status.COMPLETED).exists()

    doc_cap1 = obtener_capitulo_documento(owner, proyecto.id, 1)
    assert doc_cap1["content_tree"]["blocks"] == []
    assert doc_cap1["has_legacy_punto_cero"] is False

    # Simular un proyecto legado con P01 pegado antes de la Introducción
    md_legado = (
        "## P01. Mapa de temas viables\n\nLista de temas candidatos.\n\n"
        "## 1.1 Realidad Problemática\n\nPárrafo formal de introducción que debe preservarse."
    )
    arbol_legado, _ = markdown_a_contenido_arbol(md_legado, "legado-test")
    guardar_capitulo_documento(owner, proyecto.id, 1, arbol_legado, 0, str(uuid4()))

    doc_antes = obtener_capitulo_documento(owner, proyecto.id, 1)
    assert doc_antes["has_legacy_punto_cero"] is True

    limpio = limpiar_bloques_punto_cero_capitulo_1(owner, proyecto.id, str(uuid4()))
    assert limpio["removed_blocks"] >= 2
    assert limpio["has_legacy_punto_cero"] is False
    assert "Párrafo formal de introducción que debe preservarse." in limpio["content_md"]
    assert "Lista de temas candidatos." not in limpio["content_md"]


def test_preliminares_utp_y_exportacion_docx_oficial_completa():
    owner, proyecto = _usuario_y_proyecto()

    inicial = obtener_preliminares(owner, proyecto.id)
    assert "Universidad Tecnológica del Perú" in inicial["universidad"]
    assert "Ingeniería de Sistemas e Informática" in inicial["carrera"]
    assert inicial["autor_nombre"] == "Lucía Mendoza"

    actualizado = actualizar_preliminares(
        owner,
        proyecto.id,
        {
            "asesor_nombre": "Dr. Carlos Paredes",
            "dedicatoria": "A mi familia por su apoyo constante.",
            "agradecimiento": "A la Facultad de Ingeniería de la UTP.",
            "resumen": "La presente investigación diseña una arquitectura web para fortalecer la redacción metodológica en Ingeniería de Sistemas.",
            "palabras_clave": ["ingeniería de sistemas", "gestión de tesis", "arquitectura web"],
            "abstract": "This research designs a web architecture to strengthen methodological thesis writing in Systems Engineering.",
            "keywords": ["systems engineering", "thesis management", "web architecture"],
        },
    )
    assert actualizado["asesor_nombre"] == "Dr. Carlos Paredes"

    # Guardar Cap. 1 con bloque legado P01 + Introducción real para verificar que el DOCX UTP excluye P01
    md_cap1 = (
        "## P01. Mapa de temas viables\n\nEste borrador de Punto 0 no debe salir en la Introducción.\n\n"
        "## 1.1 Realidad Problemática\n\nLa redacción de tesis en ingeniería requiere trazabilidad metodológica."
    )
    arbol_c1, _ = markdown_a_contenido_arbol(md_cap1, "utp-cap1")
    guardar_capitulo_documento(owner, proyecto.id, 1, arbol_c1, 0, str(uuid4()))

    flujo = exportar_borrador_docx(owner, proyecto.id, style="APA_7", format_profile="UTP_SISTEMAS")
    doc = Document(flujo)
    texto_completo = "\n".join(p.text for p in doc.paragraphs)

    assert "UNIVERSIDAD TECNOLÓGICA DEL PERÚ" in texto_completo
    assert "Ingeniería de Sistemas e Informática" in texto_completo
    assert "Dr. Carlos Paredes" in texto_completo
    assert "DEDICATORIA" in texto_completo
    assert "AGRADECIMIENTO" in texto_completo
    assert "ÍNDICE GENERAL" in texto_completo
    assert "ÍNDICE DE TABLAS" in texto_completo
    assert "ÍNDICE DE FIGURAS" in texto_completo
    assert "RESUMEN" in texto_completo
    assert "ABSTRACT" in texto_completo
    assert "INTRODUCCIÓN" in texto_completo
    assert "CAPÍTULO I: PLANTEAMIENTO DEL PROBLEMA" in texto_completo
    assert "CAPÍTULO II: MARCO TEÓRICO" in texto_completo
    assert "CAPÍTULO III: METODOLOGÍA DE LA INVESTIGACIÓN" in texto_completo
    assert "ANEXOS" in texto_completo
    assert "La redacción de tesis en ingeniería requiere trazabilidad metodológica." in texto_completo
    assert "Este borrador de Punto 0 no debe salir en la Introducción." not in texto_completo


def test_auto_reparacion_1_shot_ante_output_invalid(settings):
    settings.DEBUG = True
    settings.TESISMCP_SYNC_AI_GENERATION = False
    settings.TESISMCP_LLM_PROVIDER = "DEVELOPMENT_MOCK"
    owner, proyecto = _usuario_y_proyecto()

    creado = solicitar_generacion_tarea(
        actor=owner,
        project_id=proyecto.id,
        task_id="P01",
        input_data={"user_instruction": "Sistemas de información UTP"},
        idempotency_key=uuid4(),
    )
    llamadas = {"n": 0}
    salida_valida = {
        "temas_propuestos": [
            {
                "id": i,
                "titulo_tentativo": f"Sistema web modular de apoyo metodológico #{i}",
                "pros": ["Acceso directo a datos institucionales"],
                "contras": ["Requiere validación por expertos"],
                "viabilidad_preliminar": "ALTA",
            }
            for i in range(1, 6)
        ],
        "tema_preseleccionado_id": 1,
    }

    class AdaptadorConFalloInicial:
        provider = "MOCK_REPAIR"
        model = "mock-repair-v1"

        def generar_estructurado(self, messages, output_schema, model_config=None, timeout=None):
            llamadas["n"] += 1
            if llamadas["n"] == 1:
                # Falla validación Pydantic (faltan temas_propuestos y minItems=5)
                return ResultadoLLM(
                    content_json={"temas_propuestos": [], "tema_preseleccionado_id": 99},
                    raw_text="{}",
                    provider=self.provider,
                    model=self.model,
                    usage={},
                )
            return ResultadoLLM(
                content_json=salida_valida,
                raw_text="{}",
                provider=self.provider,
                model=self.model,
                usage={},
            )

    with patch("thesis.servicios.trabajos_ia.obtener_adaptador_llm", return_value=AdaptadorConFalloInicial()):
        job_final = procesar_trabajo_generacion_ia(creado["job_id"])

    assert llamadas["n"] == 2
    assert job_final.status == AIGenerationJob.Status.SUCCEEDED
    assert job_final.output_data["tema_preseleccionado_id"] == 1


def test_personalizar_y_restablecer_prompt_maestro_paso():
    owner, proyecto = _usuario_y_proyecto()
    antes = obtener_efectivo_prompt(owner, proyecto.id, "P05")
    editado = actualizar_prompt_tarea_recorrido(
        owner,
        proyecto.id,
        "P05",
        prompt_text="Plantilla personalizada del tesista con enfoque en Ingeniería de Sistemas UTP.",
    )
    assert editado["provenance"] == "USER_EDITED"
    assert editado["prompt_version"] == antes["prompt_version"] + 1
    assert "Plantilla personalizada" in editado["prompt_text"]

    restaurado = actualizar_prompt_tarea_recorrido(
        owner,
        proyecto.id,
        "P05",
        reset_to_default=True,
    )
    assert restaurado["provenance"] == "BASE_CATALOG"
    assert "Directiva de calidad de párrafos para Introducción (P05)" in restaurado["prompt_text"]
