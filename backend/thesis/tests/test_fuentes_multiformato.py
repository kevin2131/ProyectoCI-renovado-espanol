import hashlib
import base64
from io import BytesIO
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, override_settings

from thesis.models import DocumentoFuente, ExtractoFuente, SourcePassage, SegmentoFuente
from thesis.servicios.trabajos_documentales import ejecutar_siguiente_trabajo_documental
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.busqueda import indexar_pasajes_fuente, buscar_pasajes_fuente
from thesis.servicios.fuentes import listar_segmentos_fuente, subir_fuente_pendiente


TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p1sAAAAASUVORK5CYII="
)


@pytest.fixture
def context(db, tmp_path):
    user = get_user_model().objects.create_user(
        email="multiformat@example.org", password="test-pass", display_name="Ana",
    )
    outsider = get_user_model().objects.create_user(
        email="multiformat-outsider@example.org", password="test-pass", display_name="Otra",
    )
    return user, outsider, crear_proyecto(user, "Corpus multiformato"), tmp_path


def _docx() -> bytes:
    from docx import Document
    doc = Document()
    doc.add_paragraph("El estudio describe el método de validación.")
    tabla = doc.add_table(rows=2, cols=2)
    tabla.cell(0, 0).text, tabla.cell(0, 1).text = "Variable", "Indicador"
    tabla.cell(1, 0).text, tabla.cell(1, 1).text = "Usabilidad", "Tareas completadas"
    doc.add_picture(BytesIO(TINY_PNG))
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _pptx() -> bytes:
    from pptx import Presentation
    from pptx.util import Inches
    from pptx.enum.text import PP_ALIGN
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
    box.text_frame.text = "Resultados de la evaluación"
    tabla = slide.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(4), Inches(1)).table
    tabla.cell(0, 0).text, tabla.cell(0, 1).text = "Métrica", "Valor"
    tabla.cell(1, 0).text, tabla.cell(1, 1).text = "Tiempo", "12 min"
    slide.shapes.add_picture(BytesIO(TINY_PNG), Inches(6), Inches(1))
    buffer = BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def _xlsx() -> bytes:
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = "Resultados piloto"
    sheet["A1"], sheet["B1"] = "Casos", "Éxitos"
    sheet["A2"], sheet["B2"] = 10, 8
    sheet["C2"] = "=B2/A2"
    from openpyxl.drawing.image import Image
    sheet.add_image(Image(BytesIO(TINY_PNG)), "D4")
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(("filename", "builder", "expected_kind"), [
    ("evidencia.docx", _docx, "TABLE"),
    ("resultados.pptx", _pptx, "TABLE"),
    ("datos.xlsx", _xlsx, "SPREADSHEET_ROW"),
])
def test_office_upload_extracts_native_locators_and_indexes(context, filename, builder, expected_kind):
    user, _, proyecto, media_root = context
    raw = builder()
    with override_settings(
        MEDIA_ROOT=media_root / "must-not-be-used",
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
    ), patch("thesis.servicios.busqueda.incrustar_textos") as embed:
        embed.side_effect = lambda values: [[0.01] * 384 for _ in values]
        pending = subir_fuente_pendiente(user, proyecto.id, filename, SimpleUploadedFile(filename, raw))
        assert pending["upload_status"] == "EXTRACTION_QUEUED"
        assert pending["verification_status"] == "PENDING_EXTRACTION"
        assert pending["full_text_extracted"] is False
        assert ejecutar_siguiente_trabajo_documental() is True

        fuente = DocumentoFuente.objects.get(pk=pending["source_id"])
        assert fuente.original_filename == filename
        from thesis.servicios.almacenamiento_archivos import abrir_archivo
        with abrir_archivo(fuente.storage_key) as original:
            original_bytes = original.read()
        assert original_bytes == raw
        assert hashlib.sha256(original_bytes).hexdigest() == fuente.sha256
        assert fuente.verification_status == "TEXT_CHECKED"
        assert fuente.extraction_state == "EXTRACTED"
        assert fuente.extraction_details_json["original_preserved"] is True
        assert fuente.extraction_details_json["claims_verified"] is False
        assert fuente.segments.filter(kind=expected_kind).exists()
        assert fuente.segments.filter(kind="IMAGE_REFERENCE").exists()

        listed = listar_segmentos_fuente(user, proyecto.id, fuente.id, limit=100)
        assert listed["total"] == fuente.segments.count()
        assert all(item["locator"] for item in listed["segments"])

        indexed = indexar_pasajes_fuente(user, proyecto.id, fuente.id)
        assert indexed["indexed_passages"] >= 1
        resultados = buscar_pasajes_fuente(user, proyecto.id, "resultados", limit=5)
        assert resultados["search_status"] == "CANDIDATES_ONLY"
        assert resultados["results"]
        assert resultados["results"][0]["physical_page"] is None
        assert resultados["results"][0]["segment_id"] is not None
        assert "locator" in resultados["results"][0]
        assert not (media_root / "must-not-be-used").exists()

    assert SourcePassage.objects.filter(segment__source_id=pending["source_id"]).exists()
    assert SegmentoFuente.objects.filter(source_id=pending["source_id"], text_sha256__isnull=False).exists()


def test_xlsx_records_formula_and_cached_value_without_recalculation(context):
    user, _, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        pending = subir_fuente_pendiente(user, proyecto.id, "Planilla", SimpleUploadedFile("datos.xlsx", _xlsx()))
        assert ejecutar_siguiente_trabajo_documental() is True
    fuente = DocumentoFuente.objects.get(pk=pending["source_id"])
    formula_cell = next(cell for segment in fuente.segments.all() for cell in segment.metadata_json["cells"]
                        if cell["cell"] == "C2")
    assert formula_cell["value_or_formula"] == "=B2/A2"
    assert formula_cell["is_formula"] is True
    assert formula_cell["cached_value_available"] is False
    assert fuente.extraction_details_json["formula_values_recalculated"] is False


def test_multiformat_upload_rejects_unsupported_and_malformed_package(context, tmp_path):
    user, _, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        with pytest.raises(ErrorDominio) as unsupported:
            subir_fuente_pendiente(user, proyecto.id, "CSV", SimpleUploadedFile("datos.csv", b"a,b"))
        assert unsupported.value.code == "UNSUPPORTED_FORMAT"

        pending = subir_fuente_pendiente(user, proyecto.id, "No es OOXML", SimpleUploadedFile("mal.docx", b"PKbroken"))
        assert ejecutar_siguiente_trabajo_documental() is True
        fuente = DocumentoFuente.objects.get(pk=pending["source_id"])
        source_job = fuente.document_jobs.get()
        assert source_job.status == "FAILED"
        assert source_job.error_code == "INVALID_DOCUMENT"


def test_multiformat_source_and_segments_remain_project_scoped(context, tmp_path):
    user, outsider, proyecto, media_root = context
    with override_settings(MEDIA_ROOT=media_root):
        pending = subir_fuente_pendiente(user, proyecto.id, "Archivo", SimpleUploadedFile("archivo.docx", _docx()))
        assert ejecutar_siguiente_trabajo_documental() is True
    with pytest.raises(ErrorDominio) as denied:
        listar_segmentos_fuente(outsider, proyecto.id, pending["source_id"])
    assert denied.value.code == "NOT_FOUND"

    client = Client()
    client.force_login(user)
    respuesta = client.get(f"/api/v1/projects/{proyecto.id}/sources/{pending['source_id']}/segments")
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] > 0


def test_passage_database_constraint_requires_exactly_one_source_locator(context):
    user, _, proyecto, _ = context
    fuente = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, record_provider="",
        metadata_origin=DocumentoFuente.MetadataOrigin.USER_UPLOADED_FILE,
        title="Localizador", storage_key="sources/example.docx", sha256="a" * 64,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        imported_by=user,
    )
    excerpt = ExtractoFuente.objects.create(
        source=fuente, chunk_no=1, page_no=1, text="Página original",
        text_sha256=hashlib.sha256("Página original".encode("utf-8")).hexdigest(),
    )
    segmento = SegmentoFuente.objects.create(
        source=fuente, sequence_no=1, kind=SegmentoFuente.Kind.PARAGRAPH,
        locator_json={"paragraph": 1}, text="Párrafo original",
        text_sha256=hashlib.sha256("Párrafo original".encode("utf-8")).hexdigest(),
        extraction_method="PYTHON_DOCX", extraction_version="test",
    )
    common = {"start_char": 0, "text": "pasaje", "text_sha256": hashlib.sha256(b"pasaje").hexdigest(),
              "embedding": [0.0] * 384, "embedding_model": "test"}
    with pytest.raises(IntegrityError), transaction.atomic():
        SourcePassage.objects.create(**common)
    with pytest.raises(IntegrityError), transaction.atomic():
        SourcePassage.objects.create(**common, excerpt=excerpt, segment=segmento)


def test_resubida_pdf_duplicado_fallido_actualiza_modo_y_limpia_error(context):
    user, _, proyecto, media_root = context
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    with override_settings(MEDIA_ROOT=media_root):
        with (
            patch("thesis.servicios.fuentes.extraer_paginas", return_value=(1, [(1, "Texto página 1 para probar reintento.")])),
            patch(
                "thesis.servicios.fuentes.extraer_paginas_pdf_estructuradas",
                side_effect=ErrorDominio("PDF_LAYOUT_UNAVAILABLE", "Sin Docling"),
            ),
        ):
            inicial = subir_fuente_pendiente(
                user, proyecto.id, "PDF Layout", SimpleUploadedFile("dup.pdf", pdf_bytes, content_type="application/pdf"),
                pdf_text_mode="LAYOUT", pdf_layout_pages="1",
            )
            assert ejecutar_siguiente_trabajo_documental() is True
            fuente = DocumentoFuente.objects.get(pk=inicial["source_id"])
            assert fuente.verification_status == DocumentoFuente.Status.PENDING_EXTRACTION
            assert fuente.extraction_state == DocumentoFuente.ExtractionState.FAILED
            assert fuente.extraction_details_json["pdf_text_mode"] == "LAYOUT"
            assert fuente.extraction_details_json["last_error_code"] == "PDF_LAYOUT_UNAVAILABLE"

        reintento = subir_fuente_pendiente(
            user, proyecto.id, "PDF Rápido", SimpleUploadedFile("dup.pdf", pdf_bytes, content_type="application/pdf"),
            pdf_text_mode="READING_ORDER",
        )
        fuente.refresh_from_db()
        assert reintento["source_id"] == str(fuente.id)
        assert reintento["upload_status"] == "PDF_QUEUED"
        assert fuente.extraction_state == DocumentoFuente.ExtractionState.QUEUED
        assert fuente.extraction_details_json["pdf_text_mode"] == "READING_ORDER"
        assert "last_error_code" not in fuente.extraction_details_json

        with patch(
            "thesis.servicios.fuentes.extraer_paginas",
            return_value=(1, [(1, "Texto recuperado en READING_ORDER con evidencia.")]),
        ):
            assert ejecutar_siguiente_trabajo_documental() is True
        fuente.refresh_from_db()
        assert fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED
        assert fuente.excerpts.count() == 1


def test_ocr_pagina_vacia_actualiza_ocr_required_pages_a_cero(context):
    from thesis.servicios.trabajos_documentales import encolar_documento_trabajo
    from thesis.models import DocumentJob

    user, _, proyecto, media_root = context
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    with override_settings(MEDIA_ROOT=media_root):
        with patch(
            "thesis.servicios.fuentes.extraer_paginas",
            return_value=(2, [(1, "Página 1 con texto digital válido.")]),
        ):
            inicial = subir_fuente_pendiente(
                user, proyecto.id, "PDF Mixto", SimpleUploadedFile("mixto.pdf", pdf_bytes, content_type="application/pdf"),
            )
            assert ejecutar_siguiente_trabajo_documental() is True

        fuente = DocumentoFuente.objects.get(pk=inicial["source_id"])
        assert fuente.verification_status == DocumentoFuente.Status.OCR_REQUIRED
        assert fuente.extraction_details_json["ocr_required_pages"] == 1

        encolar_documento_trabajo(user, proyecto.id, fuente.id, DocumentJob.Kind.OCR, parameters={"pages": [2]})
        with (
            patch("thesis.servicios.fuentes.crear_pdf_con_busqueda", side_effect=lambda src, dst, **kw: (dst.write_bytes(pdf_bytes), {"engine": "OCRmyPDF"})[1]),
            patch("thesis.servicios.fuentes.extraer_paginas", return_value=(2, [(1, "Página 1 con texto digital válido.")])),
        ):
            assert ejecutar_siguiente_trabajo_documental() is True

        fuente.refresh_from_db()
        assert fuente.extraction_details_json["ocr_empty_pages"] == [2]
        assert fuente.extraction_details_json["ocr_pages_remaining"] == []
        assert fuente.extraction_details_json["ocr_required_pages"] == 0
