import hashlib
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, transaction
from django.test import Client
from django.test import override_settings
from django.utils import timezone

from thesis.models import (
    ProjectParticipant, ProjectSupportInvitation, DocumentoFuente, ExtractoFuente,
    SupportContribution,
)
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.revisiones import asignar_asesor
from thesis.servicios.invitaciones_apoyo import (
    aceptar_apoyo_invitacion, crear_apoyo_invitacion, obtener_apoyo_invitacion_contexto,
    obtener_apoyo_fuente_archivo, listar_contribuciones_apoyo, listar_apoyo_invitaciones,
    revocar_apoyo_invitacion, enviar_contribucion_apoyo,
)
from thesis.servicios.recorridos import obtener_estado_recorrido
from thesis.servicios.acceso import requerir_proyecto


@pytest.fixture
def support_context(db):
    User = get_user_model()
    owner = User.objects.create_user(email="support-owner@example.org", password="pass")
    advisor = User.objects.create_user(email="support-advisor@example.org", password="pass")
    guest = User.objects.create_user(email="support-guest@example.org", password="pass")
    wrong_guest = User.objects.create_user(email="wrong-guest@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Apoyo acotado")
    asignar_asesor(owner, proyecto.id, advisor.email)
    obtener_estado_recorrido(owner, proyecto.id)
    fuente = DocumentoFuente.objects.create(
        project=proyecto,
        record_provider=DocumentoFuente.RecordProvider.OTHER,
        provider_record_id="support-source-a",
        title="Fuente compartida",
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        metadata_origin=DocumentoFuente.MetadataOrigin.USER_SELECTED_CANDIDATE,
    )
    excerpt = ExtractoFuente.objects.create(
        source=fuente, chunk_no=1, page_no=3,
        text="Fragmento localizado en la página tres.",
        text_sha256=hashlib.sha256("Fragmento localizado en la página tres.".encode()).hexdigest(),
    )
    return owner, advisor, guest, wrong_guest, proyecto, fuente, excerpt


def _create_invitation(owner, project, guest, source_ids):
    return crear_apoyo_invitacion(
        owner, project.id, guest.email, "P01",
        "Revisa la pertinencia de la fuente para explorar el tema.",
        source_ids, ttl_hours=24,
    )


@pytest.mark.django_db
def test_support_invitation_requires_acceptance_and_never_grants_project_membership(support_context):
    owner, advisor, guest, wrong_guest, proyecto, fuente, excerpt = support_context
    creado = _create_invitation(owner, proyecto, guest, [fuente.id])
    token = creado["invite_token_once"]
    invitation_id = creado["invitation_id"]
    fila = ProjectSupportInvitation.objects.get(pk=invitation_id)

    assert creado["status"] == "PENDING"
    assert token not in fila.token_sha256
    assert fila.token_sha256 == hashlib.sha256(token.encode()).hexdigest()
    assert not ProjectParticipant.objects.filter(project=proyecto, user=guest).exists()
    with pytest.raises(ErrorDominio):
        obtener_apoyo_invitacion_contexto(guest, fila.id)
    with pytest.raises(ErrorDominio):
        aceptar_apoyo_invitacion(wrong_guest, fila.id, token)

    aceptado = aceptar_apoyo_invitacion(guest, fila.id, token)
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            ProjectSupportInvitation.objects.filter(pk=fila.id).update(accepted_by=wrong_guest)
    repeated_accept = aceptar_apoyo_invitacion(guest, fila.id, token)
    assert aceptado["status"] == "ACCEPTED"
    assert repeated_accept["status"] == "ACCEPTED"
    assert not ProjectParticipant.objects.filter(project=proyecto, user=guest).exists()
    with pytest.raises(ErrorDominio) as hidden_project:
        requerir_proyecto(guest, proyecto.id)
    assert hidden_project.value.code == "NOT_FOUND"

    workspace = obtener_apoyo_invitacion_contexto(guest, fila.id)
    assert workspace["task_id"] == "P01"
    assert [item["source_id"] for item in workspace["resources"]] == [str(fuente.id)]
    assert workspace["resources"][0]["excerpts"][0]["excerpt_id"] == str(excerpt.id)
    assert "invite_token_once" not in workspace
    assert listar_apoyo_invitaciones(advisor, proyecto.id)[0]["invitation_id"] == str(fila.id)


@pytest.mark.django_db
def test_support_contribution_is_idempotent_scoped_and_survives_revocation(support_context):
    owner, _, guest, _, proyecto, fuente, excerpt = support_context
    other_source = DocumentoFuente.objects.create(
        project=proyecto,
        record_provider=DocumentoFuente.RecordProvider.OTHER,
        provider_record_id="support-source-b",
        title="Fuente no compartida",
    )
    other_excerpt = ExtractoFuente.objects.create(
        source=other_source, chunk_no=1, page_no=1,
        text="No se compartió este extracto.",
        text_sha256=hashlib.sha256("No se compartió este extracto.".encode()).hexdigest(),
    )
    creado = _create_invitation(owner, proyecto, guest, [fuente.id])
    invitation_id = creado["invitation_id"]
    aceptar_apoyo_invitacion(guest, invitation_id, creado["invite_token_once"])

    with pytest.raises(ErrorDominio) as outside_scope:
        enviar_contribucion_apoyo(
            guest, invitation_id, "Aporte", [other_excerpt.id], uuid4(),
        )
    assert outside_scope.value.code == "NOT_FOUND"

    clave = uuid4()
    contribution = enviar_contribucion_apoyo(
        guest, invitation_id, "La fuente aborda el tema y su página tres contiene el pasaje pertinente.",
        [excerpt.id], clave,
    )
    repeated = enviar_contribucion_apoyo(
        guest, invitation_id, "La fuente aborda el tema y su página tres contiene el pasaje pertinente.",
        [excerpt.id], clave,
    )
    assert repeated["contribution_id"] == contribution["contribution_id"]
    assert contribution["source_excerpt_ids"] == [str(excerpt.id)]
    assert listar_contribuciones_apoyo(owner, proyecto.id, invitation_id)[0]["response_sha256"]
    with pytest.raises(ErrorDominio):
        enviar_contribucion_apoyo(guest, invitation_id, "Texto distinto", [excerpt.id], clave)

    revoked = revocar_apoyo_invitacion(owner, proyecto.id, invitation_id)
    assert revoked["status"] == "REVOKED"
    with pytest.raises(ErrorDominio):
        obtener_apoyo_invitacion_contexto(guest, uuid4())
    with pytest.raises(ErrorDominio):
        obtener_apoyo_invitacion_contexto(guest, ProjectSupportInvitation.objects.get(pk=invitation_id).id)
    assert len(listar_contribuciones_apoyo(owner, proyecto.id, invitation_id)) == 1
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            SupportContribution.objects.filter(pk=contribution["contribution_id"]).update(response_text="editado")


@pytest.mark.django_db
def test_support_invitation_expiration_and_unshared_file_are_enforced(support_context, tmp_path, monkeypatch):
    owner, _, guest, _, proyecto, fuente, _ = support_context
    creado = _create_invitation(owner, proyecto, guest, [fuente.id])
    invitation_id = creado["invitation_id"]
    invitation = ProjectSupportInvitation.objects.get(pk=invitation_id)
    from thesis.servicios import invitaciones_apoyo as support_invitations
    expired_now = invitation.expires_at + timedelta(seconds=1)
    monkeypatch.setattr(support_invitations.timezone, "now", lambda: expired_now)
    with pytest.raises(ErrorDominio) as expired:
        aceptar_apoyo_invitacion(guest, invitation.id, creado["invite_token_once"])
    assert expired.value.code == "INVITATION_EXPIRED"
    invitation.refresh_from_db()
    assert invitation.status == ProjectSupportInvitation.Status.EXPIRED

    pdf_bytes = b"%PDF-1.4\nB6.4 isolated test file\n"
    media_root = tmp_path / "media-must-not-be-used"
    from thesis.servicios.almacenamiento_archivos import guardar_bytes
    shared_pdf = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="PDF compartido",
        storage_key=f"sources/{proyecto.id}/shared.pdf",
        sha256=hashlib.sha256(pdf_bytes).hexdigest(),
        mime_type="application/pdf",
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        page_count=1,
    )
    invite = _create_invitation(owner, proyecto, guest, [shared_pdf.id])
    monkeypatch.undo()
    aceptar_apoyo_invitacion(guest, invite["invitation_id"], invite["invite_token_once"])
    with override_settings(
        MEDIA_ROOT=media_root,
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
    ):
        guardar_bytes(shared_pdf.storage_key, pdf_bytes)
        archivo, nombre_archivo = obtener_apoyo_fuente_archivo(guest, invite["invitation_id"], shared_pdf.id)
        try:
            assert archivo.read() == pdf_bytes
        finally:
            archivo.close()
        assert nombre_archivo == f"fuente-{shared_pdf.id}.pdf"
        with pytest.raises(ErrorDominio):
            obtener_apoyo_fuente_archivo(guest, invite["invitation_id"], fuente.id)
        client = Client()
        client.force_login(guest)
        respuesta = client.get(
            f"/api/v1/projects/support-invitations/{invite['invitation_id']}/sources/{shared_pdf.id}/file",
        )
        assert respuesta.status_code == 200
        assert b"".join(respuesta.streaming_content) == pdf_bytes
        assert not media_root.exists()


@pytest.mark.django_db
def test_support_invitation_http_acceptance_workspace_and_contribution(support_context):
    owner, _, guest, _, proyecto, fuente, excerpt = support_context
    owner_client = Client()
    owner_client.force_login(owner)
    create_response = owner_client.post(
        f"/api/v1/projects/{proyecto.id}/support-invitations",
        data=json.dumps({
            "invited_email": guest.email,
            "task_id": "P01",
            "task_instructions": "Comprueba la pertinencia de esta fuente.",
            "source_ids": [str(fuente.id)],
            "ttl_hours": 72,
        }),
        content_type="application/json",
    )
    assert create_response.status_code == 200, create_response.content
    invite = create_response.json()
    assert invite["invite_token_once"]

    guest_client = Client()
    guest_client.force_login(guest)
    aceptado = guest_client.post(
        f"/api/v1/projects/support-invitations/{invite['invitation_id']}/accept",
        data=json.dumps({"invite_token": invite["invite_token_once"]}),
        content_type="application/json",
    )
    assert aceptado.status_code == 200, aceptado.content
    workspace = guest_client.get(
        f"/api/v1/projects/support-invitations/{invite['invitation_id']}/workspace",
    )
    assert workspace.status_code == 200
    assert workspace.json()["task_id"] == "P01"
    respuesta = guest_client.post(
        f"/api/v1/projects/support-invitations/{invite['invitation_id']}/contributions",
        data=json.dumps({
            "response_text": "La fuente parece pertinente para el tema indicado.",
            "source_excerpt_ids": [str(excerpt.id)],
            "idempotency_key": str(uuid4()),
        }),
        content_type="application/json",
    )
    assert respuesta.status_code == 200, respuesta.content

    contributions = owner_client.get(
        f"/api/v1/projects/{proyecto.id}/support-invitations/{invite['invitation_id']}/contributions",
    )
    assert contributions.status_code == 200
    assert len(contributions.json()["items"]) == 1
