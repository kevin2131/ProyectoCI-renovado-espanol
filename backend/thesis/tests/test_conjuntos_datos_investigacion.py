import hashlib
import json
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, connection, transaction
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext

from thesis.models import (ResearchDataset, ResearchDatasetVersion, ResearchTableRecipeVersion,
                           ResearchFigure, ResearchFigureVersion)
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.datos_investigacion import (
    agregar_version_conjunto_datos, crear_conjunto_datos, obtener_conjunto_datos_archivo, listar_conjunto_datos_versiones,
)
from thesis.servicios.tablas_investigacion import (
    crear_tabla_receta, listar_tabla_receta_versiones,
)
from thesis.servicios.figuras_investigacion import crear_figura, listar_figuras, obtener_figura_vista_previa
from thesis.servicios.artefactos_documentales import (
    validar_documento_artefactos, verificar_artefactos_instantanea,
)
from thesis.servicios.exportaciones import _resolver_revision_artefactos


@pytest.fixture
def context(db, tmp_path):
    owner = get_user_model().objects.create_user(
        email="dataset-owner@example.org", password="test-pass", display_name="Titular",
    )
    outsider = get_user_model().objects.create_user(
        email="dataset-outsider@example.org", password="test-pass", display_name="Externo",
    )
    return owner, outsider, crear_proyecto(owner, "Datos de prueba"), tmp_path


def csv_file(name="resultados.csv", body="grupo,valor\nA,2\nB,4\n"):
    return SimpleUploadedFile(name, body.encode("utf-8"), content_type="text/csv")


def xlsx_file(name="resultados.xlsx"):
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Mediciones"
    sheet.append(["grupo", "valor"])
    sheet.append(["A", 2])
    sheet.append(["B", 4])
    buffer = BytesIO()
    workbook.save(buffer)
    return SimpleUploadedFile(name, buffer.getvalue(),
                              content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def test_csv_upload_versions_original_hash_schema_and_download(context):
    owner, _, proyecto, media_root = context
    clave = uuid4()
    original = b"grupo,valor\nA,2\nB,4\n"
    with override_settings(
        MEDIA_ROOT=media_root / "media-must-not-be-used",
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
    ):
        first = crear_conjunto_datos(owner, proyecto.id, "Resultados", csv_file(), clave)
        second = agregar_version_conjunto_datos(owner, proyecto.id, first["dataset"]["id"],
                                     csv_file(body="grupo,valor\nA,3\nB,5\n"), uuid4(), 1)
        version_one, path_one = obtener_conjunto_datos_archivo(owner, proyecto.id, first["dataset"]["id"], 1)

    assert first["created"] is True
    assert first["version"]["sha256"] == hashlib.sha256(original).hexdigest()
    assert first["version"]["row_count"] == 2
    assert first["version"]["column_count"] == 2
    assert first["version"]["columns"][0]["observed_type"] == "TEXT"
    assert first["version"]["columns"][1]["observed_type"] == "INTEGER"
    assert second["version"]["version_no"] == 2
    bytes_descargados = path_one.read()
    path_one.close()
    assert version_one.sha256 == hashlib.sha256(bytes_descargados).hexdigest()
    assert bytes_descargados == original
    assert not (media_root / "media-must-not-be-used").exists()


def test_dataset_flow_uses_configured_storage_without_media_root(context):
    owner, _, proyecto, _ = context
    from pathlib import Path

    media_que_no_debe_usarse = Path("/tmp/tesismcp-media-must-not-be-used")
    with override_settings(
        MEDIA_ROOT=media_que_no_debe_usarse,
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
    ):
        creado = crear_conjunto_datos(owner, proyecto.id, "Fuera de media", csv_file(), uuid4())
        version, archivo = obtener_conjunto_datos_archivo(
            owner, proyecto.id, creado["dataset"]["id"], 1,
        )
        originales = archivo.read()
        archivo.close()
        receta = crear_tabla_receta(
            owner, proyecto.id, creado["dataset"]["id"], 1, "Tabla en storage",
            {"columns": ["grupo", "valor"], "limit": 10}, uuid4(),
        )

    assert version.storage_key.startswith(f"datasets/{proyecto.id}/")
    assert hashlib.sha256(originales).hexdigest() == version.sha256
    assert receta["version"]["result"]["rows"] == [
        {"grupo": "A", "valor": "2"},
        {"grupo": "B", "valor": "4"},
    ]
    assert not media_que_no_debe_usarse.exists()


def test_same_idempotency_key_and_content_returns_existing_version(context):
    owner, _, proyecto, media_root = context
    clave = uuid4()
    with override_settings(MEDIA_ROOT=media_root):
        first = crear_conjunto_datos(owner, proyecto.id, "Resultados", csv_file(), clave)
        retry = crear_conjunto_datos(owner, proyecto.id, "Nombre ignorado al reintentar", csv_file(), clave)
    assert retry["created"] is False
    assert retry["idempotent"] is True
    assert retry["dataset"]["id"] == first["dataset"]["id"]
    assert ResearchDataset.objects.count() == 1
    assert ResearchDatasetVersion.objects.count() == 1


def test_csv_invalid_headers_or_shape_are_rejected_without_persisting(context):
    owner, _, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root), pytest.raises(ErrorDominio) as duplicate:
        crear_conjunto_datos(owner, proyecto.id, "Duplicadas", csv_file(body="A,a\n1,2\n"), uuid4())
    assert duplicate.value.code == "INVALID_DATASET"
    with override_settings(MEDIA_ROOT=media_root), pytest.raises(ErrorDominio) as wrong_shape:
        crear_conjunto_datos(owner, proyecto.id, "Forma", csv_file(body="A,B\n1,2,3\n"), uuid4())
    assert wrong_shape.value.code == "INVALID_DATASET"
    assert ResearchDataset.objects.count() == 0


def test_xlsx_requires_sheet_for_multi_sheet_and_reports_formula_caveat(context):
    owner, _, proyecto, media_root = context
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Datos"
    sheet.append(["casos", "ratio"])
    sheet.append([10, "=5/10"])
    workbook.create_sheet("Notas")
    buffer = BytesIO()
    workbook.save(buffer)
    raw_file = SimpleUploadedFile("datos.xlsx", buffer.getvalue())

    with override_settings(MEDIA_ROOT=media_root), pytest.raises(ErrorDominio) as missing_sheet:
        crear_conjunto_datos(owner, proyecto.id, "Libro", raw_file, uuid4())
    assert missing_sheet.value.code == "VALIDATION_ERROR"
    with override_settings(MEDIA_ROOT=media_root):
        resultado = crear_conjunto_datos(owner, proyecto.id, "Libro", xlsx_file_with_formula(), uuid4(), sheet_name="Mediciones")
    metadatos = resultado["version"]["import_metadata"]
    assert metadatos["selected_sheet"] == "Mediciones"
    assert metadatos["formula_values_recalculated"] is False
    assert metadatos["formula_cells"] == 1
    assert metadatos["formula_cells_without_cached_value"] == 1
    with override_settings(MEDIA_ROOT=media_root):
        tabla = crear_tabla_receta(
            owner, proyecto.id, resultado["dataset"]["id"], 1, "Valores guardados",
            {"columns": ["casos", "ratio"], "limit": 10}, uuid4(),
        )
    assert tabla["version"]["result"]["rows"] == [{"casos": 10, "ratio": None}]


def xlsx_file_with_formula():
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Mediciones"
    sheet.append(["casos", "ratio"])
    sheet.append([10, "=5/10"])
    buffer = BytesIO()
    workbook.save(buffer)
    return SimpleUploadedFile("mediciones.xlsx", buffer.getvalue())


def test_dataset_write_permission_scope_and_stale_version(context):
    owner, outsider, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        creado = crear_conjunto_datos(owner, proyecto.id, "Datos", csv_file(), uuid4())
        with pytest.raises(ErrorDominio) as denied:
            crear_conjunto_datos(outsider, proyecto.id, "No autorizado", csv_file(), uuid4())
        assert denied.value.code == "NOT_FOUND"
        with pytest.raises(ErrorDominio) as stale:
            agregar_version_conjunto_datos(owner, proyecto.id, creado["dataset"]["id"], csv_file(), uuid4(), 2)
        assert stale.value.code == "VERSION_CONFLICT"


def test_dataset_api_upload_list_versions_and_download(context):
    owner, _, proyecto, media_root = context
    client = Client()
    client.force_login(owner)
    with override_settings(MEDIA_ROOT=media_root):
        respuesta = client.post(
            f"/api/v1/projects/{proyecto.id}/datasets",
            {"name": "Datos", "description": "Piloto", "idempotency_key": str(uuid4()), "file": csv_file()},
        )
        assert respuesta.status_code == 201, respuesta.content
        dataset_id = respuesta.json()["dataset"]["id"]
        listed = client.get(f"/api/v1/projects/{proyecto.id}/datasets")
        assert listed.status_code == 200
        assert listed.json()["datasets"][0]["id"] == dataset_id
        versions = client.get(f"/api/v1/projects/{proyecto.id}/datasets/{dataset_id}/versions")
        assert versions.json()["versions"][0]["version_no"] == 1
        downloaded = client.get(f"/api/v1/projects/{proyecto.id}/datasets/{dataset_id}/versions/1/download")
        assert downloaded.status_code == 200
        assert b"grupo,valor" in b"".join(downloaded.streaming_content)


@pytest.mark.django_db(transaction=True)
def test_dataset_versions_are_append_only(context):
    owner, _, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        creado = crear_conjunto_datos(owner, proyecto.id, "Inmutable", csv_file(), uuid4())
    version_id = creado["version"]["id"]
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ResearchDatasetVersion.objects.filter(pk=version_id).update(row_count=99)
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ResearchDatasetVersion.objects.filter(pk=version_id).delete()


def test_version_list_is_scoped_to_project(context):
    owner, outsider, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        creado = crear_conjunto_datos(owner, proyecto.id, "Datos privados", csv_file(), uuid4())
    with pytest.raises(ErrorDominio) as denied:
        listar_conjunto_datos_versiones(outsider, proyecto.id, creado["dataset"]["id"])
    assert denied.value.code == "NOT_FOUND"


def test_table_recipe_filters_sorts_projects_and_hashes_reproducible_output(context):
    owner, _, proyecto, media_root = context
    body = "grupo,valor,nota\nA,2,primero\nB,10,segundo\nC,4,tercero\n"
    with override_settings(MEDIA_ROOT=media_root):
        creado = crear_conjunto_datos(owner, proyecto.id, "Resultados", csv_file(body=body), uuid4())
        resultado = crear_tabla_receta(
            owner, proyecto.id, creado["dataset"]["id"], 1, "Valores válidos",
            {"columns": ["grupo", "valor"], "filters": [{"column": "valor", "operator": "GTE", "value": 4}],
             "sort": [{"column": "valor", "direction": "DESC"}], "limit": 5}, uuid4(),
        )
    tabla = resultado["version"]["result"]
    assert resultado["created"] is True
    assert tabla["rows"] == [{"grupo": "B", "valor": "10"}, {"grupo": "C", "valor": "4"}]
    assert tabla["matched_row_count"] == 2
    assert tabla["truncated"] is False
    assert resultado["version"]["result_sha256"] == hashlib.sha256(
        json.dumps(tabla, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def test_table_recipe_versions_are_immutable_and_idempotent(context):
    owner, _, proyecto, media_root = context
    clave = uuid4()
    spec = {"columns": ["grupo", "valor"], "limit": 10}
    with override_settings(MEDIA_ROOT=media_root):
        creado = crear_conjunto_datos(owner, proyecto.id, "Resultados", csv_file(), uuid4())
        first = crear_tabla_receta(owner, proyecto.id, creado["dataset"]["id"], 1,
                                    "Resumen", spec, clave)
        retry = crear_tabla_receta(owner, proyecto.id, creado["dataset"]["id"], 1,
                                    "Resumen", spec, clave, expected_version=1)
        second = crear_tabla_receta(owner, proyecto.id, creado["dataset"]["id"], 1,
                                     "Resumen", {"columns": ["valor"], "limit": 1}, uuid4(),
                                     expected_version=1)
        history = listar_tabla_receta_versiones(owner, proyecto.id, creado["dataset"]["id"],
                                             first["recipe"]["id"])
    assert retry["idempotent"] is True
    assert retry["version"]["id"] == first["version"]["id"]
    assert second["version"]["version_no"] == 2
    assert [item["version_no"] for item in history["versions"]] == [2, 1]
    assert history["versions"][1]["result"] == first["version"]["result"]


def test_table_recipe_rejects_free_code_unknown_fields_and_stale_expected_version(context):
    owner, _, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        creado = crear_conjunto_datos(owner, proyecto.id, "Resultados", csv_file(), uuid4())
        base = {"columns": ["valor"], "limit": 10}
        with pytest.raises(ErrorDominio) as unknown:
            crear_tabla_receta(owner, proyecto.id, creado["dataset"]["id"], 1, "Mala",
                                {**base, "python": "__import__('os').system('id')"}, uuid4())
        assert unknown.value.code == "VALIDATION_ERROR"
        with pytest.raises(ErrorDominio) as invalid_operator:
            crear_tabla_receta(owner, proyecto.id, creado["dataset"]["id"], 1, "Comparación textual",
                                {"columns": ["grupo"], "filters": [
                                    {"column": "grupo", "operator": "GT", "value": "A"}], "limit": 10}, uuid4())
        assert invalid_operator.value.code == "VALIDATION_ERROR"
        first = crear_tabla_receta(owner, proyecto.id, creado["dataset"]["id"], 1, "Control", base, uuid4())
        with pytest.raises(ErrorDominio) as stale:
            crear_tabla_receta(owner, proyecto.id, creado["dataset"]["id"], 1, "Control",
                                base, uuid4(), expected_version=2)
        assert stale.value.code == "VERSION_CONFLICT"
        with pytest.raises(ErrorDominio) as denied:
            crear_tabla_receta(get_user_model().objects.create_user(
                email="table-outsider@example.org", password="pw", display_name="Externo",
            ), proyecto.id, creado["dataset"]["id"], 1, "No", base, uuid4())
        assert denied.value.code == "NOT_FOUND"
        assert first["version"]["version_no"] == 1


def test_figure_rendering_versions_hashes_idempotency_and_truncation_confirmation(context):
    owner, outsider, proyecto, media_root = context
    with override_settings(
        MEDIA_ROOT=media_root / "media-must-not-be-used",
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
    ):
        dataset = crear_conjunto_datos(owner, proyecto.id, "Datos de figuras", csv_file(), uuid4())
        tabla = crear_tabla_receta(
            owner, proyecto.id, dataset["dataset"]["id"], 1, "Tabla truncada",
            {"columns": ["grupo", "valor"], "limit": 1}, uuid4(),
        )
        figure_input = {"chart_type": "BAR", "x_column": "grupo", "y_column": "valor",
                        "title": "Valores observados", "x_label": "Grupo", "y_label": "Valor",
                        "alt_text": "Gráfico de barras: A vale 2."}
        with pytest.raises(ErrorDominio) as consent:
            crear_figura(owner, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1,
                          "Figura 1", figure_input, uuid4())
        assert consent.value.code == "TRUNCATED_INPUT_CONFIRMATION_REQUIRED"
        clave = uuid4()
        first = crear_figura(owner, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1,
                              "Figura 1", figure_input, clave, accept_truncated_input=True)
        retry = crear_figura(owner, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1,
                              "Figura 1", figure_input, clave, expected_version=1, accept_truncated_input=True)
        preview = obtener_figura_vista_previa(owner, proyecto.id, dataset["dataset"]["id"],
                                     first["figure"]["id"], 1)
        datos = preview.read()
        preview.close()
        assert datos.startswith(b"\x89PNG\r\n\x1a\n")
        assert hashlib.sha256(datos).hexdigest() == first["version"]["output_sha256"]
        client = Client()
        client.force_login(owner)
        respuesta = client.get(
            f"/api/v1/projects/{proyecto.id}/datasets/{dataset['dataset']['id']}"
            f"/figures/{first['figure']['id']}/versions/1/preview.png",
        )
        assert respuesta.status_code == 200
        assert b"".join(respuesta.streaming_content) == datos
        assert respuesta["Content-Type"] == "image/png"
        assert not (media_root / "media-must-not-be-used").exists()
        assert first["version"]["accessibility"]["source_truncated"] is True
        assert retry["idempotent"] is True
        assert retry["version"]["id"] == first["version"]["id"]
        second = crear_figura(owner, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1,
                               "Figura 1", {**figure_input, "title": "Valores revisados"}, uuid4(),
                               expected_version=1, accept_truncated_input=True)
        assert second["version"]["version_no"] == 2
        assert ResearchFigureVersion.objects.count() == 2
        with pytest.raises(ErrorDominio) as denied:
            obtener_figura_vista_previa(outsider, proyecto.id, dataset["dataset"]["id"], first["figure"]["id"], 1)
        assert denied.value.code == "NOT_FOUND"


def test_figure_rejects_non_numeric_y_and_unknown_fields(context):
    owner, _, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        dataset = crear_conjunto_datos(owner, proyecto.id, "Datos", csv_file(), uuid4())
        tabla = crear_tabla_receta(owner, proyecto.id, dataset["dataset"]["id"], 1, "Tabla",
                                    {"columns": ["grupo", "valor"], "limit": 10}, uuid4())
        spec = {"chart_type": "BAR", "x_column": "grupo", "y_column": "grupo",
                "title": "Inválido", "x_label": "X", "y_label": "Y", "alt_text": "Texto alternativo",
                "python": "no ejecutar"}
        with pytest.raises(ErrorDominio) as invalid:
            crear_figura(owner, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1,
                          "Figura", spec, uuid4())
        assert invalid.value.code == "VALIDATION_ERROR"


def test_research_figure_api_create_list_metadata_and_preview(context):
    owner, _, proyecto, media_root = context
    client = Client()
    client.force_login(owner)
    with override_settings(MEDIA_ROOT=media_root):
        dataset = crear_conjunto_datos(owner, proyecto.id, "API datos", csv_file(), uuid4())
        tabla = crear_tabla_receta(owner, proyecto.id, dataset["dataset"]["id"], 1, "API tabla",
                                    {"columns": ["grupo", "valor"], "limit": 10}, uuid4())
        collection = (f"/api/v1/projects/{proyecto.id}/datasets/{dataset['dataset']['id']}"
                      f"/table-recipes/{tabla['recipe']['id']}/versions/1/figures")
        carga_util = {"name": "API figura", "spec": {
            "chart_type": "BAR", "x_column": "grupo", "y_column": "valor", "title": "API",
            "x_label": "Grupo", "y_label": "Valor", "alt_text": "Barras de API.",
        }, "idempotency_key": str(uuid4())}
        creado = client.post(collection, data=json.dumps(carga_util), content_type="application/json")
        assert creado.status_code == 201, creado.content
        figure_id = creado.json()["figure"]["id"]
        listed = client.get(collection)
        assert listed.status_code == 200
        assert listed.json()["figures"][0]["id"] == figure_id
        metadatos = client.get(
            f"/api/v1/projects/{proyecto.id}/datasets/{dataset['dataset']['id']}"
            f"/figures/{figure_id}/versions/1"
        )
        assert metadatos.status_code == 200
        assert metadatos.json()["version"]["mime_type"] == "image/png"
        preview = client.get(
            f"/api/v1/projects/{proyecto.id}/datasets/{dataset['dataset']['id']}"
            f"/figures/{figure_id}/versions/1/preview.png"
        )
        assert preview.status_code == 200
        assert preview["Content-Type"] == "image/png"
        assert b"".join(preview.streaming_content).startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.django_db(transaction=True)
def test_figure_versions_are_append_only(context):
    owner, _, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        dataset = crear_conjunto_datos(owner, proyecto.id, "Datos", csv_file(), uuid4())
        tabla = crear_tabla_receta(owner, proyecto.id, dataset["dataset"]["id"], 1, "Tabla",
                                    {"columns": ["grupo", "valor"], "limit": 10}, uuid4())
        resultado = crear_figura(owner, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1,
                               "Figura", {"chart_type": "BAR", "x_column": "grupo", "y_column": "valor",
                                          "title": "Título", "x_label": "Grupo", "y_label": "Valor",
                                          "alt_text": "Barras por grupo"}, uuid4())
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ResearchFigureVersion.objects.filter(pk=resultado["version"]["id"]).update(size_bytes=1)
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ResearchFigureVersion.objects.filter(pk=resultado["version"]["id"]).delete()


def test_table_recipe_api_and_integrity_check_on_read(context):
    owner, _, proyecto, media_root = context
    client = Client()
    client.force_login(owner)
    with override_settings(MEDIA_ROOT=media_root):
        uploaded = client.post(
            f"/api/v1/projects/{proyecto.id}/datasets",
            {"name": "Datos", "idempotency_key": str(uuid4()), "file": csv_file()},
        )
        dataset_id = uploaded.json()["dataset"]["id"]
        respuesta = client.post(
            f"/api/v1/projects/{proyecto.id}/datasets/{dataset_id}/versions/1/table-recipes",
            data=json.dumps({"name": "Tabla", "spec": {"columns": ["grupo"], "limit": 10},
                             "idempotency_key": str(uuid4())}),
            content_type="application/json",
        )
        assert respuesta.status_code == 201, respuesta.content
        recipe_id = respuesta.json()["recipe"]["id"]
        read = client.get(
            f"/api/v1/projects/{proyecto.id}/datasets/{dataset_id}/table-recipes/{recipe_id}/versions/1"
        )
        assert read.status_code == 200
        assert read.json()["version"]["result"]["row_count"] == 2
    assert read.json()["version"]["result"]["row_count"] == 2


@pytest.mark.django_db(transaction=True)
def test_table_recipe_versions_are_append_only(context):
    owner, _, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        dataset = crear_conjunto_datos(owner, proyecto.id, "Datos", csv_file(), uuid4())
        resultado = crear_tabla_receta(owner, proyecto.id, dataset["dataset"]["id"], 1,
                                     "Inmutable", {"columns": ["grupo"], "limit": 10}, uuid4())
    recipe_version = ResearchTableRecipeVersion.objects.get(pk=resultado["version"]["id"])
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ResearchTableRecipeVersion.objects.filter(pk=recipe_version.pk).update(row_count=99)
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ResearchTableRecipeVersion.objects.filter(pk=recipe_version.pk).delete()


@pytest.mark.django_db
def test_listar_figuras_usa_versiones_prefetched_sin_consulta_por_figura(context):
    owner, outsider, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        dataset = crear_conjunto_datos(owner, proyecto.id, "Tablas para figuras", csv_file(), uuid4())
        tabla = crear_tabla_receta(
            owner, proyecto.id, dataset["dataset"]["id"], 1, "Tabla base",
            {"columns": ["grupo", "valor"], "limit": 10}, uuid4(),
        )

    table_version = ResearchTableRecipeVersion.objects.get(pk=tabla["version"]["id"])
    esperado = {}
    for numero in range(5):
        figure = ResearchFigure.objects.create(
            table_version=table_version, name=f"Figura {numero}", created_by=owner,
        )
        cantidad_versiones = 1 + (numero % 2)
        for version_no in range(1, cantidad_versiones + 1):
            ResearchFigureVersion.objects.create(
                figure=figure, version_no=version_no, idempotency_key=uuid4(),
                source_result_sha256="a" * 64, spec_json={"version": version_no},
                spec_sha256="b" * 64, storage_key=f"figures/{figure.pk}/v{version_no}.png",
                output_sha256="c" * 64, size_bytes=1, width=1200, height=800,
                renderer_version="test", accessibility_json={"alt_text": f"Figura {numero}"},
                created_by=owner,
            )
        esperado[figure.name] = cantidad_versiones

    filtro = {
        "table_version__recipe_id": tabla["recipe"]["id"],
        "table_version__recipe__dataset_version__dataset__project": proyecto,
        "table_version__recipe__dataset_version__dataset_id": dataset["dataset"]["id"],
        "table_version__version_no": 1,
    }
    with CaptureQueriesContext(connection) as consultas_anteriores:
        for figure in ResearchFigure.objects.filter(**filtro).prefetch_related("versions"):
            figure.versions.order_by("-version_no").first()

    with CaptureQueriesContext(connection) as consultas_actuales:
        actual = listar_figuras(
            owner, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1,
        )

    assert len(consultas_anteriores) == 2 + len(esperado)
    assert len(consultas_actuales) == 3
    assert {item["name"]: item["latest_version"] for item in actual["figures"]} == esperado
    with pytest.raises(ErrorDominio) as denied:
        listar_figuras(outsider, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1)
    assert denied.value.code == "NOT_FOUND"


@pytest.mark.django_db
def test_exportacion_carga_versiones_de_artefactos_por_lote_y_conserva_integridad(context):
    owner, outsider, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        dataset = crear_conjunto_datos(owner, proyecto.id, "Datos exportables", csv_file(), uuid4())
        tabla = crear_tabla_receta(
            owner, proyecto.id, dataset["dataset"]["id"], 1, "Tabla exportable",
            {"columns": ["grupo", "valor"], "limit": 10}, uuid4(),
        )
        figura = crear_figura(
            owner, proyecto.id, dataset["dataset"]["id"], tabla["recipe"]["id"], 1,
            "Figura exportable", {
                "chart_type": "BAR", "x_column": "grupo", "y_column": "valor",
                "title": "Valores", "x_label": "Grupo", "y_label": "Valor",
                "alt_text": "Valores por grupo.",
            }, uuid4(),
        )

        bloques = []
        for indice in range(5):
            bloques.append({
                "type": "data_table", "id": str(uuid4()),
                "table_version_id": tabla["version"]["id"],
                "result_sha256": tabla["version"]["result_sha256"],
                "caption": f"Tabla {indice + 1}.",
            })
            bloques.append({
                "type": "figure", "id": str(uuid4()),
                "figure_version_id": figura["version"]["id"],
                "output_sha256": figura["version"]["output_sha256"],
                "caption": f"Figura {indice + 1}.",
            })
        tree = {"schema_version": 2, "blocks": bloques}

        with CaptureQueriesContext(connection) as consultas_validacion:
            manifiesto = validar_documento_artefactos(proyecto, tree)
        assert len(consultas_validacion) == 2
        assert [item["block_id"] for item in manifiesto] == [bloque["id"] for bloque in bloques]

        revision = SimpleNamespace(content_tree=tree)
        with CaptureQueriesContext(connection) as consultas_resolucion:
            resueltos = _resolver_revision_artefactos(proyecto, revision)
        assert len(consultas_resolucion) == 4
        assert list(resueltos) == [bloque["id"] for bloque in bloques]
        assert all("result" in resueltos[bloque["id"]] for bloque in bloques if bloque["type"] == "data_table")
        assert all("storage_key" in resueltos[bloque["id"]] for bloque in bloques if bloque["type"] == "figure")

        snapshot = SimpleNamespace(
            document_artifacts_manifest=manifiesto,
            document_revision=revision,
            chapter=SimpleNamespace(project_id=proyecto.id),
        )
        with CaptureQueriesContext(connection) as consultas_snapshot:
            verificados = verificar_artefactos_instantanea(snapshot)
        assert len(consultas_snapshot) == 2
        assert list(verificados) == [bloque["id"] for bloque in bloques]

        proyecto_ajeno = crear_proyecto(outsider, "Proyecto separado")
        with pytest.raises(ErrorDominio) as denied:
            validar_documento_artefactos(proyecto_ajeno, tree)
        assert denied.value.code == "ARTIFACT_NOT_FOUND"

        contenido_alterado = {**tree, "blocks": [dict(bloques[0], result_sha256="0" * 64)] + bloques[1:]}
        with pytest.raises(ErrorDominio) as mismatch:
            validar_documento_artefactos(proyecto, contenido_alterado)
        assert mismatch.value.code == "ARTIFACT_HASH_MISMATCH"


def test_figuras_nuevos_tipos_renderizan_png_y_validan_pie(tmp_path):
    from thesis.servicios.figuras_investigacion import _normalizar_spec, _representar_png

    rows = [
        {"grupo": "A", "valor": 12.5},
        {"grupo": "A", "valor": 15.0},
        {"grupo": "B", "valor": 22.0},
        {"grupo": "B", "valor": 19.5},
        {"grupo": "C", "valor": 31.0},
    ]
    raw_result = {
        "columns": ["grupo", "valor"],
        "rows": rows,
        "input": {"sha256": "abc"},
        "truncated": False,
    }
    import hashlib
    encoded = json.dumps(raw_result, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    version = SimpleNamespace(
        result_json=raw_result,
        result_sha256=hashlib.sha256(encoded).hexdigest(),
        expected_input_sha256="abc",
    )

    for chart_type in ("HORIZONTAL_BAR", "PIE", "HISTOGRAM", "BOXPLOT"):
        spec = {
            "chart_type": chart_type,
            "x_column": "grupo",
            "y_column": "valor",
            "title": f"Prueba {chart_type}",
            "x_label": "Grupo",
            "y_label": "Valor",
            "alt_text": f"Alt {chart_type}",
        }
        limpio, points, _ = _normalizar_spec(spec, version, accept_truncated_input=False)
        png = _representar_png(limpio, points, ["grupo", "valor"])
        assert png[:8] == b"\x89PNG\r\n\x1a\n"

    bad_pie_result = {**raw_result, "rows": [{"grupo": "A", "valor": -5.0}, {"grupo": "B", "valor": 10.0}]}
    bad_encoded = json.dumps(bad_pie_result, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    bad_version = SimpleNamespace(
        result_json=bad_pie_result,
        result_sha256=hashlib.sha256(bad_encoded).hexdigest(),
        expected_input_sha256="abc",
    )
    with pytest.raises(ErrorDominio) as exc_info:
        _normalizar_spec(
            {
                "chart_type": "PIE", "x_column": "grupo", "y_column": "valor",
                "title": "Pie negativo", "x_label": "Grupo", "y_label": "Valor", "alt_text": "Alt",
            },
            bad_version,
            accept_truncated_input=False,
        )
    assert exc_info.value.code == "VALIDATION_ERROR"
