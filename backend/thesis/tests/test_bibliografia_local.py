import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.core.files.storage import storages
from django.test import override_settings

from thesis.integraciones.bibliografia_local import (
    MOTOR_BIBLIOGRAFICO,
    VERSION_MOTOR_BIBLIOGRAFICO,
    _normalizar_referencia,
    analizar_paginas_bibliografia,
    extraer_referencias_locales,
    extraer_referencias_pdfplumber,
    metadatos_pdf_candidatos,
)
from thesis.models import (
    DocumentoFuente, ExtractoFuente, ProjectParticipant,
    SourceBibliographyAnalysis, SourceBibliographyReview,
    SourceBibliographyLookup, SourceBibliographyDecision,
)
from thesis.servicios.almacenamiento_archivos import guardar_bytes
from thesis.servicios.bibliografia import (
    _cotejar_referencias_crossref, _sha256_json, analizar_fuente_bibliografia,
    confirmar_ficha_bibliografica_fuente, crear_revision_bibliografia,
    listar_revisiones_bibliografia, obtener_fuente_bibliografia,
    cotejar_revision_bibliografica, listar_cotejos_bibliografia,
    crear_decision_cotejo_bibliografico,
)
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto


@pytest.fixture
def context(db, tmp_path, monkeypatch):
    user = get_user_model().objects.create_user(email="bibliography@example.org", password="pass", display_name="Ana")
    other = get_user_model().objects.create_user(email="other-bibliography@example.org", password="pass", display_name="Otra")
    project = crear_proyecto(user, "Bibliografía")
    content = b"%PDF-local-bibliography-fixture"
    source = DocumentoFuente.objects.create(
        project=project, kind=DocumentoFuente.Kind.UPLOAD, title="Etiqueta de usuario",
        authors_json=[], storage_key=f"sources/{project.id}/bibliography.pdf",
        sha256=hashlib.sha256(content).hexdigest(), mime_type="application/pdf", page_count=3,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        extraction_method=DocumentoFuente.ExtractionMethod.POPPLER,
    )
    storage_root = tmp_path / "media-must-not-be-used"
    guardar_bytes(source.storage_key, content)
    texto = (
        "Contexto antes de la bibliografía.\nReferencias\n"
        "[1] Smith, A. (2020). A traceable title for local review.\n"
        "Continúa la referencia. Journal de ensayo, 1(2), 1-10.\nAgradecimientos\n"
    )
    ExtractoFuente.objects.create(
        source=source, chunk_no=1, page_no=2, text=texto,
        text_sha256=hashlib.sha256(texto.encode("utf-8")).hexdigest(),
    )
    return user, other, project, source, storage_root


def _crear_analisis(source, *, references=None, section_found=True):
    payload = {"source_id": str(source.pk), "references": references or [], "section_found": section_found}
    output_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return SourceBibliographyAnalysis.objects.create(
        source=source, input_sha256=source.derived_sha256 or source.sha256,
        engine=MOTOR_BIBLIOGRAFICO, engine_version=VERSION_MOTOR_BIBLIOGRAFICO,
        output_sha256=output_hash, extracted_title="", extracted_authors_json=[],
        metadata_origin="PDF_INFO", analysis_details_json={"section_found": section_found},
        references_json=references or [], api_requests_json=[],
    )


def test_local_parser_keeps_physical_page_raw_text_and_avoids_doi_as_numbered_marker():
    pages = [
        (3, "Referencias\nApellido, A. (2020). A title.\nhttps://doi.org/10.1234/example.\n"),
        (4, "Author, B. (2021). Another title.\n"),
    ]
    result = extraer_referencias_locales(pages)
    assert result["section_found"] is True
    assert len(result["references"]) == 2
    assert result["references"][0]["physical_page"] == 3
    assert result["references"][0]["physical_pages"] == [3]
    assert result["references"][0]["doi"] == "10.1234/example"
    assert "https://doi.org/10.1234/example" in result["references"][0]["raw_text"]
    assert result["references"][1]["physical_page"] == 4
    assert result["references"][0]["boundary_confidence"] == "HEURISTIC"
    assert result["references"][0]["context_before"] == "Referencias"
    assert "Author, B." in result["references"][0]["context_after"]
    assert "REFERENCE_BOUNDARIES_HEURISTIC" in result["warnings"]


def test_local_parser_keeps_multiline_physical_pages_and_nearby_context_uncertain():
    result = extraer_referencias_locales([
        (14, "Referencias\n[1] Smith, A. (2020). A multi-line reference title that continues\n"),
        (15, "in another physical page. Journal of Tests, 4(2), 1-5.\n"
             "[2] Jones, B. (2021). A second long reference title.\nAgradecimientos\n"),
    ])
    assert len(result["references"]) == 2
    first = result["references"][0]
    assert first["physical_page"] == 14
    assert first["physical_pages"] == [14, 15]
    assert "continues" in first["raw_text"]
    assert "another physical page" in first["raw_text"]
    assert "[2] Jones" in first["context_after"]
    assert first["boundary_confidence"] == "HEURISTIC"
    assert first["verified_against_original"] is False


def test_bibliography_page_analyzer_uses_provided_extracted_text(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "thesis.integraciones.bibliografia_local.extraer_paginas",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("no debe releer el texto del PDF")),
    )
    monkeypatch.setattr(
        "thesis.integraciones.bibliografia_local.metadatos_pdf_candidatos",
        lambda _path: {"title": "", "authors": [], "origin": "PDF_INFO", "warnings": []},
    )
    salida = analizar_paginas_bibliografia(
        tmp_path / "original.pdf",
        [(6, "Contexto previo.\nReferencias\nSmith, A. (2020). A complete extracted reference title.\n")],
        12,
    )
    assert salida["physical_page_count"] == 12
    assert salida["section_start_page"] == 6
    assert salida["references"][0]["physical_page"] == 6


def test_bibliography_page_analyzer_does_not_reread_pdf_layout(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "thesis.integraciones.bibliografia_local.metadatos_pdf_candidatos",
        lambda _path: {"title": "", "authors": [], "origin": "PDF_INFO", "warnings": []},
    )
    monkeypatch.setattr(
        "thesis.integraciones.bibliografia_local.extraer_referencias_pdfplumber",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("no debe reextraer el PDF")),
    )
    salida = analizar_paginas_bibliografia(
        tmp_path / "original.pdf", [(9, "Texto general con References mencionado en una frase.")], 12,
    )
    assert salida["section_found"] is False
    assert salida["references"] == []
    assert salida["physical_page_count"] == 12


def test_local_parser_rejoins_a_doi_split_at_a_physical_line_end():
    result = extraer_referencias_locales([
        (51, "Referencias\nApellido, A. (2020). A title. doi:10.1007/s10639-\n019-09998-w\n"),
    ])
    assert len(result["references"]) == 1
    assert result["references"][0]["doi"] == "10.1007/s10639-019-09998-w"


def test_local_parser_marks_missing_section_without_fabricating_references():
    result = extraer_referencias_locales([(1, "Sin bibliografía en el documento")])
    assert result == {
        "section_found": False, "section_start_page": None, "references": [],
        "warnings": ["NO_BIBLIOGRAPHY_SECTION"],
    }


def test_local_parser_extracts_author_year_style_without_parentheses():
    reference = _normalizar_referencia(
        ["Smith, J. 2020. A title. Journal 5, pages 1-10."], [9], 1,
    )
    assert reference["year"] == "2020"
    assert reference["title"] == "A title"


def test_pdfplumber_fallback_keeps_column_and_physical_page(monkeypatch, tmp_path):
    class Crop:
        def __init__(self, lines):
            self.lines = lines

        def extract_text_lines(self, **_kwargs):
            return self.lines

    class Page:
        width = 600
        height = 800
        page_number = 7

        def crop(self, bbox):
            is_left = bbox[2] == self.width / 2
            return Crop([
                {"text": "References", "top": 20, "bottom": 28},
            ] if is_left else [
                {"text": "Smith, J. 2020. A complete first citation title.", "top": 40, "bottom": 48},
                {"text": "Jones, A. 2021. A complete second citation title.", "top": 100, "bottom": 108},
            ])

    class Pdf:
        pages = [Page() for _ in range(7)]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setitem(sys.modules, "pdfplumber", SimpleNamespace(open=lambda _path: Pdf()))
    result = extraer_referencias_pdfplumber(tmp_path / "sample.pdf", {7})
    assert result["section_found"] is True
    assert result["section_start_page"] == 7
    assert len(result["references"]) == 2
    assert [row["physical_page"] for row in result["references"]] == [7, 7]
    assert [row["physical_columns"] for row in result["references"]] == [["right"], ["right"]]


def test_pdfplumber_fallback_recovers_cogwriter_two_column_bibliography():
    root = Path(__file__).resolve().parents[3]
    path = root / "docs/antecedentes_descargados/INT3_CogWriter_Cognitive_Writing_2025.pdf"
    result = extraer_referencias_pdfplumber(path, {9})
    assert result["section_found"] is True
    assert result["section_start_page"] == 9
    assert len(result["references"]) >= 40
    assert all(row["layout_origin"] == "pdfplumber_column_crop" for row in result["references"])
    assert any("right" in row["physical_columns"] and row["physical_page"] == 9 for row in result["references"])
    assert max(row["physical_page"] for row in result["references"]) == 12


def test_local_bibliography_is_cached_by_hash_and_extractor_version(context):
    user, other, project, source, root = context
    salida = {
        "engine": MOTOR_BIBLIOGRAFICO, "engine_version": VERSION_MOTOR_BIBLIOGRAFICO,
        "physical_page_count": 3, "extracted_title": "PDF info title",
        "extracted_authors": ["Author Candidate"], "metadata_origin": "PDF_INFO",
        "section_found": True, "section_start_page": 2,
        "references": [{
            "reference_id": "ref-0001", "physical_page": 2, "physical_pages": [2],
            "raw_text": "Author, A. (2020). Verified title.", "title": "Verified title",
            "authors": ["Author, A."], "year": "2020", "doi": None,
            "verified_against_original": False, "registry_match": {"status": "NOT_CHECKED"},
        }],
        "warnings": [], "cover_metadata_verified": False, "references_verified": False,
    }
    with override_settings(
        MEDIA_ROOT=root,
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
    ):
        # Persist the fixture into the active in-memory backend after the setting
        # switch so the service and test share the same storage instance.
        guardar_bytes(source.storage_key, b"%PDF-local-bibliography-fixture", almacenamiento=storages["default"])
        with patch("thesis.servicios.bibliografia.analizar_paginas_bibliografia", return_value=salida) as analizar:
            resultado = analizar_fuente_bibliografia(user, project.id, source.id)
            otra_vez = analizar_fuente_bibliografia(user, project.id, source.id)
            assert not root.exists()

    analizar.assert_called_once()
    assert resultado["analysis_status"] == "ANALYZED"
    assert resultado["engine"] == MOTOR_BIBLIOGRAFICO
    assert "tei_xml" not in resultado and "tei_sha256" not in resultado
    assert resultado["verification_level"] == "MACHINE_EXTRACTED_UNVERIFIED"
    assert resultado["references"][0]["physical_page"] == 2
    assert analizar.call_args.args[1] == [(2, "Contexto antes de la bibliografía.\nReferencias\n[1] Smith, A. (2020). A traceable title for local review.\nContinúa la referencia. Journal de ensayo, 1(2), 1-10.\nAgradecimientos\n")]
    texto_reconstruido = "\n".join(texto for _, texto in analizar.call_args.args[1])
    assert resultado["analysis_details"]["extracted_text_sha256"] == hashlib.sha256(texto_reconstruido.encode("utf-8")).hexdigest()
    assert resultado["analysis_details"]["extracted_excerpt_manifest_sha256"]
    assert resultado["analysis_details"]["extracted_excerpt_count"] == 1
    registro = SourceBibliographyAnalysis.objects.get(source=source, engine_version=VERSION_MOTOR_BIBLIOGRAFICO)
    assert registro.output_sha256 == _sha256_json({
        **salida,
        "api_requests": [],
        "analysis_details": registro.analysis_details_json,
    })
    assert resultado["references_verified"] is False
    assert otra_vez["analysis_status"] == "ALREADY_ANALYZED"
    assert SourceBibliographyAnalysis.objects.filter(source=source).count() == 1
    assert DocumentoFuente.objects.get(pk=source.pk).title == "Etiqueta de usuario"

    with pytest.raises(ErrorDominio) as denied:
        obtener_fuente_bibliografia(other, project.id, source.id)
    assert denied.value.code == "NOT_FOUND"


def test_suggestion_review_is_append_only_hashed_and_idempotent(context):
    user, other, project, source, _ = context
    reference = {
        "reference_id": "ref-0001", "physical_page": 2, "physical_pages": [2],
        "raw_text": "[1] Smith, A. (2020). A traceable title for local review.",
        "verified_against_original": False,
    }
    analysis = _crear_analisis(source, references=[reference])
    entrada = {
        "input_sha256": analysis.input_sha256, "output_sha256": analysis.output_sha256,
        "reference_id": "ref-0001", "excerpt_id": None, "excerpt_sha256": None,
        "start_char": None, "end_char": None, "reviewed_text": reference["raw_text"],
        "idempotency_key": uuid4(),
    }
    primera = crear_revision_bibliografia(user, project.id, source.id, **entrada)
    repetida = crear_revision_bibliografia(user, project.id, source.id, **entrada)
    assert primera["decision"] == "SELECTED"
    assert primera["physical_pages"] == [2]
    assert primera["verification_level"] == "HUMAN_TEXT_REVIEW_UNVERIFIED"
    assert repetida["review_id"] == primera["review_id"]
    assert repetida["idempotent_replay"] is True
    assert SourceBibliographyReview.objects.filter(source=source).count() == 1
    assert SourceBibliographyAnalysis.objects.get(pk=analysis.pk).references_json == [reference]
    assert SourceBibliographyAnalysis.objects.get(pk=analysis.pk).output_sha256 == analysis.output_sha256

    segunda = crear_revision_bibliografia(
        user, project.id, source.id,
        **{**entrada, "reviewed_text": "Una corrección posterior", "idempotency_key": uuid4()},
    )
    assert segunda["review_id"] != primera["review_id"]
    assert SourceBibliographyReview.objects.filter(source=source).count() == 2
    assert SourceBibliographyReview.objects.get(pk=primera["review_id"]).reviewed_text == reference["raw_text"]

    with pytest.raises(ErrorDominio) as reused_key:
        crear_revision_bibliografia(user, project.id, source.id, **{**entrada, "reviewed_text": "Texto distinto"})
    assert reused_key.value.code == "VERSION_CONFLICT"
    with pytest.raises(ErrorDominio) as stale_output:
        crear_revision_bibliografia(
            user, project.id, source.id,
            **{**entrada, "output_sha256": "0" * 64, "idempotency_key": uuid4()},
        )
    assert stale_output.value.code == "VERSION_CONFLICT"
    with pytest.raises(ErrorDominio) as outsider:
        listar_revisiones_bibliografia(
            other, project.id, source.id, input_sha256=analysis.input_sha256,
            output_sha256=analysis.output_sha256,
        )
    assert outsider.value.code == "NOT_FOUND"


def test_review_rejects_candidate_with_physical_page_outside_original_pdf(context):
    user, _, project, source, _ = context
    analysis = _crear_analisis(source, references=[{
        "reference_id": "ref-out-of-range", "physical_page": 4, "physical_pages": [4],
        "raw_text": "A. Smith (2020). A candidate outside this three-page PDF.",
    }])
    with pytest.raises(ErrorDominio) as invalid_page:
        crear_revision_bibliografia(
            user, project.id, source.id, input_sha256=analysis.input_sha256,
            output_sha256=analysis.output_sha256, reference_id="ref-out-of-range",
            excerpt_id=None, excerpt_sha256=None, start_char=None, end_char=None,
            reviewed_text="A. Smith (2020). A candidate outside this three-page PDF.",
            idempotency_key=uuid4(),
        )
    assert invalid_page.value.code == "INTEGRITY_ERROR"
    assert SourceBibliographyReview.objects.filter(source=source).count() == 0


def test_analysis_rejects_tampered_extracted_text_hash(context):
    user, _, project, source, _ = context
    excerpt = source.excerpts.first()
    excerpt.text += " texto alterado después de extraer"
    excerpt.save(update_fields=["text"])

    with pytest.raises(ErrorDominio) as tampered:
        analizar_fuente_bibliografia(user, project.id, source.id)
    assert tampered.value.code == "INTEGRITY_ERROR"
    assert SourceBibliographyAnalysis.objects.filter(source=source).count() == 0


def test_analysis_cache_rejects_changed_excerpts_even_with_a_valid_new_excerpt_hash(context):
    user, _, project, source, _ = context
    salida = {
        "engine": MOTOR_BIBLIOGRAFICO, "engine_version": VERSION_MOTOR_BIBLIOGRAFICO,
        "physical_page_count": 3, "extracted_title": "", "extracted_authors": [],
        "metadata_origin": "PDF_INFO", "section_found": True, "section_start_page": 2,
        "references": [], "warnings": [], "cover_metadata_verified": False, "references_verified": False,
    }
    with patch("thesis.servicios.bibliografia.analizar_paginas_bibliografia", return_value=salida):
        analizar_fuente_bibliografia(user, project.id, source.id)

    excerpt = source.excerpts.first()
    excerpt.text += " alteración posterior con SHA actualizado"
    excerpt.text_sha256 = hashlib.sha256(excerpt.text.encode("utf-8")).hexdigest()
    excerpt.save(update_fields=["text", "text_sha256"])
    with pytest.raises(ErrorDominio) as changed:
        analizar_fuente_bibliografia(user, project.id, source.id)
    assert changed.value.code == "INTEGRITY_ERROR"


def test_manual_review_uses_excerpt_hash_offsets_and_physical_page(context):
    user, _, project, source, _ = context
    excerpt = source.excerpts.get(page_no=2)
    excerpt.text = "📚 " + excerpt.text
    excerpt.text_sha256 = hashlib.sha256(excerpt.text.encode("utf-8")).hexdigest()
    excerpt.save(update_fields=["text", "text_sha256"])
    analysis = _crear_analisis(source, references=[], section_found=False)
    start = excerpt.text.index("Smith, A.")
    end = excerpt.text.index("\n", start)
    revision = crear_revision_bibliografia(
        user, project.id, source.id, input_sha256=analysis.input_sha256,
        output_sha256=analysis.output_sha256, reference_id=None,
        excerpt_id=excerpt.pk, excerpt_sha256=excerpt.text_sha256,
        start_char=start, end_char=end,
        reviewed_text="Smith, A. (2020). Texto corregido manualmente con procedencia.",
        idempotency_key=uuid4(),
    )
    assert revision["decision"] == "CORRECTED"
    assert revision["physical_page"] == 2
    assert revision["excerpt_id"] == excerpt.pk
    assert revision["excerpt_sha256"] == excerpt.text_sha256
    assert revision["start_char"] == start
    assert revision["end_char"] == end
    assert revision["original_text"] == excerpt.text[start:end]
    assert revision["reviewed_text"].startswith("Smith, A. (2020). Texto corregido")
    assert revision["verification_level"] == "HUMAN_TEXT_REVIEW_UNVERIFIED"

    with pytest.raises(ErrorDominio) as bad_hash:
        crear_revision_bibliografia(
            user, project.id, source.id, input_sha256=analysis.input_sha256,
            output_sha256=analysis.output_sha256, reference_id=None,
            excerpt_id=excerpt.pk, excerpt_sha256="0" * 64,
            start_char=start, end_char=end, reviewed_text="No guardar",
            idempotency_key=uuid4(),
        )
    assert bad_hash.value.code == "VERSION_CONFLICT"


def test_review_read_is_project_scoped_and_create_is_owner_only(context):
    user, other, project, source, _ = context
    analysis = _crear_analisis(source, references=[], section_found=False)
    advisor = get_user_model().objects.create_user(email="advisor@example.org", password="pass", display_name="Asesor")
    ProjectParticipant.objects.create(project=project, user=advisor, role=ProjectParticipant.Role.ADVISOR)
    revision = crear_revision_bibliografia(
        user, project.id, source.id, input_sha256=analysis.input_sha256,
        output_sha256=analysis.output_sha256, reference_id=None,
        excerpt_id=source.excerpts.first().pk, excerpt_sha256=source.excerpts.first().text_sha256,
        start_char=0, end_char=10, reviewed_text="Contexto editado", idempotency_key=uuid4(),
    )
    visibles = listar_revisiones_bibliografia(
        advisor, project.id, source.id, input_sha256=analysis.input_sha256,
        output_sha256=analysis.output_sha256,
    )
    assert visibles["total"] == 1
    assert visibles["reviews"][0]["review_id"] == revision["review_id"]
    with pytest.raises(ErrorDominio) as advisor_denied:
        crear_revision_bibliografia(
            advisor, project.id, source.id, input_sha256=analysis.input_sha256,
            output_sha256=analysis.output_sha256, reference_id=None,
            excerpt_id=None, excerpt_sha256=None, start_char=None, end_char=None,
            reviewed_text="No permitido", idempotency_key=uuid4(),
        )
    assert advisor_denied.value.code == "NOT_FOUND"
    with pytest.raises(ErrorDominio) as outsider_denied:
        crear_revision_bibliografia(
            other, project.id, source.id, input_sha256=analysis.input_sha256,
            output_sha256=analysis.output_sha256, reference_id=None,
            excerpt_id=None, excerpt_sha256=None, start_char=None, end_char=None,
            reviewed_text="No permitido", idempotency_key=uuid4(),
        )
    assert outsider_denied.value.code == "NOT_FOUND"


def test_bibliography_review_rejects_stale_analysis_and_ocr_pending(context):
    user, _, project, source, _ = context
    analysis = _crear_analisis(source, references=[], section_found=False)
    with pytest.raises(ErrorDominio) as stale:
        crear_revision_bibliografia(
            user, project.id, source.id, input_sha256="0" * 64,
            output_sha256=analysis.output_sha256, reference_id=None,
            excerpt_id=None, excerpt_sha256=None, start_char=None, end_char=None,
            reviewed_text="No guardar", idempotency_key=uuid4(),
        )
    assert stale.value.code == "VERSION_CONFLICT"
    source.verification_status = DocumentoFuente.Status.OCR_REQUIRED
    source.extraction_state = DocumentoFuente.ExtractionState.NO_TEXT
    source.save(update_fields=["verification_status", "extraction_state"])
    with pytest.raises(ErrorDominio) as pending:
        analizar_fuente_bibliografia(user, project.id, source.id)
    assert pending.value.code == "OCR_REQUIRED"


def test_api_reviews_require_csrf_and_preserve_project_permissions(context):
    from django.test import Client

    user, other, project, source, _ = context
    reference = {"reference_id": "ref-api", "physical_page": 2, "physical_pages": [2],
                 "raw_text": "Smith, A. (2020). API contract reference title."}
    analysis = _crear_analisis(source, references=[reference])
    url = f"/api/v1/projects/{project.id}/sources/{source.id}/bibliography/reviews"
    body = {
        "input_sha256": analysis.input_sha256, "output_sha256": analysis.output_sha256,
        "reference_id": "ref-api", "reviewed_text": reference["raw_text"],
        "idempotency_key": str(uuid4()),
    }
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.get("/api/v1/auth/session/")
    csrf = client.cookies["csrftoken"].value
    sin_csrf = client.post(url, data=json.dumps(body), content_type="application/json")
    assert sin_csrf.status_code == 403
    creada = client.post(
        url, data=json.dumps(body), content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert creada.status_code == 201
    assert creada.json()["verification_level"] == "HUMAN_TEXT_REVIEW_UNVERIFIED"
    parametros = f"?input_sha256={analysis.input_sha256}&output_sha256={analysis.output_sha256}"
    assert client.get(url + parametros).json()["total"] == 1

    client.force_login(other)
    assert client.get(url + parametros).status_code == 404
    denegada = client.post(
        url, data=json.dumps(body), content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert denegada.status_code == 404

    client.force_login(user)
    otro_proyecto = crear_proyecto(user, "Otro proyecto")
    ruta_proyecto_cruzado = (
        f"/api/v1/projects/{otro_proyecto.id}/sources/{source.id}/bibliography/reviews{parametros}"
    )
    assert client.get(ruta_proyecto_cruzado).status_code == 404


@pytest.mark.django_db(transaction=True)
def test_mcp_review_tools_share_domain_permissions_and_idempotency(context, monkeypatch):
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp_server.server import app
    from django.db import connections
    from thesis.servicios.autenticacion_mcp import emitir_token

    user, _, project, source, _ = context
    reference = {
        "reference_id": "ref-mcp", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). MCP reference selection remains unverified.",
    }
    analysis = _crear_analisis(source, references=[reference])
    tool_guardar = app._tool_manager._tools["guardar_revision_referencia_bibliografica"].fn
    tool_listar = app._tool_manager._tools["listar_revisiones_referencia_bibliografica"].fn
    clave = str(uuid4())
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(user))

    creada = tool_guardar(
        project_id=str(project.id), source_id=str(source.id),
        input_sha256=analysis.input_sha256, output_sha256=analysis.output_sha256,
        reference_id="ref-mcp", reviewed_text=reference["raw_text"], idempotency_key=clave,
    )
    connections["default"].ensure_connection()
    replay = tool_guardar(
        project_id=str(project.id), source_id=str(source.id),
        input_sha256=analysis.input_sha256, output_sha256=analysis.output_sha256,
        reference_id="ref-mcp", reviewed_text=reference["raw_text"], idempotency_key=clave,
    )
    connections["default"].ensure_connection()
    assert creada["verification_level"] == "HUMAN_TEXT_REVIEW_UNVERIFIED"
    assert replay["review_id"] == creada["review_id"]
    assert replay["idempotent_replay"] is True
    listado = tool_listar(
        project_id=str(project.id), source_id=str(source.id),
        input_sha256=analysis.input_sha256, output_sha256=analysis.output_sha256,
    )
    connections["default"].ensure_connection()
    assert listado["total"] == 1

    otro = get_user_model().objects.create_user(email="mcp-review-outsider@example.org", password="pass")
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(otro))
    connections["default"].ensure_connection()
    with pytest.raises(ToolError, match="NOT_FOUND"):
        tool_guardar(
            project_id=str(project.id), source_id=str(source.id),
            input_sha256=analysis.input_sha256, output_sha256=analysis.output_sha256,
            reference_id="ref-mcp", reviewed_text="No autorizado", idempotency_key=str(uuid4()),
        )


def test_crossref_helper_only_returns_candidates_and_hashes_requests():
    referencias = [{
        "reference_id": "ref-0001", "raw_text": "A. Author (2020). A traceable bibliographic title.",
        "title": "A traceable bibliographic title", "doi": None,
        "registry_match": {"status": "NOT_CHECKED"},
    }]
    with (
        patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", return_value=[{
            "DOI": "10.5555/example", "title": ["A traceable bibliographic title"],
            "author": [{"given": "A.", "family": "Author"}],
        }]) as buscar,
        patch("thesis.servicios.bibliografia.time.sleep"),
    ):
        resultado, solicitudes = _cotejar_referencias_crossref(referencias)
    buscar.assert_called_once()
    assert resultado[0]["registry_match"]["status"] == "CANDIDATE"
    assert resultado[0]["registry_match"]["verified"] is False
    assert solicitudes[0]["provider"] == "Crossref"
    assert solicitudes[0]["sent_pdf"] is False
    assert solicitudes[0]["query_characters"] > 20
    assert "query" not in solicitudes[0] and "raw_text" not in solicitudes[0]


def test_crossref_helper_datacite_fallback_stays_unverified():
    referencias = [{
        "reference_id": "ref-0001", "raw_text": "A. Author (2020). A DataCite title. doi:10.7777/example",
        "title": "A DataCite title", "doi": "10.7777/example",
        "registry_match": {"status": "NOT_CHECKED"},
    }]
    with (
        patch("thesis.servicios.bibliografia.obtener_registro_doi", side_effect=ErrorDominio("NOT_FOUND", "No está en Crossref")),
        patch("thesis.servicios.bibliografia.obtener_registro_datacite", return_value={
            "DOI": "10.7777/example", "title": ["A DataCite title"],
            "author": [{"given": "A.", "family": "Author"}], "registry": "DataCite",
        }) as buscar_datacite,
        patch("thesis.servicios.bibliografia.time.sleep"),
    ):
        resultado, solicitudes = _cotejar_referencias_crossref(referencias)
    buscar_datacite.assert_called_once_with("10.7777/example")
    assert resultado[0]["registry_match"]["provider"] == "DataCite"
    assert resultado[0]["registry_match"]["verified"] is False
    assert [item["provider"] for item in solicitudes] == ["Crossref", "DataCite"]


@pytest.mark.parametrize("crossref_config", [None, "1"])
def test_local_analysis_never_calls_crossref_automatically(context, monkeypatch, crossref_config):
    user, _, project, source, _ = context
    if crossref_config is None:
        monkeypatch.delenv("TESISMCP_BIBLIOGRAPHY_CROSSREF", raising=False)
    else:
        monkeypatch.setenv("TESISMCP_BIBLIOGRAPHY_CROSSREF", crossref_config)
    salida = {
        "engine": MOTOR_BIBLIOGRAFICO, "engine_version": VERSION_MOTOR_BIBLIOGRAFICO,
        "physical_page_count": 3, "extracted_title": "", "extracted_authors": [],
        "metadata_origin": "PDF_INFO", "section_found": True, "section_start_page": 2,
        "references": [{
            "reference_id": "ref-0001", "physical_page": 2, "physical_pages": [2],
            "raw_text": "A. Author (2020). A local candidate title that remains uncertain.",
            "title": "A local candidate title", "authors": ["A. Author"], "year": "2020",
            "doi": None, "verified_against_original": False,
            "registry_match": {"status": "NOT_CHECKED"},
            "context_before": "Referencias", "context_after": "Agradecimientos",
            "boundary_confidence": "HEURISTIC",
        }],
        "warnings": ["REFERENCE_BOUNDARIES_HEURISTIC"], "cover_metadata_verified": False,
        "references_verified": False,
    }
    with (
        patch("thesis.servicios.bibliografia.analizar_paginas_bibliografia", return_value=salida),
        patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", side_effect=AssertionError("Crossref no debe ejecutarse")) as buscar,
        patch("thesis.servicios.bibliografia.obtener_registro_doi", side_effect=AssertionError("Crossref no debe ejecutarse")) as doi,
        patch("thesis.servicios.bibliografia.obtener_registro_datacite", side_effect=AssertionError("DataCite no debe ejecutarse")) as datacite,
    ):
        resultado = analizar_fuente_bibliografia(user, project.id, source.id)
    buscar.assert_not_called()
    doi.assert_not_called()
    datacite.assert_not_called()
    assert resultado["api_requests"] == []
    assert resultado["references"][0]["registry_match"]["status"] == "NOT_CHECKED"
    assert resultado["references_verified"] is False


def _crear_revision_seleccionada(user, project, source, analysis, reference, *, texto=None):
    return crear_revision_bibliografia(
        user, project.id, source.id,
        input_sha256=analysis.input_sha256, output_sha256=analysis.output_sha256,
        reference_id=reference["reference_id"], excerpt_id=None, excerpt_sha256=None,
        start_char=None, end_char=None, reviewed_text=texto or reference["raw_text"],
        idempotency_key=uuid4(),
    )


def _registro_crossref():
    return {
        "DOI": "10.5555/synthetic-reference",
        "title": ["A traceable title for local review"],
        "author": [{"given": "A.", "family": "Smith"}],
        "issued": {"date-parts": [[2020]]},
        "container-title": ["Journal de ensayo"],
        "URL": "https://doi.org/10.5555/synthetic-reference",
        "type": "journal-article",
    }


def test_explicit_crossref_lookup_is_one_selected_reference_unverified_and_append_only(context):
    user, _, project, source, _ = context
    referencia = {
        "reference_id": "ref-c3", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). A traceable title for local review.",
        "title": "A traceable title for local review", "authors": ["Smith, A."],
        "year": "2020", "doi": None,
    }
    analysis = _crear_analisis(source, references=[referencia])
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia)
    clave = uuid4()
    with (
        patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", return_value=[_registro_crossref()]) as buscar,
        patch("thesis.servicios.bibliografia.obtener_registro_doi") as buscar_doi,
        patch("thesis.servicios.bibliografia.obtener_registro_datacite") as buscar_datacite,
    ):
        cotejo = cotejar_revision_bibliografica(
            user, project.id, source.id, revision["review_id"], idempotency_key=clave,
        )
        repetido = cotejar_revision_bibliografica(
            user, project.id, source.id, revision["review_id"], idempotency_key=clave,
        )
    buscar.assert_called_once_with(referencia["raw_text"], cantidad=3)
    buscar_doi.assert_not_called()
    buscar_datacite.assert_not_called()
    assert cotejo["status"] == "COMPLETED"
    assert cotejo["query_kind"] == "bibliographic_reference_text"
    assert cotejo["sent_pdf"] is False
    assert cotejo["verified"] is False
    assert cotejo["candidates"][0]["verified"] is False
    assert cotejo["candidates"][0]["doi"] == "10.5555/synthetic-reference"
    diferencias = {item["field"]: item["status"] for item in cotejo["candidates"][0]["differences"]}
    assert diferencias["authors"] == "DIFFERENT_LITERAL_VALUE"
    assert diferencias["doi"] == "MISSING_FROM_EXTRACTED_REFERENCE"
    assert "title" not in diferencias
    assert "year" not in diferencias
    assert repetido["lookup_id"] == cotejo["lookup_id"]
    assert repetido["idempotent_replay"] is True
    assert SourceBibliographyLookup.objects.filter(review_id=revision["review_id"]).count() == 1
    source.refresh_from_db()
    analysis.refresh_from_db()
    assert source.title == "Etiqueta de usuario" and source.doi is None
    assert analysis.references_json == [referencia]
    assert analysis.output_sha256 == cotejo["analysis_output_sha256"]

    clave_aceptacion = uuid4()
    aceptada = crear_decision_cotejo_bibliografico(
        user, project.id, source.id, cotejo["lookup_id"],
        decision="ACCEPT_CANDIDATE", candidate_id=cotejo["candidates"][0]["candidate_id"],
        corrected_metadata={}, note="Elegido para revisión posterior", idempotency_key=clave_aceptacion,
    )
    assert aceptada["verification_level"] == "HUMAN_DECISION_UNVERIFIED"
    assert aceptada["decision"] == "ACCEPT_CANDIDATE"
    repetida_aceptacion = crear_decision_cotejo_bibliografico(
        user, project.id, source.id, cotejo["lookup_id"],
        decision="ACCEPT_CANDIDATE", candidate_id=cotejo["candidates"][0]["candidate_id"],
        corrected_metadata={}, note="Elegido para revisión posterior", idempotency_key=clave_aceptacion,
    )
    assert repetida_aceptacion["decision_id"] == aceptada["decision_id"]
    assert repetida_aceptacion["idempotent_replay"] is True
    with pytest.raises(ErrorDominio) as clave_reutilizada:
        crear_decision_cotejo_bibliografico(
            user, project.id, source.id, cotejo["lookup_id"],
            decision="REJECT_CANDIDATES", candidate_id=None,
            corrected_metadata={}, note="", idempotency_key=clave_aceptacion,
        )
    assert clave_reutilizada.value.code == "VERSION_CONFLICT"
    assert crear_decision_cotejo_bibliografico(
        user, project.id, source.id, cotejo["lookup_id"],
        decision="CORRECT_METADATA", candidate_id=cotejo["candidates"][0]["candidate_id"],
        corrected_metadata={"title": "Título corregido por el tesista", "year": "2021"},
        note="La ficha requiere corrección", idempotency_key=uuid4(),
    )["decision"] == "CORRECT_METADATA"
    listado = listar_cotejos_bibliografia(
        user, project.id, source.id, input_sha256=analysis.input_sha256,
        output_sha256=analysis.output_sha256,
    )
    assert [item["decision"] for item in listado["lookups"][0]["decisions"]] == [
        "ACCEPT_CANDIDATE", "CORRECT_METADATA",
    ]
    source.refresh_from_db()
    assert source.doi is None and source.title == "Etiqueta de usuario"


def test_crossref_lookup_requires_selected_current_suggestion_and_owner(context):
    user, outsider, project, source, _ = context
    referencia = {
        "reference_id": "ref-selected", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). A selected reference long enough for lookup.",
        "title": "A selected reference long enough for lookup", "authors": [], "year": "2020", "doi": None,
    }
    analysis = _crear_analisis(source, references=[referencia])
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia)
    excerpt = source.excerpts.first()
    manual_corto = crear_revision_bibliografia(
        user, project.id, source.id, input_sha256=analysis.input_sha256,
        output_sha256=analysis.output_sha256, reference_id=None,
        excerpt_id=excerpt.pk, excerpt_sha256=excerpt.text_sha256,
        start_char=0, end_char=14, reviewed_text="Extracto corto",
        idempotency_key=uuid4(),
    )
    manual_largo = crear_revision_bibliografia(
        user, project.id, source.id, input_sha256=analysis.input_sha256,
        output_sha256=analysis.output_sha256, reference_id=None,
        excerpt_id=excerpt.pk, excerpt_sha256=excerpt.text_sha256,
        start_char=0, end_char=40, reviewed_text="Una selección manual suficientemente larga para cotejo.",
        idempotency_key=uuid4(),
    )
    with (
        patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", side_effect=AssertionError("no consultar")) as buscar,
        patch("thesis.servicios.bibliografia.obtener_registro_doi", side_effect=AssertionError("no consultar")),
        patch("thesis.servicios.bibliografia.obtener_registro_datacite", side_effect=AssertionError("no consultar")),
    ):
        with pytest.raises(ErrorDominio) as manual_no_valido:
            cotejar_revision_bibliografica(user, project.id, source.id, manual_corto["review_id"], idempotency_key=uuid4())
        assert manual_no_valido.value.code == "VALIDATION_ERROR"
        with pytest.raises(ErrorDominio) as no_propietario:
            cotejar_revision_bibliografica(outsider, project.id, source.id, revision["review_id"], idempotency_key=uuid4())
        assert no_propietario.value.code == "NOT_FOUND"
        source.derived_sha256 = "0" * 64
        source.save(update_fields=["derived_sha256"])
        with pytest.raises(ErrorDominio) as obsoleta:
            cotejar_revision_bibliografica(user, project.id, source.id, revision["review_id"], idempotency_key=uuid4())
        assert obsoleta.value.code == "VERSION_CONFLICT"
    buscar.assert_not_called()
    assert SourceBibliographyLookup.objects.count() == 0

    source.derived_sha256 = analysis.input_sha256
    source.save(update_fields=["derived_sha256"])
    with patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", return_value=[_registro_crossref()]) as buscar_ok:
        cotejo_manual = cotejar_revision_bibliografica(
            user, project.id, source.id, manual_largo["review_id"], idempotency_key=uuid4(),
        )
    buscar_ok.assert_called_once_with("Una selección manual suficientemente larga para cotejo.", cantidad=3)
    assert cotejo_manual["status"] == "COMPLETED"
    assert cotejo_manual["provider"] == "CROSSREF"


def test_crossref_lookup_uses_corrected_text_and_maps_provider_failures(context):
    user, _, project, source, _ = context
    referencia = {
        "reference_id": "ref-corrected", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). Original detected reference title.",
        "title": "Original detected reference title", "authors": ["Smith, A."], "year": "2020", "doi": None,
    }
    analysis = _crear_analisis(source, references=[referencia])
    texto_corregido = "Jones, B. (2021). Corrected title sent only after human review."
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia, texto=texto_corregido)
    with patch(
        "thesis.servicios.bibliografia.buscar_registros_bibliograficos",
        side_effect=ErrorDominio("REGISTRY_UNAVAILABLE", "no disponible"),
    ) as buscar:
        respuesta = cotejar_revision_bibliografica(
            user, project.id, source.id, revision["review_id"], idempotency_key=uuid4(),
        )
    buscar.assert_called_once_with(texto_corregido, cantidad=3)
    assert respuesta["status"] == "UNAVAILABLE"
    assert respuesta["verified"] is False
    assert respuesta["candidates"] == []
    assert respuesta["error_code"] == "REGISTRY_UNAVAILABLE"


def test_crossref_exact_doi_uses_only_selected_human_review(context):
    user, _, project, source, _ = context
    referencia = {
        "reference_id": "ref-exact-doi", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). Selected reference title.",
        "title": "Selected reference title", "authors": ["Smith, A."], "year": "2020", "doi": None,
    }
    otra = {
        "reference_id": "ref-not-selected", "physical_page": 3, "physical_pages": [3],
        "raw_text": "Other author (2021). This second reference is not selected for lookup.",
    }
    analysis = _crear_analisis(source, references=[referencia, otra])
    texto_revisado = "Smith, A. (2020). Selected reference title. https://doi.org/10.5555/synthetic-reference."
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia, texto=texto_revisado)
    with (
        patch("thesis.servicios.bibliografia.obtener_registro_doi", return_value=_registro_crossref()) as exacto,
        patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos") as busqueda,
        patch("thesis.servicios.bibliografia.obtener_registro_datacite") as datacite,
    ):
        resultado = cotejar_revision_bibliografica(
            user, project.id, source.id, revision["review_id"], idempotency_key=uuid4(),
        )
    exacto.assert_called_once_with("10.5555/synthetic-reference")
    busqueda.assert_not_called()
    datacite.assert_not_called()
    assert resultado["query_kind"] == "exact_doi"
    assert resultado["query_characters"] == len("10.5555/synthetic-reference")
    assert resultado["candidates"][0]["verified"] is False


@pytest.mark.django_db(transaction=True)
def test_concurrent_lookup_coalesces_duplicate_action(context):
    user, _, project, source, _ = context
    referencia = {
        "reference_id": "ref-concurrent", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). A sufficiently long concurrent reference title.",
        "title": "A sufficiently long concurrent reference title", "authors": ["Smith, A."],
        "year": "2020", "doi": None,
    }
    analysis = _crear_analisis(source, references=[referencia])
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia)
    iniciada, liberar = Event(), Event()
    llamadas = Lock()
    numero_llamadas = 0

    def buscar(_texto, *, cantidad):
        nonlocal numero_llamadas
        with llamadas:
            numero_llamadas += 1
        iniciada.set()
        assert liberar.wait(10)
        return [_registro_crossref()]

    from django.db import connections

    def invocar(clave):
        try:
            return cotejar_revision_bibliografica(
                user, project.id, source.id, revision["review_id"], idempotency_key=clave,
            )
        finally:
            connections.close_all()

    with patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", side_effect=buscar):
        with ThreadPoolExecutor(max_workers=1) as pool:
            pendiente_futuro = pool.submit(invocar, uuid4())
            assert iniciada.wait(5)
            duplicada = cotejar_revision_bibliografica(
                user, project.id, source.id, revision["review_id"], idempotency_key=uuid4(),
            )
            assert duplicada["status"] == "PENDING"
            assert duplicada["coalesced"] is True
            liberar.set()
            terminada = pendiente_futuro.result(timeout=10)
    assert terminada["status"] == "COMPLETED"
    assert numero_llamadas == 1
    assert SourceBibliographyLookup.objects.filter(review_id=revision["review_id"]).count() == 1


@pytest.mark.django_db(transaction=True)
def test_expired_lookup_lease_supersedes_old_worker(context):
    user, _, project, source, _ = context
    referencia = {
        "reference_id": "ref-expired", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). A sufficiently long reference for lease recovery.",
        "title": "A sufficiently long reference for lease recovery", "authors": ["Smith, A."],
        "year": "2020", "doi": None,
    }
    analysis = _crear_analisis(source, references=[referencia])
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia)
    primera_iniciada, permitir_finalizar = Event(), Event()
    llamadas = Lock()
    numero_llamadas = 0

    def buscar(_texto, *, cantidad):
        nonlocal numero_llamadas
        with llamadas:
            numero_llamadas += 1
            actual = numero_llamadas
        if actual == 1:
            primera_iniciada.set()
            assert permitir_finalizar.wait(10)
            return [_registro_crossref()]
        return []

    from django.db import connections
    from django.utils import timezone
    from datetime import timedelta

    def invocar(clave):
        try:
            return cotejar_revision_bibliografica(
                user, project.id, source.id, revision["review_id"], idempotency_key=clave,
            )
        finally:
            connections.close_all()

    clave_vieja, clave_nueva = uuid4(), uuid4()
    with patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", side_effect=buscar):
        with ThreadPoolExecutor(max_workers=1) as pool:
            viejo = pool.submit(invocar, clave_vieja)
            assert primera_iniciada.wait(5)
            anterior = SourceBibliographyLookup.objects.get(review_id=revision["review_id"], idempotency_key=clave_vieja)
            SourceBibliographyLookup.objects.filter(pk=anterior.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
            nuevo = invocar(clave_nueva)
            permitir_finalizar.set()
            viejo_resultado = viejo.result(timeout=10)
    anterior.refresh_from_db()
    assert nuevo["status"] == "NO_MATCH"
    assert anterior.status == SourceBibliographyLookup.Status.SUPERSEDED
    assert viejo_resultado["status"] == "SUPERSEDED"
    assert SourceBibliographyLookup.objects.filter(review_id=revision["review_id"]).count() == 2
    assert numero_llamadas == 2


@pytest.mark.django_db(transaction=True)
def test_expired_lookup_worker_cannot_finalize_without_reclaim(context):
    user, _, project, source, _ = context
    referencia = {
        "reference_id": "ref-expired-without-reclaim", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). A sufficiently long reference for an expired worker.",
        "title": "A sufficiently long reference for an expired worker", "authors": ["Smith, A."],
        "year": "2020", "doi": None,
    }
    analysis = _crear_analisis(source, references=[referencia])
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia)
    lookup_started, allow_finalize = Event(), Event()

    def buscar(_texto, *, cantidad):
        lookup_started.set()
        assert allow_finalize.wait(10)
        return [_registro_crossref()]

    from django.db import connections
    from django.utils import timezone
    from datetime import timedelta

    clave = uuid4()

    def invocar():
        try:
            return cotejar_revision_bibliografica(
                user, project.id, source.id, revision["review_id"], idempotency_key=clave,
            )
        finally:
            connections.close_all()

    with patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", side_effect=buscar):
        with ThreadPoolExecutor(max_workers=1) as pool:
            trabajador = pool.submit(invocar)
            assert lookup_started.wait(5)
            SourceBibliographyLookup.objects.filter(review_id=revision["review_id"]).update(
                lease_expires_at=timezone.now() - timedelta(seconds=1),
            )
            allow_finalize.set()
            respuesta = trabajador.result(timeout=10)

    lookup = SourceBibliographyLookup.objects.get(review_id=revision["review_id"])
    assert respuesta["status"] == SourceBibliographyLookup.Status.SUPERSEDED
    assert respuesta["candidates"] == []
    assert lookup.status == SourceBibliographyLookup.Status.SUPERSEDED
    assert lookup.error_code == "LEASE_EXPIRED"
    assert lookup.lease_token is None
    assert lookup.candidates_json == []


def test_crossref_api_requires_csrf_and_keeps_project_scope(context):
    from django.test import Client

    user, outsider, project, source, _ = context
    referencia = {
        "reference_id": "ref-api-crossref", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). A sufficiently long API test reference title.",
        "title": "A sufficiently long API test reference title", "authors": ["Smith, A."],
        "year": "2020", "doi": None,
    }
    analysis = _crear_analisis(source, references=[referencia])
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia)
    base = f"/api/v1/projects/{project.id}/sources/{source.id}/bibliography"
    url = f"{base}/reviews/{revision['review_id']}/crossref"
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.get("/api/v1/auth/session/")
    csrf = client.cookies["csrftoken"].value
    body = {"idempotency_key": str(uuid4())}
    with patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", return_value=[_registro_crossref()]) as buscar:
        sin_csrf = client.post(url, data=json.dumps(body), content_type="application/json")
        assert sin_csrf.status_code == 403
        buscar.assert_not_called()
        respuesta = client.post(
            url, data=json.dumps(body), content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
        )
        assert respuesta.status_code == 200
        assert respuesta.json()["verified"] is False
        buscar.assert_called_once()

        query = f"?input_sha256={analysis.input_sha256}&output_sha256={analysis.output_sha256}"
        listado = client.get(f"{base}/lookups{query}")
        assert listado.status_code == 200
        assert len(listado.json()["lookups"]) == 1
        cotejo = listado.json()["lookups"][0]
        decision_url = f"{base}/lookups/{cotejo['lookup_id']}/decisions"
        decision_body = {
            "decision": "ACCEPT_CANDIDATE",
            "candidate_id": cotejo["candidates"][0]["candidate_id"],
            "idempotency_key": str(uuid4()),
        }
        decision = client.post(
            decision_url, data=json.dumps(decision_body), content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert decision.status_code == 201
        assert decision.json()["verification_level"] == "HUMAN_DECISION_UNVERIFIED"

    client.force_login(outsider)
    assert client.get(f"{base}/lookups{query}").status_code == 404
    denegada = client.post(
        url, data=json.dumps(body), content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert denegada.status_code == 404

    client.force_login(user)
    otro_proyecto = crear_proyecto(user, "Proyecto sin la fuente cotejada")
    assert client.get(
        f"/api/v1/projects/{otro_proyecto.id}/sources/{source.id}/bibliography/lookups{query}"
    ).status_code == 404


@pytest.mark.django_db(transaction=True)
def test_mcp_exposes_explicit_lookup_listing_and_human_decision(context, monkeypatch):
    from django.db import connections
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp_server.server import app
    from thesis.servicios.autenticacion_mcp import emitir_token

    user, outsider, project, source, _ = context
    referencia = {
        "reference_id": "ref-mcp-crossref", "physical_page": 2, "physical_pages": [2],
        "raw_text": "Smith, A. (2020). A sufficiently long MCP test reference title.",
        "title": "A sufficiently long MCP test reference title", "authors": ["Smith, A."],
        "year": "2020", "doi": None,
    }
    analysis = _crear_analisis(source, references=[referencia])
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia)
    tool_cotejar = app._tool_manager._tools["cotejar_revision_referencia_bibliografica"].fn
    tool_listar = app._tool_manager._tools["listar_cotejos_referencia_bibliografica"].fn
    tool_decidir = app._tool_manager._tools["decidir_cotejo_referencia_bibliografica"].fn
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(user))
    with patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", return_value=[_registro_crossref()]) as buscar:
        cotejo = tool_cotejar(
            project_id=str(project.id), source_id=str(source.id), review_id=int(revision["review_id"]),
            idempotency_key=str(uuid4()),
        )
        connections["default"].ensure_connection()
    buscar.assert_called_once_with(referencia["raw_text"], cantidad=3)
    listado = tool_listar(
        project_id=str(project.id), source_id=str(source.id),
        input_sha256=analysis.input_sha256, output_sha256=analysis.output_sha256,
    )
    connections["default"].ensure_connection()
    assert listado["lookups"][0]["lookup_id"] == cotejo["lookup_id"]
    decision = tool_decidir(
        project_id=str(project.id), source_id=str(source.id), lookup_id=cotejo["lookup_id"],
        decision="ACCEPT_CANDIDATE", candidate_id=cotejo["candidates"][0]["candidate_id"],
        idempotency_key=str(uuid4()),
    )
    connections["default"].ensure_connection()
    assert decision["verification_level"] == "HUMAN_DECISION_UNVERIFIED"

    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(outsider))
    connections["default"].ensure_connection()
    with pytest.raises(ToolError, match="NOT_FOUND"):
        tool_cotejar(
            project_id=str(project.id), source_id=str(source.id), review_id=revision["review_id"],
            idempotency_key=str(uuid4()),
        )


def test_pdfinfo_metadata_is_not_marked_as_verified(tmp_path):
    ruta = tmp_path / "missing.pdf"
    result = metadatos_pdf_candidatos(ruta)
    assert result["title"] == ""
    assert result["origin"] == "PDF_INFO"
    assert result["warnings"] == ["PDF_INFO_UNAVAILABLE"]


def test_two_column_pdfplumber_fallback_handles_embedded_header_and_fused_columns(tmp_path):
    ruta_pdf = tmp_path / "two-col.pdf"
    ruta_pdf.write_bytes(b"%PDF-synthetic-2col")

    class _FakeCrop:
        def __init__(self, lines):
            self._lines = lines

        def extract_text_lines(self, **_kwargs):
            return self._lines

    class _FakePage:
        width = 600
        height = 800

        def crop(self, bbox):
            if bbox[0] == 0:
                return _FakeCrop([
                    {"text": "8 Conclusion", "top": 40, "bottom": 50},
                    {"text": "Summary paragraph finishes here.", "top": 55, "bottom": 65},
                ])
            return _FakeCrop([
                {"text": "References", "top": 40, "bottom": 50},
                {"text": "Alpha, A. (2023). First reference in right column.", "top": 60, "bottom": 70},
                {"text": "Journal of First, 12(1), 1-10.", "top": 72, "bottom": 82},
                {"text": "Beta, B. (2024). Second reference separated by vertical gap.", "top": 98, "bottom": 108},
                {"text": "Journal of Second, 15(3), 20-30.", "top": 110, "bottom": 120},
            ])

    class _FakePdf:
        pages = [_FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    fake_pdfplumber = SimpleNamespace(open=lambda _path: _FakePdf())
    with patch.dict(sys.modules, {"pdfplumber": fake_pdfplumber}):
        embebido = analizar_paginas_bibliografia(
            ruta_pdf,
            [(1, "8 Conclusion                    References\nText here        Alpha, A. (2023)...")],
            1,
        )
        assert embebido["section_found"] is True
        assert embebido["section_start_page"] == 1
        assert len(embebido["references"]) == 2
        assert embebido["references"][0]["layout_origin"] == "pdfplumber_column_crop"
        assert embebido["references"][0]["physical_columns"] == ["right"]

        bloque_fusionado = "References\nAlpha, A. (2023). " + ("word " * 260)
        fusionado = analizar_paginas_bibliografia(ruta_pdf, [(1, bloque_fusionado)], 1)
        assert fusionado["section_found"] is True
        assert len(fusionado["references"]) == 2
        assert fusionado["references"][1]["layout_origin"] == "pdfplumber_column_crop"


def test_datacite_fallback_corporate_author_normalized_doi_and_correct_metadata(context):
    user, _, project, source, _ = context
    doi = "10.48550/arXiv.2401.00001"
    referencia = {
        "reference_id": "ref-datacite", "physical_page": 2, "physical_pages": [2],
        "raw_text": f"Organización IEEE (2024). Preprint on multi-agent systems. https://doi.org/{doi}",
        "title": "Preprint on multi-agent systems", "authors": ["Organización IEEE"],
        "year": "2024", "doi": doi.upper(),
    }
    analysis = _crear_analisis(source, references=[referencia])
    revision = _crear_revision_seleccionada(user, project, source, analysis, referencia)
    registro_datacite = {
        "DOI": doi,
        "title": ["Preprint on multi-agent systems"],
        "author": [{"name": "Organización IEEE"}],
        "issued": {"date-parts": [[2024]]},
        "container-title": ["arXiv"],
        "URL": f"https://doi.org/{doi}",
        "registry": "DataCite",
    }
    with (
        patch("thesis.servicios.bibliografia.obtener_registro_doi", side_effect=ErrorDominio("NOT_FOUND", "No en Crossref")),
        patch("thesis.servicios.bibliografia.obtener_registro_datacite", return_value=registro_datacite) as dc,
    ):
        cotejo = cotejar_revision_bibliografica(
            user, project.id, source.id, revision["review_id"], idempotency_key=uuid4(),
        )
    dc.assert_called_once_with(doi)
    assert cotejo["status"] == "COMPLETED"
    assert cotejo["provider"] == "DATACITE"
    assert len(cotejo["candidates"][0]["candidate_id"]) == 32
    assert cotejo["candidates"][0]["verification_level"] == "DATACITE_CANDIDATE_UNVERIFIED"
    assert cotejo["candidates"][0]["authors"] == ["Organización IEEE"]
    assert cotejo["candidates"][0]["differences"] == []

    with pytest.raises(ErrorDominio) as vacio:
        crear_decision_cotejo_bibliografico(
            user, project.id, source.id, cotejo["lookup_id"],
            decision="CORRECT_METADATA", candidate_id=None,
            corrected_metadata={}, note="Sin campos", idempotency_key=uuid4(),
        )
    assert vacio.value.code == "VALIDATION_ERROR"

    corregida = crear_decision_cotejo_bibliografico(
        user, project.id, source.id, cotejo["lookup_id"],
        decision="CORRECT_METADATA", candidate_id=cotejo["candidates"][0]["candidate_id"],
        corrected_metadata={
            "title": "Preprint corregido",
            "authors": ["Organización IEEE"],
            "year": 2024,
            "doi": f"https://doi.org/{doi}",
        },
        note="Validado manualmente", idempotency_key=uuid4(),
    )
    assert corregida["corrected_metadata"]["year"] == "2024"
    assert corregida["corrected_metadata"]["doi"] == doi


def test_capa3_confirmar_ficha_bibliografica_y_endpoint_http(context):
    from django.test import Client

    user, outsider, project, source, _ = context
    payload = {
        "title": "Título Canónico Confirmado en Capa 3",
        "authors": ["Autora Uno", "Autor Dos"],
        "publication_year": 2024,
        "doi": "https://doi.org/10.5555/capa3-confirmed",
        "publication_venue": "IEEE Access",
        "landing_page_url": "https://example.org/paper",
        "confirmation_origin": "EXTERNAL_LOOKUP",
        "note": "Confirmado con portada del PDF.",
    }
    client = Client(enforce_csrf_checks=True)
    client.force_login(outsider)
    client.get("/api/v1/docs")
    csrf_outsider = client.cookies["csrftoken"].value
    url = f"/api/v1/projects/{project.id}/sources/{source.id}/bibliography/confirm-card"
    assert client.post(
        url, data=json.dumps(payload), content_type="application/json", HTTP_X_CSRFTOKEN=csrf_outsider,
    ).status_code == 404

    client.force_login(user)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    resp = client.post(
        url, data=json.dumps(payload), content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["bibliography_confirmed"] is True
    assert body["has_original_pdf"] is True
    assert body["confirmed_bibliography"]["title"] == "Título Canónico Confirmado en Capa 3"
    assert body["confirmed_bibliography"]["doi"] == "10.5555/capa3-confirmed"
    source.refresh_from_db()
    assert source.title == "Título Canónico Confirmado en Capa 3"
    assert source.authors_json == ["Autora Uno", "Autor Dos"]
    assert source.publication_year == 2024
    assert source.doi == "10.5555/capa3-confirmed"


@pytest.mark.django_db(transaction=True)
def test_mcp_bibliography_on_demand_and_review_id_validation(context, monkeypatch):
    from django.db import connections
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp_server.server import app
    from thesis.servicios.autenticacion_mcp import emitir_token

    user, _, project, source, _ = context
    tool_analizar = app._tool_manager._tools["analizar_bibliografia_fuente"].fn
    tool_consultar = app._tool_manager._tools["consultar_bibliografia_fuente"].fn
    tool_cotejar = app._tool_manager._tools["cotejar_revision_referencia_bibliografica"].fn
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(user))

    res_analisis = tool_analizar(project_id=str(project.id), source_id=str(source.id))
    connections["default"].ensure_connection()
    assert res_analisis["job"]["kind"] == "BIBLIOGRAPHY"
    assert res_analisis["job"]["status"] == "SUCCEEDED"
    assert res_analisis["analysis"]["analysis_details"]["section_found"] is True
    assert len(res_analisis["analysis"]["references"]) == 1

    consulta = tool_consultar(project_id=str(project.id), source_id=str(source.id))
    connections["default"].ensure_connection()
    assert consulta["references"][0]["raw_text"] == res_analisis["analysis"]["references"][0]["raw_text"]

    analysis = SourceBibliographyAnalysis.objects.filter(source=source).order_by("-created_at").first()
    revision = _crear_revision_seleccionada(
        user, project, source, analysis, res_analisis["analysis"]["references"][0],
    )
    connections["default"].ensure_connection()
    with patch("thesis.servicios.bibliografia.buscar_registros_bibliograficos", return_value=[_registro_crossref()]):
        cotejo_str = tool_cotejar(
            project_id=str(project.id), source_id=str(source.id),
            review_id=str(revision["review_id"]), idempotency_key=str(uuid4()),
        )
        connections["default"].ensure_connection()
    assert cotejo_str["status"] == "COMPLETED"

    for invalido in (True, "abc", 0):
        with pytest.raises(ToolError, match="VALIDATION_ERROR"):
            tool_cotejar(
                project_id=str(project.id), source_id=str(source.id),
                review_id=invalido, idempotency_key=str(uuid4()),
            )


def test_aria_y_udep_segmentan_referencias_y_extraen_autores_titulos_sin_uniones():
    from thesis.integraciones.bibliografia_local import analizar_pdf_bibliografia

    root = Path(__file__).resolve().parents[3]
    aria = analizar_pdf_bibliografia(root / "docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf")
    refs_aria = aria["references"]
    assert len(refs_aria) == 20
    assert all(ref["authors"] for ref in refs_aria)
    assert all(ref["year"] for ref in refs_aria)
    assert "Supplementary Materials" not in refs_aria[-1]["raw_text"]
    assert refs_aria[9]["title"] == "Our next-generation model: Gemini 1.5"
    assert refs_aria[11]["title"] == "Application of Large Language Models (LLMs) for Software Vulnerability Detection"

    udep = analizar_pdf_bibliografia(root / "docs/antecedentes_descargados/LOC3_UDEP_Piura_Repositorio_Digital_Proyectos_2025.pdf")
    refs_udep = udep["references"]
    assert len(refs_udep) == 43
    assert sum("Bloomfire" in ref["raw_text"] for ref in refs_udep) == 1
    assert sum("Deshmukh" in ref["raw_text"] for ref in refs_udep) == 1
    assert sum("IBM" in ref["raw_text"] for ref in refs_udep) == 1
    assert sum("Lavarel" in ref["raw_text"] for ref in refs_udep) == 1
    assert sum("Railsware" in ref["raw_text"] for ref in refs_udep) == 1
    assert sum("SoluteLabs" in ref["raw_text"] for ref in refs_udep) == 1
    assert sum("Whatfix" in ref["raw_text"] for ref in refs_udep) == 1


def test_nac1_unjbg_y_loc2_unp_detectan_referencias_completas_sin_cortes_de_columna():
    from thesis.integraciones.bibliografia_local import analizar_pdf_bibliografia

    root = Path(__file__).resolve().parents[3]
    nac1 = analizar_pdf_bibliografia(root / "docs/antecedentes_descargados/NAC1_UNJBG_Sistema_Web_Control_Seguimiento_Tesis.pdf")
    assert nac1["section_found"] is True
    assert nac1["section_start_page"] == 139
    refs_nac1 = nac1["references"]
    assert len(refs_nac1) == 16
    assert all(ref["authors"] for ref in refs_nac1)
    assert all(ref["year"] for ref in refs_nac1)
    assert not any(ref["raw_text"].strip().startswith(("Libros", "Tesis", "Artículos", "Fuentes")) for ref in refs_nac1)

    loc2 = analizar_pdf_bibliografia(root / "docs/antecedentes_descargados/LOC2_UNP_Piura_Seguimiento_Control_2021.pdf")
    assert loc2["section_found"] is True
    refs_loc2 = loc2["references"]
    assert len(refs_loc2) == 30
    assert all(ref["authors"] for ref in refs_loc2)
    assert all(ref["title"] for ref in refs_loc2)
    dominguez = [ref for ref in refs_loc2 if "Domínguez M." in ref["raw_text"]]
    assert len(dominguez) == 1
    assert "Dimes, T." not in dominguez[0]["raw_text"]
    assert "Domínguez M." not in refs_loc2[refs_loc2.index(dominguez[0]) - 1]["raw_text"]

    loc1 = analizar_pdf_bibliografia(root / "docs/antecedentes_descargados/LOC1_UCV_Piura_Sistema_Web_Ingenieria_2024.pdf")
    refs_loc1 = loc1["references"]
    assert len(refs_loc1) == 67
    assert refs_loc1[13]["doi"] == "10.1007/978-3-030-68787-8_30"
    assert refs_loc1[14]["authors"] == ["CORTES, N."]


def test_asistencia_ia_bibliografia_puntual_y_por_paginas_en_rutas_http(context):
    from django.test import Client
    from thesis.integraciones.llm import (
        ResultadoLLM,
        establecer_sobrescritura_adaptador_pruebas,
    )
    from thesis.servicios.bibliografia import (
        asistir_paginas_bibliografia_ia,
        asistir_referencia_bibliografia_ia,
    )

    user, outsider, project, source, _ = context
    texto_p3 = "Kendall, K., & Kendall, J. (2011). Análisis y diseño de sistemas. Pearson.\n"
    ExtractoFuente.objects.create(
        source=source, chunk_no=2, page_no=3,
        text=texto_p3,
        text_sha256=hashlib.sha256(texto_p3.encode("utf-8")).hexdigest(),
    )
    ref_pegada = {
        "reference_id": "ref-pegada-1",
        "physical_page": 2,
        "physical_pages": [2],
        "raw_text": (
            "[1] Smith, A. (2020). First paper. Journal A, 1(1), 1-5.\n"
            "[2] Doe, J. (2021). Second paper. Journal B, 2(3), 10-20."
        ),
        "title": "First paper",
        "authors": ["Smith, A."],
        "year": "2020",
        "doi": None,
        "possible_multiple_references": True,
    }
    analysis = _crear_analisis(source, references=[ref_pegada])

    llamadas = []

    class _FakeLLM:
        provider = "openrouter"
        model = "test/fake-bib-model"

        def generar_estructurado(self, messages, output_schema, model_config=None, timeout=30.0):
            prompt_sistema = messages[0].content
            prompt_usuario = messages[-1].content
            llamadas.append({"system": prompt_sistema, "user": prompt_usuario, "timeout": timeout})
            if "Páginas físicas seleccionadas" in prompt_usuario:
                payload = {
                    "items": [
                        {
                            "raw_text": "[1] Smith, A. (2020). First paper. Journal A, 1(1), 1-5.",
                            "title": "First paper",
                            "authors": ["Smith, A."],
                            "year": "2020",
                            "doi": "",
                            "publication_venue": "Journal A",
                            "physical_page": 2,
                        },
                        {
                            "raw_text": "Kendall, K., & Kendall, J. (2011). Análisis y diseño de sistemas. Pearson.",
                            "title": "Análisis y diseño de sistemas",
                            "authors": ["Kendall, K.", "Kendall, J."],
                            "year": "2011",
                            "doi": "",
                            "publication_venue": "Pearson",
                            "physical_page": 3,
                        },
                    ],
                }
            else:
                payload = {
                    "items": [
                        {
                            "raw_text": "[1] Smith, A. (2020). First paper. Journal A, 1(1), 1-5.",
                            "title": "First paper",
                            "authors": ["Smith, A."],
                            "year": 2020,
                            "doi": "10.1000/first",
                            "publication_venue": None,
                            "physical_page": 2,
                        },
                        {
                            "raw_text": "[2] Doe, J. (2021). Second paper. Journal B, 2(3), 10-20.",
                            "title": "Second paper",
                            "authors": ["Doe, J."],
                            "year": "2021",
                            "doi": "",
                            "publication_venue": "Journal B",
                            "physical_page": 2,
                        },
                    ],
                }
            return ResultadoLLM(
                provider="openrouter",
                model="test/fake-bib-model",
                raw_text=json.dumps(payload),
                content_json=payload,
                usage={"total_tokens": 180},
            )

    establecer_sobrescritura_adaptador_pruebas(_FakeLLM())
    try:
        puntual = asistir_referencia_bibliografia_ia(
            user, project.id, source.id,
            input_sha256=analysis.input_sha256,
            output_sha256=analysis.output_sha256,
            reference_id="ref-pegada-1",
            raw_text=ref_pegada["raw_text"],
            physical_page=2,
        )
        assert puntual["mode"] == "SINGLE_REFERENCE"
        assert puntual["verified"] is False
        assert puntual["verification_level"] == "AI_ASSISTED_CANDIDATE_UNVERIFIED"
        assert len(puntual["items"]) == 2
        assert puntual["items"][0]["doi"] == "10.1000/first"
        assert puntual["items"][1]["authors"] == ["Doe, J."]
        assert all(item["verified"] is False and item["verification_level"] == "AI_ASSISTED_CANDIDATE_UNVERIFIED" for item in puntual["items"])

        lote = asistir_paginas_bibliografia_ia(
            user, project.id, source.id,
            input_sha256=analysis.input_sha256,
            output_sha256=analysis.output_sha256,
            pages=[2, 3],
        )
        assert lote["mode"] == "PAGE_BATCH"
        assert lote["pages_analyzed"] == [2, 3]
        assert lote["verified"] is False
        assert len(lote["items"]) == 2
        assert lote["items"][1]["physical_page"] == 3

        with pytest.raises(ErrorDominio) as exc_max:
            asistir_paginas_bibliografia_ia(
                user, project.id, source.id,
                input_sha256=analysis.input_sha256,
                output_sha256=analysis.output_sha256,
                pages=[1, 2, 3, 4],
            )
        assert "entre 1 y 3 páginas" in str(exc_max.value)

        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        client.get("/api/v1/auth/session/")
        csrf = client.cookies["csrftoken"].value
        base = f"/api/v1/projects/{project.id}/sources/{source.id}/bibliography"

        sin_csrf = client.post(
            f"{base}/ai-parse-reference",
            data=json.dumps({
                "input_sha256": analysis.input_sha256,
                "output_sha256": analysis.output_sha256,
                "raw_text": ref_pegada["raw_text"],
                "physical_page": 2,
            }),
            content_type="application/json",
        )
        assert sin_csrf.status_code == 403

        ok_ref = client.post(
            f"{base}/ai-parse-reference",
            data=json.dumps({
                "input_sha256": analysis.input_sha256,
                "output_sha256": analysis.output_sha256,
                "reference_id": "ref-pegada-1",
                "raw_text": ref_pegada["raw_text"],
                "physical_page": 2,
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert ok_ref.status_code == 200
        assert ok_ref.json()["verification_level"] == "AI_ASSISTED_CANDIDATE_UNVERIFIED"
        assert len(ok_ref.json()["items"]) == 2

        ok_pages = client.post(
            f"{base}/ai-parse-pages",
            data=json.dumps({
                "input_sha256": analysis.input_sha256,
                "output_sha256": analysis.output_sha256,
                "pages": [2, 3],
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert ok_pages.status_code == 200
        assert ok_pages.json()["pages_analyzed"] == [2, 3]
        assert ok_pages.json()["verified"] is False

        client.force_login(outsider)
        assert client.post(
            f"{base}/ai-parse-pages",
            data=json.dumps({
                "input_sha256": analysis.input_sha256,
                "output_sha256": analysis.output_sha256,
                "pages": [2],
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        ).status_code == 404
    finally:
        establecer_sobrescritura_adaptador_pruebas(None)

