"""Tablas descriptivas reproducibles desde versiones inmutables de datasets."""

import csv
import hashlib
import json
import math
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import cmp_to_key
from pathlib import Path
from uuid import UUID

from django.db import IntegrityError, transaction

from thesis.models import (
    ResearchDatasetVersion, ResearchTableRecipe, ResearchTableRecipeVersion,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.almacenamiento_archivos import ErrorIntegridadArchivo, materializar_archivo


VERSION_MOTOR_TABLAS = "b8.2.1"
MAX_FILAS_RESULTADO = 10_000
MAX_BYTES_RESULTADO = 4 * 1024 * 1024
_FILTER_OPERATORS = {"EQ", "NE", "GT", "GTE", "LT", "LTE", "CONTAINS", "IS_EMPTY", "NOT_EMPTY"}
_SORT_DIRECTIONS = {"ASC", "DESC"}


def _canonico_json(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _valor_json(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        return format(value, "f")
    return str(value)


def _leer_fuente_filas(path: Path, version: ResearchDatasetVersion) -> tuple[list[str], list[dict]]:
    encabezados = [columna["name"] for columna in version.columns_json]
    filas = []
    try:
        if version.file_format == ResearchDatasetVersion.Format.CSV:
            with path.open("r", encoding="utf-8-sig", newline="") as flujo:
                lector = csv.reader(flujo, strict=True)
                encabezados_actuales = [str(valor).strip() for valor in next(lector, [])]
                if encabezados_actuales != encabezados:
                    raise ErrorDominio("OUTPUT_INVALID", "Los encabezados físicos no coinciden con el esquema registrado")
                for fila in lector:
                    if not any(str(valor).strip() for valor in fila):
                        continue
                    if len(fila) > len(encabezados):
                        raise ErrorDominio("OUTPUT_INVALID", "Una fila CSV excede el número de columnas registrado")
                    fila.extend([""] * (len(encabezados) - len(fila)))
                    filas.append(dict(zip(encabezados, fila)))
        elif version.file_format == ResearchDatasetVersion.Format.XLSX:
            from openpyxl import load_workbook

            with zipfile.ZipFile(path) as archivo_comprimido:
                nombres = {elemento.filename for elemento in archivo_comprimido.infolist()}
                if "xl/workbook.xml" not in nombres:
                    raise ErrorDominio("OUTPUT_INVALID", "El archivo XLSX no conserva su estructura registrada")
            values_workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
            formulas_workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
            try:
                nombre_hoja = version.import_metadata_json.get("selected_sheet")
                if nombre_hoja not in values_workbook.sheetnames or nombre_hoja not in formulas_workbook.sheetnames:
                    raise ErrorDominio("OUTPUT_INVALID", "La hoja registrada ya no está disponible en el XLSX")
                hoja = values_workbook[nombre_hoja]
                hoja_formulas = formulas_workbook[nombre_hoja]
                fila_encabezado = next(hoja.iter_rows(values_only=True), None)
                encabezados_actuales = [str(valor).strip() if valor is not None else "" for valor in (fila_encabezado or ())]
                while encabezados_actuales and not encabezados_actuales[-1]:
                    encabezados_actuales.pop()
                if encabezados_actuales != encabezados:
                    raise ErrorDominio("OUTPUT_INVALID", "Los encabezados físicos no coinciden con el esquema registrado")
                filas_valores = hoja.iter_rows(min_row=2, max_col=len(encabezados), values_only=True)
                filas_formula = hoja_formulas.iter_rows(min_row=2, max_col=len(encabezados))
                for fila_valores, fila_formula in zip(filas_valores, filas_formula):
                    valores = list(fila_valores)
                    has_formula = any(celda.data_type == "f" for celda in fila_formula)
                    if not any(valor not in (None, "") for valor in valores) and not has_formula:
                        continue
                    valores.extend([None] * (len(encabezados) - len(valores)))
                    filas.append({nombre: _valor_json(valor) for nombre, valor in zip(encabezados, valores)})
            finally:
                values_workbook.close()
                formulas_workbook.close()
        else:
            raise ErrorDominio("INVALID_DATASET", "Formato de dataset no admitido para recetas")
    except (UnicodeDecodeError, csv.Error, zipfile.BadZipFile, OSError) as exc:
        raise ErrorDominio("OUTPUT_INVALID", "No se pudo reconstruir la tabla desde el archivo original") from exc
    if len(filas) != version.row_count:
        raise ErrorDominio("OUTPUT_INVALID", "El número de filas reconstruido no coincide con la versión importada")
    return encabezados, filas


def _validar_spec(spec, headers: list[str], type_by_column: dict[str, str]) -> dict:
    if not isinstance(spec, dict) or set(spec) - {"columns", "filters", "sort", "limit"}:
        raise ErrorDominio("VALIDATION_ERROR", "La receta solo admite columns, filters, sort y limit")
    columnas = spec.get("columns")
    if not isinstance(columnas, list) or not columnas or len(columnas) > len(headers):
        raise ErrorDominio("VALIDATION_ERROR", "columns debe ser una lista no vacía de columnas de origen")
    if any(not isinstance(nombre, str) or nombre not in headers for nombre in columnas) or len(set(columnas)) != len(columnas):
        raise ErrorDominio("VALIDATION_ERROR", "columns contiene nombres inválidos o repetidos")
    limit = spec.get("limit")
    if type(limit) is not int or not 1 <= limit <= MAX_FILAS_RESULTADO:
        raise ErrorDominio("VALIDATION_ERROR", f"limit es obligatorio y debe estar entre 1 y {MAX_FILAS_RESULTADO}")
    filtros = spec.get("filters", [])
    if not isinstance(filtros, list) or len(filtros) > 64:
        raise ErrorDominio("VALIDATION_ERROR", "filters debe contener como máximo 64 reglas")
    clean_filters = []
    for elemento in filtros:
        if not isinstance(elemento, dict):
            raise ErrorDominio("VALIDATION_ERROR", "Cada filtro debe ser un objeto")
        operator = elemento.get("operator")
        if not isinstance(operator, str):
            raise ErrorDominio("VALIDATION_ERROR", "El operador de filtro debe ser texto")
        permitido = {"column", "operator"} if operator in {"IS_EMPTY", "NOT_EMPTY"} else {"column", "operator", "value"}
        if set(elemento) != permitido or elemento.get("column") not in headers or operator not in _FILTER_OPERATORS:
            raise ErrorDominio("VALIDATION_ERROR", "Filtro inválido: revisa columna, operador y valor requeridos")
        if operator == "CONTAINS" and not isinstance(elemento.get("value"), str):
            raise ErrorDominio("VALIDATION_ERROR", "CONTAINS requiere un valor de texto")
        if operator in {"GT", "GTE", "LT", "LTE"} and type_by_column[elemento["column"]] not in {
            "INTEGER", "NUMBER", "DATE", "DATETIME",
        }:
            raise ErrorDominio("VALIDATION_ERROR", f"{operator} solo está disponible para columnas numéricas o de fecha")
        if operator in {"GT", "GTE", "LT", "LTE"}:
            tipo, valor = type_by_column[elemento["column"]], elemento.get("value")
            if tipo in {"INTEGER", "NUMBER"} and _decimal(valor) is None:
                raise ErrorDominio("VALIDATION_ERROR", "La comparación numérica requiere un número finito")
            if tipo == "DATE":
                try:
                    date.fromisoformat(valor) if isinstance(valor, str) else None
                except ValueError as exc:
                    raise ErrorDominio("VALIDATION_ERROR", "El filtro DATE requiere una fecha ISO-8601") from exc
                if not isinstance(valor, str):
                    raise ErrorDominio("VALIDATION_ERROR", "El filtro DATE requiere una fecha ISO-8601")
            if tipo == "DATETIME":
                try:
                    datetime.fromisoformat(valor) if isinstance(valor, str) else None
                except ValueError as exc:
                    raise ErrorDominio("VALIDATION_ERROR", "El filtro DATETIME requiere una fecha ISO-8601") from exc
                if not isinstance(valor, str):
                    raise ErrorDominio("VALIDATION_ERROR", "El filtro DATETIME requiere una fecha ISO-8601")
        if "value" in elemento and isinstance(elemento["value"], (dict, list)):
            raise ErrorDominio("VALIDATION_ERROR", "El valor del filtro debe ser escalar o null")
        if isinstance(elemento.get("value"), float) and not math.isfinite(elemento["value"]):
            raise ErrorDominio("VALIDATION_ERROR", "El valor numérico del filtro debe ser finito")
        clean_filters.append({clave: elemento[clave] for clave in sorted(elemento)})
    sort = spec.get("sort", [])
    if not isinstance(sort, list) or len(sort) > len(headers):
        raise ErrorDominio("VALIDATION_ERROR", "sort debe ser una lista acotada de columnas")
    clean_sort = []
    seen_sort = set()
    for elemento in sort:
        if not isinstance(elemento, dict) or set(elemento) != {"column", "direction"}:
            raise ErrorDominio("VALIDATION_ERROR", "Cada orden debe especificar column y direction")
        columna, direction = elemento["column"], elemento["direction"]
        if not isinstance(columna, str) or not isinstance(direction, str):
            raise ErrorDominio("VALIDATION_ERROR", "Columna y dirección de sort deben ser texto")
        if columna not in headers or direction not in _SORT_DIRECTIONS or columna in seen_sort:
            raise ErrorDominio("VALIDATION_ERROR", "Columna u orden de sort inválido o duplicado")
        seen_sort.add(columna)
        clean_sort.append({"column": columna, "direction": direction})
    return {"columns": columnas[:], "filters": clean_filters, "sort": clean_sort, "limit": limit}


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        resultado = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return resultado if resultado.is_finite() else None


def _coincide(row, rule, type_by_column):
    valor = row[rule["column"]]
    operator = rule["operator"]
    empty = valor is None or (isinstance(valor, str) and not valor.strip())
    if operator == "IS_EMPTY":
        return empty
    if operator == "NOT_EMPTY":
        return not empty
    esperado = rule["value"]
    if operator == "CONTAINS":
        return not empty and str(esperado).casefold() in str(valor).casefold()
    if operator in {"EQ", "NE"}:
        tipo = type_by_column[rule["column"]]
        if tipo in {"INTEGER", "NUMBER"}:
            izquierda, derecha = _decimal(valor), _decimal(esperado)
            equal = izquierda is not None and derecha is not None and izquierda == derecha
        else:
            equal = valor == esperado or (valor is not None and esperado is not None and str(valor) == str(esperado))
        return equal if operator == "EQ" else not equal
    if empty:
        return False
    tipo = type_by_column[rule["column"]]
    if tipo in {"INTEGER", "NUMBER"}:
        izquierda, derecha = _decimal(valor), _decimal(esperado)
        if izquierda is None or derecha is None:
            return False
    elif tipo in {"DATE", "DATETIME"}:
        izquierda, derecha = str(valor), str(esperado)
    else:
        raise ErrorDominio("VALIDATION_ERROR", f"{operator} solo está disponible para columnas numéricas o de fecha")
    return {"GT": izquierda > derecha, "GTE": izquierda >= derecha, "LT": izquierda < derecha, "LTE": izquierda <= derecha}[operator]


def _ordenar_filas(rows, sort, type_by_column):
    def comparar(left, right):
        for elemento in sort:
            a, b = left[elemento["column"]], right[elemento["column"]]
            a_empty = a is None or (isinstance(a, str) and not a.strip())
            b_empty = b is None or (isinstance(b, str) and not b.strip())
            if a_empty != b_empty:
                return 1 if a_empty else -1  # vacíos siempre al final
            if a_empty:
                continue
            if type_by_column[elemento["column"]] in {"INTEGER", "NUMBER"}:
                a, b = _decimal(a), _decimal(b)
                if a is None or b is None:
                    a, b = str(left[elemento["column"]]), str(right[elemento["column"]])
            else:
                a, b = str(a).casefold(), str(b).casefold()
            resultado = (a > b) - (a < b)
            if resultado:
                return -resultado if elemento["direction"] == "DESC" else resultado
        return 0

    return sorted(rows, key=cmp_to_key(comparar)) if sort else rows


def _crear_resultado(headers, source_rows, spec, version):
    type_by_column = {elemento["name"]: elemento["observed_type"] for elemento in version.columns_json}
    filas = [fila for fila in source_rows if all(_coincide(fila, rule, type_by_column) for rule in spec["filters"])]
    filas = _ordenar_filas(filas, spec["sort"], type_by_column)
    total_filas = len(filas)
    projected = [{columna: fila.get(columna) for columna in spec["columns"]} for fila in filas[:spec["limit"]]]
    resultado = {
        "columns": spec["columns"],
        "rows": projected,
        "row_count": len(projected),
        "matched_row_count": total_filas,
        "truncated": total_filas > len(projected),
        "input": {"dataset_version_id": str(version.id), "version_no": version.version_no,
                  "sha256": version.sha256},
        "engine_version": VERSION_MOTOR_TABLAS,
    }
    encoded = _canonico_json(resultado)
    if len(encoded) > MAX_BYTES_RESULTADO:
        raise ErrorDominio("OUTPUT_TOO_LARGE", "La tabla supera el máximo de 4 MiB; reduce columnas o limit")
    if not projected:
        raise ErrorDominio("EMPTY_RESULT", "La receta no produjo filas; ajusta los filtros")
    return resultado, _sha256(encoded)


def _datos_version(version):
    return {
        "id": str(version.id), "recipe_id": str(version.recipe_id), "version_no": version.version_no,
        "expected_input_sha256": version.expected_input_sha256, "spec": version.spec_json,
        "spec_sha256": version.spec_sha256, "result": version.result_json,
        "result_sha256": version.result_sha256, "engine_version": version.engine_version,
        "row_count": version.row_count, "column_count": version.column_count,
        "created_by_id": version.created_by_id, "created_at": version.created_at.isoformat(),
    }


def crear_tabla_receta(actor, project_id, dataset_id, dataset_version_no, name, spec,
                        idempotency_key, expected_version=None):
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    try:
        clave = UUID(str(idempotency_key))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
        raise ErrorDominio("VALIDATION_ERROR", "name debe contener entre 1 y 160 caracteres")
    version_entrada = ResearchDatasetVersion.objects.filter(
        dataset__project=proyecto, dataset_id=dataset_id, version_no=dataset_version_no,
    ).select_related("dataset").first()
    if version_entrada is None:
        raise ErrorDominio("NOT_FOUND", "Versión de dataset no encontrada")
    existing_identity = ResearchTableRecipe.objects.filter(dataset_version=version_entrada, name=name.strip()).first()
    if expected_version is not None and (type(expected_version) is not int or expected_version < 1):
        raise ErrorDominio("VALIDATION_ERROR", "expected_version debe ser un entero positivo")
    if existing_identity is None and expected_version is not None:
        raise ErrorDominio("VERSION_CONFLICT", "expected_version no aplica al crear una receta")
    if existing_identity is not None and expected_version is None:
        raise ErrorDominio("VALIDATION_ERROR", "expected_version es obligatorio al versionar una receta existente")
    try:
        with materializar_archivo(
            version_entrada.storage_key,
            sha256_esperado=version_entrada.sha256,
            tamano_esperado=version_entrada.size_bytes,
        ) as ruta_fuente:
            encabezados, filas_fuente = _leer_fuente_filas(ruta_fuente, version_entrada)
    except ErrorIntegridadArchivo as exc:
        raise ErrorDominio("OUTPUT_INVALID", "El hash del archivo almacenado no coincide con su versión") from exc
    type_by_column = {elemento["name"]: elemento["observed_type"] for elemento in version_entrada.columns_json}
    especificacion_limpia = _validar_spec(spec, encabezados, type_by_column)
    hash_especificacion = _sha256(_canonico_json(especificacion_limpia))
    resultado, hash_resultado = _crear_resultado(encabezados, filas_fuente, especificacion_limpia, version_entrada)
    try:
        with transaction.atomic():
            if existing_identity is None:
                recipe = ResearchTableRecipe.objects.create(
                    dataset_version=version_entrada, name=name.strip(), created_by=actor,
                )
            else:
                recipe = ResearchTableRecipe.objects.select_for_update().get(pk=existing_identity.pk)
            anterior = recipe.versions.filter(idempotency_key=clave).first()
            if anterior:
                if anterior.spec_sha256 != hash_especificacion or anterior.expected_input_sha256 != version_entrada.sha256:
                    raise ErrorDominio("VERSION_CONFLICT", "La clave idempotente ya se usó con otra receta")
                return {"recipe": _receta_datos(recipe), "version": _datos_version(anterior),
                        "created": False, "idempotent": True}
            ultimo = recipe.versions.order_by("-version_no").first()
            numero_actual = ultimo.version_no if ultimo else 0
            stale = numero_actual != expected_version if expected_version is not None else numero_actual != 0
            if stale:
                raise ErrorDominio("VERSION_CONFLICT", "La receta cambió; vuelve a consultar la versión actual")
            version_local = ResearchTableRecipeVersion.objects.create(
                recipe=recipe, version_no=numero_actual + 1, idempotency_key=clave,
                expected_input_sha256=version_entrada.sha256, spec_json=especificacion_limpia, spec_sha256=hash_especificacion,
                result_json=resultado, result_sha256=hash_resultado, engine_version=VERSION_MOTOR_TABLAS,
                row_count=resultado["row_count"], column_count=len(resultado["columns"]), created_by=actor,
            )
    except IntegrityError as exc:
        raise ErrorDominio("VERSION_CONFLICT", "La receta ya existe o tuvo un cambio concurrente") from exc
    return {"recipe": _receta_datos(recipe), "version": _datos_version(version_local),
            "created": True, "idempotent": False}


def _receta_datos(recipe):
    ultimo = recipe.versions.order_by("-version_no").first()
    return {"id": str(recipe.id), "dataset_version_id": str(recipe.dataset_version_id),
            "name": recipe.name, "latest_version": ultimo.version_no if ultimo else None,
            "created_by_id": recipe.created_by_id, "created_at": recipe.created_at.isoformat()}


def listar_recetas_tabla(actor, project_id, dataset_id, dataset_version_no):
    proyecto = requerir_proyecto(actor, project_id)
    version_entrada = ResearchDatasetVersion.objects.filter(
        dataset__project=proyecto, dataset_id=dataset_id, version_no=dataset_version_no,
    ).first()
    if version_entrada is None:
        raise ErrorDominio("NOT_FOUND", "Versión de dataset no encontrada")
    recipes = ResearchTableRecipe.objects.filter(dataset_version=version_entrada).prefetch_related("versions")
    return {"dataset_version_id": str(version_entrada.id), "recipes": [_receta_datos(elemento) for elemento in recipes]}


def listar_tabla_receta_versiones(actor, project_id, dataset_id, recipe_id):
    proyecto = requerir_proyecto(actor, project_id)
    recipe = ResearchTableRecipe.objects.filter(
        pk=recipe_id, dataset_version__dataset__project=proyecto, dataset_version__dataset_id=dataset_id,
    ).first()
    if recipe is None:
        raise ErrorDominio("NOT_FOUND", "Receta no encontrada")
    return {"recipe": _receta_datos(recipe),
            "versions": [_datos_version(elemento) for elemento in recipe.versions.order_by("-version_no")]}


def obtener_version_receta_tabla(actor, project_id, dataset_id, recipe_id, version_no):
    proyecto = requerir_proyecto(actor, project_id)
    version_local = ResearchTableRecipeVersion.objects.filter(
        recipe_id=recipe_id, recipe__dataset_version__dataset__project=proyecto,
        recipe__dataset_version__dataset_id=dataset_id, version_no=version_no,
    ).select_related("recipe").first()
    if version_local is None:
        raise ErrorDominio("NOT_FOUND", "Versión de receta no encontrada")
    datos = _datos_version(version_local)
    if _sha256(_canonico_json(datos["spec"])) != datos["spec_sha256"]:
        raise ErrorDominio("OUTPUT_INVALID", "El hash de la receta almacenada no coincide")
    if _sha256(_canonico_json(datos["result"])) != datos["result_sha256"]:
        raise ErrorDominio("OUTPUT_INVALID", "El hash de la tabla almacenada no coincide")
    return {"recipe": _receta_datos(version_local.recipe), "version": datos}
