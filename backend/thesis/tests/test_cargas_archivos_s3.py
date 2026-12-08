"""E2E sintético contra SeaweedFS local con API PUT firmada y bucket privado."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path
from threading import Event
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from uuid import uuid4

import boto3
from botocore import UNSIGNED
from botocore.client import Config
from botocore.exceptions import ClientError
import pytest
from django.contrib.auth import get_user_model
from django.db import connections
from django.core.files.storage import storages
from django.test import Client, override_settings
from django.utils import timezone

from thesis.models import (
    DocumentJob,
    DocumentoFuente,
    ExtractoFuente,
    ManuscriptDocument,
    ProjectParticipant,
    ResearchDatasetVersion,
    SesionCargaArchivo,
)
from thesis.servicios.almacenamiento_archivos import hash_archivo
from thesis.servicios.proyectos import crear_proyecto


pytestmark = pytest.mark.skipif(
    os.getenv("TESISMCP_S3_TEST") != "1",
    reason="requiere ejecutar scripts/probar_storage_s3_local.sh contra SeaweedFS local",
)


@pytest.fixture
def actores(db):
    usuario = get_user_model().objects.create_user(
        email=f"s3-owner-{uuid4()}@example.test", password="sintetica", display_name="Titular",
    )
    otro = get_user_model().objects.create_user(
        email=f"s3-otro-{uuid4()}@example.test", password="sintetica", display_name="Otra persona",
    )
    return usuario, otro, crear_proyecto(usuario, "Prueba S3 local"), crear_proyecto(otro, "Otro proyecto")


@pytest.fixture
def s3_storage():
    endpoint = os.environ["TESISMCP_S3_TEST_ENDPOINT"]
    parsed = urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        pytest.fail("Las pruebas S3 solo aceptan un endpoint HTTP loopback local")
    opciones = {
        "bucket_name": os.environ["TESISMCP_S3_TEST_BUCKET"],
        "endpoint_url": endpoint,
        "region_name": "us-east-1",
        "access_key": os.environ["TESISMCP_S3_TEST_ACCESS_KEY"],
        "secret_key": os.environ["TESISMCP_S3_TEST_SECRET_KEY"],
        "default_acl": None,
        "querystring_auth": True,
        "querystring_expire": 600,
        "custom_domain": None,
        "file_overwrite": False,
        "signature_version": "s3v4",
        "addressing_style": "path",
        "object_parameters": {"CacheControl": "private, no-store"},
    }
    config = {
        "default": {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": opciones},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        "migration": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": os.environ["TESISMCP_S3_TEST_LOCAL_STORAGE"]},
        },
    }
    configuracion = override_settings(STORAGES=config, MEDIA_ROOT=os.environ["TESISMCP_S3_TEST_MEDIA_ROOT"])
    configuracion.enable()
    try:
        storage = storages["default"]
        cliente = storage.connection.meta.client
        try:
            cliente.head_bucket(Bucket=storage.bucket_name)
        except ClientError as exc:
            codigo = str(exc.response.get("Error", {}).get("Code", ""))
            if codigo not in {"404", "NoSuchBucket", "NotFound"}:
                raise
            cliente.create_bucket(Bucket=storage.bucket_name)
        yield storage
    finally:
        configuracion.disable()


def _solicitud_api(client, method, path, body=None):
    return client.generic(
        method,
        path,
        data=json.dumps(body) if body is not None else "",
        content_type="application/json",
    )


def _iniciar_sesion(client, project_id, purpose, name, data, content_type, metadata):
    respuesta = _solicitud_api(client, "POST", f"/api/v1/projects/{project_id}/uploads", {
        "purpose": purpose,
        "filename": name,
        "size_bytes": len(data),
        "content_type": content_type,
        "metadata": metadata,
    })
    assert respuesta.status_code == 201, respuesta.content
    return respuesta.json()


def _iniciar(client, project_id, *, name="tabla.csv", data=b"grupo,valor\nA,1\n", dataset_name=None):
    metadata = {
        "name": dataset_name or f"Datos {uuid4()}",
        "description": "Archivo sintético; prueba local sin datos académicos reales.",
        "idempotency_key": str(uuid4()),
    }
    return _iniciar_sesion(
        client, project_id, "DATASET", name, data, "text/csv", metadata,
    ), metadata


def _put(carga, data, content_type="text/csv"):
    solicitud = Request(
        carga["upload_url"], data=data,
        headers={"Content-Type": content_type}, method="PUT",
    )
    with urlopen(solicitud, timeout=15) as respuesta:
        assert respuesta.status in {200, 201, 204}


def _confirmar(client, project_id, upload_id, data):
    return _solicitud_api(client, "POST", (
        f"/api/v1/projects/{project_id}/uploads/{upload_id}/confirm"
    ), {"sha256": hashlib.sha256(data).hexdigest()})


def _pdf_digital_sintetico():
    contenido = b"BT /F1 12 Tf 72 720 Td (ENSAYO TESISMCP PAGINA FISICA 1) Tj ET"
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(contenido)).encode() + b" >>\nstream\n" + contenido + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for numero, objeto in enumerate(objetos, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{numero} 0 obj\n".encode())
        pdf.extend(objeto)
        pdf.extend(b"\nendobj\n")
    inicio_xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objetos) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio_xref}\n%%EOF\n".encode())
    return bytes(pdf)


def test_direct_put_creates_dataset_only_after_hash_and_is_private(actores, s3_storage):
    owner, outsider, project, other_project = actores
    client = Client()
    client.force_login(owner)
    data = b"grupo,valor\nA,7\nB,9\n"
    carga, metadata = _iniciar(client, project.id, data=data)
    assert carga["method"] == "PUT"
    assert "Content-Type" in carga["headers"]

    unauthorized = Client()
    unauthorized.force_login(outsider)
    assert _confirmar(unauthorized, project.id, carga["upload_id"], data).status_code == 404
    assert _confirmar(client, other_project.id, carga["upload_id"], data).status_code == 404
    assert ResearchDatasetVersion.objects.count() == 0

    _put(carga, data)
    respuesta = _confirmar(client, project.id, carga["upload_id"], data)
    assert respuesta.status_code == 200, respuesta.content
    version = ResearchDatasetVersion.objects.get(dataset__name=metadata["name"])
    assert version.size_bytes == len(data)
    assert version.sha256 == hashlib.sha256(data).hexdigest()
    assert hash_archivo(version.storage_key, almacenamiento=s3_storage) == (version.sha256, len(data))

    repetida = _confirmar(client, project.id, carga["upload_id"], data)
    assert repetida.status_code == 200
    assert repetida.json() == respuesta.json()
    assert ResearchDatasetVersion.objects.count() == 1

    cliente_anonimo = boto3.client(
        "s3", endpoint_url=os.environ["TESISMCP_S3_TEST_ENDPOINT"],
        region_name="us-east-1", config=Config(signature_version=UNSIGNED, s3={"addressing_style": "path"}),
    )
    with pytest.raises(ClientError) as denegado:
        cliente_anonimo.get_object(Bucket=s3_storage.bucket_name, Key=version.storage_key)
    assert denegado.value.response["ResponseMetadata"]["HTTPStatusCode"] in {401, 403}
    assert not Path(os.environ["TESISMCP_S3_TEST_MEDIA_ROOT"]).exists()


@pytest.mark.django_db(transaction=True)
def test_parallel_confirmation_is_leased_and_idempotent(actores, s3_storage, monkeypatch):
    owner, _, project, _ = actores
    primer_cliente = Client()
    segundo_cliente = Client()
    primer_cliente.force_login(owner)
    segundo_cliente.force_login(owner)
    data = b"grupo,valor\nconcurrente,11\n"
    carga, metadata = _iniciar(primer_cliente, project.id, data=data)
    _put(carga, data)

    import thesis.servicios.cargas_archivos as servicio_cargas

    registro_iniciado = Event()
    permitir_activacion = Event()
    crear_registro = servicio_cargas._crear_registro

    def pausar_activacion(*args, **kwargs):
        registro_iniciado.set()
        assert permitir_activacion.wait(timeout=20)
        return crear_registro(*args, **kwargs)

    def confirmar_en_hilo():
        try:
            return _confirmar(primer_cliente, project.id, carga["upload_id"], data)
        finally:
            connections.close_all()

    monkeypatch.setattr(servicio_cargas, "_crear_registro", pausar_activacion)
    with ThreadPoolExecutor(max_workers=1) as ejecutor:
        primer_intento = ejecutor.submit(confirmar_en_hilo)
        assert registro_iniciado.wait(timeout=20)
        try:
            respuesta_concurrente = _confirmar(
                segundo_cliente, project.id, carga["upload_id"], data,
            )
            assert respuesta_concurrente.status_code == 409
            assert "UPLOAD_IN_PROGRESS" in respuesta_concurrente.json()["detail"]
        finally:
            permitir_activacion.set()
        respuesta_primera = primer_intento.result(timeout=30)

    assert respuesta_primera.status_code == 200, respuesta_primera.content
    respuesta_reintentada = _confirmar(primer_cliente, project.id, carga["upload_id"], data)
    assert respuesta_reintentada.status_code == 200
    assert respuesta_reintentada.json() == respuesta_primera.json()
    assert ResearchDatasetVersion.objects.filter(dataset__name=metadata["name"]).count() == 1


def test_source_manuscript_dataset_and_version_flow_use_verified_original_objects(actores, s3_storage):
    owner, _, project, _ = actores
    client = Client()
    client.force_login(owner)

    original_pdf = b"%PDF-1.4\n% archivo sintetico de prueba\n%%EOF\n"
    carga_fuente = _iniciar_sesion(
        client, project.id, "SOURCE", "fuente-sintetica.pdf", original_pdf, "application/pdf",
        {"label": "PDF de ensayo", "pdf_text_mode": "READING_ORDER", "pdf_layout_pages": ""},
    )
    _put(carga_fuente, original_pdf, "application/pdf")
    fuente_resultado = _confirmar(client, project.id, carga_fuente["upload_id"], original_pdf)
    assert fuente_resultado.status_code == 200, fuente_resultado.content
    fuente = DocumentoFuente.objects.get(pk=fuente_resultado.json()["source_id"])
    assert fuente.original_filename == "fuente-sintetica.pdf"
    assert fuente.sha256 == hashlib.sha256(original_pdf).hexdigest()
    assert hash_archivo(fuente.storage_key, almacenamiento=s3_storage) == (
        fuente.sha256, len(original_pdf),
    )

    from docx import Document

    buffer = BytesIO()
    documento = Document()
    documento.add_paragraph("Manuscrito sintético para prueba de almacenamiento.")
    documento.save(buffer)
    original_docx = buffer.getvalue()
    tipo_docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    carga_manuscrito = _iniciar_sesion(
        client, project.id, "MANUSCRIPT", "manuscrito-sintetico.docx", original_docx,
        tipo_docx, {"label": "Manuscrito de ensayo"},
    )
    _put(carga_manuscrito, original_docx, tipo_docx)
    manuscrito_resultado = _confirmar(
        client, project.id, carga_manuscrito["upload_id"], original_docx,
    )
    assert manuscrito_resultado.status_code == 200, manuscrito_resultado.content
    manuscrito = ManuscriptDocument.objects.get(pk=manuscrito_resultado.json()["manuscript_id"])
    assert manuscrito.processing_status == ManuscriptDocument.ProcessingStatus.QUEUED
    assert manuscrito.sha256 == hashlib.sha256(original_docx).hexdigest()
    assert hash_archivo(manuscrito.storage_key, almacenamiento=s3_storage) == (
        manuscrito.sha256, len(original_docx),
    )

    csv_v1 = b"grupo,valor\nA,2\n"
    carga_dataset, metadata = _iniciar(client, project.id, data=csv_v1)
    _put(carga_dataset, csv_v1)
    dataset_resultado = _confirmar(client, project.id, carga_dataset["upload_id"], csv_v1)
    assert dataset_resultado.status_code == 200, dataset_resultado.content
    dataset_id = dataset_resultado.json()["dataset"]["id"]

    csv_v2 = b"grupo,valor\nA,3\n"
    metadata_v2 = {
        "dataset_id": dataset_id,
        "expected_version": 1,
        "idempotency_key": str(uuid4()),
        "sheet_name": "",
    }
    carga_version = _iniciar_sesion(
        client, project.id, "DATASET_VERSION", "tabla-v2.csv", csv_v2,
        "text/csv", metadata_v2,
    )
    _put(carga_version, csv_v2)
    resultado_v2 = _confirmar(client, project.id, carga_version["upload_id"], csv_v2)
    assert resultado_v2.status_code == 200, resultado_v2.content
    version = ResearchDatasetVersion.objects.get(dataset_id=dataset_id, version_no=2)
    assert version.sha256 == hashlib.sha256(csv_v2).hexdigest()
    assert hash_archivo(version.storage_key, almacenamiento=s3_storage) == (version.sha256, len(csv_v2))
    assert ResearchDatasetVersion.objects.filter(dataset__name=metadata["name"]).count() == 2


def test_cloud_style_pdf_upload_extract_once_and_reopen_original_is_project_scoped(actores, s3_storage):
    owner, outsider, project, other_project = actores
    owner_client = Client()
    owner_client.force_login(owner)
    pdf_original = _pdf_digital_sintetico()
    upload = _iniciar_sesion(
        owner_client, project.id, "SOURCE", "ensayo-tesismcp.pdf", pdf_original,
        "application/pdf", {"label": "PDF digital sintético", "pdf_text_mode": "READING_ORDER", "pdf_layout_pages": ""},
    )
    _put(upload, pdf_original, "application/pdf")
    confirmacion = _confirmar(owner_client, project.id, upload["upload_id"], pdf_original)
    assert confirmacion.status_code == 200, confirmacion.content
    fuente = DocumentoFuente.objects.get(pk=confirmacion.json()["source_id"])
    trabajo = DocumentJob.objects.get(source=fuente, kind=DocumentJob.Kind.PDF_EXTRACT)
    hash_original = hashlib.sha256(pdf_original).hexdigest()
    assert fuente.sha256 == hash_original
    assert hash_archivo(fuente.storage_key, almacenamiento=s3_storage) == (hash_original, len(pdf_original))
    assert hash_archivo(fuente.storage_key) == (hash_original, len(pdf_original))
    assert fuente.verification_status == DocumentoFuente.Status.PENDING_EXTRACTION

    outsider_client = Client()
    outsider_client.force_login(outsider)
    assert outsider_client.get(
        f"/api/v1/projects/{project.id}/sources/{fuente.id}/file",
    ).status_code == 404
    assert outsider_client.post(
        f"/api/v1/projects/{project.id}/jobs/{trabajo.id}/run-pdf-extraction",
    ).status_code == 404
    assert owner_client.post(
        f"/api/v1/projects/{other_project.id}/jobs/{trabajo.id}/run-pdf-extraction",
    ).status_code == 404

    asesor = get_user_model().objects.create_user(
        email=f"s3-asesor-{uuid4()}@example.test", password="sintetica", display_name="Asesora",
    )
    ProjectParticipant.objects.create(project=project, user=asesor, role=ProjectParticipant.Role.ADVISOR)
    advisor_client = Client()
    advisor_client.force_login(asesor)
    asesor_pdf = advisor_client.get(
        f"/api/v1/projects/{project.id}/sources/{fuente.id}/file",
    )
    assert asesor_pdf.status_code == 200, asesor_pdf.content
    assert advisor_client.post(
        f"/api/v1/projects/{project.id}/jobs/{trabajo.id}/run-pdf-extraction",
    ).status_code == 404

    original_response = owner_client.get(f"/api/v1/projects/{project.id}/sources/{fuente.id}/file")
    assert original_response.status_code == 200
    assert original_response["Content-Type"] == "application/pdf"
    assert original_response["Cache-Control"] == "private, no-store"
    assert original_response["Content-Disposition"].startswith("inline;")
    bytes_reabiertos = b"".join(original_response.streaming_content)
    assert bytes_reabiertos == pdf_original
    assert hashlib.sha256(bytes_reabiertos).hexdigest() == fuente.sha256

    procesado = owner_client.post(
        f"/api/v1/projects/{project.id}/jobs/{trabajo.id}/run-pdf-extraction",
    )
    assert procesado.status_code == 200, procesado.content
    assert procesado.json()["status"] == DocumentJob.Status.SUCCEEDED
    fuente.refresh_from_db()
    trabajo.refresh_from_db()
    assert trabajo.status == DocumentJob.Status.SUCCEEDED
    assert fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED
    assert fuente.page_count == 1
    extracto = ExtractoFuente.objects.get(source=fuente, chunk_no=1)
    assert extracto.page_no == 1
    assert "ENSAYO TESISMCP PAGINA FISICA 1" in extracto.text
    assert hash_archivo(fuente.storage_key, almacenamiento=s3_storage) == (hash_original, len(pdf_original))
    assert fuente.extraction_details_json["original_preserved"] is True

    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(owner)
    token_csrf = csrf_client.get("/api/v1/auth/session/").json()["csrf_token"]
    ruta_ejecucion = f"/api/v1/projects/{project.id}/jobs/{trabajo.id}/run-pdf-extraction"
    assert csrf_client.post(ruta_ejecucion).status_code == 403
    repetido = csrf_client.post(ruta_ejecucion, HTTP_X_CSRFTOKEN=token_csrf)
    assert repetido.status_code == 200
    assert repetido.json()["status"] == DocumentJob.Status.SUCCEEDED

    unsigned = boto3.client(
        "s3", endpoint_url=os.environ["TESISMCP_S3_TEST_ENDPOINT"],
        region_name="us-east-1", config=Config(signature_version=UNSIGNED, s3={"addressing_style": "path"}),
    )
    with pytest.raises(ClientError) as denegado:
        unsigned.get_object(Bucket=s3_storage.bucket_name, Key=fuente.storage_key)
    assert denegado.value.response["ResponseMetadata"]["HTTPStatusCode"] in {401, 403}


def test_bajo_demanda_no_acepta_otros_tipos_de_trabajo(actores, s3_storage):
    owner, _, project, _ = actores
    client = Client()
    client.force_login(owner)
    fuente = DocumentoFuente.objects.create(
        project=project,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Fuente sintética para rechazar tipo de trabajo",
        authors_json=[],
        storage_key="",
        sha256="",
        mime_type="application/pdf",
        verification_status=DocumentoFuente.Status.PENDING_EXTRACTION,
    )
    job = DocumentJob.objects.create(
        project=project, source=fuente, requested_by=owner, kind=DocumentJob.Kind.INDEX,
    )
    response = client.post(f"/api/v1/projects/{project.id}/jobs/{job.id}/run-pdf-extraction")
    assert response.status_code == 400
    assert "solo admite extracción PDF" in response.json()["detail"]
    job.refresh_from_db()
    assert job.status == DocumentJob.Status.QUEUED


def test_incomplete_put_size_hash_and_signed_url_retry_leave_no_record_until_valid(actores, s3_storage):
    owner, _, project, _ = actores
    client = Client()
    client.force_login(owner)
    data = b"grupo,valor\nA,1\nB,2\n"
    carga, metadata = _iniciar(client, project.id, data=data)

    incompleta = _confirmar(client, project.id, carga["upload_id"], data)
    assert incompleta.status_code == 409
    assert "UPLOAD_INCOMPLETE" in incompleta.json()["detail"]
    assert not ResearchDatasetVersion.objects.filter(dataset__name=metadata["name"]).exists()

    with pytest.raises(HTTPError) as tamaño_no_firmado:
        _put(carga, data[:-1])
    assert tamaño_no_firmado.value.code in {400, 403}

    sesion = SesionCargaArchivo.objects.get(pk=carga["upload_id"])
    # Simula un objeto alterado por una credencial de servicio comprometida;
    # la confirmación vuelve a verificar el tamaño al margen de la firma PUT.
    s3_storage.connection.meta.client.put_object(
        Bucket=s3_storage.bucket_name, Key=sesion.staging_storage_key,
        Body=data[:-1], ContentType="text/csv",
    )
    tamano_erroneo = _confirmar(client, project.id, carga["upload_id"], data)
    assert tamano_erroneo.status_code == 409
    assert "UPLOAD_SIZE_MISMATCH" in tamano_erroneo.json()["detail"]
    assert not ResearchDatasetVersion.objects.filter(dataset__name=metadata["name"]).exists()

    refrescada = _solicitud_api(
        client, "POST", f"/api/v1/projects/{project.id}/uploads/{carga['upload_id']}/refresh",
    )
    assert refrescada.status_code == 200
    _put(refrescada.json(), data)
    hash_erroneo = _solicitud_api(
        client, "POST", f"/api/v1/projects/{project.id}/uploads/{carga['upload_id']}/confirm",
        {"sha256": "0" * 64},
    )
    assert hash_erroneo.status_code == 409
    assert "UPLOAD_HASH_MISMATCH" in hash_erroneo.json()["detail"]
    assert not ResearchDatasetVersion.objects.filter(dataset__name=metadata["name"]).exists()

    _put(refrescada.json(), data)
    aceptada = _confirmar(client, project.id, carga["upload_id"], data)
    assert aceptada.status_code == 200, aceptada.content
    assert ResearchDatasetVersion.objects.filter(dataset__name=metadata["name"]).count() == 1


def test_same_filename_gets_distinct_keys_and_orphan_cleanup_is_safe(actores, s3_storage):
    owner, _, project, _ = actores
    client = Client()
    client.force_login(owner)
    primera, metadata_uno = _iniciar(client, project.id, name="mismo.csv", data=b"a,b\n1,2\n")
    segunda, metadata_dos = _iniciar(client, project.id, name="mismo.csv", data=b"a,b\n3,4\n")
    assert primera["upload_url"] != segunda["upload_url"]
    sesion_uno = SesionCargaArchivo.objects.get(pk=primera["upload_id"])
    sesion_dos = SesionCargaArchivo.objects.get(pk=segunda["upload_id"])
    assert sesion_uno.staging_storage_key != sesion_dos.staging_storage_key
    assert sesion_uno.final_storage_key != sesion_dos.final_storage_key

    _put(primera, b"a,b\n1,2\n")
    _put(segunda, b"a,b\n3,4\n")
    assert _confirmar(client, project.id, primera["upload_id"], b"a,b\n1,2\n").status_code == 200
    assert _confirmar(client, project.id, segunda["upload_id"], b"a,b\n3,4\n").status_code == 200
    assert ResearchDatasetVersion.objects.filter(dataset__name__in=[metadata_uno["name"], metadata_dos["name"]]).count() == 2

    huérfana, _ = _iniciar(client, project.id, data=b"a,b\n5,6\n")
    sesión = SesionCargaArchivo.objects.get(pk=huérfana["upload_id"])
    _put(huérfana, b"a,b\n5,6\n")
    sesión.expires_at = timezone.now() - timezone.timedelta(seconds=1)
    sesión.upload_url_expires_at = timezone.now() + timezone.timedelta(hours=1)
    sesión.save(update_fields=["expires_at", "upload_url_expires_at"])
    assert s3_storage.exists(sesión.staging_storage_key)
    from thesis.servicios.cargas_archivos import limpiar_sesiones_carga_expiradas

    resultado = limpiar_sesiones_carga_expiradas()
    sesión.refresh_from_db()
    assert resultado["expired"] == 1
    assert sesión.status == SesionCargaArchivo.Status.EXPIRED
    assert sesión.staging_storage_key is not None
    assert s3_storage.exists(sesión.staging_storage_key)

    sesión.upload_url_expires_at = timezone.now() - timezone.timedelta(seconds=1)
    sesión.save(update_fields=["upload_url_expires_at"])
    resultado_limpieza_final = limpiar_sesiones_carga_expiradas()
    sesión.refresh_from_db()
    assert resultado_limpieza_final["deleted_objects"] == 1
    assert sesión.staging_storage_key is None
    assert sesión.final_storage_key is None


def test_migration_and_file_bundle_restore_verify_hash_and_keep_database_keys(actores, s3_storage, tmp_path):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    owner, _, project, _ = actores
    client = Client()
    client.force_login(owner)
    data = b"grupo,valor\nA,12\n"
    carga, metadata = _iniciar(client, project.id, data=data)
    _put(carga, data)
    assert _confirmar(client, project.id, carga["upload_id"], data).status_code == 200
    version = ResearchDatasetVersion.objects.get(dataset__name=metadata["name"])
    clave_original = version.storage_key

    origen_local = os.environ["TESISMCP_S3_TEST_LOCAL_STORAGE"]
    ruta_local = os.path.join(origen_local, clave_original)
    os.makedirs(os.path.dirname(ruta_local), exist_ok=True)
    with open(ruta_local, "wb") as salida:
        salida.write(data)
    s3_storage.delete(clave_original)
    call_command("migrar_archivos_storage", source_alias="migration", target_alias="default", apply=True)
    assert hash_archivo(clave_original, almacenamiento=s3_storage) == (version.sha256, len(data))

    archivo_respaldo = tmp_path / "objetos-sinteticos.tar.gz"
    call_command("respaldar_archivos_storage", output=str(archivo_respaldo), storage_alias="default")
    respaldo_original = archivo_respaldo.read_bytes()
    with pytest.raises(CommandError):
        call_command("respaldar_archivos_storage", output=str(archivo_respaldo), storage_alias="default")
    assert archivo_respaldo.read_bytes() == respaldo_original
    s3_storage.delete(clave_original)
    assert not s3_storage.exists(clave_original)
    call_command("restaurar_archivos_storage", input=str(archivo_respaldo), storage_alias="default")
    assert hash_archivo(clave_original, almacenamiento=s3_storage) == (version.sha256, len(data))
    version.refresh_from_db()
    assert version.storage_key == clave_original
