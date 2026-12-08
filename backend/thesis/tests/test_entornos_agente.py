import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from thesis.entornos_agente import obtener_adaptador_entorno
from thesis.entornos_agente.base import EventoEjecucionAgente
from thesis.management.commands.run_byoa_connector import (
    Command as ByoaConnectorCommand,
    _es_lectura_mcp_codex_confirmada,
    _instruccion_lectura_mcp,
    _clasificar_fallo_runtime,
    _diagnosticar_configuracion_runtime,
)


def test_byoa_runtime_diagnostics_do_not_expose_secret_output():
    assert _clasificar_fallo_runtime("API key is missing: sk-secret") == (
        "RUNTIME_AUTH_MISSING", "El runtime no tiene autenticación o API key utilizable; inicia sesión localmente."
    )
    assert _clasificar_fallo_runtime("unknown model xyz") [0] == "RUNTIME_MODEL_UNAVAILABLE"
    assert _clasificar_fallo_runtime("unrelated process failure") is None
    with patch("thesis.management.commands.run_byoa_connector.subprocess.run") as run_mock, \
         patch.dict("os.environ", {"OPENAI_API_KEY": "", "CODEX_API_KEY": ""}):
        run_mock.return_value.returncode = 1
        assert "codex login" in _diagnosticar_configuracion_runtime("CODEX_CLI", "/codex", "")


def test_registry_exposes_antigravity_codex_and_opencode():
    assert obtener_adaptador_entorno("ANTIGRAVITY_CLI").runtime_code == "ANTIGRAVITY_CLI"
    assert obtener_adaptador_entorno("CODEX_CLI").runtime_code == "CODEX_CLI"
    assert obtener_adaptador_entorno("OPENCODE_CLI").runtime_code == "OPENCODE_CLI"


def test_codex_builds_scoped_headless_command_and_reads_structured_result(tmp_path):
    adapter = obtener_adaptador_entorno("CODEX_CLI")
    ruta_configuracion = adapter.configure_mcp(tmp_path, {
        "tesismcp-byoa": {
            "command": "/python", "args": ["-m", "mcp_server.server"],
            "cwd": "/repo", "env": {"TESISMCP_MCP_TOKEN": "secret"},
            "enabledTools": ["consultar_capitulo"],
        },
        "tesismcp-global": {"disabled": True, "enabled": False},
    })
    schema = tmp_path / "schema.json"
    command = adapter.construir_comando("/codex", schema, model="test-model", effort="high", mcp_config_path=ruta_configuracion)
    assert "--ignore-user-config" in command
    assert "--ephemeral" in command
    assert "--sandbox" in command and "read-only" in command
    assert all("tesismcp-global" not in item for item in command)
    assert any("mcp_servers.tesismcp-byoa.enabled_tools" in item for item in command)
    assert any('mcp_servers.tesismcp-byoa.env_vars=["TESISMCP_MCP_TOKEN"' in item for item in command)
    assert any('"TESISMCP_API_BASE_URL"' in item and '"TESISMCP_MCP_HTTP"' in item for item in command)
    (tmp_path / "codex-final-output.json").write_text('{"answer":"ok"}', encoding="utf-8")
    resultado = adapter.finalizar_resultado(tmp_path, {}, "")
    assert resultado["status"] == "SUCCESS"
    assert resultado["structured_output"] == {"answer": "ok"}


def test_codex_parses_thread_and_tool_events():
    adapter = obtener_adaptador_entorno("CODEX_CLI")
    assert adapter.analizar_evento('{"type":"thread.started","thread_id":"thread-1"}') == EventoEjecucionAgente(
        "metadata", {"conversation_id": "thread-1"},
    )
    assert adapter.analizar_evento('{"type":"item.completed","item":{"type":"mcp_tool_call","tool":"consultar_capitulo"}}') == EventoEjecucionAgente(
        "tool_activity", {"tool_name": "consultar_capitulo", "server": None, "project_id": None, "success": False},
    )
    exitoso = adapter.analizar_evento('{"type":"item.completed","item":{"type":"mcp_tool_call","server":"tesismcp-byoa","tool":"obtener_estado","arguments":{"project_id":"p1"},"status":"completed","result":{"content":[]},"error":null}}')
    assert exitoso.payload["success"] is True
    assert _es_lectura_mcp_codex_confirmada(exitoso, "p1")
    assert not _es_lectura_mcp_codex_confirmada(exitoso, "p2")
    exitoso_str = adapter.analizar_evento('{"type":"item.completed","item":{"type":"mcp_tool_call","server":"tesismcp-byoa","tool":"obtener_estado","arguments":"{\\"project_id\\":\\"p1\\"}","status":"completed","result":{"content":[]},"error":null}}')
    assert exitoso_str.payload["project_id"] == "p1"
    assert _es_lectura_mcp_codex_confirmada(exitoso_str, "p1")
    fallido = adapter.analizar_evento('{"type":"item.completed","item":{"type":"mcp_tool_call","server":"tesismcp-byoa","tool":"obtener_estado","status":"completed","result":{"isError":true},"error":null}}')
    assert fallido.payload["success"] is False
    assert not _es_lectura_mcp_codex_confirmada(fallido, "p1")
    assert not _es_lectura_mcp_codex_confirmada(EventoEjecucionAgente("progress", {"message": "ok"}), "p1")
    assert not _es_lectura_mcp_codex_confirmada(EventoEjecucionAgente("tool_activity", {"tool_name": "obtener_estado", "server": "otro", "success": True}), "p1")


def test_byoa_instructions_require_state_read_before_proposal():
    instruction = _instruccion_lectura_mcp("proyecto-1")
    assert "obtener_estado" in instruction
    assert "tesismcp-byoa" in instruction
    assert "project_id=proyecto-1" in instruction
    assert "detente sin producir una propuesta" in instruction


def test_opencode_config_allows_only_tesismcp_mcp_tools_and_parses_json_events(tmp_path):
    adapter = obtener_adaptador_entorno("OPENCODE_CLI")
    ruta_configuracion = adapter.configure_mcp(tmp_path, {
        "tesismcp-byoa": {
            "command": "/python", "args": ["-m", "mcp_server.server"],
            "cwd": "/repo", "env": {"TESISMCP_MCP_TOKEN": "secret"},
            "enabledTools": ["consultar_capitulo"],
        },
        "tesismcp-global": {"disabled": True, "enabled": False},
    })
    environment = adapter.environment_overrides(ruta_configuracion)
    configuracion = json.loads(environment["OPENCODE_CONFIG_CONTENT"])
    assert set(configuracion["mcp"]) == {"tesismcp-byoa"}
    assert configuracion["permission"] == {"*": "deny", "tesismcp-byoa_*": "allow"}
    assert configuracion["tools"]["*"] is False
    assert configuracion["tools"]["tesismcp-byoa_consultar_capitulo"] is True
    assert len(configuracion["tools"]) == 2
    assert configuracion["mcp"]["tesismcp-byoa"]["environment"]["TESISMCP_MCP_TOKEN"] == "{env:TESISMCP_MCP_TOKEN}"
    assert configuracion["mcp"]["tesismcp-byoa"]["environment"]["TESISMCP_API_BASE_URL"] == "{env:TESISMCP_API_BASE_URL}"
    assert configuracion["mcp"]["tesismcp-byoa"]["environment"]["TESISMCP_MCP_HTTP"] == "{env:TESISMCP_MCP_HTTP}"
    assert "secret" not in environment["OPENCODE_CONFIG_CONTENT"]
    assert environment["OPENCODE_DISABLE_CLAUDE_CODE"] == "1"
    assert environment["OPENCODE_DISABLE_PROJECT_CONFIG"] == "1"
    cmd = adapter.construir_comando("opencode", tmp_path / "schema.json")
    assert "--pure" not in cmd
    assert cmd[:4] == ["opencode", "run", "--format", "json"]
    evento = adapter.analizar_evento('{"type":"text","sessionID":"s1","part":{"text":"{\\\"x\\\":1}"}}')
    assert evento.kind == "output_text"
    assert evento.payload["conversation_id"] == "s1"
    assert adapter.finalizar_resultado(tmp_path, {}, '{"x":1}') == {
        "status": "SUCCESS", "structured_output": {"x": 1},
    }


def test_byoa_connector_completes_codex_job_after_preflight_mcp_without_redundant_tool_call():
    adapter = obtener_adaptador_entorno("CODEX_CLI")
    cmd = ByoaConnectorCommand()
    llamadas = []

    class FakeSession:
        def request(self, method, url, **kwargs):
            llamadas.append((method, url, kwargs.get("json")))
            resp = MagicMock()
            resp.raise_for_status.return_value = None
            resp.json.return_value = {}
            return resp

    class FakeProc:
        def __init__(self, args, **kwargs):
            assert any("mcp_servers.tesismcp-byoa.env_vars=" in item for item in args), (
                f"Falta configuración MCP tesismcp-byoa en comando: {args}"
            )
            workspace = Path(kwargs["cwd"])
            (workspace / "codex-final-output.json").write_text('{"tema": "Tesis"}', encoding="utf-8")
            self.stdin = MagicMock()
            self.stdout = iter([
                '{"type":"thread.started","thread_id":"thread-abc"}\n',
                '{"type":"item.completed","item":{"type":"agent_message"}}\n',
                '{"type":"turn.completed","usage":{"input_tokens":100,"output_tokens":20}}\n',
            ])
            self.stderr = iter([])

        def wait(self, timeout=None):
            return 0

    envelope = {
        "job_id": "job-1",
        "runtime": "CODEX_CLI",
        "task": {
            "task_id": "P01",
            "project_id": "11111111-1111-1111-1111-111111111111",
            "prompt_text": "Prepara P01",
            "input_data": {},
            "context_snapshot": {"proyecto": "Demo"},
            "output_schema": {"type": "object", "properties": {"tema": {"type": "string"}}},
        },
    }

    async def fake_preflight(*args, **kwargs):
        return None

    with patch("thesis.management.commands.run_byoa_connector._verificar_lectura_proyecto_mcp", side_effect=fake_preflight) as preflight_mock, \
         patch("thesis.management.commands.run_byoa_connector.subprocess.Popen", side_effect=FakeProc):
        cmd._ejecutar_trabajo(
            envelope,
            "https://api.example.test/api/v1/integrations/agents/connector",
            FakeSession(),
            "/usr/bin/codex",
            adapter,
            "mcp-token-test",
            {"model": "", "effort": "medium"},
        )

    assert preflight_mock.call_count == 1
    assert any(url.endswith("/jobs/job-1/complete") for _, url, _ in llamadas)
    assert not any(url.endswith("/jobs/job-1/fail") for _, url, _ in llamadas)
    complete_payload = next(payload for _, url, payload in llamadas if url.endswith("/jobs/job-1/complete"))
    assert complete_payload["output_data"] == {"tema": "Tesis"}
    assert complete_payload["provenance"]["conversation_id"] == "thread-abc"
