from unittest.mock import MagicMock, patch

from thesis.integraciones.llm.base import (
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorProveedorLLMNoDisponible,
    MensajeLLM,
)
from thesis.integraciones.llm.fabrica import obtener_adaptador_llm
from thesis.integraciones.llm.http_proveedores import validar_base_url_llm


def test_openai_compatible_adapter_parses_json_response():
    respuesta = MagicMock()
    respuesta.status_code = 200
    respuesta.json.return_value = {
        "choices": [{"message": {"content": '```json\n{"ok": true, "tema": "Tesis"}\n```'}}],
        "usage": {"total_tokens": 42},
    }
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", return_value=respuesta) as post_mock:
        adapter = obtener_adaptador_llm(
            "OPENAI_COMPATIBLE",
            api_key="sk-test-1234567890",
            model="deepseek-chat",
            base_url="https://api.deepseek.com/v1/",
        )
        res = adapter.generar_estructurado(
            [MensajeLLM(role="user", content="Hola")],
            {"type": "object"},
        )
    assert res.content_json == {"ok": True, "tema": "Tesis"}
    assert res.provider == "OPENAI_COMPATIBLE"
    assert post_mock.call_args.args[0] == "https://api.deepseek.com/v1/chat/completions"


def test_anthropic_adapter_parses_json_response():
    respuesta = MagicMock()
    respuesta.status_code = 200
    respuesta.json.return_value = {
        "content": [{"type": "text", "text": '{"resumen": "listo"}'}],
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", return_value=respuesta):
        adapter = obtener_adaptador_llm("ANTHROPIC", api_key="sk-ant-1234567890", model="claude-3-5-haiku-latest")
        res = adapter.generar_estructurado(
            [MensajeLLM(role="user", content="Hola")],
            {"type": "object"},
        )
    assert res.content_json == {"resumen": "listo"}
    assert res.provider == "ANTHROPIC"


def test_validar_base_url_rechaza_http_no_local():
    try:
        validar_base_url_llm("http://ejemplo.com/v1")
    except ValueError as exc:
        assert "HTTPS" in str(exc)
    else:
        raise AssertionError("Debió rechazar HTTP no local")


def test_openrouter_adapter_strips_think_tags_and_retries_without_response_format():
    bad_resp = MagicMock()
    bad_resp.status_code = 400
    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = {
        "choices": [{"message": {"content": '<think>razonamiento interno</think>\nAquí está el JSON:\n{"ok": true, "tema": "Tesis Libre"}'}}],
        "usage": {"total_tokens": 55},
    }
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", side_effect=[bad_resp, ok_resp]) as post_mock:
        adapter = obtener_adaptador_llm(
            "OPENROUTER",
            api_key="sk-test-openrouter-1234567890",
            model="nvidia/nemotron-3-ultra-550b-a55b:free",
        )
        res = adapter.generar_estructurado([MensajeLLM(role="user", content="Hola")], {"type": "object"})
    assert res.content_json == {"ok": True, "tema": "Tesis Libre"}
    assert post_mock.call_count == 2
    assert "response_format" in post_mock.call_args_list[0].kwargs["json"]
    assert "response_format" not in post_mock.call_args_list[1].kwargs["json"]


def test_openai_compatible_generar_texto_sin_response_format_limpia_think_y_fences():
    respuesta = MagicMock()
    respuesta.status_code = 200
    respuesta.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": "<think>plan interno</think>\n```markdown\nPárrafo académico verificado con cita [1].\n\nSegundo párrafo continuo.\n```"
                }
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 220, "total_tokens": 320},
    }
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", return_value=respuesta) as post_mock:
        adapter = obtener_adaptador_llm(
            "OPENROUTER",
            api_key="sk-test-openrouter-1234567890",
            model="nvidia/nemotron-3-ultra-550b-a55b:free",
        )
        res = adapter.generar_texto(
            [MensajeLLM(role="user", content="Redacta la subsección")],
            model_config={"max_tokens": 4096, "reasoning_effort": "low"},
        )
    enviado = post_mock.call_args.kwargs["json"]
    assert "response_format" not in enviado
    assert enviado["max_tokens"] == 4096
    assert enviado["reasoning"] == {"effort": "low"}
    assert "<think>" not in res.text
    assert "```" not in res.text
    assert res.text.startswith("Párrafo académico verificado")
    assert res.provider == "OPENROUTER"
    assert res.usage["total_tokens"] == 320


def test_openrouter_generar_texto_reintenta_sin_reasoning_ante_400():
    bad_resp = MagicMock()
    bad_resp.status_code = 400
    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = {
        "choices": [{"message": {"content": "Prosa extensa académica recuperada tras reintento."}}],
        "usage": {"total_tokens": 40},
    }
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", side_effect=[bad_resp, ok_resp]) as post_mock:
        adapter = obtener_adaptador_llm(
            "OPENROUTER",
            api_key="sk-test-openrouter-1234567890",
            model="nvidia/nemotron-3-ultra-550b-a55b:free",
        )
        res = adapter.generar_texto(
            [MensajeLLM(role="user", content="Hola")],
            model_config={"reasoning_effort": "low"},
        )
    assert res.text == "Prosa extensa académica recuperada tras reintento."
    assert post_mock.call_count == 2
    assert "reasoning" in post_mock.call_args_list[0].kwargs["json"]
    assert "reasoning" not in post_mock.call_args_list[1].kwargs["json"]


def test_anthropic_generar_texto_y_max_tokens_estructurado():
    resp_texto = MagicMock()
    resp_texto.status_code = 200
    resp_texto.json.return_value = {
        "content": [{"type": "text", "text": "<think>oculto</think>Texto académico largo en español."}],
        "usage": {"input_tokens": 20, "output_tokens": 30},
    }
    resp_json = MagicMock()
    resp_json.status_code = 200
    resp_json.json.return_value = {
        "content": [{"type": "text", "text": '{"ok": true}'}],
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", side_effect=[resp_texto, resp_json]) as post_mock:
        adapter = obtener_adaptador_llm("ANTHROPIC", api_key="sk-ant-1234567890", model="claude-3-5-haiku-latest")
        res_txt = adapter.generar_texto([MensajeLLM(role="user", content="Redacta")])
        res_struct = adapter.generar_estructurado([MensajeLLM(role="user", content="JSON")], {"type": "object"})
    assert res_txt.text == "Texto académico largo en español."
    assert post_mock.call_args_list[0].kwargs["json"]["max_tokens"] == 4096
    assert "esquema JSON" not in post_mock.call_args_list[0].kwargs["json"]["system"]
    assert res_struct.content_json == {"ok": True}
    assert post_mock.call_args_list[1].kwargs["json"]["max_tokens"] == 8192


def test_openrouter_429_conserva_detalle_y_headers_sin_secretos():
    resp = MagicMock()
    resp.status_code = 429
    resp.headers = {
        "X-RateLimit-Limit": "50",
        "X-RateLimit-Remaining": "0",
        "Retry-After": "60",
    }
    resp.json.return_value = {
        "error": {
            "message": "Rate limit exceeded: free-models-per-day con clave sk-or-v1-secreta12345.",
            "metadata": {"provider_name": "NVIDIA"},
        }
    }
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", return_value=resp):
        adapter = obtener_adaptador_llm(
            "OPENROUTER",
            api_key="sk-test-openrouter-1234567890",
            model="openrouter/free",
        )
        try:
            adapter.generar_texto([MensajeLLM(role="user", content="Hola")])
        except ErrorLimiteSolicitudesProveedorLLM as exc:
            msg = str(exc)
        else:
            raise AssertionError("Debió lanzar ErrorLimiteSolicitudesProveedorLLM")
    assert "OPENROUTER limitó temporalmente las solicitudes (HTTP 429)." in msg
    assert "free-models-per-day" in msg
    assert "proveedor_upstream=NVIDIA" in msg
    assert "rate_limit=0/50" in msg
    assert "retry_after=60" in msg
    assert "sk-or-v1-secreta12345" not in msg
    assert "[REDACTED]" in msg


def test_openrouter_429_sin_json_valido_mantiene_mensaje_base():
    resp = MagicMock()
    resp.status_code = 429
    resp.headers = {}
    resp.json.side_effect = ValueError("No JSON")
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", return_value=resp):
        adapter = obtener_adaptador_llm(
            "OPENROUTER",
            api_key="sk-test-openrouter-1234567890",
            model="openrouter/free",
        )
        try:
            adapter.generar_texto([MensajeLLM(role="user", content="Hola")])
        except ErrorLimiteSolicitudesProveedorLLM as exc:
            msg = str(exc)
        else:
            raise AssertionError("Debió lanzar ErrorLimiteSolicitudesProveedorLLM")
    assert msg == "OPENROUTER limitó temporalmente las solicitudes (HTTP 429)."


def test_openrouter_error_402_incluye_detalle_del_proveedor():
    resp = MagicMock()
    resp.status_code = 402
    resp.headers = {}
    resp.json.return_value = {"error": {"message": "Insufficient credits"}}
    with patch("thesis.integraciones.llm.http_proveedores.httpx.post", return_value=resp):
        adapter = obtener_adaptador_llm(
            "OPENROUTER",
            api_key="sk-test-openrouter-1234567890",
            model="openrouter/free",
        )
        try:
            adapter.generar_texto([MensajeLLM(role="user", content="Hola")])
        except ErrorProveedorLLMNoDisponible as exc:
            msg = str(exc)
        else:
            raise AssertionError("Debió lanzar ErrorProveedorLLMNoDisponible")
    assert "HTTP 402" in msg
    assert "Insufficient credits" in msg


def test_obtener_estado_credencial_llm_marca_no_configurada_si_falla_descifrado(db):
    from django.contrib.auth import get_user_model
    from thesis.models import CredencialLLMUsuario
    from thesis.servicios.credenciales_llm import obtener_estado_credencial_llm

    User = get_user_model()
    usuario = User.objects.create_user(email="rotacion.key@utp.edu.pe", password="ClaveSegura!2026")
    CredencialLLMUsuario.objects.create(
        user=usuario,
        provider="OPENROUTER",
        model="openrouter/free",
        encrypted_api_key="token-fernet-invalido-tras-cambio-secret-key",
        key_hint="sk-o••••1729",
    )
    estado = obtener_estado_credencial_llm(usuario)
    assert estado["configured"] is False
    assert estado["key_hint"] is None
    assert estado["updated_at"] is None
    assert estado["provider"] == "OPENROUTER"


def test_mejorar_instruccion_prompt_usa_contexto_real_y_devuelve_prompt_mejorado(db):
    from django.contrib.auth import get_user_model
    from thesis.servicios.proyectos import crear_proyecto
    from thesis.servicios.trabajos_ia import mejorar_instruccion_prompt

    User = get_user_model()
    tesista = User.objects.create_user(email="prompt.master@utp.edu.pe", password="ClaveSegura!2026")
    proyecto = crear_proyecto(tesista, name="Proyecto Prompt Master", title="Plataforma IA para gestión de tesis en Lima")

    class _AdaptadorFalso:
        provider = "GROQ"
        model = "openai/gpt-oss-120b"

        def generar_texto(self, messages, model_config=None, timeout=30.0):
            assert "Plataforma IA para gestión de tesis en Lima" in messages[1].content
            assert "hazme la realidad problematica" in messages[1].content
            return type(
                "_Res",
                (),
                {
                    "text": "Redacta la realidad problemática en contexto peruano (APA7), citando únicamente las fuentes verificadas del proyecto y sin inventar cifras.",
                    "provider": "GROQ",
                    "model": "openai/gpt-oss-120b",
                },
            )()

    with patch("thesis.servicios.trabajos_ia.obtener_config_llm_usuario", return_value=None):
        with patch("thesis.servicios.trabajos_ia.obtener_adaptador_llm", return_value=_AdaptadorFalso()):
            res = mejorar_instruccion_prompt(
                tesista,
                proyecto.id,
                raw_instruction="hazme la realidad problematica",
                chapter_no=1,
                task_id="P01",
            )
    assert "realidad problemática" in res["improved_instruction"]
    assert res["provider"] == "GROQ"
    assert res["model"] == "openai/gpt-oss-120b"


def test_evaluar_cumplimiento_propuesta_ignora_stopwords_meta_y_valora_estructura(db):
    import uuid
    from django.contrib.auth import get_user_model
    from thesis.models import AIGenerationJob
    from thesis.servicios.auditoria_propuestas_ia import evaluar_cumplimiento_propuesta
    from thesis.servicios.proyectos import crear_proyecto

    User = get_user_model()
    tesista = User.objects.create_user(email="auditoria.cobertura@utp.edu.pe", password="ClaveSegura!2026")
    proyecto = crear_proyecto(tesista, name="Proyecto Cobertura", title="Optimización logística en almacenes de Lima")

    job = AIGenerationJob(
        id=uuid.uuid4(),
        project=proyecto,
        requested_by=tesista,
        workflow_task_id="P01",
        status=AIGenerationJob.Status.SUCCEEDED,
        prompt_text_used="Redacta estrictamente en español académico obligatorio con formato Markdown.",
        input_data={"user_instruction": "Enfocar en optimización logística en almacenes de Lima"},
        output_schema_used={
            "type": "object",
            "properties": {
                "tema_central": {"type": "string"},
                "problematica": {"type": "string"},
            },
        },
        output_data={
            "tema_central": "Optimización logística en almacenes de Lima mediante control de inventarios.",
            "problematica": "En los almacenes de Lima se registran demoras en la preparación de pedidos y desajustes de stock que afectan la continuidad operativa.",
        },
    )
    informe = evaluar_cumplimiento_propuesta(job)
    assert informe is not None
    assert informe["prompt_keyword_coverage"] >= 80
    assert informe["status"] == "PASS"
