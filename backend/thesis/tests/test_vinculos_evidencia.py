import hashlib
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.test import Client

from thesis.models import (
    AgentConnection, DocumentoFuente, EvidenceLink, ExtractoFuente,
    SourcePassage, SourceSegment,
)
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.revisiones import asignar_asesor
from thesis.servicios.vinculos_evidencia import (
    crear_evidencia_vinculo_desde_pasaje,
    listar_evidencia_vinculos,
    revisar_evidencia_vinculo,
)


@pytest.fixture
def evidence_context(db):
    User = get_user_model()
    owner = User.objects.create_user(email="evidence-owner@example.test", password="pwd")
    advisor = User.objects.create_user(email="evidence-advisor@example.test", password="pwd")
    outsider = User.objects.create_user(email="evidence-outsider@example.test", password="pwd")
    project = crear_proyecto(owner, "Proyecto sintético de evidencia")
    asignar_asesor(owner, project.id, advisor.email)
    source = DocumentoFuente.objects.create(
        project=project,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Artículo PDF sintético de evidencia",
        storage_key=f"projects/{project.id}/sources/evidence.pdf",
        original_filename="evidence-synthetic.pdf",
        mime_type="application/pdf",
        sha256="a" * 64,
        derived_sha256="b" * 64,
        page_count=3,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        extraction_state=DocumentoFuente.ExtractionState.EXTRACTED,
        extraction_method=DocumentoFuente.ExtractionMethod.POPPLER,
    )
    text = "El estudio sintético registra una mejora observada en el grupo de prueba."
    excerpt_text = "  " + text + "  Fin del extracto."
    excerpt = ExtractoFuente.objects.create(
        source=source,
        chunk_no=1,
        page_no=2,
        text=excerpt_text,
        text_sha256=hashlib.sha256(excerpt_text.encode()).hexdigest(),
    )
    passage = SourcePassage.objects.create(
        excerpt=excerpt,
        start_char=0,
        text=text,
        text_sha256=hashlib.sha256(text.encode()).hexdigest(),
        embedding=[0.0] * 384,
        embedding_model="synthetic-test-only",
    )
    return owner, advisor, outsider, project, source, excerpt, passage


def test_pdf_passage_link_pins_physical_page_hashes_and_idempotency(evidence_context):
    owner, _, _, project, source, excerpt, passage = evidence_context
    claim = "El grupo de prueba mostró una mejora según el estudio sintético."
    key = uuid4()

    link = crear_evidencia_vinculo_desde_pasaje(owner, project.id, passage.id, claim, key)
    replay = crear_evidencia_vinculo_desde_pasaje(owner, project.id, passage.id, claim, key)

    assert link["status"] == EvidenceLink.Status.CANDIDATE
    assert link["automatically_verified"] is False
    assert link["physical_page"] == 2
    assert link["source_title"] == source.title
    assert link["source_sha256"] == source.sha256
    assert link["extraction_sha256"] == source.derived_sha256
    assert link["excerpt_sha256"] == excerpt.text_sha256
    assert link["passage_sha256"] == passage.text_sha256
    assert link["matched_text"] == passage.text
    assert link["start_char"] == 2  # el pasaje indexado quitó dos espacios iniciales
    assert link["end_char"] == link["start_char"] + len(passage.text)
    assert link["idempotent_replay"] is False
    assert replay["evidence_link_id"] == link["evidence_link_id"]
    assert replay["idempotent_replay"] is True
    assert EvidenceLink.objects.filter(project=project, created_by=owner).count() == 1

    with pytest.raises(ErrorDominio) as conflicto:
        crear_evidencia_vinculo_desde_pasaje(
            owner, project.id, passage.id, "Una afirmación distinta para el mismo ID.", key,
        )
    assert conflicto.value.code == "IDEMPOTENCY_CONFLICT"

    with pytest.raises(ErrorDominio) as mcp_sin_conexion:
        crear_evidencia_vinculo_desde_pasaje(
            owner, project.id, passage.id, claim, uuid4(),
            creation_channel=EvidenceLink.CreationChannel.MCP,
        )
    assert mcp_sin_conexion.value.code == "AGENT_CONNECTION_REQUIRED"


def test_fuente_parcial_explica_procesamiento_pendiente(evidence_context):
    owner, _, _, project, source, _, passage = evidence_context
    source.verification_status = DocumentoFuente.Status.OCR_REQUIRED
    source.save(update_fields=["verification_status"])
    with pytest.raises(ErrorDominio) as error:
        crear_evidencia_vinculo_desde_pasaje(
            owner, project.id, passage.id, "Afirmación sintética del tesista.", uuid4(),
        )
    assert error.value.code == "VALIDATION_ERROR"
    assert "OCR" in str(error.value)
    assert not EvidenceLink.objects.filter(project=project).exists()


def test_pdf_passage_link_enforces_project_owner_and_physical_pdf(evidence_context):
    owner, _, outsider, project, source, excerpt, passage = evidence_context
    with pytest.raises(ErrorDominio) as no_miembro:
        crear_evidencia_vinculo_desde_pasaje(
            outsider, project.id, passage.id, "Afirmación sintética del tesista.", uuid4(),
        )
    assert no_miembro.value.code == "NOT_FOUND"

    otro_proyecto = crear_proyecto(owner, "Otro proyecto aislado")
    with pytest.raises(ErrorDominio) as otra_procedencia:
        crear_evidencia_vinculo_desde_pasaje(
            owner, otro_proyecto.id, passage.id, "Afirmación sintética del tesista.", uuid4(),
        )
    assert otra_procedencia.value.code == "NOT_FOUND"

    segment = SourceSegment.objects.create(
        source=source,
        sequence_no=1,
        kind=SourceSegment.Kind.PARAGRAPH,
        locator_json={"paragraph": 1},
        text="Un segmento sin página física verificable.",
        text_sha256=hashlib.sha256("Un segmento sin página física verificable.".encode()).hexdigest(),
        extraction_method="SYNTHETIC",
        extraction_version="test",
    )
    office_like_passage = SourcePassage.objects.create(
        segment=segment,
        start_char=0,
        text=segment.text,
        text_sha256=segment.text_sha256,
        embedding=[0.0] * 384,
        embedding_model="synthetic-test-only",
    )
    with pytest.raises(ErrorDominio) as sin_pagina:
        crear_evidencia_vinculo_desde_pasaje(
            owner, project.id, office_like_passage.id,
            "Afirmación sobre un segmento sin página.", uuid4(),
        )
    assert sin_pagina.value.code == "PHYSICAL_PAGE_REQUIRED"

    SourcePassage.objects.filter(pk=passage.pk).update(text="texto alterado")
    with pytest.raises(ErrorDominio) as hash_invalido:
        crear_evidencia_vinculo_desde_pasaje(
            owner, project.id, passage.id, "Afirmación tras alterar el hash.", uuid4(),
        )
    assert hash_invalido.value.code == "INTEGRITY_ERROR"


def test_advisor_review_is_scoped_and_fenced_by_source_hash(evidence_context):
    owner, advisor, outsider, project, source, _, passage = evidence_context
    claim = "La afirmación sintética requiere evaluación humana del asesor."
    link = crear_evidencia_vinculo_desde_pasaje(owner, project.id, passage.id, claim, uuid4())

    with pytest.raises(ErrorDominio) as no_asesor:
        revisar_evidencia_vinculo(outsider, project.id, link["evidence_link_id"], "CONFIRMED")
    assert no_asesor.value.code == "NOT_FOUND"

    confirmada = revisar_evidencia_vinculo(
        advisor, project.id, link["evidence_link_id"], "CONFIRMED", "Revisión sintética.",
    )
    assert confirmada["status"] == EvidenceLink.Status.CONFIRMED
    assert confirmada["reviewed_by_id"] == advisor.pk
    assert confirmada["review_note"] == "Revisión sintética."

    otro = crear_evidencia_vinculo_desde_pasaje(owner, project.id, passage.id, claim, uuid4())
    DocumentoFuente.objects.filter(pk=source.pk).update(sha256="c" * 64)
    with pytest.raises(ErrorDominio) as fuente_cambiada:
        revisar_evidencia_vinculo(advisor, project.id, otro["evidence_link_id"], "REJECTED")
    assert fuente_cambiada.value.code == "VERSION_CONFLICT"


def test_advisor_review_rejects_tampered_pinned_passage_text(evidence_context):
    from django.db import DatabaseError, transaction

    owner, advisor, _, project, _, _, passage = evidence_context
    link = crear_evidencia_vinculo_desde_pasaje(
        owner, project.id, passage.id,
        "Afirmación sintética con hash de pasaje fijado.", uuid4(),
    )
    with pytest.raises(DatabaseError, match="Evidence provenance is immutable"):
        with transaction.atomic():
            EvidenceLink.objects.filter(pk=link["evidence_link_id"]).update(matched_text="texto manipulado")
    persistido = EvidenceLink.objects.get(pk=link["evidence_link_id"])
    assert persistido.matched_text == passage.text
    assert persistido.passage_sha256 == passage.text_sha256
    assert revisar_evidencia_vinculo(advisor, project.id, link["evidence_link_id"], "CONFIRMED")["status"] == EvidenceLink.Status.CONFIRMED


def test_deleting_passage_with_evidence_is_blocked(evidence_context):
    from django.db.models import ProtectedError

    owner, advisor, _, project, _, _, passage = evidence_context
    link = crear_evidencia_vinculo_desde_pasaje(
        owner, project.id, passage.id,
        "La evidencia académica protege el pasaje que fija su procedencia.", uuid4(),
    )
    passage_hash = link["passage_sha256"]

    with pytest.raises(ProtectedError):
        passage.delete()

    persisted = EvidenceLink.objects.get(pk=link["evidence_link_id"])
    assert persisted.passage_id == passage.pk
    assert persisted.passage_sha256 == passage_hash
    assert SourcePassage.objects.filter(pk=passage.pk).exists()
    assert revisar_evidencia_vinculo(
        advisor, project.id, persisted.pk, EvidenceLink.Status.CONFIRMED,
    )["status"] == EvidenceLink.Status.CONFIRMED


def test_api_requires_csrf_and_returns_only_project_links(evidence_context):
    owner, _, outsider, project, _, _, passage = evidence_context
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    client.get("/api/v1/auth/session/")
    csrf = client.cookies["csrftoken"].value
    url = f"/api/v1/projects/{project.id}/evidence-links/from-passage"
    payload = {
        "passage_id": passage.id,
        "claim_text": "Una afirmación del titular para revisar su fuente.",
        "idempotency_key": str(uuid4()),
    }
    without_csrf = client.post(url, data=json.dumps(payload), content_type="application/json")
    assert without_csrf.status_code == 403
    canal_falsificado = client.post(
        url,
        data=json.dumps({**payload, "creation_channel": "MCP", "agent_connection_id": str(uuid4())}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf,
    )
    assert canal_falsificado.status_code == 422
    created = client.post(
        url, data=json.dumps(payload), content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert created.status_code == 201
    assert created.json()["status"] == EvidenceLink.Status.CANDIDATE
    assert created.json()["physical_page"] == 2
    assert created.json()["creation_channel"] == EvidenceLink.CreationChannel.WEB
    assert created.json()["agent_connection_id"] is None

    client.force_login(outsider)
    assert client.get(f"/api/v1/projects/{project.id}/evidence-links").status_code == 404
    assert client.post(
        url, data=json.dumps(payload), content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    ).status_code == 404


@pytest.mark.django_db(transaction=True)
def test_mcp_exposes_same_project_scoped_link_operation(evidence_context, monkeypatch):
    from django.db import connections
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp_server.server import app
    from thesis.servicios.autenticacion_mcp import emitir_token

    owner, advisor, outsider, project, _, _, passage = evidence_context
    tool_vincular = app._tool_manager._tools["vincular_pasaje_a_afirmacion"].fn
    tool_listar = app._tool_manager._tools["listar_vinculos_evidencia"].fn
    tool_revisar = app._tool_manager._tools["revisar_vinculo_evidencia"].fn
    otro_proyecto = crear_proyecto(owner, "Proyecto fuera del alcance BYOA")
    conexion = AgentConnection.objects.create(
        user=owner,
        project=project,
        name="Conexión sintética de prueba",
        runtime=AgentConnection.Runtime.CODEX_CLI,
        connector_token_hash=hashlib.sha256(uuid4().bytes).hexdigest(),
        expires_at=timezone.now() + timedelta(hours=1),
    )
    token_titular = emitir_token(owner, agent_connection=conexion)
    token_asesor = emitir_token(advisor)
    token_externo = emitir_token(outsider)
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", token_titular)
    claim = "El mismo vínculo también está disponible mediante MCP."
    idempotency_key = uuid4()
    vinculo_web = crear_evidencia_vinculo_desde_pasaje(
        owner, project.id, passage.id, claim, idempotency_key,
    )
    assert vinculo_web["creation_channel"] == EvidenceLink.CreationChannel.WEB
    connections["default"].ensure_connection()
    with pytest.raises(ToolError, match="IDEMPOTENCY_CONFLICT"):
        tool_vincular(
            project_id=str(project.id), passage_id=passage.id,
            claim_text=claim, idempotency_key=str(idempotency_key),
        )

    idempotency_key = uuid4()
    result = tool_vincular(
        project_id=str(project.id), passage_id=passage.id,
        claim_text=claim, idempotency_key=str(idempotency_key),
    )
    assert result["status"] == EvidenceLink.Status.CANDIDATE
    assert result["physical_page"] == 2
    assert result["automatically_verified"] is False
    assert result["creation_channel"] == EvidenceLink.CreationChannel.MCP
    assert result["agent_connection_id"] == str(conexion.pk)

    connections["default"].ensure_connection()
    replay = tool_vincular(
        project_id=str(project.id), passage_id=passage.id,
        claim_text=claim, idempotency_key=str(idempotency_key),
    )
    assert replay["evidence_link_id"] == result["evidence_link_id"]
    assert replay["idempotent_replay"] is True

    connections["default"].ensure_connection()
    otra_conexion = AgentConnection.objects.create(
        user=owner,
        project=project,
        name="Segunda conexión sintética",
        runtime=AgentConnection.Runtime.OPENCODE_CLI,
        connector_token_hash=hashlib.sha256(uuid4().bytes).hexdigest(),
        expires_at=timezone.now() + timedelta(hours=1),
    )
    token_otra_conexion = emitir_token(owner, agent_connection=otra_conexion)
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", token_otra_conexion)
    with pytest.raises(ToolError, match="IDEMPOTENCY_CONFLICT"):
        tool_vincular(
            project_id=str(project.id), passage_id=passage.id,
            claim_text=claim, idempotency_key=str(idempotency_key),
        )

    connections["default"].ensure_connection()
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(owner))
    with pytest.raises(ToolError, match="AGENT_CONNECTION_REQUIRED"):
        tool_vincular(
            project_id=str(project.id), passage_id=passage.id,
            claim_text="Sin conexión BYOA no se atribuye intervención MCP.",
            idempotency_key=str(uuid4()),
        )

    monkeypatch.setenv("TESISMCP_MCP_TOKEN", token_titular)

    connections["default"].ensure_connection()
    with pytest.raises(ToolError, match="NOT_FOUND"):
        tool_vincular(
            project_id=str(otro_proyecto.id), passage_id=passage.id,
            claim_text=claim, idempotency_key=str(uuid4()),
        )

    connections["default"].ensure_connection()
    listado = tool_listar(project_id=str(project.id))
    assert listado[0]["evidence_link_id"] == result["evidence_link_id"]
    assert listado[0]["physical_page"] == 2

    connections["default"].ensure_connection()
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", token_asesor)
    revisado = tool_revisar(
        project_id=str(project.id), link_id=result["evidence_link_id"],
        decision="CONFIRMED", note="Revisión MCP sintética.",
    )
    assert revisado["status"] == EvidenceLink.Status.CONFIRMED
    assert revisado["review_note"] == "Revisión MCP sintética."

    connections["default"].ensure_connection()
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", token_externo)
    with pytest.raises(ToolError, match="NOT_FOUND"):
        tool_vincular(
            project_id=str(project.id), passage_id=passage.id,
            claim_text=claim, idempotency_key=str(uuid4()),
        )


@pytest.mark.django_db(transaction=True)
def test_mcp_vincular_evidencia_registra_canal_y_actualiza_last_seen(evidence_context, monkeypatch):
    from django.db import connections
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp_server.server import app
    from thesis.servicios.autenticacion_mcp import emitir_token

    owner, advisor, _, project, _, excerpt, _ = evidence_context
    conexion = AgentConnection.objects.create(
        user=owner,
        project=project,
        name="Conector Excerpt MCP",
        runtime=AgentConnection.Runtime.ANTIGRAVITY_CLI,
        connector_token_hash=hashlib.sha256(uuid4().bytes).hexdigest(),
        expires_at=timezone.now() + timedelta(hours=1),
    )
    assert conexion.last_seen_at is None
    tool_vincular_ext = app._tool_manager._tools["vincular_evidencia"].fn
    tool_revisar = app._tool_manager._tools["revisar_vinculo_evidencia"].fn

    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(owner))
    connections["default"].ensure_connection()
    with pytest.raises(ToolError, match="AGENT_CONNECTION_REQUIRED"):
        tool_vincular_ext(
            project_id=str(project.id), excerpt_id=excerpt.id,
            claim_text="Afirmación desde extracto sin conexión BYOA.",
            start_char=2, end_char=18, matched_text=excerpt.text[2:18],
        )

    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(owner, agent_connection=conexion))
    connections["default"].ensure_connection()
    creado = tool_vincular_ext(
        project_id=str(project.id), excerpt_id=excerpt.id,
        claim_text="Afirmación directa sobre extracto desde cliente MCP.",
        start_char=2, end_char=18, matched_text=excerpt.text[2:18],
    )
    connections["default"].ensure_connection()
    conexion.refresh_from_db()
    assert conexion.last_seen_at is not None
    assert creado["creation_channel"] == EvidenceLink.CreationChannel.MCP
    assert creado["agent_connection_id"] == str(conexion.pk)
    assert creado["created_by_id"] == owner.id
    assert creado["created_at"] is not None
    assert creado["reviewed_at"] is None

    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(advisor))
    connections["default"].ensure_connection()
    revisado = tool_revisar(
        project_id=str(project.id), link_id=creado["evidence_link_id"],
        decision="CONFIRMED", note="Verificado en sesión.",
    )
    assert revisado["reviewed_at"] is not None
