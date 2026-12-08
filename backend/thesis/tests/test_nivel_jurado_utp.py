"""Pruebas de calidad nivel jurado UTP: encabezados formales, densidad, síntesis, P26-P29 y TOC."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from thesis.servicios.decisiones_propuesta_ia import (
    _combinar_bloques_seccion,
    encabezado_formal_paso,
    formatear_propuesta_markdown,
)
from thesis.servicios.documentos_capitulo import (
    guardar_capitulo_documento,
    markdown_a_bloques,
    normalizar_contenido_arbol,
)
from thesis.servicios.exportaciones import _agregar_runs_markdown, _sanear_encabezado_docx
from thesis.servicios.plantilla_recorrido import PILOT_LAST_ACTIVE_STEP
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.redaccion_extensa import _SECCIONES_P05, _construir_consulta_rag_dinamica
from thesis.servicios.sintesis_capitulo import mejorar_parrafo_capitulo, sintetizar_capitulo_prosa
from thesis.servicios.trabajos_ia import analizar_calidad_sustantiva_propuesta


def test_encabezados_formales_utp_sin_codigos_internos():
    assert encabezado_formal_paso("P06") == "1.2 Formulación del problema"
    assert encabezado_formal_paso("P09") == "2.1 Objetivos de la investigación"
    assert encabezado_formal_paso("P25") == "5.1 Diseño metodológico"

    md = formatear_propuesta_markdown(
        "P06",
        {
            "problema_central": "Problema central analizado en detalle.",
            "causas_directas": ["Causa 1"],
            "efectos_directos": ["Efecto 1"],
            "pregunta_general": "¿Cómo influye X en Y?",
            "preguntas_especificas": ["¿Cómo influye X1 en Y1?"],
        },
    )
    assert md.startswith("## 1.2 Formulación del problema")
    assert "P06." not in md


def test_combinar_bloques_reemplaza_seccion_legada_y_formal():
    bloques_legados = [
        {"id": "h1", "type": "heading", "level": 2, "text": "P06. Formulación del problema"},
        {"id": "p1", "type": "paragraph", "text": "Texto antiguo"},
        {"id": "h2", "type": "heading", "level": 2, "text": "1.3 Justificación de la investigación"},
        {"id": "p2", "type": "paragraph", "text": "Justificación conservada"},
    ]
    propuesta = [
        {"id": "nh1", "type": "heading", "level": 2, "text": "1.2 Formulación del problema"},
        {"id": "np1", "type": "paragraph", "text": "Texto nuevo"},
    ]
    combinados, op = _combinar_bloques_seccion(bloques_legados, propuesta, "P06")
    assert op == "replace_section"
    textos = [b["text"] for b in combinados]
    assert "P06. Formulación del problema" not in textos
    assert "Texto antiguo" not in textos
    assert "1.2 Formulación del problema" in textos
    assert "Justificación conservada" in textos


def test_sanear_encabezado_docx_limpia_prefijos_legados():
    assert _sanear_encabezado_docx("P09. Objetivos de la investigación") == "2.1 Objetivos de la investigación"
    assert _sanear_encabezado_docx("1.2 Formulación del problema") == "1.2 Formulación del problema"


def test_agregar_runs_markdown_convierte_resaltado_a_highlight_word():
    from docx import Document
    from docx.enum.text import WD_COLOR_INDEX
    from thesis.servicios.exportaciones import _agregar_runs_markdown

    doc = Document()
    p = doc.add_paragraph()
    _agregar_runs_markdown(p, "Texto base con ==hallazgo clave== y **negrita**.")
    assert "==" not in p.text
    assert p.text == "Texto base con hallazgo clave y negrita."
    runs_resaltados = [r for r in p.runs if r.font.highlight_color == WD_COLOR_INDEX.YELLOW]
    assert len(runs_resaltados) == 1
    assert runs_resaltados[0].text == "hallazgo clave"


def test_arbol_v3_persiste_rangos_tipograficos_y_docx_aplica_fuente_y_tamano():
    from docx import Document

    bloque_id = "11111111-1111-4111-8111-111111111111"
    arbol, contenido = normalizar_contenido_arbol({
        "schema_version": 3,
        "blocks": [{
            "type": "paragraph",
            "id": bloque_id,
            "text": "Texto destacado",
            "text_styles": [{
                "start": 0,
                "end": 5,
                "font_family": "Aptos",
                "font_size_pt": 14,
            }],
        }],
    })
    assert arbol["blocks"][0]["text_styles"][0]["font_family"] == "Aptos"
    assert contenido == "Texto destacado"

    documento = Document()
    parrafo = documento.add_paragraph()
    _agregar_runs_markdown(parrafo, "Texto destacado", arbol["blocks"][0]["text_styles"])
    destacado = next(run for run in parrafo.runs if run.text == "Texto")
    assert destacado.font.name == "Aptos"
    assert destacado.font.size.pt == 14
    assert next(run for run in parrafo.runs if run.text == " destacado").font.name is None


@pytest.mark.parametrize("estilo_exportacion", ["apa", "ieee"])
def test_docx_conserva_estilos_en_texto_antes_y_despues_de_citas(estilo_exportacion):
    from docx import Document
    from thesis.servicios.exportaciones import (
        _agregar_contenido_arbol_con_apa,
        _agregar_contenido_arbol_con_ieee,
    )

    block_id = "11111111-1111-4111-8111-111111111111"
    source_id = "22222222-2222-4222-8222-222222222222"
    text = "before after"
    tree = {
        "blocks": [{
            "id": block_id,
            "type": "paragraph",
            "text": text,
            "text_styles": [{
                "start": 0,
                "end": len(text),
                "font_family": "Aptos",
                "font_size_pt": 14,
            }],
        }],
    }
    citation_view = {
        "marks": [{
            "block_id": block_id,
            "position": len("before"),
            "source_ids": [source_id],
            "citation_text": "[1]",
            "locators": [],
        }],
        "references": [{
            "source_id": source_id,
            "number": 1,
            "reference": {"authors": ["Ana Ejemplo"], "publication_year": 2025},
        }],
    }
    document = Document()
    renderizar = (
        _agregar_contenido_arbol_con_apa
        if estilo_exportacion == "apa"
        else _agregar_contenido_arbol_con_ieee
    )
    renderizar(document, tree, citation_view, incluir_referencias=False)

    parrafo = document.paragraphs[0]
    for texto in ("before", "after"):
        run = next(run for run in parrafo.runs if texto in run.text)
        assert run.font.name == "Aptos"
        assert run.font.size.pt == 14


def test_normalizar_contenido_rechaza_rango_tipografico_fuera_de_limites():
    from thesis.servicios.errores import ErrorDominio

    with pytest.raises(ErrorDominio):
        normalizar_contenido_arbol({
            "schema_version": 3,
            "blocks": [{
                "type": "paragraph",
                "id": "11111111-1111-4111-8111-111111111111",
                "text": "corto",
                "text_styles": [{"start": 0, "end": 6, "font_family": "Arial"}],
            }],
        })


def test_markdown_a_bloques_promueve_subtitulos_numerados_sin_romper_listas():
    md = (
        "1.1 Realidad problemática\n\n"
        "Este es un párrafo narrativo completo sobre el contexto del estudio.\n\n"
        "2. Contexto Nacional\n\n"
        "1. Primer objetivo específico.\n"
        "2. Segundo objetivo específico.\n\n"
        "2.1.1 Instrumento de medición\n\n"
        "Detalle del instrumento."
    )
    bloques = markdown_a_bloques(md, "test-toc")
    tipos = [(b["type"], b.get("level"), b.get("text")) for b in bloques]
    assert tipos[0] == ("heading", 2, "1.1 Realidad problemática")
    assert tipos[2] == ("heading", 2, "2. Contexto Nacional")
    assert tipos[3][0] == "ordered_list"
    assert tipos[4] == ("heading", 3, "2.1.1 Instrumento de medición")


@pytest.mark.django_db
def test_calidad_sustantiva_y_rag_dinamico_sin_literales_hardcodeados(django_user_model):
    from thesis.models import ResearchVariable, SourceDocument

    user = django_user_model.objects.create_user(
        email="evidencia.test@utp.edu.pe",
        password="PasswordSegura2026!",
        display_name="Tesista Evidencia",
    )
    proyecto = crear_proyecto(user, "Monitoreo Predictivo TI en Pymes", "Estudio sobre incidentes TI")
    ResearchVariable.objects.create(project=proyecto, name="Monitoreo predictivo TI", role="INDEPENDENT", ordinal=1)
    ResearchVariable.objects.create(project=proyecto, name="Frecuencia de incidentes TI", role="DEPENDENT", ordinal=2)
    SourceDocument.objects.create(
        project=proyecto,
        title="AIOps for Enterprise Incident Management",
        publication_year=2025,
        openalex_id="W9988776655",
    )

    # Ninguna sección base de P05 debe tener literales hardcodeados de TesisMCP/SUNEDU
    for sec in _SECCIONES_P05:
        q = sec["consulta_rag"].lower()
        assert "sunedu" not in q
        assert "mcp" not in q

    job_fake = SimpleNamespace(project=proyecto, project_id=proyecto.id)
    consulta = _construir_consulta_rag_dinamica(job_fake, "contexto internacional")
    assert "monitoreo predictivo ti" in consulta.lower()
    assert "frecuencia de incidentes ti" in consulta.lower()

    # Propuesta sin citas [N] y sin cubrir variables dispara la puerta sustantiva
    sin_evidencia = {"contenido_markdown": "Este texto habla de forma genérica sin citar nada ni abordar las variables."}
    necesita, motivos, conc = analizar_calidad_sustantiva_propuesta(proyecto, "P05", sin_evidencia)
    assert necesita is True
    assert len(motivos) >= 2
    assert conc["verified_sources_total"] == 1
    assert conc["cited_source_indices"] == []
    assert "Monitoreo predictivo TI" in conc["variables_missing"]

    # Propuesta bien fundamentada con cita [1] válida y variables cubiertas pasa sin exigir cuota rígida de palabras
    con_evidencia = {
        "contenido_markdown": (
            "El monitoreo predictivo TI permite anticipar fallas críticas mediante analítica de telemetría y "
            "detección temprana de anomalías en servidores productivos [1], lo cual incide directamente en la "
            "reducción de la frecuencia de incidentes TI en pymes de servicios al transformar la operación reactiva "
            "en mantenimiento proactivo sustentado en evidencia empírica verificada y métricas operativas continuas."
        )
    }
    necesita_ok, motivos_ok, conc_ok = analizar_calidad_sustantiva_propuesta(proyecto, "P05", con_evidencia)
    assert necesita_ok is False
    assert motivos_ok == []
    assert conc_ok["cited_source_indices"] == [1]
    assert conc_ok["variables_missing"] == []


def test_pilot_last_active_step_activa_capitulo_6_completo():
    assert PILOT_LAST_ACTIVE_STEP == 29


@pytest.mark.django_db
def test_sintesis_capitulo_y_mejora_parrafo_con_llm_simulado(django_user_model):
    user = django_user_model.objects.create_user(
        email="jurado.test@utp.edu.pe",
        password="PasswordSegura2026!",
        display_name="Tesista Jurado",
    )
    res_proy = crear_proyecto(user, "Tesis UTP Monitoreo", "Tesis sobre monitoreo predictivo TI")
    project_id = res_proy.id
    from thesis.models import SourceDocument
    SourceDocument.objects.create(
        project=res_proy,
        title="Predictive Incident Monitoring in SMEs",
        publication_year=2025,
        openalex_id="W1122334455",
        abstract="Empirical evidence showing predictive monitoring reduces critical IT downtime.",
    )

    doc = guardar_capitulo_documento(
        user,
        project_id,
        2,
        {
            "schema_version": 2,
            "blocks": [
                {"id": "11111111-1111-4111-8111-111111111111", "type": "heading", "level": 2, "text": "P06. Formulación"},
                {"id": "22222222-2222-4222-8222-222222222222", "type": "paragraph", "text": "Párrafo breve inicial sobre monitoreo predictivo en sistemas empresariales."},
            ],
        },
        0,
        "33333333-3333-4333-8333-333333333333",
    )
    assert doc["document_version"] == 1

    parrafo_extenso = " ".join(["investigación"] * 170)

    class _FakeAdapter:
        def generar_estructurado(self, messages, output_schema, model_config=None, timeout=60.0):
            if "enhanced_text" in (output_schema.get("properties") or {}):
                return SimpleNamespace(content_json={"enhanced_text": parrafo_extenso})
            return SimpleNamespace(
                content_json={
                    "contenido_markdown": f"## 1.2 Formulación del problema\n\n{parrafo_extenso}",
                    "resumen_cambios": "Se consolidó el capítulo en prosa académica continua.",
                }
            )

    with patch("thesis.servicios.sintesis_capitulo._resolver_adaptador_usuario", return_value=_FakeAdapter()):
        res_sint = sintetizar_capitulo_prosa(user, project_id, 2)
        assert "P06." not in res_sint["after_content_md"]
        assert res_sint["word_count_after"] >= 170
        assert any(b["type"] == "heading" and b["text"] == "1.2 Formulación del problema" for b in res_sint["after_tree"]["blocks"])

        res_par = mejorar_parrafo_capitulo(
            user,
            project_id,
            2,
            block_id="22222222-2222-4222-8222-222222222222",
            text="Párrafo breve inicial sobre monitoreo predictivo en sistemas empresariales.",
            mode="expand",
        )
        assert res_par["word_count_after"] == 170
        assert res_par["mode"] == "expand"
