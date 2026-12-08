import hashlib
import gc
import tracemalloc
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from thesis.integraciones.grobid import analizar_tei
from thesis.models import DocumentoFuente, ExtractoFuente, SourceGrobidAnalysis, SourcePassage
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.grobid import _sha256_archivo, analyze_fuente_grobid, obtener_fuente_grobid
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.busqueda import indexar_pasajes_fuente, buscar_pasajes_fuente


TEI = b'''<TEI xmlns="http://www.tei-c.org/ns/1.0">
<teiHeader><fileDesc><titleStmt><title>Extracted study</title>
 </titleStmt><sourceDesc><biblStruct><analytic>
<author><persName><forename>Ana</forename><surname>Test</surname></persName></author>
</analytic></biblStruct></sourceDesc></fileDesc></teiHeader>
<text><back><listBibl><biblStruct xml:id="b1"><analytic><title>Reference title</title>
<author><persName><forename>Juan</forename><surname>Sample</surname></persName></author>
</analytic><idno type="DOI">10.1234/example</idno></biblStruct></listBibl></back></text>
</TEI>'''


@pytest.fixture
def context(db, tmp_path):
    user = get_user_model().objects.create_user(email="analysis@example.org", password="pass", display_name="Ana")
    other = get_user_model().objects.create_user(email="other-analysis@example.org", password="pass", display_name="Otra")
    proyecto = crear_proyecto(user, "Análisis")
    contenido = b"%PDF-synthetic-source"
    folder = tmp_path / "sources" / str(proyecto.id)
    folder.mkdir(parents=True)
    (folder / "source.pdf").write_bytes(contenido)
    fuente = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, title="Etiqueta de prueba",
        authors_json=[], storage_key=f"sources/{proyecto.id}/source.pdf",
        sha256=hashlib.sha256(contenido).hexdigest(), mime_type="application/pdf",
        page_count=2, verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        extraction_method=DocumentoFuente.ExtractionMethod.POPPLER,
    )
    texto = "La investigación usa evidencias documentales sobre educación. " * 18
    ExtractoFuente.objects.create(source=fuente, chunk_no=1, page_no=2,
                                 text=texto, text_sha256=hashlib.sha256(texto.encode()).hexdigest())
    return user, other, proyecto, fuente, tmp_path


def test_grobid_keeps_machine_metadata_separate(context):
    user, other, proyecto, fuente, root = context
    from thesis.servicios.almacenamiento_archivos import guardar_bytes
    contenido = b"%PDF-synthetic-source"
    with override_settings(
        MEDIA_ROOT=root / "media-must-not-be-used",
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
    ), patch("thesis.servicios.grobid.procesar_texto_completo", return_value=TEI) as client:
        guardar_bytes(fuente.storage_key, contenido)
        resultado = analyze_fuente_grobid(user, proyecto.id, fuente.id)
        again = analyze_fuente_grobid(user, proyecto.id, fuente.id)
        assert not (root / "media-must-not-be-used").exists()
    assert resultado["analysis_status"] == "ANALYZED"
    assert again["analysis_status"] == "ALREADY_ANALYZED"
    client.assert_called_once()
    assert resultado["extracted_title"] == "Extracted study"
    assert resultado["extracted_authors"] == ["Ana Test"]
    assert resultado["references"][0]["doi"] == "10.1234/example"
    assert resultado["cover_metadata_verified"] is False
    assert DocumentoFuente.objects.get(pk=fuente.pk).title == "Etiqueta de prueba"
    assert SourceGrobidAnalysis.objects.get(source=fuente).tei_sha256 == hashlib.sha256(TEI).hexdigest()
    with pytest.raises(ErrorDominio) as denied:
        obtener_fuente_grobid(other, proyecto.id, fuente.id)
    assert denied.value.code == "NOT_FOUND"


def test_pgvector_search_keeps_physical_page_and_project_scope(context):
    user, other, proyecto, fuente, _ = context
    def vectors(texts):
        return [[1.0 if "educación" in text else 0.0, 0.0 if "educación" in text else 1.0] + [0.0] * 382 for text in texts]

    with patch("thesis.servicios.busqueda.incrustar_textos", side_effect=vectors):
        indexed = indexar_pasajes_fuente(user, proyecto.id, fuente.id)
        resultado = buscar_pasajes_fuente(user, proyecto.id, "educación", limit=2)
        again = indexar_pasajes_fuente(user, proyecto.id, fuente.id)
    assert indexed["indexed_passages"] >= 1
    assert indexed["indexed_passages"] == again["indexed_passages"]
    assert SourcePassage.objects.filter(excerpt__source=fuente).count() == indexed["indexed_passages"]
    assert resultado["results"][0]["physical_page"] == 2
    assert resultado["results"][0]["supports_claim_verified"] is False
    with pytest.raises(ErrorDominio) as denied:
        buscar_pasajes_fuente(other, proyecto.id, "educación")
    assert denied.value.code == "NOT_FOUND"


def test_indexacion_en_lotes_conserva_indice_anterior_si_falla(context):
    user, _, proyecto, fuente, _ = context
    extracto = fuente.excerpts.get()
    extracto.text = "A" * (500 * 65)
    extracto.text_sha256 = hashlib.sha256(extracto.text.encode()).hexdigest()
    extracto.save(update_fields=["text", "text_sha256"])

    tamanos_lote = []

    def incrustar(textos):
        tamanos_lote.append(len(textos))
        return [[0.01] * 384 for _ in textos]

    with patch("thesis.servicios.busqueda.incrustar_textos", side_effect=incrustar):
        resultado = indexar_pasajes_fuente(user, proyecto.id, fuente.id)
    assert resultado["indexed_passages"] == 65
    assert tamanos_lote == [64, 1]
    ids_anteriores = list(SourcePassage.objects.filter(excerpt__source=fuente).order_by("pk").values_list("pk", flat=True))

    def fallar_segundo_lote(textos):
        if len(textos) == 1:
            raise ErrorDominio("EMBEDDING_UNAVAILABLE", "Fallo de prueba")
        return [[0.01] * 384 for _ in textos]

    with patch("thesis.servicios.busqueda.incrustar_textos", side_effect=fallar_segundo_lote):
        with pytest.raises(ErrorDominio) as error:
            indexar_pasajes_fuente(user, proyecto.id, fuente.id)
    assert error.value.code == "EMBEDDING_UNAVAILABLE"
    assert list(SourcePassage.objects.filter(excerpt__source=fuente).order_by("pk").values_list("pk", flat=True)) == ids_anteriores


def test_tei_parser_rejects_non_tei():
    with pytest.raises(ErrorDominio) as error:
        analizar_tei(b"<html><title>Not TEI</title></html>")
    assert error.value.code == "GROBID_FAILED"


def test_grobid_hashes_large_pdf_in_bounded_memory(tmp_path):
    contenido = b"x" * (12 * 1024 * 1024)
    esperado = hashlib.sha256(contenido).hexdigest()
    ruta = tmp_path / "large-source.pdf"
    ruta.write_bytes(contenido)
    del contenido
    gc.collect()

    tracemalloc.start()
    try:
        actual = _sha256_archivo(ruta)
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert actual == esperado
    assert peak_bytes < 3 * 1024 * 1024


@pytest.mark.django_db(transaction=True)
def test_reindexar_conserva_pasaje_protegido_e_indexa_ocr_requerido_y_filtra_mcp(context, monkeypatch):
    from django.db import connections
    from mcp_server.server import app
    from thesis.models import EvidenceLink, SourceSegment
    from thesis.servicios.autenticacion_mcp import emitir_token
    from thesis.servicios.vinculos_evidencia import crear_evidencia_vinculo_desde_pasaje

    user, _, proyecto, fuente, _ = context
    with patch("thesis.servicios.busqueda.incrustar_textos", side_effect=lambda textos: [[0.5] + [0.0] * 383 for _ in textos]):
        indexar_pasajes_fuente(user, proyecto.id, fuente.id)

    protegido = SourcePassage.objects.filter(excerpt__source=fuente).order_by("pk").first()
    assert protegido is not None
    link = crear_evidencia_vinculo_desde_pasaje(
        user, proyecto.id, protegido.pk,
        "Afirmación académica que protege al pasaje contra eliminación.",
        __import__("uuid").uuid4(),
    )

    with patch("thesis.servicios.busqueda.incrustar_textos", side_effect=lambda textos: [[0.9] + [0.0] * 383 for _ in textos]):
        reindexado = indexar_pasajes_fuente(user, proyecto.id, fuente.id)
    assert reindexado["indexed_passages"] >= 1
    assert EvidenceLink.objects.filter(pk=link["evidence_link_id"], passage_id=protegido.pk).exists()
    protegido.refresh_from_db()
    assert float(protegido.embedding[0]) == pytest.approx(0.9)

    parcial = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, title="Fuente Parcial OCR",
        storage_key=f"sources/{proyecto.id}/parcial.pdf", sha256="p" * 64,
        mime_type="application/pdf", page_count=4, verification_status=DocumentoFuente.Status.OCR_REQUIRED,
    )
    seg_txt = "Texto parcial con metadatos de página física para búsqueda vectorial."
    SourceSegment.objects.create(
        source=parcial, sequence_no=1, kind=SourceSegment.Kind.TABLE,
        locator_json={"physical_page": 3, "table_no": 1},
        text=seg_txt, text_sha256=hashlib.sha256(seg_txt.encode()).hexdigest(),
        extraction_method="DOCLING", extraction_version="1.0",
    )
    with patch("thesis.servicios.busqueda.incrustar_textos", side_effect=lambda textos: [[0.0, 1.0] + [0.0] * 382 for _ in textos]):
        idx_parcial = indexar_pasajes_fuente(user, proyecto.id, parcial.id)
        assert idx_parcial["indexed_passages"] == 1
        por_servicio = buscar_pasajes_fuente(user, proyecto.id, "búsqueda vectorial", source_ids=[parcial.id])
    assert por_servicio["results"][0]["source_id"] == str(parcial.id)
    assert por_servicio["results"][0]["physical_page"] == 3

    tool_buscar = app._tool_manager._tools["buscar_pasajes"].fn
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(user))
    with patch("thesis.servicios.busqueda.incrustar_textos", side_effect=lambda textos: [[0.0, 1.0] + [0.0] * 382 for _ in textos]):
        por_mcp = tool_buscar(project_id=str(proyecto.id), query="búsqueda vectorial", source_ids=[str(parcial.id)])
        connections["default"].ensure_connection()
    assert len(por_mcp["results"]) == 1
    assert por_mcp["results"][0]["source_id"] == str(parcial.id)
    assert por_mcp["results"][0]["physical_page"] == 3
