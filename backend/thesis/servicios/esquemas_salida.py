"""Validación acotada de esquemas y outputs JSON de tareas personalizadas."""

import json
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError, ValidationError

from thesis.servicios.errores import ErrorDominio

MAX_BYTES_ESQUEMA_SALIDA = 64_000
MAX_PROFUNDIDAD_ESQUEMA_SALIDA = 24
MAX_BYTES_SALIDA = 500_000


def validar_salida_esquema_definition(schema: Any) -> dict[str, Any]:
    """Valida esquema JSON Schema local y acotado, sin referencias externas/recursivas."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ErrorDominio("VALIDATION_ERROR", "output_schema debe definir un objeto JSON Schema con type='object'")
    if not isinstance(schema.get("properties"), dict):
        raise ErrorDominio("VALIDATION_ERROR", "output_schema debe incluir un mapa 'properties'")
    if schema.get("additionalProperties") is not False:
        raise ErrorDominio("VALIDATION_ERROR", "output_schema debe declarar additionalProperties=false")
    try:
        encoded = json.dumps(schema, sort_keys=True, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "output_schema debe contener JSON válido") from exc
    if len(encoded) > MAX_BYTES_ESQUEMA_SALIDA:
        raise ErrorDominio("VALIDATION_ERROR", "output_schema excede el tamaño máximo permitido")

    def inspeccionar(node: Any, depth: int = 0) -> None:
        if depth > MAX_PROFUNDIDAD_ESQUEMA_SALIDA:
            raise ErrorDominio("VALIDATION_ERROR", "output_schema excede la profundidad máxima permitida")
        if isinstance(node, dict):
            if any(clave in node for clave in ("$ref", "$dynamicRef", "$recursiveRef")):
                raise ErrorDominio("VALIDATION_ERROR", "output_schema no permite referencias JSON Schema")
            for valor in node.values():
                inspeccionar(valor, depth + 1)
        elif isinstance(node, list):
            for valor in node:
                inspeccionar(valor, depth + 1)

    inspeccionar(schema)
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise ErrorDominio("VALIDATION_ERROR", "output_schema no es un JSON Schema Draft 2020-12 válido") from exc
    return schema


def validar_salida_datos(data: Any, schema: dict[str, Any]) -> dict[str, Any]:
    """Valida recursivamente un output custom y devuelve el objeto sin transformarlo."""
    schema = validar_salida_esquema_definition(schema)
    if not isinstance(data, dict):
        raise ErrorDominio("OUTPUT_INVALID", "La salida generada debe ser un objeto JSON")
    try:
        encoded = json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ErrorDominio("OUTPUT_INVALID", "La salida generada no es JSON serializable") from exc
    if len(encoded) > MAX_BYTES_SALIDA:
        raise ErrorDominio("OUTPUT_INVALID", "La salida generada supera el tamaño máximo permitido")

    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    error = next(iter(validator.iter_errors(data)), None)
    if error is not None:
        ubicacion = ".".join(str(parte) for parte in error.absolute_path)
        campo = f" en '{ubicacion}'" if ubicacion else ""
        raise ErrorDominio("OUTPUT_INVALID", f"La salida no cumple output_schema{campo}: {error.message[:300]}")
    return data
