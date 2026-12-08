"""Materializadores organizados por dominio; importa handlers para registrarlos."""

from .registro import MANEJADORES_PASO, ContextoEjecucionPaso, ejecutar_materializador_paso, registrar_paso_manejador
from . import consistencia, literatura, instrumentos

__all__ = ["MANEJADORES_PASO", "ContextoEjecucionPaso", "ejecutar_materializador_paso", "registrar_paso_manejador"]
