from uuid import uuid4
from unittest.mock import patch
import json
import asyncio
import hashlib

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from docx import Document

from thesis.models import Chapter, ChapterRevision, ProjectParticipant, ReviewComment, ReviewEvent, DocumentoFuente, ExtractoFuente
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.evidencia import comprobar_fuente_doi, localizar_cita
from thesis.servicios.vinculos_evidencia import crear_evidencia_vinculo, revisar_evidencia_vinculo
from thesis.servicios.exportaciones import exportar_instantanea_aprobada_docx, exportar_borrador_docx
from thesis.servicios.documentos_capitulo import obtener_capitulo_documento, guardar_capitulo_documento
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.revisiones import agregar_comentario, asignar_asesor, decidir_capitulo, listar_comentarios, resolver_comentario
from thesis.servicios.pasos import obtener_capitulo, guardar_paso, enviar_capitulo
from thesis.servicios.contratos_pasos import P20Output
from pydantic import ValidationError


@pytest.fixture
def context(db):
    users = get_user_model().objects
    owner = users.create_user(email="flow-owner@example.org", password="pass", display_name="Ana")
    advisor = users.create_user(email="flow-advisor@example.org", password="pass", display_name="Asesora")
    outsider = users.create_user(email="flow-outsider@example.org", password="pass", display_name="Otra")
    proyecto = crear_proyecto(owner, "Tesis")
    return owner, advisor, outsider, proyecto


def outputs():
    candidates = [{"id": i, "titulo_tentativo": f"Tema candidato número {i}", "pros": ["Acceso"],
                   "contras": ["Tiempo"], "viabilidad_preliminar": "MEDIA"} for i in range(1, 6)]
    score = {"acceso_a_datos": 4, "relevancia_profesional": 4, "brecha_conocimiento": 4,
             "recursos_disponibles": 4}
    matrix = [{"tema_id": i, "titulo": f"Tema candidato número {i}", "puntajes": score,
               "puntaje_total": 16, "justificacion_eleccion": "Se dispone de datos y tiempo suficiente."}
              for i in range(1, 4)]
    introduction = "\n\n".join(["palabra " * 90] * 3).strip()
    return [
        {"temas_propuestos": candidates, "tema_preseleccionado_id": 1},
        {"matriz_comparativa": matrix, "tema_ganador_id": 1, "tema_ganador_titulo": matrix[0]["titulo"]},
        {"ods_principal_numero": 4, "ods_principal_nombre": "Educación de calidad",
         "meta_ods_especifica": "4.4", "argumento_alineacion": "El trabajo aborda acceso a formación y necesidades de una comunidad educativa concreta.",
         "linea_utp_vinculada": "Tecnología educativa"},
        {"titulo_oficial": "Uso de herramientas digitales en estudiantes de Piura durante 2026",
         "conteo_palabras": 10, "variables_confirmadas": ["herramientas digitales"],
         "unidad_analisis_confirmada": "estudiantes", "lugar_confirmado": "Piura", "periodo_confirmado": 2026},
        {"contenido_markdown": introduction, "num_parrafos": 3, "palabras_totales": 270},
    ]


def test_draft_export_contains_saved_revision_and_enforces_membership(context):
    owner, _, outsider, proyecto = context
    guardar_paso(owner, proyecto.id, "P01", "# Tema propio\nTexto redactado por el tesista.", outputs()[0], 0, str(uuid4()))
    documento = Document(exportar_borrador_docx(owner, proyecto.id))
    assert round(documento.sections[0].left_margin.cm, 1) == 3.0
    assert documento.styles["Normal"].font.name == "Arial"
    body = "\n".join(paragraph.text for paragraph in documento.paragraphs)
    assert "Texto redactado por el tesista." in body
    assert "Capítulo 1" in body
    assert "Capítulo 2" not in body
    client = Client()
    client.force_login(owner)
    respuesta = client.get(f"/api/v1/projects/{proyecto.id}/export/draft.docx")
    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    with pytest.raises(ErrorDominio) as denied:
        exportar_borrador_docx(outsider, proyecto.id)
    assert denied.value.code == "NOT_FOUND"
    client.force_login(outsider)
    assert client.get(f"/api/v1/projects/{proyecto.id}/export/draft.docx").status_code == 404


def test_approved_snapshot_export_is_frozen_and_requires_approved_snapshot(context):
    owner, advisor, outsider, proyecto = context
    asignar_asesor(owner, proyecto.id, advisor.email)
    for indice, salida in enumerate(outputs(), start=1):
        guardar_paso(owner, proyecto.id, f"P{indice:02d}", f"Texto congelado de P{indice:02d}", salida,
                  indice - 1, str(uuid4()))
    submitted = enviar_capitulo(owner, proyecto.id, 1)

    with pytest.raises(ErrorDominio) as pending:
        exportar_instantanea_aprobada_docx(owner, proyecto.id, 1)
    assert pending.value.code == "VERSION_CONFLICT"

    decidir_capitulo(advisor, proyecto.id, 1, "APPROVE")
    flujo = exportar_instantanea_aprobada_docx(owner, proyecto.id, 1)
    documento = Document(flujo)
    body = "\n".join(paragraph.text for paragraph in documento.paragraphs)
    assert "Capítulo 1" in body
    assert "Texto congelado de P01" in body
    assert "Texto congelado de P05" in body
    assert submitted["snapshot"]["id"] in body
    assert submitted["snapshot"]["payload_sha256"] in body
    assert "temas_propuestos" not in body
    assert round(documento.sections[0].left_margin.cm, 1) == 3.0

    client = Client()
    client.force_login(owner)
    respuesta = client.get(f"/api/v1/projects/{proyecto.id}/chapters/1/export/approved.docx")
    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert respuesta["Content-Disposition"].endswith('filename="capitulo-1-aprobado.docx"')

    with pytest.raises(ErrorDominio) as denied:
        exportar_instantanea_aprobada_docx(outsider, proyecto.id, 1)
    assert denied.value.code == "NOT_FOUND"
    client.force_login(outsider)
    assert client.get(f"/api/v1/projects/{proyecto.id}/chapters/1/export/approved.docx").status_code == 404

    decidir_capitulo(advisor, proyecto.id, 1, "REOPEN", "Corrección posterior")
    with pytest.raises(ErrorDominio) as reopened:
        exportar_instantanea_aprobada_docx(owner, proyecto.id, 1)
    assert reopened.value.code == "VERSION_CONFLICT"


def test_canonical_chapter_document_versioning_snapshot_and_export(context):
    owner, advisor, outsider, proyecto = context
    asignar_asesor(owner, proyecto.id, advisor.email)
    for indice, salida in enumerate(outputs(), start=1):
        guardar_paso(owner, proyecto.id, f"P{indice:02d}", f"Texto legado de P{indice:02d}", salida,
                  indice - 1, str(uuid4()))

    client = Client()
    client.force_login(owner)
    legacy = client.get(f"/api/v1/projects/{proyecto.id}/chapters/1/document")
    assert legacy.status_code == 200
    assert legacy.json()["is_legacy_projection"] is True
    assert "P05. Redacción de la Introducción" in legacy.json()["content_md"]
    assert "P01. Mapa de temas viables" not in legacy.json()["content_md"]

    first_tree = {
        "schema_version": 1,
        "blocks": [
            {"type": "heading", "id": str(uuid4()), "level": 1, "text": "Capítulo canónico"},
            {"type": "paragraph", "id": str(uuid4()), "text": "Texto editable que debe quedar congelado."},
            {"type": "bullet_list", "id": str(uuid4()), "items": ["Elemento uno", "Elemento dos"]},
        ],
    }
    idempotency_key = str(uuid4())
    save_response = client.put(
        f"/api/v1/projects/{proyecto.id}/chapters/1/document",
        data=json.dumps({"content_tree": first_tree, "expected_version": 0,
                         "idempotency_key": idempotency_key}),
        content_type="application/json",
    )
    assert save_response.status_code == 200
    first_saved = save_response.json()
    assert first_saved["document_version"] == 1
    assert first_saved["content_tree"] == first_tree
    assert "# Capítulo canónico" in first_saved["content_md"]
    repeated = client.put(
        f"/api/v1/projects/{proyecto.id}/chapters/1/document",
        data=json.dumps({"content_tree": first_tree, "expected_version": 0,
                         "idempotency_key": idempotency_key}),
        content_type="application/json",
    )
    assert repeated.status_code == 200
    assert repeated.json()["idempotent"] is True
    assert repeated.json()["revision_id"] == first_saved["revision_id"]

    current_profile_version = first_saved["state_version"]
    guardar_paso(owner, proyecto.id, "P05", "Revisión de paso posterior", outputs()[4],
              current_profile_version, str(uuid4()))
    with pytest.raises(ErrorDominio) as stale_document:
        enviar_capitulo(owner, proyecto.id, 1)
    assert stale_document.value.code == "CONTEXT_STALE"

    second_tree = {
        "schema_version": 1,
        "blocks": [
            {"type": "heading", "id": first_tree["blocks"][0]["id"], "level": 1, "text": "Capítulo canónico"},
            {"type": "paragraph", "id": first_tree["blocks"][1]["id"], "text": "Texto editado y revisado."},
        ],
    }
    second_saved = guardar_capitulo_documento(
        owner, proyecto.id, 1, second_tree, expected_version=1, idempotency_key=str(uuid4()),
    )
    submitted = enviar_capitulo(owner, proyecto.id, 1)
    snapshot = Chapter.objects.get(project=proyecto, number=1).submitted_snapshot
    assert snapshot.format_version == 2
    assert str(snapshot.document_revision_id) == second_saved["revision_id"]
    assert snapshot.content_md == second_saved["content_md"]
    assert all(item["rendered_in_text"] is False for item in snapshot.sections_manifest)
    assert submitted["snapshot"]["document_revision_id"] == second_saved["revision_id"]

    decidir_capitulo(advisor, proyecto.id, 1, "APPROVE")
    approved_doc = Document(exportar_instantanea_aprobada_docx(owner, proyecto.id, 1))
    approved_body = "\n".join(paragraph.text for paragraph in approved_doc.paragraphs)
    assert "Capítulo canónico" in approved_body
    assert "Texto editado y revisado." in approved_body
    assert "Texto editable que debe quedar congelado." not in approved_body
    assert "##" not in approved_body

    outsider_client = Client()
    outsider_client.force_login(outsider)
    assert outsider_client.get(f"/api/v1/projects/{proyecto.id}/chapters/1/document").status_code == 404


def test_p20_accepts_ieee_and_preserves_legacy_apa():
    referencias = ["Referencia de prueba"]
    for style in ("IEEE", "APA_7"):
        assert P20Output.model_validate({
            "estilo_citacion": style, "referencias_formateadas": referencias,
        }).estilo_citacion == style
    with pytest.raises(ValidationError):
        P20Output.model_validate({"estilo_citacion": "OTRO", "referencias_formateadas": referencias})


def test_full_chapter_review_with_immutable_revisions(context):
    owner, advisor, outsider, proyecto = context
    asignar_asesor(owner, proyecto.id, advisor.email)
    assert ProjectParticipant.objects.filter(project=proyecto, user=advisor, active=True).exists()
    with pytest.raises(ErrorDominio) as denied:
        asignar_asesor(outsider, proyecto.id, advisor.email)
    assert denied.value.code == "NOT_FOUND"

    for indice, salida in enumerate(outputs(), start=1):
        code = f"P{indice:02d}"
        resultado = guardar_paso(owner, proyecto.id, code, f"Texto de capítulo en paso {code}", salida,
                           indice - 1, str(uuid4()))
        assert resultado["revision_no"] == indice
    chapter = obtener_capitulo(owner, proyecto.id, 1)
    assert chapter["latest_revision"]["step_code"] == "P05"
    submitted = enviar_capitulo(owner, proyecto.id, 1)
    assert submitted["status"] == "READY"
    snapshot1_id = submitted["snapshot"]["id"]
    with pytest.raises(ErrorDominio) as blocked:
        decidir_capitulo(advisor, proyecto.id, 1, "REQUEST_CHANGES")
    assert blocked.value.code == "VALIDATION_ERROR"
    revision = ChapterRevision.objects.get(chapter__project=proyecto, chapter__number=1, revision_no=5)
    snapshot1 = submitted["snapshot"]
    comment = agregar_comentario(
        advisor,
        proyecto.id,
        1,
        0,
        5,
        "Texto",
        "Aclare la formulación del capítulo",
        snapshot_id=snapshot1_id,
    )
    assert comment["revision_id"] is None
    assert comment["snapshot_id"] == snapshot1_id
    assert comment["snapshot_sha256"] == snapshot1["payload_sha256"]
    assert str(ReviewComment.objects.get(pk=comment["comment_id"]).snapshot_id) == snapshot1_id
    with pytest.raises(ErrorDominio) as stale_snapshot:
        agregar_comentario(advisor, proyecto.id, 1, 0, 5, "Texto", "Comentario obsoleto", snapshot_id=uuid4())
    assert stale_snapshot.value.code == "VERSION_CONFLICT"
    with pytest.raises(ErrorDominio) as denied_comment:
        agregar_comentario(outsider, proyecto.id, 1, 0, 5, "Texto", "Sin permiso", snapshot_id=snapshot1_id)
    assert denied_comment.value.code == "NOT_FOUND"
    with pytest.raises(ErrorDominio) as incorrect_selection:
        agregar_comentario(advisor, proyecto.id, 1, 0, 5, "texto", "Texto no coincidente", snapshot_id=snapshot1_id)
    assert incorrect_selection.value.code == "VALIDATION_ERROR"
    with pytest.raises(ErrorDominio) as blocked:
        decidir_capitulo(advisor, proyecto.id, 1, "APPROVE")
    assert blocked.value.code == "ADVISOR_UNRESOLVED_COMMENTS"
    assert decidir_capitulo(advisor, proyecto.id, 1, "REQUEST_CHANGES")["status"] == "CHANGES_REQUESTED"
    request_event = ReviewEvent.objects.get(chapter__project=proyecto, action=ReviewEvent.Action.REQUEST_CHANGES)
    assert str(request_event.snapshot_id) == snapshot1_id
    assert request_event.revision_id is None
    another = guardar_paso(owner, proyecto.id, "P05", "Texto corregido del capítulo", outputs()[4],
                        5, str(uuid4()))
    assert another["revision_no"] == 6
    assert obtener_capitulo(owner, proyecto.id, 1)["status"] == "DRAFT"
    submitted2 = enviar_capitulo(owner, proyecto.id, 1)
    snapshot2_id = submitted2["snapshot"]["id"]
    assert len(listar_comentarios(advisor, proyecto.id, 1, snapshot_id=snapshot1_id)) == 1
    assert listar_comentarios(advisor, proyecto.id, 1, snapshot_id=snapshot2_id) == []
    with pytest.raises(ErrorDominio) as observacion_anterior:
        decidir_capitulo(advisor, proyecto.id, 1, "APPROVE")
    assert observacion_anterior.value.code == "ADVISOR_UNRESOLVED_COMMENTS"
    assert str(ReviewComment.objects.get(pk=comment["comment_id"]).snapshot_id) == snapshot1_id
    assert resolver_comentario(advisor, proyecto.id, comment["comment_id"])["status"] == "RESOLVED"
    assert decidir_capitulo(advisor, proyecto.id, 1, "APPROVE")["status"] == "APPROVED"
    approved_chapter = Chapter.objects.get(project=proyecto, number=1)
    assert str(approved_chapter.approved_snapshot_id) == snapshot2_id
    assert approved_chapter.approved_revision_id is None
    approved_event = ReviewEvent.objects.get(chapter=approved_chapter, action=ReviewEvent.Action.APPROVE)
    assert str(approved_event.snapshot_id) == snapshot2_id
    assert approved_event.revision_id is None
    assert decidir_capitulo(advisor, proyecto.id, 1, "REOPEN", "Revisar una corrección adicional")["status"] == "DRAFT"
    reopen_event = ReviewEvent.objects.get(chapter=approved_chapter, action=ReviewEvent.Action.REOPEN)
    assert str(reopen_event.snapshot_id) == snapshot2_id
    assert Chapter.objects.get(pk=approved_chapter.pk).approved_snapshot_id is None
    assert ReviewEvent.objects.filter(chapter__project=proyecto).count() == 5
    assert resolver_comentario(advisor, proyecto.id, comment["comment_id"])["status"] == "RESOLVED"


def test_legacy_ready_chapter_without_snapshot_keeps_revision_review_path(context):
    owner, advisor, _, proyecto = context
    asignar_asesor(owner, proyecto.id, advisor.email)
    saved = guardar_paso(owner, proyecto.id, "P01", "Texto histórico revisable", outputs()[0], 0, str(uuid4()))
    chapter = Chapter.objects.get(project=proyecto, number=1)
    chapter.enviar()
    chapter.save(update_fields=["status", "updated_at"])

    comment = agregar_comentario(advisor, proyecto.id, 1, 0, 5, "Texto", "Aclarar el sentido histórico")
    assert comment["revision_id"] == saved["revision_id"]
    assert comment["snapshot_id"] is None
    assert listar_comentarios(advisor, proyecto.id, 1)[0]["revision_id"] == saved["revision_id"]
    resolver_comentario(advisor, proyecto.id, comment["comment_id"])

    decidir_capitulo(advisor, proyecto.id, 1, "APPROVE")
    chapter.refresh_from_db()
    assert chapter.approved_revision_id == saved["revision_id"]
    assert chapter.approved_snapshot_id is None
    approval = ReviewEvent.objects.get(chapter=chapter, action=ReviewEvent.Action.APPROVE)
    assert approval.revision_id == saved["revision_id"]
    assert approval.snapshot_id is None
    with pytest.raises(ErrorDominio) as no_snapshot_export:
        exportar_instantanea_aprobada_docx(owner, proyecto.id, 1)
    assert no_snapshot_export.value.code == "VERSION_CONFLICT"


def test_contract_and_idempotency(context):
    owner, _, _, proyecto = context
    invalid = outputs()[0]
    invalid["tema_preseleccionado_id"] = 9
    with pytest.raises(ErrorDominio) as error:
        guardar_paso(owner, proyecto.id, "P01", "Texto", invalid, 0, str(uuid4()))
    assert error.value.code == "VALIDATION_SCHEMA_ERROR"
    clave = str(uuid4())
    valid = outputs()[0]
    first = guardar_paso(owner, proyecto.id, "P01", "Texto", valid, 0, clave)
    second = guardar_paso(owner, proyecto.id, "P01", "Texto", valid, 0, clave)
    assert first["revision_id"] == second["revision_id"]
    assert second["idempotent"] is True
    with pytest.raises(ErrorDominio) as error:
        guardar_paso(owner, proyecto.id, "P03", "Texto", outputs()[2], 1, str(uuid4()))
    assert error.value.code == "PREREQUISITE_LOCKED"


def test_registry_and_quote_report_only_candidates(context):
    owner, advisor, _, proyecto = context
    fuente = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, title="Etiqueta del usuario",
        authors_json=[], storage_key="sample.pdf", sha256="a" * 64,
        doi="10.1234/example", verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    excerpt_text = "Esta es la frase exacta del documento."
    excerpt = ExtractoFuente.objects.create(source=fuente, chunk_no=1, page_no=4,
                                           text=excerpt_text, text_sha256=hashlib.sha256(excerpt_text.encode()).hexdigest())
    with patch("thesis.servicios.evidencia.obtener_registro_doi", return_value={
        "DOI": "10.1234/example", "title": ["Título registrado"],
        "author": [{"given": "Ana", "family": "Prueba"}],
    }):
        checked = comprobar_fuente_doi(owner, proyecto.id, fuente.id)
    assert checked["registered_title"] == "Título registrado"
    assert checked["title_similarity_candidate"] is None
    assert checked["cover_metadata_verified"] is False
    encontrado = localizar_cita(owner, proyecto.id, fuente.id, "frase exacta del documento")
    assert encontrado["matches"][0]["physical_page"] == 4
    assert encontrado["matches"][0]["match_type"] == "EXACT"
    assert encontrado["scientific_claims_verified"] is False
    with pytest.raises(ErrorDominio):
        localizar_cita(advisor, proyecto.id, fuente.id, "frase exacta del documento")
    asignar_asesor(owner, proyecto.id, advisor.email)
    coincidencia = encontrado["matches"][0]
    link = crear_evidencia_vinculo(owner, proyecto.id, excerpt.id,
                                "La frase exacta describe el documento", coincidencia["start_char"],
                                coincidencia["end_char"], coincidencia["matched_text"])
    assert link["status"] == "CANDIDATE"
    assert link["physical_page"] == 4
    with pytest.raises(ErrorDominio):
        revisar_evidencia_vinculo(owner, proyecto.id, link["evidence_link_id"], "CONFIRMED")
    reviewed = revisar_evidencia_vinculo(advisor, proyecto.id, link["evidence_link_id"], "CONFIRMED")
    assert reviewed["status"] == "CONFIRMED"
    assert reviewed["automatically_verified"] is False


def test_api_and_mcp_expose_new_workflow(context):
    owner, advisor, _, proyecto = context
    client = Client()
    client.force_login(owner)
    assigned = client.post(f"/api/v1/projects/{proyecto.id}/advisor",
                           data=json.dumps({"email": advisor.email}), content_type="application/json")
    assert assigned.status_code == 200, assigned.content
    saved = client.put(f"/api/v1/projects/{proyecto.id}/steps/P01", data=json.dumps({
        "content_md": "Texto confirmado por Ana", "output_data": outputs()[0],
        "expected_version": 0, "idempotency_key": str(uuid4()),
    }), content_type="application/json")
    assert saved.status_code == 200, saved.content
    client.force_login(advisor)
    dashboard = client.get("/api/v1/projects/advisor/dashboard")
    assert dashboard.status_code == 200, dashboard.content
    assert dashboard.json()[0]["project_id"] == str(proyecto.id)
    chapter = client.get(f"/api/v1/projects/{proyecto.id}/chapters/1")
    assert chapter.json()["latest_revision"]["step_code"] == "P01"

    from mcp_server.server import app
    tool_names = {tool.name for tool in asyncio.run(app.list_tools())}
    assert {"guardar_paso", "consultar_capitulo", "decidir_capitulo", "localizar_frase", "cotejar_doi"} <= tool_names


def test_exportar_borrador_docx_prioriza_documento_canonico_y_stale_acotado(context):
    owner, _, _, proyecto = context
    fuente = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA,
        provider_record_id="alicia-export-canon",
        title="Evidencia verificada DOCX",
        authors_json=["Ana Investigadora"],
        publication_year=2025,
        publication_venue="Revista IEEE",
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    valores = outputs()
    version_estado = 0
    for idx, codigo in enumerate(("P01", "P02", "P03", "P04", "P05")):
        res = guardar_paso(owner, proyecto.id, codigo, f"Contenido legado {codigo}", valores[idx], version_estado, str(uuid4()))
        version_estado = res["state_version"]

    bid = str(uuid4())
    tree = {
        "schema_version": 2,
        "blocks": [
            {"type": "heading", "id": str(uuid4()), "level": 2, "text": "Introducción"},
            {"type": "paragraph", "id": bid, "text": "Edición manual del tesista con evidencia."},
        ],
    }
    doc_cap1 = guardar_capitulo_documento(
        owner,
        proyecto.id,
        1,
        tree,
        expected_version=0,
        idempotency_key=str(uuid4()),
        citations=[{
            "group_id": str(uuid4()),
            "block_id": bid,
            "position": 40,
            "sources": [{"source_id": str(fuente.id), "locator": "p. 7"}],
        }],
    )
    version_estado = doc_cap1["state_version"]

    # Completar P06 (Capítulo 2) no debe invalidar ni volver stale al Capítulo 1
    p06_out = {
        "problema_central": "Problema central del estudio.",
        "causas_directas": ["Causa 1", "Causa 2"],
        "efectos_directos": ["Efecto 1", "Efecto 2"],
        "pregunta_general": "¿Cómo influyen las herramientas digitales en estudiantes de Piura?",
        "preguntas_especificas": ["¿P1?", "¿P2?"],
    }
    guardar_paso(owner, proyecto.id, "P06", "Borrador legado P06", p06_out, version_estado, str(uuid4()))

    estado_cap1 = obtener_capitulo_documento(owner, proyecto.id, 1)
    assert estado_cap1["is_stale"] is False

    docx_ieee = Document(exportar_borrador_docx(owner, proyecto.id, style="IEEE"))
    texto_ieee = "\n".join(p.text for p in docx_ieee.paragraphs)
    assert "Edición manual del tesista con evidencia [1]." in texto_ieee
    assert "Contenido legado P01" not in texto_ieee
    assert "[1]" in texto_ieee
    assert "Evidencia verificada DOCX" in texto_ieee
    assert "Capítulo 1" in texto_ieee
    assert "Capítulo 2" in texto_ieee


def test_exportar_borrador_docx_formatea_markdown_citas_listas_y_mermaid(context):
    owner, _, _, proyecto = context
    fuente = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Accelerating Scientific Research Through a Multi-LLM Framework",
        authors_json=["Joaquin Ramirez-Medina", "Mohammadmehdi Ataei", "Alidad Amirfazli"],
        publication_year=2025,
        publication_venue="arXiv",
        storage_key=f"sources/{proyecto.id}/aria.pdf",
        mime_type="application/pdf",
        sha256="a" * 64,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        extraction_details_json={"confirmed_bibliography": {"confirmed": True}},
    )
    bid_h = str(uuid4())
    bid_p = str(uuid4())
    bid_l = str(uuid4())
    bid_m = str(uuid4())
    bid_ol = str(uuid4())
    tree = {
        "schema_version": 2,
        "blocks": [
            {"type": "heading", "id": bid_h, "level": 2, "text": "P23. Modelo conceptual"},
            {"type": "paragraph", "id": bid_p, "text": "Texto con **negrita real** y *cursiva real* y [COMPLETAR CON DATO EMPÍRICO LOCAL]."},
            {
                "type": "bullet_list",
                "id": bid_l,
                "items": [
                    "Primer hallazgo optimizado [1, p. 11].",
                    "Brecha pendiente de medir [COMPLETAR CON DATO EMPÍRICO LOCAL].",
                ],
            },
            {"type": "ordered_list", "id": bid_ol, "items": ["Cita ambigua [1, p. 8] y referencia [2]."]},
            {
                "type": "code_block",
                "id": bid_m,
                "text": 'flowchart LR\n  subgraph Entradas\n    A["Protocolo MCP"]\n  end\n  A -->|orquesta| B["Trazabilidad Documental"]',
            },
        ],
    }
    guardar_capitulo_documento(
        owner, proyecto.id, 5, tree, expected_version=0, idempotency_key=str(uuid4()), citations=[],
    )

    docx_apa = Document(exportar_borrador_docx(owner, proyecto.id, style="APA_7"))
    texto_apa = "\n".join(p.text for p in docx_apa.paragraphs)
    assert "**negrita real**" not in texto_apa
    assert "negrita real" in texto_apa
    assert "Primer hallazgo optimizado [1, p. 11]." in texto_apa
    assert "(Ramirez-Medina et al., 2025, p. 11)" not in texto_apa
    assert "[COMPLETAR CON DATO EMPÍRICO LOCAL]" in texto_apa
    assert "Accelerating Scientific Research Through a Multi-LLM Framework" not in texto_apa
    assert "flowchart LR" not in texto_apa
    assert docx_apa.tables, "El diagrama Mermaid debe renderizarse en tabla estructurada"
    texto_tabla = "\n".join(p.text for cell in docx_apa.tables[0].rows[1].cells for p in cell.paragraphs)
    assert "Protocolo MCP —(orquesta)→ Trazabilidad Documental" in texto_tabla

    runs_bold = [r.text for p in docx_apa.paragraphs for r in p.runs if r.bold]
    runs_italic = [r.text for p in docx_apa.paragraphs for r in p.runs if r.italic]
    assert "negrita real" in runs_bold
    assert "cursiva real" in runs_italic

    docx_ieee = Document(exportar_borrador_docx(owner, proyecto.id, style="IEEE"))
    texto_ieee = "\n".join(p.text for p in docx_ieee.paragraphs)
    assert "Primer hallazgo optimizado [1, p. 11]." in texto_ieee
    assert "[1], Joaquin Ramirez-Medina" not in texto_ieee
    assert "Cita ambigua [1, p. 8] y referencia [2]." in texto_apa
    assert "Cita ambigua [1, p. 8] y referencia [2]." in texto_ieee

    # El catálogo vivo cambia: la cita literal no tiene una fuente asignada de forma comprobable.
    DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA,
        provider_record_id="fuente-anadida-despues-de-redactar",
        title="Otra fuente añadida después", authors_json=["Otra Autora"],
        publication_year=2026, verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    for estilo in ("APA_7", "IEEE"):
        exportado = Document(exportar_borrador_docx(owner, proyecto.id, style=estilo))
        texto = "\n".join(p.text for p in exportado.paragraphs)
        assert "Primer hallazgo optimizado [1, p. 11]." in texto
        assert "Cita ambigua [1, p. 8] y referencia [2]." in texto
        assert "Otra fuente añadida después" not in texto
        assert "Accelerating Scientific Research Through a Multi-LLM Framework" not in texto


def test_todos_los_codigos_error_dominio_estan_mapeados_en_api():
    import ast
    from pathlib import Path
    from config.api import ERROR_DOMINIO_HTTP_STATUS

    raiz = Path(__file__).resolve().parents[2]
    encontrados: set[str] = set()
    for base in ("backend", "mcp_server"):
        for archivo in sorted((raiz / base).rglob("*.py")):
            if "migrations" in archivo.parts or "tests" in archivo.parts:
                continue
            arbol = ast.parse(archivo.read_text(encoding="utf-8"))
            for nodo in ast.walk(arbol):
                if not isinstance(nodo, ast.Call):
                    continue
                fn = nodo.func
                nombre = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else None)
                if nombre in {"ErrorDominio", "_error"} and nodo.args:
                    arg0 = nodo.args[0]
                    if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                        encontrados.add(arg0.value)

    faltantes = sorted(encontrados - set(ERROR_DOMINIO_HTTP_STATUS))
    assert not faltantes, f"Códigos ErrorDominio sin mapeo HTTP en api.py: {faltantes}"
    en_500 = sorted(codigo for codigo, status in ERROR_DOMINIO_HTTP_STATUS.items() if status == 500)
    assert not en_500, f"Códigos ErrorDominio mapeados a 500: {en_500}"


def test_error_dominio_rule_consistency_mismatch_retorna_422(context):
    from thesis.models import StepProgress

    owner, _, _, proyecto = context
    valores = outputs()
    version_estado = 0
    for idx, codigo in enumerate(("P01", "P02", "P03", "P04", "P05"), start=0):
        res = guardar_paso(owner, proyecto.id, codigo, f"Paso {codigo}", valores[idx], version_estado, str(uuid4()))
        version_estado = res["state_version"]
    res_p06 = guardar_paso(
        owner,
        proyecto.id,
        "P06",
        "Pregunta general",
        {
            "problema_central": "Falta de adopción sistemática de herramientas digitales.",
            "causas_directas": ["Capacitación insuficiente", "Material disperso"],
            "efectos_directos": ["Bajo desempeño", "Retrasos"],
            "pregunta_general": "¿Cómo influyen herramientas digitales en estudiantes?",
            "preguntas_especificas": ["¿Cuál es el nivel 1?", "¿Cuál es el nivel 2?"],
        },
        version_estado,
        str(uuid4()),
    )
    version_estado = res_p06["state_version"]
    for extra in ("P07", "P08"):
        StepProgress.objects.create(
            project=proyecto, step_code=extra, status=StepProgress.Status.COMPLETED, output_json={}
        )

    client = Client()
    client.force_login(owner)
    resp = client.put(
        f"/api/v1/projects/{proyecto.id}/steps/P09",
        data=json.dumps({
            "content_md": "Objetivos con desajuste de cantidad respecto a P06",
            "output_data": {
                "objetivo_general": "Evaluar el impacto de herramientas digitales en estudiantes.",
                "objetivos_especificos": [
                    "Medir el nivel 1",
                    "Medir el nivel 2",
                    "Medir un tercer aspecto no declarado en P06",
                ],
            },
            "expected_version": version_estado,
            "idempotency_key": str(uuid4()),
        }),
        content_type="application/json",
    )
    assert resp.status_code == 422, resp.content
    assert "RULE_CONSISTENCY_MISMATCH" in resp.json()["detail"]


def test_apellido_apa_compuestos_hispanos_y_docx(context):
    from thesis.servicios.exportaciones import _apellido_apa

    casos = {
        "Leticia Isabel Dávalos Valle": "Dávalos Valle",
        "Kenlly Alexis Estrada Mendoza": "Estrada Mendoza",
        "Juan Carlos Navarro Vilela": "Navarro Vilela",
        "Dávalos Valle, Leticia Isabel": "Dávalos Valle",
        "Joaquin Ramirez-Medina": "Ramirez-Medina",
        "Kaiyang Wan": "Wan",
        "J. R. R. Tolkien": "Tolkien",
        "Carlos del Valle": "del Valle",
        "María de la Cruz": "de la Cruz",
        "José Ortega y Gasset": "Ortega y Gasset",
    }
    for entrada, esperado in casos.items():
        assert _apellido_apa(entrada) == esperado

    owner, _, _, proyecto = context
    fuente = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Gestión archivística y control interno",
        authors_json=["Leticia Isabel Dávalos Valle"],
        publication_year=2017,
        publication_venue="Repositorio UCV",
        storage_key=f"sources/{proyecto.id}/davalos.pdf",
        mime_type="application/pdf",
        sha256="b" * 64,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        extraction_details_json={"confirmed_bibliography": {"confirmed": True}},
    )
    valores = outputs()
    version_estado = 0
    for idx, codigo in enumerate(("P01", "P02", "P03", "P04", "P05")):
        res = guardar_paso(owner, proyecto.id, codigo, f"Texto {codigo}", valores[idx], version_estado, str(uuid4()))
        version_estado = res["state_version"]
    bid = str(uuid4())
    guardar_capitulo_documento(
        owner,
        proyecto.id,
        1,
        {"schema_version": 2, "blocks": [{"type": "paragraph", "id": bid, "text": "Antecedente empírico de control interno."}]},
        expected_version=0,
        idempotency_key=str(uuid4()),
        citations=[{
            "group_id": str(uuid4()),
            "block_id": bid,
            "position": 40,
            "sources": [{"source_id": str(fuente.id), "locator": "p. 27"}],
        }],
    )
    docx_apa = Document(exportar_borrador_docx(owner, proyecto.id, style="APA_7"))
    texto_apa = "\n".join(p.text for p in docx_apa.paragraphs)
    assert "(Dávalos Valle, 2017, p. 27)" in texto_apa

