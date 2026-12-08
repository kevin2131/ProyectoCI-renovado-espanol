"""Reglas de delimitación, consistencia y operacionalización."""

from django.db.models import Q

from thesis.models import ConsistencyRow, ConsistencyRowVariable, Indicator, Project, ResearchVariable, VariableDimension
from thesis.servicios.errores import ErrorDominio

from .registro import ContextoEjecucionPaso, _obtener_salida_paso_completado, registrar_paso_manejador


def _sincronizar_filas_consistencia(proyecto: Project, campo: str, valor_general: str, valores_especificos: list[str],
                           truncar_excedentes: bool = False) -> None:
    """Sincroniza la fila general (0) y las filas específicas (1..n) de la matriz de consistencia."""
    ConsistencyRow.objects.update_or_create(
        project=proyecto,
        ordinal=0,
        defaults={campo: valor_general},
    )
    for indice, valor_texto in enumerate(valores_especificos, start=1):
        ConsistencyRow.objects.update_or_create(
            project=proyecto,
            ordinal=indice,
            defaults={campo: valor_texto},
        )
    if truncar_excedentes:
        ConsistencyRowVariable.objects.filter(
            consistency_row__project=proyecto,
            consistency_row__ordinal__gt=len(valores_especificos),
        ).delete()
        ConsistencyRow.objects.filter(
            project=proyecto,
            ordinal__gt=len(valores_especificos),
        ).delete()


@registrar_paso_manejador("P03")
def procesar_p03_ods(ctx: ContextoEjecucionPaso) -> None:
    ctx.perfil.ods_code = (
        f"ODS-{ctx.salida_validada['ods_principal_numero']:02d}:{ctx.salida_validada['meta_ods_especifica']}"
    )[:20]


@registrar_paso_manejador("P04")
def procesar_p04_titulo(ctx: ContextoEjecucionPaso) -> None:
    ctx.proyecto.title = ctx.salida_validada["titulo_oficial"]
    ctx.proyecto.save(update_fields=["title", "updated_at"])
    ctx.perfil.unit_of_analysis = ctx.salida_validada["unidad_analisis_confirmada"]
    ctx.perfil.place = ctx.salida_validada["lugar_confirmado"]
    ctx.perfil.period_text = str(ctx.salida_validada["periodo_confirmado"])


@registrar_paso_manejador("P06")
def procesar_p06_problema(ctx: ContextoEjecucionPaso) -> None:
    datos_p04 = _obtener_salida_paso_completado(ctx.proyecto, "P04")
    if any(
        valor.casefold() not in ctx.salida_validada["pregunta_general"].casefold()
        for valor in datos_p04.get("variables_confirmadas", [])
    ):
        raise ErrorDominio("RULE_QUESTION_FORMAT", "La pregunta general debe mencionar las variables confirmadas")
    ctx.perfil.problem_statement = ctx.salida_validada["pregunta_general"]
    _sincronizar_filas_consistencia(
        proyecto=ctx.proyecto,
        campo="question_text",
        valor_general=ctx.salida_validada["pregunta_general"],
        valores_especificos=ctx.salida_validada.get("preguntas_especificas", []),
        truncar_excedentes=True,
    )


@registrar_paso_manejador("P09")
def procesar_p09_objetivos(ctx: ContextoEjecucionPaso) -> None:
    datos_p04 = _obtener_salida_paso_completado(ctx.proyecto, "P04")
    if any(
        valor.casefold() not in ctx.salida_validada["objetivo_general"].casefold()
        for valor in datos_p04.get("variables_confirmadas", [])
    ):
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            "El objetivo general debe mencionar las variables confirmadas en P04",
        )
    datos_p06 = _obtener_salida_paso_completado(ctx.proyecto, "P06")
    preguntas_p06 = datos_p06.get("preguntas_especificas", [])
    objetivos_esp = ctx.salida_validada["objetivos_especificos"]
    if preguntas_p06 and len(objetivos_esp) != len(preguntas_p06):
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            f"El número de objetivos específicos ({len(objetivos_esp)}) "
            f"debe coincidir con las preguntas específicas de P06 ({len(preguntas_p06)})",
        )
    _sincronizar_filas_consistencia(
        proyecto=ctx.proyecto,
        campo="objective_text",
        valor_general=ctx.salida_validada["objetivo_general"],
        valores_especificos=objetivos_esp,
        truncar_excedentes=True,
    )


@registrar_paso_manejador("P10")
def procesar_p10_preguntas(ctx: ContextoEjecucionPaso) -> None:
    datos_p09 = _obtener_salida_paso_completado(ctx.proyecto, "P09")
    objetivos_p09 = datos_p09.get("objetivos_especificos", [])
    preguntas_esp = ctx.salida_validada["preguntas_especificas"]
    if len(preguntas_esp) != len(objetivos_p09):
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            f"El número de preguntas específicas en P10 ({len(preguntas_esp)}) "
            f"debe coincidir con los objetivos específicos de P09 ({len(objetivos_p09)})",
        )
    _sincronizar_filas_consistencia(
        proyecto=ctx.proyecto,
        campo="question_text",
        valor_general=ctx.salida_validada["pregunta_general"],
        valores_especificos=preguntas_esp,
        truncar_excedentes=False,
    )


@registrar_paso_manejador("P11")
def procesar_p11_hipotesis_y_variables(ctx: ContextoEjecucionPaso) -> None:
    datos_p09 = _obtener_salida_paso_completado(ctx.proyecto, "P09")
    objetivos_p09 = datos_p09.get("objetivos_especificos", [])
    hipotesis_esp = ctx.salida_validada["hipotesis_especificas"]
    if len(hipotesis_esp) != len(objetivos_p09):
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            f"El número de hipótesis específicas en P11 ({len(hipotesis_esp)}) "
            f"debe coincidir con los objetivos específicos de P09 ({len(objetivos_p09)})",
        )
    datos_p04 = _obtener_salida_paso_completado(ctx.proyecto, "P04")
    declared_vars = {
        ctx.salida_validada["variable_independiente"].casefold(),
        ctx.salida_validada["variable_dependiente"].casefold(),
    }
    for confirmed_var in datos_p04.get("variables_confirmadas", []):
        if confirmed_var.casefold() not in declared_vars:
            raise ErrorDominio(
                "RULE_CONSISTENCY_MISMATCH",
                f"La variable confirmada '{confirmed_var}' en P04 debe figurar como variable en P11",
            )
    _sincronizar_filas_consistencia(
        proyecto=ctx.proyecto,
        campo="hypothesis_text",
        valor_general=ctx.salida_validada["hipotesis_general"],
        valores_especificos=hipotesis_esp,
        truncar_excedentes=False,
    )
    var_ind, _ = ResearchVariable.objects.update_or_create(
        project=ctx.proyecto,
        ordinal=1,
        defaults={
            "role": ResearchVariable.Role.INDEPENDENT,
            "name": ctx.salida_validada["variable_independiente"],
        },
    )
    var_dep, _ = ResearchVariable.objects.update_or_create(
        project=ctx.proyecto,
        ordinal=2,
        defaults={
            "role": ResearchVariable.Role.DEPENDENT,
            "name": ctx.salida_validada["variable_dependiente"],
        },
    )
    if ResearchVariable.objects.filter(project=ctx.proyecto, ordinal__gt=2, dimensions__isnull=False).exists():
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            "No se pueden eliminar variables de P11 que ya tienen dimensiones en P12",
        )
    ConsistencyRowVariable.objects.filter(variable__project=ctx.proyecto, variable__ordinal__gt=2).delete()
    ResearchVariable.objects.filter(project=ctx.proyecto, ordinal__gt=2).delete()
    for fila in ConsistencyRow.objects.filter(project=ctx.proyecto):
        ConsistencyRowVariable.objects.get_or_create(consistency_row=fila, variable=var_ind)
        ConsistencyRowVariable.objects.get_or_create(consistency_row=fila, variable=var_dep)


@registrar_paso_manejador("P12")
def procesar_p12_operacionalizacion(ctx: ContextoEjecucionPaso) -> None:
    variables_proyecto = list(ResearchVariable.objects.filter(project=ctx.proyecto).order_by("ordinal"))
    variables_por_nombre = {v.name.casefold(): v for v in variables_proyecto}
    incoming_names = {fila["variable"].casefold() for fila in ctx.salida_validada["matriz_operacionalizacion"]}
    if not variables_proyecto or incoming_names != set(variables_por_nombre.keys()):
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            "Las variables en la matriz de operacionalización (P12) deben coincidir "
            "exactamente con las variables definidas en P11",
        )
    for fila in ctx.salida_validada["matriz_operacionalizacion"]:
        var_obj = variables_por_nombre[fila["variable"].casefold()]
        var_obj.conceptual_definition = fila["definicion_conceptual"]
        var_obj.operational_definition = fila["definicion_operacional"]
        var_obj.save(update_fields=["conceptual_definition", "operational_definition"])
        dims = []
        for d_idx, nombre_dimension in enumerate(fila["dimensiones"], start=1):
            dim_obj, _ = VariableDimension.objects.update_or_create(
                variable=var_obj,
                ordinal=d_idx,
                defaults={"name": nombre_dimension},
            )
            dims.append(dim_obj)
        active_indicator_ids: set[int] = set()
        for i_idx, nombre_indicador in enumerate(fila["indicadores"]):
            dimension_objetivo = dims[i_idx % len(dims)]
            dim_ordinal = (i_idx // len(dims)) + 1
            ind_obj, _ = Indicator.objects.update_or_create(
                dimension=dimension_objetivo,
                ordinal=dim_ordinal,
                defaults={
                    "name": nombre_indicador,
                    "measurement_scale": fila["escala_medicion"],
                },
            )
            active_indicator_ids.add(ind_obj.pk)
        if Indicator.objects.filter(
            dimension__variable=var_obj,
            item_links__isnull=False,
        ).exclude(pk__in=active_indicator_ids).exists():
            raise ErrorDominio(
                "RULE_CONSISTENCY_MISMATCH",
                "No se pueden eliminar indicadores de P12 referenciados por ítems de instrumento en P30; actualiza P30 primero o conserva dichos indicadores",
            )
        Indicator.objects.filter(
            dimension__variable=var_obj,
            item_links__isnull=True,
        ).exclude(pk__in=active_indicator_ids).delete()
        if VariableDimension.objects.filter(
            variable=var_obj,
            ordinal__gt=len(dims),
        ).filter(Q(instrument_items__isnull=False) | Q(indicators__isnull=False)).exists():
            raise ErrorDominio(
                "RULE_CONSISTENCY_MISMATCH",
                "No se pueden eliminar dimensiones de P12 referenciadas por ítems de instrumento en P30; actualiza P30 primero o conserva dichas dimensiones",
            )
        VariableDimension.objects.filter(
            variable=var_obj,
            ordinal__gt=len(dims),
            instrument_items__isnull=True,
            indicators__isnull=True,
        ).delete()
