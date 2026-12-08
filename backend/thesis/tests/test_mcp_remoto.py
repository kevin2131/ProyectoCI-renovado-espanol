from unittest.mock import MagicMock, patch
import os
import pytest

from thesis.servicios.errores import ErrorDominio
from thesis.servicios.mcp_remoto import ejecutar_herramienta_mcp_remota
from mcp_server.puente_http import invocar_herramienta_http, usar_modo_http


def test_mcp_remoto_rechaza_herramientas_no_autorizadas():
    with pytest.raises(ErrorDominio) as exc:
        ejecutar_herramienta_mcp_remota(object(), "crear_proyecto", {"name": "Hack"})
    assert exc.value.code == "FORBIDDEN"


def test_mcp_remoto_valida_uuid():
    with pytest.raises(ErrorDominio) as exc:
        ejecutar_herramienta_mcp_remota(object(), "obtener_estado", {"project_id": "no-uuid"})
    assert exc.value.code == "VALIDATION_ERROR"


def test_mcp_remoto_despacha_obtener_estado():
    actor = object()
    pid = "86bfd112-4623-4238-ad1a-737a6d412d97"
    with patch("thesis.servicios.mcp_remoto.obtener_estado_proyecto", return_value={"project_id": pid}) as fn:
        res = ejecutar_herramienta_mcp_remota(actor, "obtener_estado", {"project_id": pid})
    assert res == {"project_id": pid}
    fn.assert_called_once()


def test_puente_http_detecta_modo_remoto_sin_database_url(monkeypatch):
    monkeypatch.delenv("TESISMCP_MCP_HTTP", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("TESISMCP_API_BASE_URL", "https://tesismcp-g1-sintetico.pages.dev")
    assert usar_modo_http() is True


def test_invocar_herramienta_http_llama_endpoint(monkeypatch):
    monkeypatch.setenv("TESISMCP_API_BASE_URL", "https://tesismcp-g1-sintetico.pages.dev")
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", "tok-123")
    resp = MagicMock()
    resp.status_code = 200
    resp.ok = True
    resp.json.return_value = {"result": {"ok": True}}
    with patch("mcp_server.puente_http.requests.post", return_value=resp) as post_mock:
        res = invocar_herramienta_http("obtener_estado", {"project_id": "86bfd112-4623-4238-ad1a-737a6d412d97"})
    assert res == {"ok": True}
    assert post_mock.call_args.args[0] == "https://tesismcp-g1-sintetico.pages.dev/api/v1/integrations/agents/mcp/call"


def test_mcp_remoto_despacha_guardar_paso_con_versionado():
    actor = object()
    pid = "86bfd112-4623-4238-ad1a-737a6d412d97"
    with patch("thesis.servicios.mcp_remoto.guardar_paso", return_value={"saved": True}) as fn:
        res = ejecutar_herramienta_mcp_remota(
            actor,
            "guardar_paso",
            {
                "project_id": pid,
                "step_code": "P01",
                "content_md": "Contenido",
                "output_data": {"temas": []},
                "expected_version": 3,
                "idempotency_key": "k-1",
            },
        )
    assert res == {"saved": True}
    fn.assert_called_once()


def test_mcp_remoto_despacha_lecturas_sin_argumentos_incompatibles():
    actor = object()
    pid = "86bfd112-4623-4238-ad1a-737a6d412d97"
    sid = "11111111-1111-4111-8111-111111111111"
    with patch("thesis.servicios.mcp_remoto.listar_fuentes", return_value=[{"source_id": sid}]) as fn_fuentes:
        assert ejecutar_herramienta_mcp_remota(actor, "listar_fuentes", {"project_id": pid}) == [{"source_id": sid}]
        fn_fuentes.assert_called_once()
        assert len(fn_fuentes.call_args.args) == 2 and not fn_fuentes.call_args.kwargs

    with patch("thesis.servicios.mcp_remoto.listar_extractos", return_value={"excerpts": []}) as fn_extractos:
        assert ejecutar_herramienta_mcp_remota(actor, "consultar_extractos", {"project_id": pid, "source_id": sid}) == {"excerpts": []}
        assert set(fn_extractos.call_args.kwargs) == {"page_no", "limit"}

    with patch("thesis.servicios.mcp_remoto.buscar_pasajes_fuente", return_value={"results": []}) as fn_pasajes:
        assert ejecutar_herramienta_mcp_remota(actor, "buscar_pasajes", {"project_id": pid, "query": "q", "source_id": sid}) == {"results": []}
        assert fn_pasajes.call_args.kwargs["limit"] == 5
        assert len(fn_pasajes.call_args.kwargs["source_ids"]) == 1

    with patch("thesis.servicios.mcp_remoto.listar_comentarios", return_value=[]) as fn_obs:
        assert ejecutar_herramienta_mcp_remota(actor, "consultar_observaciones", {"project_id": pid, "chapter_no": 1}) == []
        assert fn_obs.call_args.kwargs == {"snapshot_id": None}

    with patch("thesis.servicios.mcp_remoto.listar_manuscritos", return_value=[]) as fn_ms:
        assert ejecutar_herramienta_mcp_remota(actor, "listar_borradores", {"project_id": pid}) == []
        assert not fn_ms.call_args.kwargs

    with patch("thesis.servicios.mcp_remoto.localizar_cita", return_value={"matches": []}) as fn_loc:
        assert ejecutar_herramienta_mcp_remota(actor, "localizar_frase", {"project_id": pid, "source_id": sid, "quote": "hola"}) == {"matches": []}
        assert fn_loc.call_args.kwargs == {"limit": 5}

    with patch("thesis.servicios.mcp_remoto.listar_evidencia_vinculos", return_value=[]) as fn_ev:
        assert ejecutar_herramienta_mcp_remota(actor, "listar_vinculos_evidencia", {"project_id": pid}) == []
        assert fn_ev.call_args.kwargs == {"limit": 50}
