from uuid import uuid4
import pytest
from django.contrib.auth import get_user_model

from thesis.integraciones.llm import AdaptadorProveedorSimuladoDesarrollo, establecer_sobrescritura_adaptador_pruebas
from thesis.models import AIGenerationJob, ResearchDatasetVersion, ResearchFigureVersion, ResearchTableRecipeVersion
from thesis.servicios.artefactos_desde_fuentes import materializar_tabla_desde_propuesta
from thesis.servicios.auditoria_propuestas_ia import evaluar_cumplimiento_propuesta
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.recorridos import crear_o_actualizar_borrador, obtener_estado_recorrido, publicar_recorrido_borrador
from thesis.servicios.serializacion_trabajo_ia import presentar_ia_trabajo
from thesis.servicios.trabajos_ia import solicitar_generacion_tarea


@pytest.fixture(autouse=True)
def _reset_llm_override():
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo())
    yield
    establecer_sobrescritura_adaptador_pruebas(None)


def _crear_proyecto_con_recorrido(db, email_suffix: str):
    user = get_user_model().objects.create_user(
        email=f"pilar-{email_suffix}@example.org",
        password="test-pass-123",
        display_name="Tesista Pilares",
    )
    proyecto = crear_proyecto(user, "Proyecto Pilares 1-3")
    obtener_estado_recorrido(user, proyecto.id)
    crear_o_actualizar_borrador(user, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(user, proyecto.id, "Activar recorrido base", expected_version=1)
    return user, proyecto


def test_prompt_override_persists_and_rejects_oversized(db):
    user, proyecto = _crear_proyecto_con_recorrido(db, "override")

    prompt_personalizado = "Redacta el título académico con enfoque cuantitativo en ingeniería de software."
    res = solicitar_generacion_tarea(
        user,
        proyecto.id,
        "P01",
        {"topic": "Calidad de código"},
        [],
        str(uuid4()),
        prompt_override=prompt_personalizado,
    )
    job = AIGenerationJob.objects.get(id=res["job_id"])
    assert job.prompt_text_used == prompt_personalizado

    with pytest.raises(ErrorDominio) as exc:
        solicitar_generacion_tarea(
            user,
            proyecto.id,
            "P01",
            {"topic": "Calidad"},
            [],
            str(uuid4()),
            prompt_override="x" * 6001,
        )
    assert exc.value.code == "VALIDATION_ERROR"


def test_materialize_table_and_figure_from_proposal(db):
    user, proyecto = _crear_proyecto_con_recorrido(db, "materialize")

    resultado = materializar_tabla_desde_propuesta(
        user,
        proyecto.id,
        name="Comparativa de antecedentes IA",
        columns=["Estudio", "Precision"],
        rows=[
            {"Estudio": "UNJBG 2025", "Precision": 82.5},
            {"Estudio": "UDEP 2024", "Precision": 76.0},
        ],
        idempotency_key=str(uuid4()),
        description="Tabla extraída de fuentes verificadas",
        chart_spec={
            "chart_type": "BAR",
            "x": "Estudio",
            "y": "Precision",
            "title": "Precisión por estudio",
            "x_label": "Estudio",
            "y_label": "Precisión (%)",
        },
        accept_truncated_input=True,
    )

    assert ResearchDatasetVersion.objects.filter(dataset__project=proyecto).count() == 1
    assert resultado["dataset"] is not None
    assert resultado["table"] is not None
    assert resultado["figure"] is not None
    assert ResearchTableRecipeVersion.objects.filter(id=resultado["table"]["version"]["id"]).count() == 1
    assert ResearchFigureVersion.objects.filter(id=resultado["figure"]["version"]["id"]).count() == 1


def test_prompt_compliance_report_pass_warn_and_block(db):
    user, proyecto = _crear_proyecto_con_recorrido(db, "compliance")
    res = solicitar_generacion_tarea(
        user,
        proyecto.id,
        "P01",
        {"source_excerpts": [{"source_id": "s1", "title": "Fuente 1", "excerpt": "Texto base"}]},
        [],
        str(uuid4()),
        prompt_override="Analiza arquitectura microservicios rendimiento latencia tesis.",
    )
    job = AIGenerationJob.objects.get(id=res["job_id"])
    job.status = AIGenerationJob.Status.SUCCEEDED

    # PASS: texto académico suficiente, sin placeholders, cita [1] válida dentro de source_excerpts (len=1)
    texto_valido = " ".join(["arquitectura microservicios rendimiento latencia tesis"] * 12) + " según [1]."
    job.output_data = {"content_md": texto_valido}
    rep_pass = evaluar_cumplimiento_propuesta(job)
    assert rep_pass is not None
    assert rep_pass["status"] == "PASS"
    assert rep_pass["invalid_citation_indices"] == []

    # WARN: placeholder literal [COMPLETAR...] y pocas palabras
    job.output_data = {"content_md": "Borrador preliminar [COMPLETAR con datos]."}
    rep_warn = evaluar_cumplimiento_propuesta(job)
    assert rep_warn is not None
    assert rep_warn["status"] == "WARN"
    assert len(rep_warn["placeholder_hits"]) >= 1

    # BLOCK: cita [9] fuera de rango (solo hay 1 extracto)
    job.output_data = {"content_md": " ".join(["arquitectura microservicios rendimiento"] * 15) + " [9]."}
    rep_block = evaluar_cumplimiento_propuesta(job)
    assert rep_block is not None
    assert rep_block["status"] == "BLOCK"
    assert 9 in rep_block["invalid_citation_indices"]

    serializado = presentar_ia_trabajo(job)
    assert serializado["prompt_compliance_report"] is not None
    assert serializado["prompt_compliance_report"]["status"] == "BLOCK"
    assert serializado["prompt_text_used"] == job.prompt_text_used
