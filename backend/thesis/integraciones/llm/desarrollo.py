"""Adaptador de proveedor de desarrollo y pruebas locales."""

import json
from typing import Any, Callable

from .base import (
    ErrorLLM,
    MensajeLLM,
    ErrorSalidaLLMInvalida,
    AdaptadorProveedorLLM,
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorTiempoAgotadoProveedorLLM,
    ErrorProveedorLLMNoDisponible,
    ResultadoLLM,
    ResultadoTextoLLM,
)


_TEXTO_DESARROLLO_POR_DEFECTO = (
    "En el ámbito de la investigación académica aplicada, la integración de arquitecturas desacopladas "
    "mediante protocolos estandarizados permite separar la capacidad generativa probabilística de las reglas "
    "deterministas de validación metodológica. Diversos estudios recientes destacan que cuando los sistemas "
    "de apoyo a la redacción operan sin trazabilidad hacia fuentes verificadas ni contratos formales, el riesgo "
    "de inconsistencia estructural y alucinación bibliográfica se incrementa de manera significativa, dificultando "
    "la labor de revisión crítica por parte de los asesores universitarios.\n\n"
    "Desde una perspectiva operativa en la educación superior, la ausencia de criterios homogéneos de seguimiento "
    "por etapas genera cuellos de botella reiterados entre la formulación del proyecto y su aprobación final. "
    "Sin embargo, al incorporar una base documental indexada con recuperación semántica sobre páginas físicas "
    "reales y preservar la distinción explícita frente a vacíos empíricos mediante el marcador "
    "[COMPLETAR CON DATO EMPÍRICO LOCAL], se evita fabricar porcentajes o tamaños muestrales no contrastados.\n\n"
    "Por consiguiente, la articulación entre evidencia documental primaria, contratos estructurales verificables "
    "y revisión docente con anclaje exacto consolida una propuesta metodológica rigurosa y auditable, acorde con "
    "las exigencias de calidad académica institucional y las buenas prácticas de ingeniería de software."
)


class AdaptadorProveedorSimuladoDesarrollo(AdaptadorProveedorLLM):
    """Adaptador de desarrollo que simula respuestas estructuradas, texto libre o errores."""

    def __init__(
        self,
        default_response: dict[str, Any] | None = None,
        simulate_error: str | None = None,
        custom_responder: Callable[[list[MensajeLLM], dict[str, Any]], dict[str, Any]] | None = None,
        text_responder: Callable[[list[MensajeLLM]], str] | None = None,
        provider_name: str = "DEVELOPMENT_MOCK",
        model_name: str = "mock-thesis-v1",
    ):
        self.default_response = default_response or {}
        self.simulate_error = simulate_error
        self.custom_responder = custom_responder
        self.text_responder = text_responder
        self.provider_name = provider_name
        self.model_name = model_name

    def _lanzar_si_simula_error(self) -> None:
        if self.simulate_error == "timeout":
            raise ErrorTiempoAgotadoProveedorLLM("El proveedor no respondió en el tiempo límite asignado")
        if self.simulate_error == "rate_limit":
            raise ErrorLimiteSolicitudesProveedorLLM("Límite de tasa de solicitudes excedido en el proveedor")
        if self.simulate_error == "unavailable":
            raise ErrorProveedorLLMNoDisponible("El servicio de inferencia no se encuentra disponible")
        if self.simulate_error == "invalid_json":
            raise ErrorSalidaLLMInvalida("La salida del proveedor no tiene formato JSON válido")

    def generar_estructurado(
        self,
        messages: list[MensajeLLM],
        output_schema: dict[str, Any],
        model_config: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> ResultadoLLM:
        self._lanzar_si_simula_error()

        if self.custom_responder is not None:
            datos = self.custom_responder(messages, output_schema)
        elif self.default_response:
            datos = self.default_response
        else:
            datos = {}

        texto_original = json.dumps(datos, ensure_ascii=False)
        return ResultadoLLM(
            content_json=datos,
            raw_text=texto_original,
            provider=self.provider_name,
            model=self.model_name,
            usage={},
        )

    def generar_texto(
        self,
        messages: list[MensajeLLM],
        model_config: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> ResultadoTextoLLM:
        self._lanzar_si_simula_error()
        texto = self.text_responder(messages) if self.text_responder is not None else _TEXTO_DESARROLLO_POR_DEFECTO
        if not texto or not str(texto).strip():
            raise ErrorSalidaLLMInvalida("La respuesta simulada de texto está vacía")
        return ResultadoTextoLLM(
            text=str(texto).strip(),
            provider=self.provider_name,
            model=self.model_name,
            usage={"prompt_tokens": 120, "completion_tokens": 350, "total_tokens": 470},
        )
