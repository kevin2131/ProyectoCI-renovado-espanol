"""Pruebas automatizadas para el Motor de Prompts y Roles Multi-Agente del Servidor MCP."""

import asyncio
from unittest.mock import patch
import pytest
from uuid import uuid4

from mcp_server.server import app
from thesis.models import Project, ProjectParticipant, ResearchProfile, User
from thesis.servicios.errores import ErrorDominio


def test_mcp_exposes_bibliography_review_contracts():
    tool_names = set(app._tool_manager._tools)
    assert "listar_revisiones_referencia_bibliografica" in tool_names
    assert "guardar_revision_referencia_bibliografica" in tool_names
    assert "cotejar_revision_referencia_bibliografica" in tool_names
    assert "listar_cotejos_referencia_bibliografica" in tool_names
    assert "decidir_cotejo_referencia_bibliografica" in tool_names
    schema = app._tool_manager.get_tool("guardar_revision_referencia_bibliografica").parameters
    assert "input_sha256" in schema["properties"]
    assert "output_sha256" in schema["properties"]
    assert "idempotency_key" in schema["properties"]


def test_list_prompts_contains_all_32_steps_and_roles():
    """Verifica que el catálogo de MCP exponga los 32 pasos metodológicos y los 3 roles de agente."""
    async def run():
        prompts = await app.list_prompts()
        prompt_names = {p.name for p in prompts}

        assert len(prompts) == 35, f"Se esperaban 35 prompts registrados, se encontraron {len(prompts)}"

        # Verificar presencia de los 32 pasos (P01 a P32)
        for num in range(1, 33):
            code_str = f"p{num:02d}"
            matching = [name for name in prompt_names if f"paso_{code_str}" in name]
            assert len(matching) == 1, f"Falta el prompt del paso P{num:02d} en el catálogo MCP"

        # Verificar presencia de los 3 roles dedicados
        assert "rol_asesor_metodologico" in prompt_names
        assert "rol_investigador_grounded" in prompt_names
        assert "rol_revisor_contratos" in prompt_names

    asyncio.run(run())


def test_prompt_examples_validate_against_step_contracts():
    from mcp_server.prompts.templates import TEMPLATES_POR_PASO
    from thesis.servicios.contratos_pasos import CONTRACTS

    assert set(TEMPLATES_POR_PASO) == set(CONTRACTS)
    for code, template in TEMPLATES_POR_PASO.items():
        CONTRACTS[code].model_validate(template["esquema_json_ejemplo"])


def test_project_prompt_requires_authenticated_actor():
    from mcp_server.prompts.hidratacion import hidratar_contexto_proyecto

    with patch("mcp_server.prompts.hidratacion.actor_actual", side_effect=ErrorDominio(
        "UNAUTHENTICATED", "Token MCP inválido"
    )):
        with pytest.raises(ErrorDominio) as exc:
            hidratar_contexto_proyecto(str(uuid4()))
    assert exc.value.code == "UNAUTHENTICATED"


def test_get_prompt_without_project_id():
    """Verifica la generación de un prompt en modo preliminar sin ID de proyecto."""
    async def run():
        res = await app.get_prompt("paso_p01_mapa_temas", {})
        assert res is not None
        assert len(res.messages) == 1
        texto = res.messages[0].content.text

        assert "P01: Mapa de Temas Viables" in texto
        assert "Protocolo de Tres Roles Secuenciales" in texto
        assert "Fase 1: Asesor Metodológico" in texto
        assert "Fase 2: Investigador Grounded" in texto
        assert "Fase 3: Revisor de Contratos" in texto
        assert "No se especificó `project_id`" in texto
        assert "temas_propuestos" in texto

    asyncio.run(run())


@pytest.mark.django_db(transaction=True)
def test_get_prompt_with_hydrated_project(monkeypatch):
    """Verifica que el prompt hidrate automáticamente los datos consolidados desde PostgreSQL."""
    from thesis.servicios.proyectos import crear_proyecto
    from thesis.servicios.autenticacion_mcp import emitir_token

    student = User.objects.create_user(
        email="tesista.prompts@utp.edu.pe",
        password="test-password-123",
        display_name="Tesista MCP Prompts",
    )
    monkeypatch.setenv("TESISMCP_MCP_TOKEN", emitir_token(student))
    proyecto = crear_proyecto(student, "Proyecto MCP Test Prompts", "Sistema de Prueba para el Motor de Prompts")

    # Enriquecer el perfil para la prueba de hidratación
    perfil = proyecto.profile
    perfil.topic = "Arquitecturas Multi-Agente en Educación Superior"
    perfil.ods_code = "ODS-04:4.4"
    perfil.lock_version = 5
    perfil.save()

    async def run():
        res = await app.get_prompt(
            "paso_p04_delimitacion_titulo",
            {"project_id": str(proyecto.id), "detalle_estudiante": "Deseo enfocarlo en la UTP Sede Piura"}
        )
        assert res is not None
        texto = res.messages[0].content.text

        # Comprobar hidratación desde PostgreSQL
        assert str(proyecto.id) in texto
        assert "Sistema de Prueba para el Motor de Prompts" in texto
        assert "Arquitecturas Multi-Agente en Educación Superior" in texto
        assert "ODS-04:4.4" in texto
        assert "lock_version" in texto
        assert "`5`" in texto
        assert "Deseo enfocarlo en la UTP Sede Piura" in texto
        assert "titulo_oficial" in texto

    asyncio.run(run())


def test_all_32_step_prompts_load_successfully():
    """Comprueba que los 32 prompts de paso retornen contenido válido sin excepciones."""
    async def run():
        prompts = await app.list_prompts()
        step_prompts = [p for p in prompts if p.name.startswith("paso_p")]

        assert len(step_prompts) == 32

        for p in step_prompts:
            res = await app.get_prompt(p.name, {})
            assert res is not None
            assert len(res.messages) == 1
            contenido = res.messages[0].content.text
            assert len(contenido) > 200
            assert "Protocolo de Tres Roles Secuenciales" in contenido
            assert "guardar_paso" in contenido

    asyncio.run(run())


def test_dedicated_role_prompts():
    """Comprueba el funcionamiento de los 3 prompts de rol multi-agente."""
    async def run():
        # 1. Asesor metodológico
        res_adv = await app.get_prompt("rol_asesor_metodologico", {"consulta": "¿Cómo redacto mis hipótesis?"})
        text_adv = res_adv.messages[0].content.text
        assert "Modo Asesor Metodológico Principal" in text_adv
        assert "Taxonomía de Bloom" in text_adv
        assert "¿Cómo redacto mis hipótesis?" in text_adv

        # 2. Investigador Grounded
        res_inv = await app.get_prompt("rol_investigador_grounded", {"tema_o_criterio": "Model Context Protocol"})
        text_inv = res_inv.messages[0].content.text
        assert "Modo Investigador Grounded" in text_inv
        assert "buscar_antecedentes_peru" in text_inv
        assert "Model Context Protocol" in text_inv

        # 3. Revisor de contratos
        res_rev = await app.get_prompt("rol_revisor_contratos", {"paso_a_auditar": "P06"})
        text_rev = res_rev.messages[0].content.text
        assert "Modo Revisor de Contratos (Paso P06)" in text_rev
        assert "problema_central" in text_rev
        assert "pregunta_general" in text_rev

    asyncio.run(run())
