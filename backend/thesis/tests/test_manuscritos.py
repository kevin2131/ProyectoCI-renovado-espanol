import hashlib
from io import BytesIO
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from thesis.integraciones.docx import inspeccionar_docx
from thesis.models import ManuscriptDocument
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.manuscritos import obtener_manuscrito, listar_manuscrito_citas, leer_manuscrito_seccion, subir_docx_pendiente
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.trabajos_documentales import ejecutar_siguiente_trabajo_documental


def sample_docx() -> bytes:
    documento = Document()
    documento.add_paragraph("Esta es una idea propia (Autor, 2020), escrita solo como texto.")
    parrafo = documento.add_paragraph("Cita estructurada: ")
    campo = OxmlElement("w:fldSimple")
    campo.set(qn("w:instr"), "CITATION Smith2021 \\p 15")
    run = OxmlElement("w:r")
    texto = OxmlElement("w:t")
    texto.text = "(Smith, 2021, p. 15)"
    run.append(texto)
    campo.append(run)
    parrafo._p.append(campo)
    zotero = OxmlElement("w:fldSimple")
    zotero.set(qn("w:instr"), 'ADDIN ZOTERO_ITEM CSL_CITATION {"citationItems":[{"id":42,"locator":"7","label":"page"}]}')
    run2 = OxmlElement("w:r")
    text2 = OxmlElement("w:t")
    text2.text = "(Doe, 2022, p. 7)"
    run2.append(text2)
    zotero.append(run2)
    parrafo._p.append(zotero)
    salida = BytesIO()
    documento.save(salida)
    return salida.getvalue()


@pytest.fixture
def context(db):
    user = get_user_model().objects.create_user(email="docx@example.org", password="test-pass", display_name="Ana")
    other = get_user_model().objects.create_user(email="other-docx@example.org", password="test-pass", display_name="Otra")
    return user, other, crear_proyecto(user, "Tesis DOCX")


@pytest.mark.django_db(transaction=True)
def test_docx_fields_and_conversion_are_kept_separate(context, tmp_path):
    user, other, proyecto = context
    contenido = sample_docx()
    with override_settings(
        MEDIA_ROOT=tmp_path,
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
    ):
        resultado = subir_docx_pendiente(user, proyecto.id, "Capítulo de Ana", SimpleUploadedFile("chapter.docx", contenido))
        assert resultado["upload_status"] == "DOCX_QUEUED"
        assert ejecutar_siguiente_trabajo_documental() is True
        trabajo = ManuscriptDocument.objects.get(pk=resultado["manuscript_id"]).document_jobs.get()
        assert trabajo.status == "SUCCEEDED", trabajo.error_message
        detail = obtener_manuscrito(user, proyecto.id, resultado["manuscript_id"])
        from thesis.servicios.almacenamiento_archivos import abrir_archivo

        with abrir_archivo(ManuscriptDocument.objects.get(pk=resultado["manuscript_id"]).storage_key) as stored:
            assert stored.read() == contenido
        assert resultado["sha256"] == hashlib.sha256(contenido).hexdigest()
        duplicate = subir_docx_pendiente(user, proyecto.id, "Repetido", SimpleUploadedFile("chapter.docx", contenido))
        assert list(tmp_path.iterdir()) == []
    assert duplicate["upload_status"] == "DUPLICATE_DOCX"
    assert detail["citation_count"] == 2
    assert "idea propia" in detail["markdown"]
    assert {citation["kind"] for citation in detail["citations"]} == {"WORD", "ZOTERO"}
    assert detail["citations"][1]["citation_items"][0]["locator"] == "7"
    assert all(citation["verified_against_source"] is False for citation in detail["citations"])
    section = leer_manuscrito_seccion(user, proyecto.id, resultado["manuscript_id"], offset=0, limit=12)
    assert section["markdown"] == detail["markdown"][:12]
    assert section["next_offset"] == 12
    citations_page = listar_manuscrito_citas(user, proyecto.id, resultado["manuscript_id"], limit=1)
    assert citations_page["total_citations"] == 2
    assert len(citations_page["citations"]) == 1
    with pytest.raises(ErrorDominio) as denied:
        obtener_manuscrito(other, proyecto.id, resultado["manuscript_id"])
    assert denied.value.code == "NOT_FOUND"


def test_docx_api_and_invalid_archive(context, tmp_path):
    user, _, proyecto = context
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    with override_settings(MEDIA_ROOT=tmp_path):
        respuesta = client.post(
            f"/api/v1/projects/{proyecto.id}/manuscripts/upload",
            {"label": "Borrador", "file": SimpleUploadedFile("chapter.docx", sample_docx())},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert respuesta.status_code == 202, respuesta.content
        assert respuesta.json()["job"]["status"] == "QUEUED"
        with patch("thesis.servicios.manuscritos.convertir_docx", return_value="Borrador convertido"), \
             patch("thesis.servicios.manuscritos.inspeccionar_docx", return_value=[]):
            assert ejecutar_siguiente_trabajo_documental() is True
        assert client.get(f"/api/v1/projects/{proyecto.id}/manuscripts").json()[0]["processing_status"] == "READY"
        invalid = client.post(
            f"/api/v1/projects/{proyecto.id}/manuscripts/upload",
            {"label": "Falso", "file": SimpleUploadedFile("fake.docx", b"not an archive")},
            HTTP_X_CSRFTOKEN=csrf,
        )
    assert invalid.status_code == 422
    assert ManuscriptDocument.objects.filter(project=proyecto).count() == 1
