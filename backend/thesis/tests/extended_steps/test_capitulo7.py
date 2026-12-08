from uuid import uuid4

import pytest

from thesis.models import Chapter, Indicator, ResearchVariable, StepProgress, VariableDimension
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import obtener_estado_proyecto
from thesis.servicios.pasos import guardar_paso, enviar_capitulo


def test_flujo_capitulo_7_instrumentos_y_trazabilidad_indicadores(base_project_with_p08):
    from thesis.models import Instrument, InstrumentItem, InstrumentItemIndicator

    owner, proyecto = base_project_with_p08

    # Crear variables, dimensiones e indicadores (como si P11 y P12 ya hubieran corrido)
    var = ResearchVariable.objects.create(
        project=proyecto, ordinal=1, role=ResearchVariable.Role.INDEPENDENT, name="protocolo MCP"
    )
    dim = VariableDimension.objects.create(variable=var, ordinal=1, name="Validación de Esquemas")
    ind = Indicator.objects.create(
        dimension=dim, ordinal=1, name="Tasa de contratos válidos", measurement_scale="RAZON"
    )

    for i in range(9, 30):
        StepProgress.objects.create(
            project=proyecto, step_code=f"P{i:02d}", status=StepProgress.Status.COMPLETED, output_json={}
        )

    # 1. Fallo en P30 si un ítem apunta a una dimensión o indicador inexistente ("huérfano")
    with pytest.raises(ErrorDominio) as exc_orphan:
        guardar_paso(
            actor=owner,
            project_id=proyecto.id,
            step_code="P30",
            content_md="# Cuestionario con indicador inventado",
            output_data={
                "nombre_instrumento": "Cuestionario de Validación MCP",
                "poblacion_objetivo": "Tesistas de Ingeniería",
                "banco_items": [
                    {
                        "numero": idx,
                        "dimension_asociada": "Validación de Esquemas",
                        "indicador": "Indicador Huérfano No Registrado",
                        "enunciado_reactivo": f"El ítem {idx} evalúa una métrica inexistente en P12",
                        "tipo_escala": "LIKERT_5",
                    }
                    for idx in range(1, 6)
                ],
            },
            expected_version=0,
            idempotency_key=str(uuid4()),
        )
    assert exc_orphan.value.code == "RULE_CONSISTENCY_MISMATCH"

    # 2. Guardado exitoso de P30 con trazabilidad exacta a VariableDimension e Indicator
    res_p30 = guardar_paso(
        actor=owner,
        project_id=proyecto.id,
        step_code="P30",
        content_md="# Cuestionario Validado",
        output_data={
            "nombre_instrumento": "Cuestionario de Validación MCP",
            "poblacion_objetivo": "Tesistas de Ingeniería",
            "banco_items": [
                {
                    "numero": idx,
                    "dimension_asociada": "Validación de Esquemas",
                    "indicador": "Tasa de contratos válidos",
                    "enunciado_reactivo": f"El contrato del paso {idx} previene errores estructurales",
                    "tipo_escala": "LIKERT_5",
                }
                for idx in range(1, 6)
            ],
        },
        expected_version=0,
        idempotency_key=str(uuid4()),
    )
    assert res_p30["state_version"] == 1
    assert Instrument.objects.filter(project=proyecto, kind=Instrument.Kind.QUESTIONNAIRE).count() == 1
    assert InstrumentItem.objects.filter(instrument__project=proyecto, dimension=dim).count() == 5
    assert InstrumentItemIndicator.objects.filter(indicator=ind).count() == 5

    # 3. Guardado exitoso de P31 (Guía de Entrevista)
    res_p31 = guardar_paso(
        actor=owner,
        project_id=proyecto.id,
        step_code="P31",
        content_md="# Guía de Entrevista a Asesores",
        output_data={
            "nombre_guia": "Guía de Entrevista Semiestructurada para Asesores",
            "perfil_informante_clave": "Docentes asesores de tesis con más de 3 años de experiencia",
            "preguntas": [
                {
                    "numero": idx,
                    "eje_tematico": "Validación de Esquemas",
                    "pregunta_principal": f"¿Cómo evalúa la precisión del paso metodológico {idx}?",
                    "repregunta_profundizacion": "¿Qué casos de inconsistencia detectó con mayor frecuencia?",
                }
                for idx in range(1, 4)
            ],
        },
        expected_version=1,
        idempotency_key=str(uuid4()),
    )
    assert res_p31["state_version"] == 2
    assert Instrument.objects.filter(project=proyecto, kind=Instrument.Kind.INTERVIEW).count() == 1

    # 4. Fallo en P32 si declara CALIBRADO con confiabilidad < 0.70, y éxito con >= 0.70
    with pytest.raises(ErrorDominio) as exc_pilot:
        guardar_paso(
            actor=owner,
            project_id=proyecto.id,
            step_code="P32",
            content_md="# Piloto con baja confiabilidad",
            output_data={
                "tamanio_muestra_piloto": 15,
                "coeficiente_confiabilidad_obtenido": 0.55,
                "ajustes_redaccion_items": ["Se simplificó el ítem 2"],
                "estado_instrumento": "CALIBRADO",
            },
            expected_version=2,
            idempotency_key=str(uuid4()),
        )
    assert exc_pilot.value.code == "RULE_CONSISTENCY_MISMATCH"

    res_p32 = guardar_paso(
        actor=owner,
        project_id=proyecto.id,
        step_code="P32",
        content_md="# Piloto Calibrado Exitosamente",
        output_data={
            "tamanio_muestra_piloto": 20,
            "coeficiente_confiabilidad_obtenido": 0.86,
            "ajustes_redaccion_items": ["Se precisó la redacción técnica del ítem 3"],
            "estado_instrumento": "CALIBRADO",
        },
        expected_version=2,
        idempotency_key=str(uuid4()),
    )
    assert res_p32["state_version"] == 3
    cap7 = enviar_capitulo(owner, proyecto.id, 7)
    assert cap7["status"] == Chapter.Status.READY
    estado_final = obtener_estado_proyecto(owner, proyecto.id)
    assert len(estado_final["instruments"]) == 2


def test_reguardar_p12_despues_de_p30_no_lanza_protected_error(base_project_with_p08):
    from thesis.models import InstrumentItem, InstrumentItemIndicator

    owner, proyecto = base_project_with_p08
    var = ResearchVariable.objects.create(
        project=proyecto, ordinal=1, role=ResearchVariable.Role.INDEPENDENT, name="protocolo MCP"
    )
    dim1 = VariableDimension.objects.create(variable=var, ordinal=1, name="Validación de Esquemas")
    dim2 = VariableDimension.objects.create(variable=var, ordinal=2, name="Trazabilidad")
    ind1 = Indicator.objects.create(
        dimension=dim1, ordinal=1, name="Tasa de contratos válidos", measurement_scale="RAZON"
    )
    Indicator.objects.create(
        dimension=dim2, ordinal=1, name="Cobertura de trazabilidad", measurement_scale="RAZON"
    )

    for i in range(9, 30):
        StepProgress.objects.create(
            project=proyecto, step_code=f"P{i:02d}", status=StepProgress.Status.COMPLETED, output_json={}
        )

    res_p30 = guardar_paso(
        actor=owner,
        project_id=proyecto.id,
        step_code="P30",
        content_md="# Cuestionario Validado",
        output_data={
            "nombre_instrumento": "Cuestionario de Validación MCP",
            "poblacion_objetivo": "Tesistas de Ingeniería",
            "banco_items": [
                {
                    "numero": idx,
                    "dimension_asociada": "Validación de Esquemas",
                    "indicador": "Tasa de contratos válidos",
                    "enunciado_reactivo": f"El reactivo {idx} mide validez contractual",
                    "tipo_escala": "LIKERT_5",
                }
                for idx in range(1, 6)
            ],
        },
        expected_version=0,
        idempotency_key=str(uuid4()),
    )
    assert res_p30["state_version"] == 1

    # 1. Re-guardar P12 actualizando definiciones y nombres SIN eliminar la dimensión/indicador enlazados
    res_p12 = guardar_paso(
        actor=owner,
        project_id=proyecto.id,
        step_code="P12",
        content_md="# Matriz de Operacionalización actualizada",
        output_data={
            "matriz_operacionalizacion": [
                {
                    "variable": "protocolo MCP",
                    "definicion_conceptual": "Protocolo estándar de contexto actualizado tras revisión.",
                    "definicion_operacional": "Conteo actualizado de validación estructural.",
                    "dimensiones": ["Validación Estructural de Esquemas", "Trazabilidad de Estado"],
                    "indicadores": ["Porcentaje de contratos válidos", "Cobertura de trazabilidad"],
                    "escala_medicion": "RAZON",
                }
            ]
        },
        expected_version=1,
        idempotency_key=str(uuid4()),
    )
    assert res_p12["state_version"] == 2
    dim1.refresh_from_db()
    ind1.refresh_from_db()
    assert dim1.name == "Validación Estructural de Esquemas"
    assert ind1.name == "Porcentaje de contratos válidos"
    assert InstrumentItem.objects.filter(instrument__project=proyecto, dimension=dim1).count() == 5
    assert InstrumentItemIndicator.objects.filter(indicator=ind1).count() == 5

    # 2. Enlazar un ítem también a la 2da dimensión e intentar eliminarla en P12 -> debe devolver ErrorDominio (HTTP 422), no ProtectedError (HTTP 500)
    primer_item = InstrumentItem.objects.filter(instrument__project=proyecto).first()
    primer_item.dimension = dim2
    primer_item.save(update_fields=["dimension"])
    with pytest.raises(ErrorDominio) as exc_protected:
        guardar_paso(
            actor=owner,
            project_id=proyecto.id,
            step_code="P12",
            content_md="# Intento de recorte de dimensión usada en P30",
            output_data={
                "matriz_operacionalizacion": [
                    {
                        "variable": "protocolo MCP",
                        "definicion_conceptual": "Definición conceptual intacta.",
                        "definicion_operacional": "Definición operacional intacta.",
                        "dimensiones": ["Validación Estructural de Esquemas"],
                        "indicadores": ["Porcentaje de contratos válidos"],
                        "escala_medicion": "RAZON",
                    }
                ]
            },
            expected_version=2,
            idempotency_key=str(uuid4()),
        )
    assert exc_protected.value.code == "RULE_CONSISTENCY_MISMATCH"
