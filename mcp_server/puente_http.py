"""Cliente HTTP ligero para que mcp_server consulte TesisMCP sin DATABASE_URL local."""

import os
from typing import Any

import requests
from mcp.server.mcpserver.exceptions import ToolError


def usar_modo_http() -> bool:
    if os.getenv("TESISMCP_MCP_HTTP", "").strip() == "1":
        return True
    base = os.getenv("TESISMCP_API_BASE_URL", "").strip()
    return base.startswith("https://") and not os.getenv("DATABASE_URL", "").strip()


def invocar_herramienta_http(tool: str, arguments: dict[str, Any]) -> Any:
    base_url = os.getenv("TESISMCP_API_BASE_URL", "").strip().rstrip("/")
    token = os.getenv("TESISMCP_MCP_TOKEN", "").strip()
    if not base_url or not token:
        raise ToolError("AUTH_REQUIRED: Configura TESISMCP_API_BASE_URL y TESISMCP_MCP_TOKEN")
    if not base_url.startswith("https://") and not base_url.startswith("http://127.0.0.1") and not base_url.startswith("http://localhost"):
        raise ToolError("CONFIG_ERROR: TESISMCP_API_BASE_URL requiere HTTPS fuera de localhost")
    try:
        resp = requests.post(
            f"{base_url}/api/v1/integrations/agents/mcp/call",
            headers={"Authorization": f"Bearer {token}"},
            json={"tool": tool, "arguments": arguments},
            timeout=25,
        )
    except requests.RequestException as exc:
        raise ToolError(f"PROVIDER_UNAVAILABLE: No se pudo consultar TesisMCP ({exc})") from exc

    if resp.status_code == 401:
        raise ToolError("AUTH_REQUIRED: Token MCP inválido, vencido o revocado")
    if not resp.ok:
        try:
            detalle = resp.json().get("detail", f"HTTP {resp.status_code}")
        except ValueError:
            detalle = f"HTTP {resp.status_code}"
        raise ToolError(str(detalle))
    return resp.json().get("result")
