"""Ingesta versionada de datasets CSV/XLSX sin ejecutar código del archivo."""

import csv
import hashlib
import math
import re
import tempfile
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID, uuid4

from django.db import IntegrityError, transaction

from thesis.models import ResearchDataset, ResearchDatasetVersion
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.almacenamiento_archivos import (
    abrir_archivo,
    eliminar_archivo,
    guardar_archivo_desde_ruta,
    hash_archivo,
    validar_clave_storage,
)


MAX_DATASET_BYTES = 30 * 1024 * 1024
MAX_FILAS_CONJUNTO_DATOS = 100_000
MAX_COLUMNAS_CONJUNTO_DATOS = 256
MAX_XLSX_MEMBERS = 10_000
MAX_XLSX_EXPANDED_BYTES = 250 * 1024 * 1024
MAX_XLSX_COMPRESSION_RATIO = 10_000
_HEADER_INVALID = re.compile(r"[\x00-\x1f]")


def _datos_version_conjunto_datos(version: ResearchDatasetVersion) -> dict:
    return {
        "id": str(version.id), "dataset_id": str(version.dataset_id), "version_no": version.version_no,
        "original_filename": version.original_filename, "file_format": version.file_format,
        "sha256": version.sha256, "size_bytes": version.size_bytes,
        "row_count": version.row_count, "column_count": version.column_count,
        "columns": version.columns_json, "import_metadata": version.import_metadata_json,
        "created_by_id": version.created_by_id, "created_at": version.created_at.isoformat(),
    }


def _clasificar(value) -> str:
    if value is None or value == "":
        return "EMPTY"
    if isinstance(value, bool):
        return "BOOLEAN"
    if isinstance(value, (datetime, date)):
        return "DATETIME" if isinstance(value, datetime) else "DATE"
    if isinstance(value, int):
        return "INTEGER"
    if isinstance(value, (float, Decimal)):
        return "NUMBER" if math.isfinite(float(value)) else "TEXT"
    if isinstance(value, str):
        texto = value.strip()
        if not texto:
            return "EMPTY"
        if re.fullmatch(r"[+-]?\d+", texto):
            return "INTEGER"
        try:
            value = Decimal(texto)
            return "NUMBER" if value.is_finite() else "TEXT"
        except InvalidOperation:
            pass
        try:
            date.fromisoformat(texto)
            return "DATE"
        except ValueError:
            return "TEXT"
    return "TEXT"


def _finalizar_columnas(headers, type_sets, blank_counts) -> list[dict]:
    columnas = []
    for indice, encabezado in enumerate(headers):
        observed = sorted(type_sets[indice] - {"EMPTY"})
        columnas.append({
            "index": indice,
            "name": encabezado,
            "observed_type": observed[0] if len(observed) == 1 else ("MIXED" if observed else "UNKNOWN"),
            "nonempty_types": observed,
            "blank_cells": blank_counts[indice],
        })
    return columnas


def _validar_encabezados(raw_headers) -> list[str]:
    if not raw_headers:
        raise ErrorDominio("INVALID_DATASET", "El archivo no contiene encabezados")
    if len(raw_headers) > MAX_COLUMNAS_CONJUNTO_DATOS:
        raise ErrorDominio("INVALID_DATASET", f"El dataset supera el límite de {MAX_COLUMNAS_CONJUNTO_DATOS} columnas")
    encabezados = []
    for original in raw_headers:
        nombre = str(original).strip() if original is not None else ""
        if not nombre or len(nombre) > 200 or _HEADER_INVALID.search(nombre):
            raise ErrorDominio("INVALID_DATASET", "Cada columna requiere un encabezado legible de hasta 200 caracteres")
        encabezados.append(nombre)
    normalizado = [name.casefold() for name in encabezados]
    if len(normalizado) != len(set(normalizado)):
        raise ErrorDominio("INVALID_DATASET", "Los encabezados deben ser únicos, sin distinguir mayúsculas")
    return encabezados


def _inspeccionar_csv(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as flujo:
            lector = csv.reader(flujo, strict=True)
            encabezados = _validar_encabezados(next(lector, []))
            types = [set() for _ in encabezados]
            blanks = [0 for _ in encabezados]
            filas = 0
            for fila in lector:
                if len(fila) > len(encabezados):
                    raise ErrorDominio("INVALID_DATASET", "Una fila CSV tiene más valores que columnas")
                if not any(str(valor_dato).strip() for valor_dato in fila):
                    continue
                filas += 1
                if filas > MAX_FILAS_CONJUNTO_DATOS:
                    raise ErrorDominio("DATASET_TOO_LARGE", f"El dataset supera {MAX_FILAS_CONJUNTO_DATOS} filas")
                fila.extend([""] * (len(encabezados) - len(fila)))
                for indice, valor in enumerate(fila):
                    tipo = _clasificar(valor)
                    types[indice].add(tipo)
                    if tipo == "EMPTY":
                        blanks[indice] += 1
    except UnicodeDecodeError as exc:
        raise ErrorDominio("INVALID_DATASET", "El CSV debe estar codificado en UTF-8") from exc
    except csv.Error as exc:
        raise ErrorDominio("INVALID_DATASET", "El CSV no tiene una estructura válida") from exc
    if filas == 0:
        raise ErrorDominio("INVALID_DATASET", "El dataset debe contener al menos una fila de datos")
    return {
        "row_count": filas,
        "column_count": len(encabezados),
        "columns": _finalizar_columnas(encabezados, types, blanks),
        "metadata": {"parser": "python.csv", "parser_version": "stdlib", "header_row": 1,
                     "blank_rows_ignored": True, "formula_cells": 0},
    }


def _validar_paquete_xlsx(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as archivo_comprimido:
            members = archivo_comprimido.infolist()
            if len(members) > MAX_XLSX_MEMBERS:
                raise ErrorDominio("INVALID_DATASET", "El XLSX contiene demasiados componentes internos")
            expanded = sum(elemento_en_curso.file_size for elemento_en_curso in members)
            if expanded > MAX_XLSX_EXPANDED_BYTES:
                raise ErrorDominio("INVALID_DATASET", "El contenido expandido del XLSX supera el límite local")
            for elemento in members:
                if elemento.file_size and elemento.file_size / max(elemento.compress_size, 1) > MAX_XLSX_COMPRESSION_RATIO:
                    raise ErrorDominio("INVALID_DATASET", "El XLSX tiene una razón de compresión no admitida")
            nombres = {elemento_en_curso.filename for elemento_en_curso in members}
            if "[Content_Types].xml" not in nombres or "xl/workbook.xml" not in nombres:
                raise ErrorDominio("INVALID_DATASET", "El archivo no es un libro XLSX válido")
    except zipfile.BadZipFile as exc:
        raise ErrorDominio("INVALID_DATASET", "El archivo XLSX está dañado") from exc


def _inspeccionar_xlsx(path: Path, sheet_name: str | None) -> dict:
    _validar_paquete_xlsx(path)
    from openpyxl import load_workbook

    try:
        formulas_book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        valores_libro = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except Exception as exc:
        raise ErrorDominio("INVALID_DATASET", "No se pudo leer la estructura XLSX") from exc
    try:
        visible = [hoja.title for hoja in formulas_book.worksheets if hoja.sheet_state == "visible"]
        if not visible:
            raise ErrorDominio("INVALID_DATASET", "El libro no contiene hojas visibles")
        if sheet_name:
            if sheet_name not in visible:
                raise ErrorDominio("VALIDATION_ERROR", "La hoja solicitada no existe o no es visible")
            seleccionado = sheet_name
        elif len(visible) == 1:
            seleccionado = visible[0]
        else:
            raise ErrorDominio("VALIDATION_ERROR", "Indica sheet_name cuando el libro contiene varias hojas visibles")

        hoja_formulas = formulas_book[seleccionado]
        valores_hoja = valores_libro[seleccionado]
        if hoja_formulas.max_column and hoja_formulas.max_column > MAX_COLUMNAS_CONJUNTO_DATOS:
            raise ErrorDominio("DATASET_TOO_LARGE", f"La hoja supera el límite de {MAX_COLUMNAS_CONJUNTO_DATOS} columnas")
        if hoja_formulas.max_row and hoja_formulas.max_row > MAX_FILAS_CONJUNTO_DATOS + 1:
            raise ErrorDominio("DATASET_TOO_LARGE", f"La hoja supera el límite de {MAX_FILAS_CONJUNTO_DATOS} filas de datos")
        filas_iteradas = zip(hoja_formulas.iter_rows(), valores_hoja.iter_rows())
        first = next(filas_iteradas, None)
        if first is None:
            raise ErrorDominio("INVALID_DATASET", "La hoja seleccionada está vacía")
        celdas_encabezado_formula, celdas_encabezado_valor = first
        raw_headers = [celda.value for celda in celdas_encabezado_valor]
        last_nonempty = 0
        for indice, val in enumerate(raw_headers, start=1):
            if val not in (None, ""):
                last_nonempty = indice
        if not last_nonempty:
            raise ErrorDominio("INVALID_DATASET", "La primera fila de la hoja requiere encabezados")
        encabezados = _validar_encabezados(raw_headers[:last_nonempty])
        types = [set() for _ in encabezados]
        blanks = [0 for _ in encabezados]
        filas = 0
        cantidad_formulas = 0
        formula_without_cache = 0
        for fila_formula, fila_valores in filas_iteradas:
            fila_formula = fila_formula[:last_nonempty]
            fila_valores = fila_valores[:last_nonempty]
            if not any(celda.value not in (None, "") for celda in fila_valores) and not any(
                celda.data_type == "f" for celda in fila_formula
            ):
                continue
            filas += 1
            if filas > MAX_FILAS_CONJUNTO_DATOS:
                raise ErrorDominio("DATASET_TOO_LARGE", f"El dataset supera {MAX_FILAS_CONJUNTO_DATOS} filas")
            for indice, celda_formula in enumerate(fila_formula):
                celda_valor = fila_valores[indice]
                if celda_formula.data_type == "f":
                    cantidad_formulas += 1
                    if celda_valor.value is None:
                        formula_without_cache += 1
                tipo = _clasificar(celda_valor.value)
                types[indice].add(tipo)
                if tipo == "EMPTY":
                    blanks[indice] += 1
        if filas == 0:
            raise ErrorDominio("INVALID_DATASET", "La hoja debe contener al menos una fila de datos")
        return {
            "row_count": filas,
            "column_count": len(encabezados),
            "columns": _finalizar_columnas(encabezados, types, blanks),
            "metadata": {
                "parser": "openpyxl", "parser_version": __import__("openpyxl").__version__,
                "selected_sheet": seleccionado, "visible_sheets": visible, "header_row": 1,
                "formula_cells": cantidad_formulas, "formula_cells_without_cached_value": formula_without_cache,
                "formula_values_recalculated": False,
                "analysis_warning": "Los valores de fórmula son cachés del libro y pueden estar desactualizados."
                    if cantidad_formulas else "",
            },
        }
    finally:
        formulas_book.close()
        valores_libro.close()


def _inspeccionar(path: Path, extension: str, sheet_name: str | None) -> dict:
    if extension == ".csv":
        if sheet_name:
            raise ErrorDominio("VALIDATION_ERROR", "sheet_name solo corresponde a XLSX")
        return {**_inspeccionar_csv(path), "file_format": ResearchDatasetVersion.Format.CSV}
    if extension == ".xlsx":
        return {**_inspeccionar_xlsx(path, sheet_name), "file_format": ResearchDatasetVersion.Format.XLSX}
    raise ErrorDominio("UNSUPPORTED_FORMAT", "Los datasets admiten CSV UTF-8 y XLSX")


def _escribir_subir(uploaded_file, folder: Path) -> tuple[Path, str, int, str]:
    nombre_archivo = Path(getattr(uploaded_file, "name", "")).name
    extension = Path(nombre_archivo).suffix.lower()
    if extension not in {".csv", ".xlsx"}:
        raise ErrorDominio("UNSUPPORTED_FORMAT", "Los datasets admiten CSV UTF-8 y XLSX")
    folder.mkdir(parents=True, exist_ok=True)
    # openpyxl valida la extensión del path; conservar la extensión validada en el staging.
    temporary = folder / f"upload-{uuid4().hex}{extension}"
    resumen_hash = hashlib.sha256()
    tamano = 0
    try:
        with temporary.open("wb") as destino:
            for fragmento in uploaded_file.chunks():
                tamano += len(fragmento)
                if tamano > MAX_DATASET_BYTES:
                    raise ErrorDominio("DATASET_TOO_LARGE", "El archivo supera el límite local de 30 MiB")
                destino.write(fragmento)
                resumen_hash.update(fragmento)
        if tamano == 0:
            raise ErrorDominio("INVALID_DATASET", "El archivo está vacío")
        if extension == ".xlsx":
            with temporary.open("rb") as original:
                if original.read(2) != b"PK":
                    raise ErrorDominio("INVALID_DATASET", "El archivo XLSX no tiene cabecera ZIP")
        return temporary, resumen_hash.hexdigest(), tamano, extension
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _analizar_clave(value) -> UUID:
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc


def _presentar_conjunto_datos(dataset: ResearchDataset) -> dict:
    ultimo = dataset.versions.order_by("-version_no").first()
    return {
        "id": str(dataset.id), "project_id": str(dataset.project_id), "name": dataset.name,
        "description": dataset.description, "created_by_id": dataset.created_by_id,
        "created_at": dataset.created_at.isoformat(),
        "latest_version": _datos_version_conjunto_datos(ultimo) if ultimo else None,
    }


def _crear_version(
    dataset, actor, temp, digest, size, filename, extension, info, key, expected_version=None,
    storage_key_verificado=None,
):
    storage_key = None
    try:
        with transaction.atomic():
            locked = ResearchDataset.objects.select_for_update().get(pk=dataset.pk)
            existente = locked.versions.filter(idempotency_key=key).first()
            if existente:
                if existente.sha256 != digest:
                    raise ErrorDominio("VERSION_CONFLICT", "La clave idempotente ya se usó con otro archivo")
                return existente, False
            actual = locked.versions.order_by("-version_no").first()
            numero_actual = actual.version_no if actual else 0
            if expected_version is not None and expected_version != numero_actual:
                raise ErrorDominio("VERSION_CONFLICT", "El dataset cambió; vuelve a consultar su versión actual")
            next_no = numero_actual + 1
            clave_storage = f"datasets/{locked.project_id}/{locked.id}/v{next_no}-{digest[:12]}{extension}"
            storage_key = (
                validar_clave_storage(storage_key_verificado)
                if storage_key_verificado else guardar_archivo_desde_ruta(clave_storage, temp)
            )
            version_local = ResearchDatasetVersion.objects.create(
                dataset=locked, version_no=next_no, idempotency_key=key, original_filename=filename,
                file_format=info["file_format"], storage_key=storage_key, sha256=digest,
                size_bytes=size, row_count=info["row_count"], column_count=info["column_count"],
                columns_json=info["columns"], import_metadata_json=info["metadata"], created_by=actor,
            )
        return version_local, True
    except Exception:
        if storage_key:
            eliminar_archivo(storage_key)
        raise


def crear_conjunto_datos(
    actor, project_id, name: str, uploaded_file, idempotency_key, *, description="", sheet_name=None,
    storage_key_verificado=None,
):
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    name = str(name or "").strip()
    description = str(description or "").strip()
    if not name or len(name) > 160 or len(description) > 4000:
        raise ErrorDominio("VALIDATION_ERROR", "Nombre (1–160) y descripción (hasta 4000 caracteres) requeridos")
    clave = _analizar_clave(idempotency_key)
    carpeta = Path(tempfile.gettempdir()) / "tesismcp-datasets"
    temporal, resumen_hash, tamano, extension = _escribir_subir(uploaded_file, carpeta)
    try:
        info = _inspeccionar(temporal, extension, sheet_name)
        version_existente = ResearchDatasetVersion.objects.filter(dataset__project=proyecto, idempotency_key=clave).first()
        if version_existente:
            if version_existente.sha256 != resumen_hash:
                raise ErrorDominio("VERSION_CONFLICT", "La clave idempotente ya se usó con otro archivo")
            dataset = version_existente.dataset
            return {"dataset": _presentar_conjunto_datos(dataset), "version": _datos_version_conjunto_datos(version_existente),
                    "created": False, "idempotent": True}
        try:
            with transaction.atomic():
                dataset = ResearchDataset.objects.create(project=proyecto, name=name, description=description,
                                                         created_by=actor)
                version_local, creado = _crear_version(dataset, actor, temporal, resumen_hash, tamano,
                    Path(getattr(uploaded_file, "name", "dataset" )).name, extension, info, clave,
                    storage_key_verificado=storage_key_verificado)
        except IntegrityError as exc:
            raise ErrorDominio("VERSION_CONFLICT", "Ya existe un dataset con ese nombre en el proyecto") from exc
        return {"dataset": _presentar_conjunto_datos(dataset), "version": _datos_version_conjunto_datos(version_local),
                "created": creado, "idempotent": not creado}
    finally:
        temporal.unlink(missing_ok=True)


def agregar_version_conjunto_datos(actor, project_id, dataset_id, uploaded_file, idempotency_key, expected_version: int,
                        *, sheet_name=None, storage_key_verificado=None):
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    dataset = ResearchDataset.objects.filter(project=proyecto, pk=dataset_id).first()
    if dataset is None:
        raise ErrorDominio("NOT_FOUND", "Dataset no encontrado")
    if type(expected_version) is not int or expected_version < 1:
        raise ErrorDominio("VALIDATION_ERROR", "expected_version debe ser la versión actual positiva")
    clave = _analizar_clave(idempotency_key)
    carpeta = Path(tempfile.gettempdir()) / "tesismcp-datasets"
    temporal, resumen_hash, tamano, extension = _escribir_subir(uploaded_file, carpeta)
    try:
        info = _inspeccionar(temporal, extension, sheet_name)
        version_local, creado = _crear_version(dataset, actor, temporal, resumen_hash, tamano,
            Path(getattr(uploaded_file, "name", "dataset")).name, extension, info, clave, expected_version,
            storage_key_verificado=storage_key_verificado)
        dataset.refresh_from_db()
        return {"dataset": _presentar_conjunto_datos(dataset), "version": _datos_version_conjunto_datos(version_local),
                "created": creado, "idempotent": not creado}
    finally:
        temporal.unlink(missing_ok=True)


def listar_conjuntos_datos(actor, project_id):
    proyecto = requerir_proyecto(actor, project_id)
    datasets = ResearchDataset.objects.filter(project=proyecto).prefetch_related("versions").order_by("created_at", "id")
    return {"datasets": [_presentar_conjunto_datos(dataset) for dataset in datasets]}


def listar_conjunto_datos_versiones(actor, project_id, dataset_id):
    proyecto = requerir_proyecto(actor, project_id)
    dataset = ResearchDataset.objects.filter(project=proyecto, pk=dataset_id).first()
    if dataset is None:
        raise ErrorDominio("NOT_FOUND", "Dataset no encontrado")
    versions = dataset.versions.select_related("created_by").order_by("-version_no")
    return {"dataset": {"id": str(dataset.id), "name": dataset.name},
            "versions": [_datos_version_conjunto_datos(version) for version in versions]}


def obtener_version_conjunto_datos(actor, project_id, dataset_id, version_no: int):
    proyecto = requerir_proyecto(actor, project_id)
    version_local = ResearchDatasetVersion.objects.filter(
        dataset__project=proyecto, dataset_id=dataset_id, version_no=version_no,
    ).select_related("dataset").first()
    if version_local is None:
        raise ErrorDominio("NOT_FOUND", "Versión de dataset no encontrada")
    resultado = {"dataset": {"id": str(version_local.dataset_id), "name": version_local.dataset.name},
              "version": _datos_version_conjunto_datos(version_local)}
    return resultado


def obtener_conjunto_datos_archivo(actor, project_id, dataset_id, version_no: int):
    proyecto = requerir_proyecto(actor, project_id)
    version_local = ResearchDatasetVersion.objects.filter(
        dataset__project=proyecto,
        dataset_id=dataset_id,
        version_no=version_no,
    ).select_related("dataset").first()
    if version_local is None:
        raise ErrorDominio("NOT_FOUND", "Versión de dataset no encontrada")
    resumen_hash, tamano = hash_archivo(version_local.storage_key)
    if resumen_hash != version_local.sha256 or tamano != version_local.size_bytes:
        raise ErrorDominio("OUTPUT_INVALID", "El hash del archivo almacenado no coincide con su versión")
    return version_local, abrir_archivo(version_local.storage_key)
