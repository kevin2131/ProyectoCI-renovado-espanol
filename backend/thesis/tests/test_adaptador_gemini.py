"""Pruebas unitarias y de integración para AdaptadorProveedorGemini y la fábrica LLM."""

import json
import uuid
from unittest.mock import MagicMock, patch

import pytest
from django.test import override_settings
from google.genai import errors

from thesis.integraciones.llm.base import (
    MensajeLLM,
    ErrorSalidaLLMInvalida,
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorTiempoAgotadoProveedorLLM,
    ErrorProveedorLLMNoDisponible,
)
from thesis.integraciones.llm.fabrica import obtener_adaptador_llm, establecer_sobrescritura_adaptador_pruebas
from thesis.integraciones.llm.gemini import AdaptadorProveedorGemini
from thesis.models import AIGenerationJob, ChapterRevision, ResearchProfile, StepProgress, User
from thesis.servicios.trabajos_ia import aceptar_ia_propuesta, procesar_trabajo_generacion_ia, solicitar_generacion_tarea
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.recorridos import crear_o_actualizar_borrador, obtener_estado_recorrido, publicar_recorrido_borrador


def _make_dummy_usage(prompt: int = 120, candidates: int = 85, total: int = 205):
    usage = MagicMock()
    usage.prompt_token_count = prompt
    usage.candidates_token_count = candidates
    usage.total_token_count = total
    return usage


# ==============================================================================
# 1. Pruebas unitarias de AdaptadorProveedorGemini con SDK simulado
# ==============================================================================


def test_gemini_adapter_init_requires_api_key():
    with pytest.raises(ErrorProveedorLLMNoDisponible, match="Falta la clave API"):
        AdaptadorProveedorGemini(api_key="")

    with pytest.raises(ErrorProveedorLLMNoDisponible, match="Falta la clave API"):
        AdaptadorProveedorGemini(api_key="   ")


def test_gemini_adapter_init_requires_model():
    with pytest.raises(ErrorProveedorLLMNoDisponible, match="Falta TESISMCP_GEMINI_MODEL"):
        AdaptadorProveedorGemini(api_key="fake-secret-key", model=" ")


@patch("thesis.integraciones.llm.gemini.genai.Client")
def test_gemini_adapter_generar_estructurado_success_with_usage(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client

    sample_output = {"tema_ganador_id": 1, "tema_ganador_titulo": "Tema A"}
    mock_response = MagicMock()
    mock_response.text = json.dumps(sample_output)
    mock_response.usage_metadata = _make_dummy_usage(100, 50, 150)
    mock_client.models.generate_content.return_value = mock_response

    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key", model="gemini-3.8-flash")
    messages = [
        MensajeLLM(role="system", content="Instrucción de sistema"),
        MensajeLLM(role="user", content="Pregunta de usuario"),
    ]
    schema = {"type": "object", "properties": {"tema_ganador_id": {"type": "integer"}}}

    resultado = adapter.generar_estructurado(messages=messages, output_schema=schema, timeout=25.0)

    assert resultado.provider == "GEMINI"
    assert resultado.model == "gemini-3.8-flash"
    assert resultado.content_json == sample_output
    assert resultado.usage == {
        "prompt_token_count": 100,
        "candidates_token_count": 50,
        "total_token_count": 150,
    }
    mock_client_cls.assert_called_once()
    mock_client.models.generate_content.assert_called_once()


@patch("thesis.integraciones.llm.gemini.genai.Client")
def test_gemini_adapter_generar_estructurado_without_usage_metadata(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client

    mock_response = MagicMock()
    mock_response.text = json.dumps({"status": "ok"})
    mock_response.usage_metadata = None
    mock_client.models.generate_content.return_value = mock_response

    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key")
    resultado = adapter.generar_estructurado(
        messages=[MensajeLLM(role="user", content="Hola")],
        output_schema={"type": "object"},
    )
    assert resultado.usage == {}
    assert resultado.content_json == {"status": "ok"}


def test_model_cannot_be_overridden_through_model_config():
    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key", model="gemini-3.8-flash")
    with pytest.raises(ErrorProveedorLLMNoDisponible, match="configure TESISMCP_GEMINI_MODEL"):
        adapter.generar_estructurado(
            [MensajeLLM(role="user", content="Hola")],
            {"type": "object"},
            model_config={"model": "arbitrary-model"},
        )


def test_unknown_message_role_is_rejected_before_provider_call():
    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key")
    with pytest.raises(ErrorSalidaLLMInvalida, match="Rol de mensaje no compatible"):
        adapter.generar_estructurado(
            [MensajeLLM(role="tool", content="untrusted payload")],
            {"type": "object"},
        )


@patch("thesis.integraciones.llm.gemini.genai.Client")
def test_gemini_adapter_empty_or_non_json_output(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client

    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key")

    # Caso texto vacío
    mock_response_empty = MagicMock()
    mock_response_empty.text = ""
    mock_client.models.generate_content.return_value = mock_response_empty
    with pytest.raises(ErrorSalidaLLMInvalida, match="respuesta vacía"):
        adapter.generar_estructurado([MensajeLLM(role="user", content="test")], {})

    # Caso JSON malformado
    mock_response_bad = MagicMock()
    mock_response_bad.text = "{malformed json:"
    mock_client.models.generate_content.return_value = mock_response_bad
    with pytest.raises(ErrorSalidaLLMInvalida, match="no es un JSON válido"):
        adapter.generar_estructurado([MensajeLLM(role="user", content="test")], {})

    # Caso JSON que no es un objeto/dict
    mock_response_list = MagicMock()
    mock_response_list.text = "[1, 2, 3]"
    mock_client.models.generate_content.return_value = mock_response_list
    with pytest.raises(ErrorSalidaLLMInvalida, match="debe ser un objeto JSON"):
        adapter.generar_estructurado([MensajeLLM(role="user", content="test")], {})


@patch("thesis.integraciones.llm.gemini.genai.Client")
def test_gemini_adapter_timeout_mapping(mock_client_cls):
    import httpx
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.models.generate_content.side_effect = httpx.ReadTimeout("Timeout from httpx")

    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key")
    with pytest.raises(ErrorTiempoAgotadoProveedorLLM, match="Tiempo de espera agotado"):
        adapter.generar_estructurado([MensajeLLM(role="user", content="test")], {})


@patch("thesis.integraciones.llm.gemini.genai.Client")
def test_gemini_adapter_rate_limit_mapping(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    err = errors.ClientError(429, {"error": {"message": "Resource exhausted"}})
    mock_client.models.generate_content.side_effect = err

    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key")
    with pytest.raises(ErrorLimiteSolicitudesProveedorLLM, match="Límite de tasa de Gemini alcanzado"):
        adapter.generar_estructurado([MensajeLLM(role="user", content="test")], {})


@patch("thesis.integraciones.llm.gemini.genai.Client")
def test_gemini_adapter_auth_error_mapping(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    err = errors.ClientError(403, {"error": {"message": "Permission denied: invalid API key"}})
    mock_client.models.generate_content.side_effect = err

    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key")
    with pytest.raises(ErrorProveedorLLMNoDisponible, match="Credenciales o permisos de Gemini inválidos"):
        adapter.generar_estructurado([MensajeLLM(role="user", content="test")], {})


@patch("thesis.integraciones.llm.gemini.genai.Client")
def test_gemini_adapter_server_error_mapping(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    err = errors.ServerError(503, {"error": {"message": "Backend service unavailable"}})
    mock_client.models.generate_content.side_effect = err

    adapter = AdaptadorProveedorGemini(api_key="fake-secret-key")
    with pytest.raises(ErrorProveedorLLMNoDisponible, match="no está disponible temporalmente"):
        adapter.generar_estructurado([MensajeLLM(role="user", content="test")], {})


# ==============================================================================
# 2. Pruebas de la Fábrica (Factory) y Guardarraíles de Configuración
# ==============================================================================


def test_factory_default_disabled():
    establecer_sobrescritura_adaptador_pruebas(None)
    with override_settings(TESISMCP_LLM_PROVIDER="DISABLED"):
        with pytest.raises(ErrorProveedorLLMNoDisponible, match="deshabilitado por política"):
            obtener_adaptador_llm()


def test_factory_development_mock_restricted_to_debug():
    establecer_sobrescritura_adaptador_pruebas(None)
    with override_settings(TESISMCP_LLM_PROVIDER="DEVELOPMENT_MOCK", DEBUG=False):
        with pytest.raises(ErrorProveedorLLMNoDisponible, match="solo está permitido en modo DEBUG"):
            obtener_adaptador_llm()


def test_factory_gemini_requires_api_key(monkeypatch):
    establecer_sobrescritura_adaptador_pruebas(None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with override_settings(TESISMCP_LLM_PROVIDER="GEMINI"):
        with pytest.raises(ErrorProveedorLLMNoDisponible, match=r"falta (?:la variable de entorno )?GEMINI_API_KEY"):
            obtener_adaptador_llm()


def test_factory_gemini_success(monkeypatch):
    establecer_sobrescritura_adaptador_pruebas(None)
    monkeypatch.setenv("GEMINI_API_KEY", "real-or-test-secret-key")
    with override_settings(TESISMCP_LLM_PROVIDER="GEMINI", TESISMCP_GEMINI_MODEL="gemini-3.8-flash"):
        adapter = obtener_adaptador_llm()
        assert isinstance(adapter, AdaptadorProveedorGemini)
        assert adapter.model == "gemini-3.8-flash"


# ==============================================================================
# 3. Flujo Integrado con AIGenerationJob y Aceptación Canónica
# ==============================================================================


@pytest.mark.django_db
@patch("thesis.integraciones.llm.gemini.genai.Client")
def test_gemini_job_flow_creates_pending_proposal_without_modifying_canonical_content(
    mock_client_cls, monkeypatch
):
    establecer_sobrescritura_adaptador_pruebas(None)
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-api-key")

    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client

    # Salida válida para P01
    p01_payload = {
        "temas_propuestos": [
            {
                "id": i,
                "titulo_tentativo": f"Implementación de arquitectura de software para análisis de datos {i}",
                "pros": ["Alto impacto"],
                "contras": ["Complejidad"],
                "viabilidad_preliminar": "ALTA",
            }
            for i in range(1, 6)
        ],
        "tema_preseleccionado_id": 1,
    }
    mock_response = MagicMock()
    mock_response.text = json.dumps(p01_payload)
    mock_response.usage_metadata = _make_dummy_usage(150, 90, 240)
    mock_client.models.generate_content.return_value = mock_response

    user = User.objects.create(email="gemini_tesista@example.com", is_active=True)
    proyecto = crear_proyecto(user, "Proyecto Gemini B5.1")

    # Activar recorrido publicado en el proyecto
    obtener_estado_recorrido(user, proyecto.id)
    crear_o_actualizar_borrador(user, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(user, proyecto.id, "Activar recorrido inicial", expected_version=1)

    perfil = ResearchProfile.objects.get(project=proyecto)
    start_lock_version = perfil.lock_version

    # Iniciar generación configurando GEMINI
    with override_settings(TESISMCP_LLM_PROVIDER="GEMINI", TESISMCP_GEMINI_MODEL="gemini-3.8-flash"):
        job_data = solicitar_generacion_tarea(
            actor=user,
            project_id=proyecto.id,
            task_id="P01",
            idempotency_key=str(uuid.uuid4()),
            expected_state_version=start_lock_version,
        )
        assert job_data["status"] == "QUEUED"
        assert job_data["acceptance_status"] == "PENDING_ACCEPTANCE"

        # Procesar con el worker
        trabajo = procesar_trabajo_generacion_ia(job_data["job_id"])
        assert trabajo.status == AIGenerationJob.Status.SUCCEEDED
        assert trabajo.acceptance_status == AIGenerationJob.AcceptanceStatus.PENDING_ACCEPTANCE
        assert trabajo.provider == "GEMINI"
        assert trabajo.model == "gemini-3.8-flash"
        assert trabajo.usage_data == {
            "prompt_token_count": 150,
            "candidates_token_count": 90,
            "total_token_count": 240,
        }

        # Comprobar que NO ha modificado el manuscrito ni creado revisiones canónicas antes de aceptación
        assert ChapterRevision.objects.filter(chapter__project=proyecto).count() == 0
        progreso = StepProgress.objects.filter(project=proyecto, step_code="P01").first()
        assert progreso is None or progreso.status != StepProgress.Status.COMPLETED

        # Aceptar explícitamente la propuesta
        accept_res = aceptar_ia_propuesta(
            actor=user,
            project_id=proyecto.id,
            job_id=trabajo.id,
            expected_state_version=start_lock_version,
            decision_key=str(uuid.uuid4()),
        )
        assert accept_res["acceptance_status"] == "ACCEPTED"
        assert accept_res["result_revision_id"] is not None

        # Ahora sí existe la revisión canónica
        assert ChapterRevision.objects.filter(chapter__project=proyecto).count() == 1
        rev = ChapterRevision.objects.filter(chapter__project=proyecto).first()
        assert rev.step_code == "P01"
