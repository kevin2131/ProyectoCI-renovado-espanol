"""Registro explícito de runtimes soportados por el conector."""

from .antigravity_cli import AdaptadorCliAntigravity
from .codex_cli import AdaptadorCliCodex
from .opencode_cli import AdaptadorCliOpenCode

_ADAPTERS = {
    adapter.runtime_code: adapter
    for adapter in (AdaptadorCliAntigravity, AdaptadorCliCodex, AdaptadorCliOpenCode)
}


def obtener_adaptador_entorno(runtime_code: str):
    adapter_class = _ADAPTERS.get(runtime_code)
    if adapter_class is None:
        raise ValueError(f"Runtime BYOA no soportado: {runtime_code}")
    return adapter_class()
