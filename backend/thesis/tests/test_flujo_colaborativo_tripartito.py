from uuid import uuid4
import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from thesis.servicios.invitaciones_apoyo import (
    aceptar_apoyo_invitacion,
    crear_apoyo_invitacion,
    enviar_contribucion_apoyo,
    listar_todas_contribuciones_proyecto,
)
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.recorridos import crear_o_actualizar_borrador, obtener_estado_recorrido, publicar_recorrido_borrador
from thesis.servicios.revisiones import asignar_asesor


def test_list_all_project_support_contributions_and_permissions(db):
    User = get_user_model()
    owner = User.objects.create_user(email="tri-owner@example.org", password="pass-123", display_name="Tesista Tri")
    advisor = User.objects.create_user(email="tri-advisor@example.org", password="pass-123", display_name="Asesor Tri")
    helper = User.objects.create_user(email="tri-helper@example.org", password="pass-123", display_name="Ayudante Tri")
    outsider = User.objects.create_user(email="tri-outsider@example.org", password="pass-123", display_name="Externo Tri")

    proyecto = crear_proyecto(owner, "Tesis Colaborativa Tripartita")
    asignar_asesor(owner, proyecto.id, advisor.email)
    obtener_estado_recorrido(owner, proyecto.id)
    crear_o_actualizar_borrador(owner, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(owner, proyecto.id, "Activar", expected_version=1)

    invitacion = crear_apoyo_invitacion(
        owner,
        proyecto.id,
        helper.email,
        "P05",
        "Extraer síntesis comparativa de antecedentes",
        [],
        24,
    )
    aceptar_apoyo_invitacion(helper, invitacion["invitation_id"], invitacion["invite_token_once"])
    enviar_contribucion_apoyo(
        helper,
        invitacion["invitation_id"],
        "Aporte estructurado del ayudante sobre antecedentes locales.",
        [],
        str(uuid4()),
    )

    items_owner = listar_todas_contribuciones_proyecto(owner, proyecto.id)
    assert len(items_owner) == 1
    assert items_owner[0]["author_name"] == "Ayudante Tri"
    assert items_owner[0]["task_id"] == "P05"
    assert "Aporte estructurado" in items_owner[0]["response_text"]

    items_advisor = listar_todas_contribuciones_proyecto(advisor, proyecto.id)
    assert len(items_advisor) == 1

    client = Client()
    client.force_login(owner)
    resp_ok = client.get(f"/api/v1/projects/{proyecto.id}/support-contributions")
    assert resp_ok.status_code == 200
    assert len(resp_ok.json()["items"]) == 1

    client.force_login(outsider)
    resp_forbidden = client.get(f"/api/v1/projects/{proyecto.id}/support-contributions")
    assert resp_forbidden.status_code in (403, 404)
