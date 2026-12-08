"""Paquete MCP; importar plantillas no debe iniciar el servidor."""


def __getattr__(nombre):
    if nombre == "app":
        from mcp_server.server import app
        return app
    raise AttributeError(f"module {__name__!r} has no attribute {nombre!r}")

__all__ = ["app"]
