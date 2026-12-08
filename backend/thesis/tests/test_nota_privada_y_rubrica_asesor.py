import json
from django.contrib.auth import get_user_model
from django.test import Client

from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.revisiones import asignar_asesor


def test_advisor_rubric_and_private_note_permissions_and_persistence(db):
    User = get_user_model()
    owner = User.objects.create_user(email="rubrica-owner@example.org", password="pass-123", display_name="Tesista")
    advisor = User.objects.create_user(email="rubrica-advisor@example.org", password="pass-123", display_name="Asesor")

    proyecto = crear_proyecto(owner, "Tesis Rúbrica Asesor")
    asignar_asesor(owner, proyecto.id, advisor.email)

    endpoint = f"/api/v1/projects/{proyecto.id}/chapters/1/advisor-note"

    # El tesista propietario NO puede leer ni escribir notas privadas del asesor (403)
    client_owner = Client()
    client_owner.force_login(owner)
    assert client_owner.get(endpoint).status_code == 403
    assert (
        client_owner.put(
            endpoint,
            data=json.dumps({"rubric": {"rigor": True}, "private_note": "Intento indebido"}),
            content_type="application/json",
        ).status_code
        == 403
    )

    # El asesor asignado obtiene valores iniciales por defecto
    client_advisor = Client()
    client_advisor.force_login(advisor)
    res_get = client_advisor.get(endpoint)
    assert res_get.status_code == 200
    data_inicial = res_get.json()
    assert data_inicial["chapter_no"] == 1
    assert data_inicial["private_note"] == ""
    assert data_inicial["rubric"] == {
        "rigor": False,
        "citas": False,
        "redaccion": False,
        "sin_placeholders": False,
    }

    # El asesor guarda rúbrica y nota privada
    res_put = client_advisor.put(
        endpoint,
        data=json.dumps({
            "rubric": {
                "rigor": True,
                "citas": True,
                "redaccion": False,
                "sin_placeholders": True,
            },
            "private_note": "Revisar operacionalización en la siguiente sesión.",
        }),
        content_type="application/json",
    )
    assert res_put.status_code == 200
    data_guardada = res_put.json()
    assert data_guardada["rubric"]["rigor"] is True
    assert data_guardada["rubric"]["citas"] is True
    assert data_guardada["rubric"]["redaccion"] is False
    assert data_guardada["rubric"]["sin_placeholders"] is True
    assert data_guardada["private_note"] == "Revisar operacionalización en la siguiente sesión."
    assert data_guardada["updated_at"] is not None

    # Persistencia real en GET posterior
    res_get_2 = client_advisor.get(endpoint)
    assert res_get_2.status_code == 200
    assert res_get_2.json()["private_note"] == "Revisar operacionalización en la siguiente sesión."

    # Contrato Pydantic estricto (extra='forbid') rechaza campos no declarados
    res_extra = client_advisor.put(
        endpoint,
        data=json.dumps({
            "rubric": {"rigor": True},
            "private_note": "ok",
            "campo_extra": "prohibido",
        }),
        content_type="application/json",
    )
    assert res_extra.status_code == 422
