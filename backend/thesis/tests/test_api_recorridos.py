import json
import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from thesis.servicios.proyectos import crear_proyecto


@pytest.fixture
def api_setup(db):
    User = get_user_model()
    owner = User.objects.create_user(email="api-owner@example.org", password="pass")
    advisor = User.objects.create_user(email="api-advisor@example.org", password="pass")
    outsider = User.objects.create_user(email="api-outsider@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Proyecto API Workflow")
    from thesis.servicios.revisiones import asignar_asesor
    asignar_asesor(owner, proyecto.id, advisor.email)
    return owner, advisor, outsider, proyecto


def test_workflow_api_crud_flow(api_setup):
    owner, advisor, outsider, proyecto = api_setup
    client = Client()

    # 1. Outsider gets 404 (NOT_FOUND)
    client.force_login(outsider)
    res = client.get(f"/api/v1/projects/{proyecto.id}/workflow")
    assert res.status_code == 404

# 2. El titular recibe 200 y un recorrido inicializado.
    client.force_login(owner)
    res = client.get(f"/api/v1/projects/{proyecto.id}/workflow")
    assert res.status_code == 200
    datos = res.json()
    assert datos["published"]["version_no"] == 1
    assert datos["draft"] is None

# 3. El asesor también puede consultar el recorrido (200).
    client.force_login(advisor)
    adv_res = client.get(f"/api/v1/projects/{proyecto.id}/workflow")
    assert adv_res.status_code == 200

# 4. El asesor no puede editar el borrador (404/denegado).
    res_adv_edit = client.put(
        f"/api/v1/projects/{proyecto.id}/workflow/draft",
        data=json.dumps({"tasks": [], "expected_version": 0}),
        content_type="application/json",
    )
    assert res_adv_edit.status_code == 404

# 5. El titular crea y edita el borrador.
    client.force_login(owner)
    draft_payload = {
        "tasks": [
            {
                "task_id": "P01",
                "prompt_text": "Nuevo prompt vía API REST",
            }
        ],
        "expected_version": 0,
    }
    res_draft = client.put(
        f"/api/v1/projects/{proyecto.id}/workflow/draft",
        data=json.dumps(draft_payload),
        content_type="application/json",
    )
    assert res_draft.status_code == 200
    draft_data = res_draft.json()["draft"]
    assert draft_data["version_no"] == 2
    assert draft_data["lock_version"] == 1

# 6. Conflicto de concurrencia en el borrador (VERSION_CONFLICT -> 409).
    res_conflict = client.put(
        f"/api/v1/projects/{proyecto.id}/workflow/draft",
        data=json.dumps(draft_payload),
        content_type="application/json",
    )
    assert res_conflict.status_code == 409

# 7. Validar el borrador.
    res_val = client.post(f"/api/v1/projects/{proyecto.id}/workflow/validate")
    assert res_val.status_code == 200
    assert res_val.json()["valid"] is True

# 8. Publicar el borrador.
    pub_payload = {
        "change_summary": "Versión 2 personalizada publicada vía API",
        "expected_version": 1,
    }
    res_pub = client.post(
        f"/api/v1/projects/{proyecto.id}/workflow/publish",
        data=json.dumps(pub_payload),
        content_type="application/json",
    )
    assert res_pub.status_code == 200
    pub_data = res_pub.json()
    assert pub_data["published"]["version_no"] == 2
    assert pub_data["draft"] is None

# 9. Obtener el prompt efectivo.
    res_prompt = client.get(f"/api/v1/projects/{proyecto.id}/workflow/tasks/P01/prompt")
    assert res_prompt.status_code == 200
    assert res_prompt.json()["prompt_text"] == "Nuevo prompt vía API REST"

    # 10. Restore past version 1
    restore_payload = {
        "target_version_no": 1,
        "change_summary": "Restaurando a v1 inicial",
    }
    res_restore = client.post(
        f"/api/v1/projects/{proyecto.id}/workflow/restore",
        data=json.dumps(restore_payload),
        content_type="application/json",
    )
    assert res_restore.status_code == 200
    assert res_restore.json()["published"]["version_no"] == 3


def test_draft_preserves_initially_inactive_protected_task(api_setup):
    owner, _, _, proyecto = api_setup
    client = Client()
    client.force_login(owner)

    # El editor envía todas las tareas, incluida P28 protegida e inactiva.
    response = client.put(
        f"/api/v1/projects/{proyecto.id}/workflow/draft",
        data=json.dumps({"tasks": [
            {"task_id": "P28", "is_active": False},
            {"task_id": "P01", "prompt_text": "Ruta breve de prueba"},
        ], "expected_version": 0}),
        content_type="application/json",
    )
    assert response.status_code == 200
    draft = response.json()["draft"]
    assert next(task for task in draft["tasks"] if task["task_id"] == "P28")["is_active"] is False

    # Una tarea protegida activa sigue sin poder desactivarse.
    denied = client.put(
        f"/api/v1/projects/{proyecto.id}/workflow/draft",
        data=json.dumps({"tasks": [{"task_id": "P04", "is_active": False}],
                         "expected_version": draft["lock_version"]}),
        content_type="application/json",
    )
    assert denied.status_code == 400
