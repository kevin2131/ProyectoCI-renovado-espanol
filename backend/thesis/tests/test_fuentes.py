import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from thesis.integraciones.pdf import extraer_paginas
from thesis.models import DocumentoFuente
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.fuentes import encolar_openalex_fuente, importar_openalex_fuente, listar_extractos, procesar_fuente_ocr, subir_pdf_pendiente
from thesis.servicios.trabajos_documentales import obtener_documento_trabajo, ejecutar_siguiente_trabajo_documental


@pytest.fixture
def context(db):
    user = get_user_model().objects.create_user(email="fuentes@example.org", password="test-pass", display_name="Ana")
    other = get_user_model().objects.create_user(email="otra-fuente@example.org", password="test-pass", display_name="Otra")
    return user, other, crear_proyecto(user, "Investigación")


def work(pdf_url):
    return {
        "openalex_id": "https://openalex.org/W123", "title": "Ficha sintética de prueba",
        "authors": ["Autora de prueba"], "publication_year": None,
        "doi": None, "landing_page_url": None, "pdf_url": pdf_url,
    }


def test_extract_pages_uses_content_stream_order_only_for_selected_pages():
    commands = []

    def run(command, **_kwargs):
        commands.append(command)
        if command[0] == "pdfinfo":
            return SimpleNamespace(stdout="Pages: 2\n")
        mode = "raw" if "-raw" in command else "default"
        return SimpleNamespace(stdout=f"{mode} page 1\f{mode} page 2\f")

    with patch("thesis.integraciones.pdf.subprocess.run", side_effect=run):
        cantidad, paginas = extraer_paginas(Path("sample.pdf"), paginas_orden_original={2})

    assert cantidad == 2
    assert paginas == [(1, "default page 1"), (2, "raw page 2")]
    assert sum("-raw" in command for command in commands) == 1
    assert sum(command[0] == "pdftotext" for command in commands) == 2


def test_extract_pages_uses_one_poppler_pass_for_a_digital_pdf():
    commands = []

    def run(command, **_kwargs):
        commands.append(command)
        if command[0] == "pdfinfo":
            return SimpleNamespace(stdout="Pages: 3\n")
        return SimpleNamespace(stdout="page one\f\fpage three\f")

    with patch("thesis.integraciones.pdf.subprocess.run", side_effect=run):
        cantidad, paginas = extraer_paginas(Path("large-book.pdf"))

    assert cantidad == 3
    assert paginas == [(1, "page one"), (3, "page three")]
    assert sum(command[0] == "pdftotext" for command in commands) == 1


def test_extract_pages_accepts_a_500_page_book_with_bounded_poppler_calls():
    commands = []
    texto = "\f".join(f"page {page}" for page in range(1, 501)) + "\f"

    def run(command, **_kwargs):
        commands.append(command)
        if command[0] == "pdfinfo":
            return SimpleNamespace(stdout="Pages: 500\n")
        return SimpleNamespace(stdout=texto)

    with patch("thesis.integraciones.pdf.subprocess.run", side_effect=run):
        cantidad, paginas = extraer_paginas(Path("reference-book.pdf"))

    assert cantidad == 500
    assert len(paginas) == 500
    assert paginas[0] == (1, "page 1")
    assert paginas[-1] == (500, "page 500")
    assert sum(command[0] == "pdftotext" for command in commands) == 1


def test_metadata_only_when_no_pdf_link(context):
    user, other, proyecto = context
    with patch("thesis.servicios.fuentes.obtener_trabajo", return_value=work(None)):
        resultado = importar_openalex_fuente(user, proyecto.id, "W123")
    assert resultado["download_status"] == "NO_PDF_LINK"
    assert resultado["full_text_extracted"] is False
    assert resultado["physical_page_count"] is None
    with pytest.raises(ErrorDominio) as exc:
        listar_extractos(other, proyecto.id, resultado["source_id"])
    assert exc.value.code == "NOT_FOUND"


def test_openalex_retracted_work_is_kept_but_not_downloaded(context):
    user, _, proyecto = context
    registro = work("https://example.org/file.pdf") | {"openalex_retracted": True}
    with patch("thesis.servicios.fuentes.obtener_trabajo", return_value=registro), \
         patch("thesis.servicios.fuentes.descargar_pdf") as download:
        resultado = importar_openalex_fuente(user, proyecto.id, "W123")
    download.assert_not_called()
    assert resultado["verification_status"] == "REJECTED"
    assert resultado["download_status"] == "RETRACTED_IN_OPENALEX"
    assert listar_extractos(user, proyecto.id, resultado["source_id"])["excerpts"] == []


def test_import_preserves_physical_page_and_hash(context, tmp_path):
    user, _, proyecto = context

    def fake_download(_url, destination):
        destination.write_bytes(b"%PDF-test")
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    with override_settings(MEDIA_ROOT=tmp_path), \
         patch("thesis.servicios.fuentes.obtener_trabajo", return_value=work("https://example.org/file.pdf")), \
         patch("thesis.servicios.fuentes.descargar_pdf", side_effect=fake_download), \
         patch("thesis.servicios.fuentes.extraer_paginas", return_value=(3, [(1, "Portada"), (3, "Resultado textual")])):
        resultado = importar_openalex_fuente(user, proyecto.id, "W123")
    assert resultado["download_status"] == "OCR_REQUIRED"
    assert resultado["physical_page_count"] == 3
    assert resultado["cover_metadata_verified"] is False
    excerpts = listar_extractos(user, proyecto.id, resultado["source_id"])["excerpts"]
    assert [item["physical_page"] for item in excerpts] == [1, 3]
    assert excerpts[1]["text_sha256"] == hashlib.sha256(b"Resultado textual").hexdigest()
    fuente = DocumentoFuente.objects.get(pk=resultado["source_id"])
    assert fuente.verification_status == "OCR_REQUIRED"
    assert fuente.extraction_details_json["ocr_required_pages"] == 1


def test_openalex_pdf_download_runs_in_worker(context, tmp_path):
    user, _, proyecto = context

    def fake_download(_url, destination):
        destination.write_bytes(b"%PDF-test")
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    with override_settings(MEDIA_ROOT=tmp_path), \
         patch("thesis.servicios.fuentes.obtener_trabajo", return_value=work("https://example.org/file.pdf")), \
         patch("thesis.servicios.fuentes.descargar_pdf", side_effect=fake_download) as download, \
         patch("thesis.servicios.fuentes.extraer_paginas", return_value=(3, [(1, "Uno"), (2, "Dos"), (3, "Pasaje verificado en PDF")])):
        pending = encolar_openalex_fuente(user, proyecto.id, "W123")
        assert pending["job"]["status"] == "QUEUED"
        assert pending["full_text_extracted"] is False
        download.assert_not_called()
        assert ejecutar_siguiente_trabajo_documental() is True
        assert download.call_count == 1
    fuente = DocumentoFuente.objects.get(pk=pending["source_id"])
    assert fuente.page_count == 3
    assert fuente.verification_status == "TEXT_CHECKED"
    assert listar_extractos(user, proyecto.id, fuente.id)["excerpts"][2]["physical_page"] == 3


def test_pdf_extractor_uses_physical_page_count_from_audited_document():
    ruta = Path(__file__).resolve().parents[3] / "docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf"
    cantidad, paginas = extraer_paginas(ruta)
    assert cantidad == 34  # Registrado y comprobado por core.grounding.auditoria_cli.
    assert paginas and paginas[0][0] == 1


def test_source_api_routes_use_session_and_project_access(context):
    import json
    from django.test import Client

    user, other, proyecto = context
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    with patch("thesis.servicios.fuentes.obtener_trabajo", return_value=work(None)):
        respuesta = client.post(
            f"/api/v1/projects/{proyecto.id}/sources",
            data=json.dumps({"openalex_id": "W123"}), content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
    assert respuesta.status_code == 200
    source_id = respuesta.json()["source_id"]
    assert client.get(f"/api/v1/projects/{proyecto.id}/sources/{source_id}/excerpts").json()["excerpts"] == []
    client.force_login(other)
    assert client.get(f"/api/v1/projects/{proyecto.id}/sources").status_code == 404


def test_upload_audited_pdf_and_reject_cross_project_access(context, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client

    user, other, proyecto = context
    ruta = Path(__file__).resolve().parents[3] / "docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf"
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    with override_settings(MEDIA_ROOT=tmp_path):
        respuesta = client.post(
            f"/api/v1/projects/{proyecto.id}/sources/upload",
            data={"label": "PDF aportado por Ana", "file": SimpleUploadedFile("source.pdf", ruta.read_bytes(), content_type="application/pdf")},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert respuesta.status_code == 202, respuesta.content
        fuente = respuesta.json()
        assert fuente["kind"] == "UPLOAD"
        assert fuente["physical_page_count"] is None
        assert fuente["title_verified_against_cover"] is False
        assert fuente["full_text_extracted"] is False
        assert fuente["verification_status"] == "PENDING_EXTRACTION"
        assert fuente["job"]["status"] == "QUEUED"
        assert ejecutar_siguiente_trabajo_documental() is True
        stored = DocumentoFuente.objects.get(pk=fuente["source_id"])
        assert stored.page_count == 34
        assert stored.verification_status == "TEXT_CHECKED"
        assert listar_extractos(user, proyecto.id, fuente["source_id"])["excerpts"]
        client.force_login(other)
        forbidden = client.post(
            f"/api/v1/projects/{proyecto.id}/sources/upload",
            data={"label": "Intento", "file": SimpleUploadedFile("x.pdf", ruta.read_bytes(), content_type="application/pdf")},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert forbidden.status_code == 404


def test_upload_marks_scanned_pdf_for_ocr(context, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    user, _, proyecto = context
    with override_settings(MEDIA_ROOT=tmp_path), patch("thesis.servicios.fuentes.extraer_paginas", return_value=(2, [])):
        queued = subir_pdf_pendiente(user, proyecto.id, "Escaneo", SimpleUploadedFile("scan.pdf", b"%PDF-synthetic"))
        assert queued["upload_status"] == "PDF_QUEUED"
        assert ejecutar_siguiente_trabajo_documental() is True
    resultado = obtener_documento_trabajo(user, proyecto.id, queued["job"]["job_id"])["result"]
    fuente = DocumentoFuente.objects.get(pk=queued["source_id"])
    assert resultado["upload_status"] == "OCR_REQUIRED"
    assert resultado["physical_page_count"] == 2
    assert resultado["full_text_extracted"] is False
    assert resultado["excerpt_count"] == 0
    assert fuente.verification_status == "OCR_REQUIRED"
    assert fuente.page_count == 2
    assert fuente.excerpts.count() == 0


def test_mixed_pdf_marks_missing_pages_for_selective_ocr(context, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    user, _, proyecto = context
    original = b"%PDF-mixed-pages"
    with override_settings(MEDIA_ROOT=tmp_path), \
         patch("thesis.servicios.fuentes.extraer_paginas", return_value=(3, [(1, "Texto digital uno"), (3, "Texto digital tres")])):
        uploaded = subir_pdf_pendiente(user, proyecto.id, "PDF mixto", SimpleUploadedFile("mixed.pdf", original))
        assert ejecutar_siguiente_trabajo_documental() is True
    fuente = DocumentoFuente.objects.get(pk=uploaded["source_id"])
    assert fuente.verification_status == "OCR_REQUIRED"
    assert fuente.extraction_state == "OCR_REQUIRED"
    assert fuente.extraction_details_json["ocr_required_pages"] == 1
    assert fuente.extraction_details_json["pages_with_digital_text"] == [1, 3]
    assert fuente.excerpts.count() == 2

    def searchable_copy(_original, output, *, pages=None):
        output.write_bytes(original + b"-ocr-copy")
        return {"engine": "test-ocr"}

    with override_settings(MEDIA_ROOT=tmp_path), \
         patch("thesis.servicios.fuentes.crear_pdf_con_busqueda", side_effect=searchable_copy), \
         patch("thesis.servicios.fuentes.extraer_paginas", return_value=(3, [(1, "Texto uno"), (2, "Texto OCR dos"), (3, "Texto tres")])) as extract_ocr_pages:
        resultado = procesar_fuente_ocr(user, proyecto.id, fuente.id)
    assert extract_ocr_pages.call_args.kwargs["paginas_orden_original"] == {2}
    fuente.refresh_from_db()
    assert resultado["download_status"] == "OCR_EXTRACTED"
    assert fuente.verification_status == "TEXT_CHECKED"
    assert fuente.extraction_details_json["selective_ocr"] is True
    assert fuente.extraction_details_json["pages_with_text_after_ocr_count"] == 3
    assert fuente.extraction_details_json["text_ordering"]["ocr_order_pages"] == [2]
    assert [row.page_no for row in fuente.excerpts.order_by("page_no")] == [1, 2, 3]


def test_upload_rejects_non_pdf(context, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    user, _, proyecto = context
    with override_settings(MEDIA_ROOT=tmp_path), pytest.raises(ErrorDominio) as error:
        subir_pdf_pendiente(user, proyecto.id, "Falso PDF", SimpleUploadedFile("fake.pdf", b"not a pdf"))
    assert error.value.code == "VALIDATION_ERROR"
    assert not DocumentoFuente.objects.filter(project=proyecto, kind="UPLOAD").exists()


def test_ocr_keeps_original_and_records_derived_evidence(context, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    user, other, proyecto = context
    ruta = Path(__file__).resolve().parents[3] / "docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf"
    original_bytes = ruta.read_bytes()

    def verified_copy(_original, output, *, pages=None):
        output.write_bytes(original_bytes)
        return {"engine": "test-ocr"}

    with override_settings(
         MEDIA_ROOT=tmp_path / "media-must-not-be-used",
         STORAGES={
             "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
         },
    ):
        with patch("thesis.servicios.fuentes.extraer_paginas", return_value=(34, [])):
            uploaded = subir_pdf_pendiente(user, proyecto.id, "Escaneo pendiente", SimpleUploadedFile("source.pdf", original_bytes))
            assert ejecutar_siguiente_trabajo_documental() is True

        source_id = uploaded["source_id"]
        with patch("thesis.servicios.fuentes.crear_pdf_con_busqueda", side_effect=verified_copy):
            with pytest.raises(ErrorDominio) as denied:
                procesar_fuente_ocr(other, proyecto.id, source_id)
            assert denied.value.code == "NOT_FOUND"
            resultado = procesar_fuente_ocr(user, proyecto.id, source_id)

        from thesis.servicios.almacenamiento_archivos import abrir_archivo
        fuente = DocumentoFuente.objects.get(pk=source_id)
        with abrir_archivo(fuente.storage_key) as original:
            assert original.read() == original_bytes
        with abrir_archivo(fuente.derived_storage_key) as derivado:
            bytes_derivados = derivado.read()
        assert fuente.derived_sha256 == hashlib.sha256(bytes_derivados).hexdigest()
        paginas_fisicas = list(fuente.excerpts.order_by("chunk_no").values_list("page_no", flat=True))
        assert paginas_fisicas and min(paginas_fisicas) == 1 and max(paginas_fisicas) == 34
        assert not (tmp_path / "media-must-not-be-used").exists()

    fuente = DocumentoFuente.objects.get(pk=source_id)
    assert resultado["download_status"] == "OCR_EXTRACTED"
    assert resultado["text_extraction_method"] == "OCR"
    assert resultado["physical_page_count"] == 34
    assert fuente.sha256 == hashlib.sha256(original_bytes).hexdigest()
    assert listar_extractos(user, proyecto.id, source_id)["excerpts"]


def test_ocr_rejects_missing_engine_without_changing_source(context, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    user, _, proyecto = context
    with override_settings(MEDIA_ROOT=tmp_path), \
         patch("thesis.servicios.fuentes.extraer_paginas", return_value=(2, [])):
        uploaded = subir_pdf_pendiente(user, proyecto.id, "Escaneo", SimpleUploadedFile("source.pdf", b"%PDF-synthetic"))
        assert ejecutar_siguiente_trabajo_documental() is True
    with override_settings(MEDIA_ROOT=tmp_path), \
         patch("thesis.integraciones.ocr.importlib.util.find_spec", return_value=None), \
         pytest.raises(ErrorDominio) as error:
        procesar_fuente_ocr(user, proyecto.id, uploaded["source_id"])
    assert error.value.code == "OCR_UNAVAILABLE"
    fuente = DocumentoFuente.objects.get(pk=uploaded["source_id"])
    assert fuente.verification_status == "OCR_REQUIRED"
    assert fuente.derived_storage_key is None


def test_ocrmy_pdf_is_configured_to_skip_pages_that_already_have_text(tmp_path):
    from thesis.integraciones.ocr import crear_pdf_con_busqueda

    command = {}
    def run(args, **kwargs):
        if args[-1] == "--list-langs":
            return SimpleNamespace(stdout="List of available languages (3):\neng\nosd\nspa\n")
        if args[-1] == "--version":
            return SimpleNamespace(stdout="tesseract 5.5.0\n")
        command["args"] = args
        Path(args[-1]).write_bytes(b"derived")
        return None

    with patch("thesis.integraciones.ocr.importlib.util.find_spec", return_value=object()), \
         patch("thesis.integraciones.ocr.shutil.which", return_value="/usr/bin/tesseract"), \
         patch("thesis.integraciones.ocr.subprocess.run", side_effect=run):
        details = crear_pdf_con_busqueda(Path("input.pdf"), tmp_path / "output.pdf")
    assert "--skip-text" in command["args"]
    assert "--deskew" in command["args"]
    assert "--rotate-pages" in command["args"]
    assert "--jobs" in command["args"]
    assert details["quality_metric"] == "NOT_MEASURED"
    assert details["languages"] == ["spa", "eng"]


def test_ocr_fails_closed_when_requested_tesseract_language_is_missing():
    from thesis.integraciones.ocr import _configuracion_tesseract

    with patch("thesis.integraciones.ocr.shutil.which", return_value="/usr/bin/tesseract"), \
         patch("thesis.integraciones.ocr.subprocess.run", side_effect=[
             SimpleNamespace(stdout="List of available languages (2):\neng\nosd\n"),
             SimpleNamespace(stdout="tesseract 5.5.0\n"),
         ]):
        with pytest.raises(ErrorDominio) as error:
            _configuracion_tesseract({}, "spa+eng")
    assert error.value.code == "OCR_UNAVAILABLE"


def test_ocr_http_route_requires_owner_and_enqueues(context, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client

    user, other, proyecto = context
    with override_settings(MEDIA_ROOT=tmp_path), \
         patch("thesis.servicios.fuentes.extraer_paginas", return_value=(2, [])):
        uploaded = subir_pdf_pendiente(user, proyecto.id, "Escaneo", SimpleUploadedFile("scan.pdf", b"%PDF-synthetic"))
        assert ejecutar_siguiente_trabajo_documental() is True
    url = f"/api/v1/projects/{proyecto.id}/sources/{uploaded['source_id']}/ocr"
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    with override_settings(MEDIA_ROOT=tmp_path), \
         patch("thesis.servicios.fuentes.procesar_fuente_ocr") as heavy:
        respuesta = client.post(url, data="{}", content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
    assert respuesta.status_code == 202
    assert respuesta.json()["status"] == "QUEUED"
    heavy.assert_not_called()
    client.force_login(other)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    with override_settings(MEDIA_ROOT=tmp_path):
        forbidden = client.post(url, data="{}", content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
    assert forbidden.status_code == 404


def test_reintentar_extraccion_http_y_conflicto_con_evidencia(context, tmp_path):
    from django.test import Client
    from thesis.models import DocumentJob, ExtractoFuente
    from thesis.servicios.almacenamiento_archivos import guardar_bytes
    from thesis.servicios.vinculos_evidencia import crear_evidencia_vinculo

    user, _, proyecto = context
    contenido = b"%PDF-retry-extract"
    key = f"sources/{proyecto.id}/retry.pdf"
    with override_settings(MEDIA_ROOT=tmp_path):
        guardar_bytes(key, contenido)
        fuente = DocumentoFuente.objects.create(
            project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, title="PDF Reextracción",
            storage_key=key, original_filename="retry.pdf", mime_type="application/pdf",
            sha256=hashlib.sha256(contenido).hexdigest(), page_count=1,
            verification_status=DocumentoFuente.Status.OCR_REQUIRED,
        )
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        client.get("/api/v1/docs")
        csrf = client.cookies["csrftoken"].value
        url = f"/api/v1/projects/{proyecto.id}/sources/{fuente.id}/extract"
        resp = client.post(
            url,
            data='{"pdf_text_mode":"READING_ORDER"}',
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert resp.status_code == 202
        body = resp.json()
        assert body["upload_status"] == "PDF_QUEUED"
        assert body["job"]["kind"] == DocumentJob.Kind.PDF_EXTRACT
        DocumentJob.objects.filter(pk=body["job"]["job_id"]).update(status=DocumentJob.Status.SUCCEEDED)

        fuente.refresh_from_db()
        fuente.verification_status = DocumentoFuente.Status.TEXT_CHECKED
        fuente.save(update_fields=["verification_status"])
        texto_ext = "Texto físico citado en una afirmación del tesista."
        extracto = ExtractoFuente.objects.create(
            source=fuente, chunk_no=1, page_no=1, text=texto_ext,
            text_sha256=hashlib.sha256(texto_ext.encode()).hexdigest(),
        )
        crear_evidencia_vinculo(
            user, proyecto.id, extracto.id,
            "El estudio respalda explícitamente este hallazgo.",
            0, len("Texto físico citado"), "Texto físico citado",
        )
        conflicto = client.post(
            url,
            data='{"pdf_text_mode":"READING_ORDER"}',
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert conflicto.status_code == 409
        assert conflicto.json()["detail"].startswith("CONFLICT:")


def test_external_pdf_source_exposes_has_original_pdf_and_serves_file(context, tmp_path):
    from django.test import Client
    from thesis.servicios.almacenamiento_archivos import guardar_bytes
    from thesis.servicios.fuentes import listar_fuentes

    user, _, proyecto = context
    contenido = b"%PDF-external-openalex"
    key = f"sources/{proyecto.id}/openalex.pdf"
    with override_settings(MEDIA_ROOT=tmp_path):
        guardar_bytes(key, contenido)
        fuente = DocumentoFuente.objects.create(
            project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
            metadata_origin=DocumentoFuente.MetadataOrigin.PROVIDER_API,
            title="Fuente Externa Con PDF",
            storage_key=key, original_filename="openalex.pdf", mime_type="application/pdf",
            sha256=hashlib.sha256(contenido).hexdigest(), page_count=1,
            verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        )
        listado = listar_fuentes(user, proyecto.id)
        item = next(x for x in listado if x["source_id"] == str(fuente.id))
        assert item["has_original_pdf"] is True

        client = Client()
        client.force_login(user)
        descarga = client.get(f"/api/v1/projects/{proyecto.id}/sources/{fuente.id}/file")
        assert descarga.status_code == 200
        assert descarga["Content-Type"] == "application/pdf"
        assert b"".join(descarga.streaming_content) == contenido


def test_ocr_empty_pages_exclusion_and_explicit_force_ocr(context, tmp_path):
    from thesis.integraciones.ocr import crear_pdf_con_busqueda
    from thesis.models import DocumentJob
    from thesis.servicios.trabajos_documentales import encolar_documento_trabajo

    user, _, proyecto = context
    comandos = []

    def run(args, **_kwargs):
        if args[-1] == "--list-langs":
            return SimpleNamespace(stdout="List of available languages (3):\neng\nosd\nspa\n")
        if args[-1] == "--version":
            return SimpleNamespace(stdout="tesseract 5.5.0\n")
        comandos.append(args)
        Path(args[-1]).write_bytes(b"derived")
        return None

    with patch("thesis.integraciones.ocr.importlib.util.find_spec", return_value=object()), \
         patch("thesis.integraciones.ocr.shutil.which", return_value="/usr/bin/tesseract"), \
         patch("thesis.integraciones.ocr.subprocess.run", side_effect=run):
        details = crear_pdf_con_busqueda(Path("input.pdf"), tmp_path / "forced.pdf", pages=[2])
    assert "--force-ocr" in comandos[0]
    assert "--skip-text" not in comandos[0]
    assert "--pages" in comandos[0] and "2" in comandos[0]
    assert details["skipped_pages_with_text"] is False

    fuente = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, title="Escaneo con páginas vacías",
        storage_key=f"sources/{proyecto.id}/empty.pdf", mime_type="application/pdf",
        sha256="e" * 64, page_count=3, verification_status=DocumentoFuente.Status.OCR_REQUIRED,
        extraction_details_json={"pages_with_digital_text": [1], "ocr_empty_pages": [2]},
    )
    por_defecto = encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.OCR)
    assert por_defecto["status"] == DocumentJob.Status.QUEUED
    fuente.refresh_from_db()
    assert fuente.extraction_details_json["ocr_requested_pages"] == [3]

    DocumentJob.objects.filter(pk=por_defecto["job_id"]).update(status=DocumentJob.Status.SUCCEEDED)
    explicito = encolar_documento_trabajo(
        user, proyecto.id, fuente.id, DocumentJob.Kind.OCR, parameters={"pages": [2]},
    )
    assert explicito["status"] == DocumentJob.Status.QUEUED
    fuente.refresh_from_db()
    assert fuente.extraction_details_json["ocr_requested_pages"] == [2]


def test_serializacion_fuente_upload_expone_autores_si_confirmada_o_poblada(context):
    from thesis.servicios.fuentes import listar_fuentes

    user, _, proyecto = context
    sin_confirmar = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Etiqueta provisional sin autores",
        storage_key=f"sources/{proyecto.id}/sin_meta.pdf",
        mime_type="application/pdf",
        sha256="1" * 64,
        authors_json=[],
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    con_autores = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Documento con ficha confirmada",
        storage_key=f"sources/{proyecto.id}/con_meta.pdf",
        mime_type="application/pdf",
        sha256="2" * 64,
        authors_json=["Joaquin Ramirez-Medina", "Mohammadmehdi Ataei"],
        publication_year=2025,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        extraction_details_json={
            "confirmed_bibliography": {
                "confirmed": True,
                "title": "Accelerating Scientific Research Through a Multi-LLM Framework",
                "authors": ["Joaquin Ramirez-Medina", "Mohammadmehdi Ataei"],
                "publication_year": 2025,
            }
        },
    )
    items = {f["source_id"]: f for f in listar_fuentes(user, proyecto.id)}
    assert items[str(sin_confirmar.id)]["authors"] is None
    assert items[str(sin_confirmar.id)]["title"] is None
    assert items[str(con_autores.id)]["authors"] == ["Joaquin Ramirez-Medina", "Mohammadmehdi Ataei"]
    assert items[str(con_autores.id)]["title"] == "Documento con ficha confirmada"
    assert items[str(con_autores.id)]["bibliography_confirmed"] is True


def test_comprobar_fuente_doi_calcula_similitud_si_ficha_capa3_confirmada(context):
    from thesis.servicios.evidencia import comprobar_fuente_doi

    user, _, proyecto = context
    doi = "10.1000/test-capa3-doi"
    registro = {
        "DOI": doi,
        "title": ["Accelerating Scientific Research Through a Multi-LLM Framework"],
        "author": [{"given": "Joaquin", "family": "Ramirez-Medina"}],
        "published": {"date-parts": [[2025]]},
        "container-title": ["arXiv"],
    }
    sin_confirmar = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="archivo_subido_provisional.pdf",
        doi=doi,
        storage_key=f"sources/{proyecto.id}/sin_capa3.pdf",
        mime_type="application/pdf",
        sha256="a" * 64,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    confirmada = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Accelerating Scientific Research Through a Multi-LLM Framework",
        doi=doi,
        storage_key=f"sources/{proyecto.id}/con_capa3.pdf",
        mime_type="application/pdf",
        sha256="b" * 64,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        extraction_details_json={
            "confirmed_bibliography": {
                "confirmed": True,
                "title": "Accelerating Scientific Research Through a Multi-LLM Framework",
            }
        },
    )
    with patch("thesis.servicios.evidencia.obtener_registro_doi", return_value=registro):
        res_sin = comprobar_fuente_doi(user, proyecto.id, sin_confirmar.id)
        res_con = comprobar_fuente_doi(user, proyecto.id, confirmada.id)
    assert res_sin["title_similarity_candidate"] is None
    assert res_con["title_similarity_candidate"] == 100.0


def test_inspeccionar_paginas_escaneadas_y_blancas_en_nac1_unjbg():
    from pathlib import Path
    from thesis.integraciones.pdf import extraer_paginas, inspeccionar_paginas_escaneadas_y_blancas

    ruta = (
        Path(__file__).resolve().parents[3]
        / "docs/antecedentes_descargados/NAC1_UNJBG_Sistema_Web_Control_Seguimiento_Tesis.pdf"
    )
    cantidad, paginas = extraer_paginas(ruta)
    diag = inspeccionar_paginas_escaneadas_y_blancas(ruta, dict(paginas), cantidad)
    assert 3 in diag["scanned_pages_with_minimal_text"]
    assert 4 in diag["blank_pages"]
    assert 2 not in diag["blank_pages"]
    assert 2 not in diag["scanned_pages_with_minimal_text"]


def test_extraer_tablas_livianas_pdfplumber_en_nac1_unjbg():
    from pathlib import Path
    from thesis.integraciones.pdf import extraer_tablas_livianas_pdfplumber

    ruta = (
        Path(__file__).resolve().parents[3]
        / "docs/antecedentes_descargados/NAC1_UNJBG_Sistema_Web_Control_Seguimiento_Tesis.pdf"
    )
    tablas = extraer_tablas_livianas_pdfplumber(ruta, paginas_excluidas={1, 2, 3, 4}, max_tablas=20)
    assert isinstance(tablas, list)
    assert len(tablas) >= 1
    primera = tablas[0]
    assert primera["kind"] == "TABLE"
    assert primera["extraction_method"] == "PDFPLUMBER"
    assert primera["locator_json"]["physical_page"] >= 5
    assert len(primera["metadata_json"]["columns"]) >= 2
    assert len(primera["metadata_json"]["rows"]) >= 1
    assert "|" in primera["text"]
    for tabla in tablas:
        cols = tabla["metadata_json"]["columns"]
        rows = tabla["metadata_json"]["rows"]
        for c_idx in range(len(cols)):
            tiene_dato = (cols[c_idx] and not cols[c_idx].startswith("Columna ")) or any(
                c_idx < len(r) and bool(r[c_idx]) for r in rows
            )
            assert tiene_dato, f"Columna completamente vacía en pág. {tabla['locator_json']['physical_page']}"


def test_docling_tabla_persiste_table_html_y_cell_structure():
    from pathlib import Path
    from thesis.integraciones.disposicion_pdf import extraer_paginas_pdf_estructuradas

    ruta = (
        Path(__file__).resolve().parents[3]
        / "docs/antecedentes_descargados/NAC1_UNJBG_Sistema_Web_Control_Seguimiento_Tesis.pdf"
    )
    res = extraer_paginas_pdf_estructuradas(ruta, [31], max_document_pages=147)
    tablas = res.get("table_segments") or []
    assert len(tablas) >= 1
    meta = tablas[0]["metadata_json"]
    assert isinstance(meta.get("cell_structure"), list) and len(meta["cell_structure"]) >= 4
    assert isinstance(meta.get("table_html"), str) and "<table" in meta["table_html"]


def test_reintentar_extraccion_layout_incremental_conserva_ocr_citas_y_acumula_paginas(transactional_db, tmp_path):
    from pathlib import Path
    from thesis.models import DocumentJob, ExtractoFuente, SegmentoFuente
    from thesis.servicios.almacenamiento_archivos import guardar_bytes
    from thesis.servicios.fuentes import reintentar_extraccion_fuente
    from thesis.servicios.trabajos_documentales import ejecutar_trabajo_documental
    from thesis.servicios.vinculos_evidencia import crear_evidencia_vinculo

    user = get_user_model().objects.create_user(email="fuentes-inc@example.org", password="test-pass", display_name="Ana")
    proyecto = crear_proyecto(user, "Investigación")
    pdf_path = (
        Path(__file__).resolve().parents[3]
        / "docs/antecedentes_descargados/NAC1_UNJBG_Sistema_Web_Control_Seguimiento_Tesis.pdf"
    )
    contenido = pdf_path.read_bytes()
    key = f"sources/{proyecto.id}/nac1_incremental.pdf"
    with override_settings(MEDIA_ROOT=tmp_path):
        guardar_bytes(key, contenido)
        fuente = DocumentoFuente.objects.create(
            project=proyecto,
            kind=DocumentoFuente.Kind.UPLOAD,
            title="NAC1 Incremental",
            storage_key=key,
            original_filename="nac1.pdf",
            mime_type="application/pdf",
            sha256=hashlib.sha256(contenido).hexdigest(),
            page_count=147,
            verification_status=DocumentoFuente.Status.TEXT_CHECKED,
            extraction_state=DocumentoFuente.ExtractionState.EXTRACTED,
            extraction_method=DocumentoFuente.ExtractionMethod.OCR,
            extraction_details_json={
                "pages_with_digital_text": [1, 31, 49],
                "pages_with_text_after_ocr": [2, 3],
                "text_ordering": {"structured_pages": [31]},
            },
        )
        ex1 = ExtractoFuente.objects.create(
            source=fuente, chunk_no=1, page_no=1, text="Portada citada en capítulo.",
            text_sha256=hashlib.sha256("Portada citada en capítulo.".encode("utf-8")).hexdigest(),
        )
        ExtractoFuente.objects.create(
            source=fuente, chunk_no=2, page_no=3, text="Acta OCR española conservada.",
            text_sha256=hashlib.sha256("Acta OCR española conservada.".encode("utf-8")).hexdigest(),
        )
        ExtractoFuente.objects.create(
            source=fuente, chunk_no=3, page_no=49, text="Texto plano Poppler p49.",
            text_sha256=hashlib.sha256(b"Texto plano Poppler p49.").hexdigest(),
        )
        crear_evidencia_vinculo(
            user, proyecto.id, ex1.id,
            "Afirmación vinculada a la carátula.", 0, len("Portada citada"), "Portada citada",
        )
        SegmentoFuente.objects.create(
            source=fuente, sequence_no=1, kind="TABLE",
            locator_json={"physical_page": 31, "table_index": 1},
            text="| VARIABLES | INDICADORES |",
            text_sha256=hashlib.sha256(b"| VARIABLES | INDICADORES |").hexdigest(),
            extraction_method="DOCLING", extraction_version="2.149.0",
            metadata_json={"columns": ["VARIABLES", "INDICADORES"], "rows": []},
        )

        # No debe lanzar 409 CONFLICT aunque la fuente tenga citas en página 1.
        encolado = reintentar_extraccion_fuente(
            user, proyecto.id, fuente.id, pdf_text_mode="LAYOUT", pdf_layout_pages="49",
        )
        assert encolado["verification_status"] == DocumentoFuente.Status.TEXT_CHECKED
        job = DocumentJob.objects.get(pk=encolado["job"]["job_id"])

        assert ejecutar_trabajo_documental(job_id=job.id, lease_seconds=600) is True
        job.refresh_from_db()
        assert job.status == DocumentJob.Status.SUCCEEDED

        fuente.refresh_from_db()
        assert fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED
        assert fuente.extraction_method == DocumentoFuente.ExtractionMethod.OCR
        assert set(fuente.extraction_details_json["text_ordering"]["structured_pages"]) == {31, 49}
        assert ExtractoFuente.objects.get(source=fuente, page_no=3).text == "Acta OCR española conservada."
        assert "CARACTERÍSTICAS" in ExtractoFuente.objects.get(source=fuente, page_no=49).text
        paginas_seg = {seg.locator_json.get("physical_page") for seg in fuente.segments.all()}
        assert paginas_seg == {31, 49}


def test_es_autor_pdfinfo_plausible_descarta_ruido():
    from thesis.integraciones.bibliografia_local import _es_autor_pdfinfo_plausible

    assert _es_autor_pdfinfo_plausible("123") is False
    assert _es_autor_pdfinfo_plausible("Admin") is False
    assert _es_autor_pdfinfo_plausible("HP") is False
    assert _es_autor_pdfinfo_plausible("Diego Cáceres-Saldaña") is True
