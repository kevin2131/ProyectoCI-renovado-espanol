from uuid import uuid4

import pytest
import hashlib
from django.contrib.auth import get_user_model
from django.db import DatabaseError, transaction
from django.test import Client

from thesis.models import (
    ChapterCitationOccurrence, ChapterDocumentRevision, CitationEvidenceReview, ChapterQualityAssessment,
    CitationReplacementDecision, DocumentoFuente, ExtractoFuente,
)
from thesis.servicios.documentos_capitulo import obtener_capitulo_documento, guardar_capitulo_documento
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.citas_ieee import construir_ieee_cita_view
from thesis.servicios.evidencia_citas import crear_cita_evidencia_candidato, revisar_cita_evidencia
from thesis.servicios.calidad_capitulo import construir_informe_calidad, obtener_informe_capitulo, procesar_evaluacion_semantica
from thesis.servicios.revisiones import asignar_asesor
from thesis.servicios.reemplazos_citas import (
    crear_cita_reemplazo_propuesta, decidir_cita_reemplazo, vista_previa_cita_reemplazo,
)
from thesis.servicios.proyectos import crear_proyecto


@pytest.fixture
def citation_context(db):
    owner = get_user_model().objects.create_user(email="citation-owner@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Citas estructuradas")
    fuente = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia-citation-001",
        title="Título de la fuente de prueba", authors_json=["Autora Uno", "Autor Dos"],
        publication_year=2024, doi="10.1234/citation", publication_venue="Revista de Prueba",
        url="https://example.org/paper", metadata_origin=DocumentoFuente.MetadataOrigin.USER_FILE_IMPORT,
        verification_status=DocumentoFuente.Status.UNVERIFIED_METADATA,
    )
    return owner, proyecto, fuente


def citation_mark(block_id, source_id, *, position=12, locator="p. 4", group_id=None):
    return {
        "group_id": group_id or uuid4(), "block_id": block_id, "position": position,
        "sources": [{"source_id": source_id, "locator": locator}],
    }


@pytest.mark.django_db
def test_citations_are_saved_with_revision_frozen_metadata_and_idempotency(citation_context):
    owner, proyecto, fuente = citation_context
    block_id = str(uuid4())
    tree = {"schema_version": 1, "blocks": [{
        "type": "paragraph", "id": block_id, "text": "Esta afirmación usa evidencia."}]}
    mark = citation_mark(block_id, fuente.id)
    clave = str(uuid4())
    saved = guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, clave, citations=[mark])
    assert saved["citation_manifest_sha256"]
    assert len(saved["citations"]) == 1
    assert saved["citations"][0]["sources"][0]["reference"]["title"] == fuente.title
    repeated = guardar_capitulo_documento(
        owner, proyecto.id, 1, tree, 0, clave, citations=[mark],
    )
    assert repeated["idempotent"] is True
    assert repeated["revision_id"] == saved["revision_id"]
    fuente.title = "Metadato cambiado después de guardar"
    fuente.save(update_fields=["title"])
    actual = obtener_capitulo_documento(owner, proyecto.id, 1)
    assert actual["citations"][0]["sources"][0]["reference"]["title"] == "Título de la fuente de prueba"
    retried_after_metadata_change = guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, clave, citations=[mark])
    assert retried_after_metadata_change["idempotent"] is True
    assert retried_after_metadata_change["citations"][0]["sources"][0]["reference"]["title"] == "Título de la fuente de prueba"
    assert retried_after_metadata_change["document_version"] == 1
    assert retried_after_metadata_change["current_document_version"] == 1
    assert retried_after_metadata_change["is_current"] is True

    newer_tree = {"schema_version": 1, "blocks": [{
        "type": "paragraph", "id": block_id, "text": "Esta afirmación usa evidencia actualizada."}]}
    newer = guardar_capitulo_documento(owner, proyecto.id, 1, newer_tree, 1, str(uuid4()), citations=[mark])
    historical_retry = guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, clave, citations=[mark])
    assert historical_retry["revision_id"] == saved["revision_id"]
    assert historical_retry["document_version"] == 1
    assert historical_retry["current_document_version"] == 2
    assert historical_retry["is_current"] is False
    assert obtener_capitulo_documento(owner, proyecto.id, 1)["revision_id"] == newer["revision_id"]

    with pytest.raises(ErrorDominio) as conflict:
        guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, clave,
                              citations=[{**mark, "position": mark["position"] + 1}])
    assert conflict.value.code == "IDEMPOTENCY_CONFLICT"


@pytest.mark.django_db
def test_citation_document_and_ieee_http_contract(citation_context):
    owner, proyecto, fuente = citation_context
    block_id = str(uuid4())
    client = Client()
    client.force_login(owner)
    respuesta = client.put(
        f"/api/v1/projects/{proyecto.id}/chapters/1/document",
        data={
            "content_tree": {"schema_version": 1, "blocks": [
                {"type": "paragraph", "id": block_id, "text": "Una afirmación con fuente."},
            ]},
            "citations": [{
                "group_id": str(uuid4()), "block_id": block_id, "position": 8,
                "sources": [{"source_id": str(fuente.id), "locator": "p. 4"}],
            }],
            "expected_version": 0,
            "idempotency_key": str(uuid4()),
        },
        content_type="application/json",
    )
    assert respuesta.status_code == 200, respuesta.content
    ieee = client.get(f"/api/v1/projects/{proyecto.id}/chapters/1/citations/ieee")
    assert ieee.status_code == 200, ieee.content
    carga_util = ieee.json()
    assert carga_util["marks"][0]["citation_text"] == "[1]"
    assert carga_util["references"][0]["reference"]["title"] == fuente.title


@pytest.mark.django_db
def test_citation_validation_rejects_nonparagraph_bad_offset_and_foreign_source(citation_context):
    owner, proyecto, fuente = citation_context
    paragraph_id, heading_id = str(uuid4()), str(uuid4())
    tree = {"schema_version": 1, "blocks": [
        {"type": "heading", "id": heading_id, "level": 1, "text": "Capítulo"},
        {"type": "paragraph", "id": paragraph_id, "text": "Texto breve."},
    ]}
    with pytest.raises(ErrorDominio) as wrong_block:
        guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, str(uuid4()),
                              citations=[citation_mark(heading_id, fuente.id)])
    assert wrong_block.value.code == "VALIDATION_ERROR"
    with pytest.raises(ErrorDominio) as bad_offset:
        guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, str(uuid4()),
                              citations=[citation_mark(paragraph_id, fuente.id, position=99)])
    assert bad_offset.value.code == "VALIDATION_ERROR"
    other_project = crear_proyecto(owner, "Proyecto fuente ajeno")
    foreign = DocumentoFuente.objects.create(
        project=other_project, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia-citation-foreign",
        title="Fuente ajena", authors_json=[],
    )
    with pytest.raises(ErrorDominio) as foreign_source:
        guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, str(uuid4()),
                              citations=[citation_mark(paragraph_id, foreign.id, position=4)])
    assert foreign_source.value.code == "NOT_FOUND"


@pytest.mark.django_db
def test_citation_occurrence_is_append_only_in_postgres(citation_context):
    owner, proyecto, fuente = citation_context
    block_id = str(uuid4())
    tree = {"schema_version": 1, "blocks": [{
        "type": "paragraph", "id": block_id, "text": "Una frase con cita."}]}
    saved = guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, str(uuid4()),
                                  citations=[citation_mark(block_id, fuente.id, position=8)])
    occurrence = ChapterCitationOccurrence.objects.get(document_revision_id=saved["revision_id"])
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ChapterCitationOccurrence.objects.filter(pk=occurrence.pk).update(locator="p. 9")
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ChapterCitationOccurrence.objects.filter(pk=occurrence.pk).delete()


@pytest.mark.django_db
def test_postgres_guard_rejects_cross_project_source_and_invalid_anchor(citation_context):
    owner, proyecto, fuente = citation_context
    block_id = str(uuid4())
    tree = {"schema_version": 1, "blocks": [{
        "type": "paragraph", "id": block_id, "text": "Una frase con cita."}]}
    saved = guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, str(uuid4()))
    revision = saved["revision_id"]
    other_project = crear_proyecto(owner, "Proyecto de fuente externa")
    foreign_source = DocumentoFuente.objects.create(
        project=other_project, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA,
        provider_record_id="alicia-citation-db-guard", title="Fuente externa", authors_json=[],
    )

    for source_id, anchor_id in ((foreign_source.id, block_id), (fuente.id, str(uuid4()))):
        fila = ChapterCitationOccurrence(
            document_revision_id=revision, group_id=uuid4(), group_order=1,
            block_id=anchor_id, char_offset=2, source_id=source_id, source_order=1,
            locator="", reference_snapshot={}, reference_sha256="a" * 64, created_by=owner,
        )
        with pytest.raises(DatabaseError):
            with transaction.atomic():
                fila.pk = uuid4()
                fila.save(force_insert=True)


@pytest.mark.django_db
def test_ieee_numbers_follow_first_occurrence_and_frozen_metadata(citation_context):
    owner, proyecto, first_source = citation_context
    second_source = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia-ieee-second",
        title="Segunda fuente", authors_json=["B. Autora"], publication_year=2023,
        publication_venue="Revista B", verification_status=DocumentoFuente.Status.UNVERIFIED_METADATA,
    )
    first_block, second_block = str(uuid4()), str(uuid4())
    tree = {"schema_version": 1, "blocks": [
        {"type": "paragraph", "id": first_block, "text": "Primera afirmación."},
        {"type": "paragraph", "id": second_block, "text": "Segunda afirmación."},
    ]}
    first_group_id = uuid4()
    saved = guardar_capitulo_documento(owner, proyecto.id, 1, tree, 0, str(uuid4()), citations=[
        {"group_id": first_group_id, "block_id": first_block, "position": 5,
         "sources": [
             {"source_id": first_source.id, "locator": "p. 4"},
             {"source_id": second_source.id, "locator": "p. 6"},
         ]},
        citation_mark(second_block, second_source.id, position=5),
    ])
    revision = ChapterDocumentRevision.objects.get(pk=saved["revision_id"])
    view = construir_ieee_cita_view(revision)
    assert [mark["citation_text"] for mark in view["marks"]] == ["[1], [2]", "[2]"]
    assert [item["reference"]["title"] for item in view["references"]] == [
        "Título de la fuente de prueba", "Segunda fuente",
    ]
    assert view["references"][0]["status"] == "METADATA_COMPLETE"
    assert view["references"][1]["status"] == "METADATA_COMPLETE"

    reordered = {"schema_version": 1, "blocks": [tree["blocks"][1], tree["blocks"][0]]}
    updated = guardar_capitulo_documento(owner, proyecto.id, 1, reordered, 1, str(uuid4()), citations=[
        citation_mark(second_block, second_source.id, position=5),
        {"group_id": first_group_id, "block_id": first_block, "position": 5,
         "sources": [
             {"source_id": first_source.id, "locator": "p. 4"},
             {"source_id": second_source.id, "locator": "p. 6"},
         ]},
    ])
    updated_revision = ChapterDocumentRevision.objects.get(pk=updated["revision_id"])
    updated_view = construir_ieee_cita_view(updated_revision)
    assert [mark["citation_text"] for mark in updated_view["marks"]] == ["[1]", "[2], [1]"]
    assert [item["reference"]["title"] for item in updated_view["references"]] == [
        "Segunda fuente", "Título de la fuente de prueba",
    ]


@pytest.mark.django_db
def test_claim_evidence_is_separate_from_identity_and_advisor_review(citation_context):
    owner, proyecto, fuente = citation_context
    advisor = get_user_model().objects.create_user(email="citation-advisor@example.org", password="pass")
    asignar_asesor(owner, proyecto.id, advisor.email)
    texto = "La evidencia textual permite revisar esta afirmación académica."
    block_id = str(uuid4())
    saved = guardar_capitulo_documento(owner, proyecto.id, 1, {
        "schema_version": 1,
        "blocks": [{"type": "paragraph", "id": block_id, "text": texto}],
    }, 0, str(uuid4()), citations=[citation_mark(block_id, fuente.id, position=15)])
    occurrence = ChapterCitationOccurrence.objects.get(document_revision_id=saved["revision_id"])
    fuente.verification_status = DocumentoFuente.Status.TEXT_CHECKED
    fuente.save(update_fields=["verification_status"])
    excerpt_text = "Este pasaje corresponde al texto extraído del documento fuente."
    excerpt = ExtractoFuente.objects.create(
        source=fuente, chunk_no=1, page_no=4, text=excerpt_text,
        text_sha256=hashlib.sha256(excerpt_text.encode()).hexdigest(),
    )
    candidato = crear_cita_evidencia_candidato(
        owner, proyecto.id, 1, occurrence.id, excerpt.id, 0, len(texto),
        0, len(excerpt_text), str(uuid4()),
    )
    assert candidato["status"] == CitationEvidenceReview.Status.CANDIDATE
    assert candidato["source_identity"] == "NOT_CHECKED"
    assert candidato["source_text_status"] == DocumentoFuente.Status.TEXT_CHECKED
    assert candidato["automated_semantic_assessment"] == "NOT_PERFORMED"

    decision_key = str(uuid4())
    decision = revisar_cita_evidencia(
        advisor, proyecto.id, 1, candidato["review_id"], CitationEvidenceReview.Status.SUPPORTS,
        expected_version=1, idempotency_key=decision_key, note="Revisión humana del pasaje.",
    )
    assert decision["status"] == CitationEvidenceReview.Status.SUPPORTS
    assert decision["review_version"] == 2
    assert decision["previous_review_id"] == candidato["review_id"]
    assert CitationEvidenceReview.objects.filter(occurrence=occurrence).count() == 2
    informe = obtener_informe_capitulo(owner, proyecto.id, 1)
    assert {item["code"] for item in informe["findings"]} == {"UNEDITED_PLACEHOLDER"}
    assert informe["ai_status"] == "NOT_REQUESTED"
    with pytest.raises(ErrorDominio) as changed_note:
        revisar_cita_evidencia(
            advisor, proyecto.id, 1, candidato["review_id"], CitationEvidenceReview.Status.SUPPORTS,
            expected_version=1, idempotency_key=decision_key, note="Justificación alterada.",
        )
    assert changed_note.value.code == "IDEMPOTENCY_CONFLICT"


@pytest.mark.django_db
def test_quality_report_warns_missing_passage_and_blocks_literal_mismatch(citation_context):
    owner, proyecto, fuente = citation_context
    texto = 'La fuente afirma «la cifra fue 25%» y sustenta el análisis.'
    block_id = str(uuid4())
    saved = guardar_capitulo_documento(owner, proyecto.id, 1, {
        "schema_version": 1, "blocks": [{"type": "paragraph", "id": block_id, "text": texto}],
    }, 0, str(uuid4()), citations=[citation_mark(block_id, fuente.id, position=25)])
    revision = ChapterDocumentRevision.objects.get(pk=saved["revision_id"])
    sin_pasaje = construir_informe_calidad(project_title="Tesis", content_md=texto, revision=revision)
    assert sin_pasaje["blocking"] is False
    assert [item["code"] for item in sin_pasaje["findings"]] == ["PASSAGE_MISSING"]
    fuente.verification_status = DocumentoFuente.Status.TEXT_CHECKED
    fuente.save(update_fields=["verification_status"])
    pasaje = "La cifra observada fue 20% en la muestra examinada."
    extracto = ExtractoFuente.objects.create(source=fuente, chunk_no=1, page_no=4, text=pasaje,
                                            text_sha256=hashlib.sha256(pasaje.encode()).hexdigest())
    aparicion = ChapterCitationOccurrence.objects.get(document_revision=revision)
    crear_cita_evidencia_candidato(owner, proyecto.id, 1, aparicion.id, extracto.id,
                                   0, len(texto), 0, len(pasaje), str(uuid4()))
    informe = construir_informe_calidad(project_title="Tesis", content_md=texto, revision=revision)
    assert informe["blocking"] is True
    assert {item["code"] for item in informe["findings"]} >= {"LITERAL_QUOTE_MISMATCH", "NUMERIC_SUPPORT_UNCLEAR"}


def test_quality_report_blocks_known_placeholders_without_database():
    informe = construir_informe_calidad(project_title="Título por definir",
                                        content_md="[COMPLETAR CON DATO EMPÍRICO LOCAL]", revision=None)
    assert informe["blocking"] is True
    assert [item["code"] for item in informe["findings"]] == ["UNEDITED_PLACEHOLDER", "UNEDITED_PLACEHOLDER"]


@pytest.mark.django_db
def test_semantic_assessment_is_assistive_and_keeps_provider_provenance(citation_context, monkeypatch):
    owner, proyecto, fuente = citation_context
    texto = "Esta afirmación dispone de un respaldo documental comprobable."
    block_id = str(uuid4())
    saved = guardar_capitulo_documento(owner, proyecto.id, 1, {
        "schema_version": 1, "blocks": [{"type": "paragraph", "id": block_id, "text": texto}],
    }, 0, str(uuid4()), citations=[citation_mark(block_id, fuente.id, position=20)])
    revision = ChapterDocumentRevision.objects.get(pk=saved["revision_id"])
    fuente.verification_status = DocumentoFuente.Status.TEXT_CHECKED
    fuente.save(update_fields=["verification_status"])
    pasaje = "Documento examinado con datos de la investigación."
    extracto = ExtractoFuente.objects.create(source=fuente, chunk_no=1, page_no=5, text=pasaje,
                                            text_sha256=hashlib.sha256(pasaje.encode()).hexdigest())
    aparicion = ChapterCitationOccurrence.objects.get(document_revision=revision)
    crear_cita_evidencia_candidato(owner, proyecto.id, 1, aparicion.id, extracto.id,
                                   0, len(texto), 0, len(pasaje), str(uuid4()))
    informe = construir_informe_calidad(project_title="Tesis", content_md=texto, revision=revision)
    trabajo = ChapterQualityAssessment.objects.create(document_revision=revision, requested_by=owner,
                                                       input_sha256=informe["input_sha256"], status="RUNNING")

    class Respuesta:
        content_json = {"findings": [{"occurrence_id": str(aparicion.id), "kind": "UNCERTAIN",
                                      "note": "El pasaje disponible no permite confirmar toda la afirmación."}]}
        provider = "provider-test"
        model = "model-test"

    class Adaptador:
        def generar_estructurado(self, **kwargs):
            return Respuesta()

    monkeypatch.setattr("thesis.servicios.calidad_capitulo.obtener_config_llm_usuario",
                        lambda usuario: ("provider-test", "model-test", "key-test", ""))
    monkeypatch.setattr("thesis.servicios.calidad_capitulo.obtener_adaptador_llm", lambda *a, **kw: Adaptador())
    procesar_evaluacion_semantica(trabajo.id)
    informe_final = construir_informe_calidad(project_title="Tesis", content_md=texto, revision=revision)
    assert informe_final["ai_status"] == "SUCCEEDED"
    assert informe_final["ai_model"] == "model-test"
    assert informe_final["blocking"] is False
    assert any(item["code"] == "UNCERTAIN" and item["severity"] == "WARNING" for item in informe_final["findings"])


@pytest.mark.django_db
def test_citation_replacement_requires_acceptance_and_creates_new_revision(citation_context):
    owner, proyecto, old_source = citation_context
    new_source = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia-replacement",
        title="Fuente alternativa", authors_json=["C. Autora"], publication_year=2025,
        publication_venue="Revista C", verification_status=DocumentoFuente.Status.UNVERIFIED_METADATA,
    )
    block_id = str(uuid4())
    saved = guardar_capitulo_documento(owner, proyecto.id, 1, {
        "schema_version": 1,
        "blocks": [{"type": "paragraph", "id": block_id, "text": "Una afirmación citada."}],
    }, 0, str(uuid4()), citations=[citation_mark(block_id, old_source.id, position=10)])
    occurrence = ChapterCitationOccurrence.objects.get(document_revision_id=saved["revision_id"])
    proposal = crear_cita_reemplazo_propuesta(
        owner, proyecto.id, 1, occurrence.id, new_source.id,
        "La fuente alternativa se propone para revisión académica.", str(uuid4()),
    )
    preview = vista_previa_cita_reemplazo(owner, proyecto.id, 1, proposal["proposal_id"])
    assert preview["preview"]["requires_explicit_acceptance"] is True
    assert preview["preview"]["from"]["title"] == old_source.title
    assert preview["preview"]["to"]["title"] == new_source.title
    assert ChapterDocumentRevision.objects.count() == 1

    decision_key = str(uuid4())
    decision = decidir_cita_reemplazo(
        owner, proyecto.id, 1, proposal["proposal_id"], CitationReplacementDecision.Status.ACCEPTED,
        expected_document_version=proposal["expected_document_version"], idempotency_key=decision_key,
    )
    assert decision["decision"]["status"] == CitationReplacementDecision.Status.ACCEPTED
    assert decision["decision"]["resulting_document_revision_id"] != saved["revision_id"]
    assert ChapterDocumentRevision.objects.count() == 2
    old_occurrence = ChapterCitationOccurrence.objects.get(pk=occurrence.pk)
    assert old_occurrence.source_id == old_source.id
    new_revision = ChapterDocumentRevision.objects.get(pk=decision["decision"]["resulting_document_revision_id"])
    new_occurrence = ChapterCitationOccurrence.objects.get(document_revision=new_revision)
    assert new_occurrence.source_id == new_source.id
    assert new_occurrence.reference_snapshot["title"] == new_source.title
    with pytest.raises(ErrorDominio) as changed_reason:
        decidir_cita_reemplazo(
            owner, proyecto.id, 1, proposal["proposal_id"], CitationReplacementDecision.Status.ACCEPTED,
            expected_document_version=proposal["expected_document_version"], idempotency_key=decision_key,
            reason="Razón distinta.",
        )
    assert changed_reason.value.code == "VERSION_CONFLICT"
