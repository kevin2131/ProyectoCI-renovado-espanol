"""Prompts MCP; las plantillas se pueden leer sin importar el runtime MCP."""


def __getattr__(nombre):
    if nombre == "registrar_prompts_proyecto":
        from mcp_server.prompts.catalogo import registrar_prompts_proyecto
        return registrar_prompts_proyecto
    raise AttributeError(f"module {__name__!r} has no attribute {nombre!r}")

__all__ = ["registrar_prompts_proyecto"]
