"""Reglas de diseño metodológico e instrumentos."""

from uuid import UUID

from thesis.models import Indicator, Instrument, InstrumentItem, InstrumentItemIndicator, Project, ResearchProfile, VariableDimension
from thesis.servicios.errores import ErrorDominio

from .registro import ContextoEjecucionPaso, _obtener_salida_paso_completado, registrar_paso_manejador


APPROACH_MAP = {
    "CUANTITATIVO": ResearchProfile.Approach.QUANTITATIVE,
    "CUALITATIVO": ResearchProfile.Approach.QUALITATIVE,
    "MIXTO": ResearchProfile.Approach.MIXED,
}

SCOPE_EQUIVALENCE = {
    "DESCRIPTIVA": "DESCRIPTIVO",
    "CORRELACIONAL": "CORRELACIONAL",
    "EXPLICATIVA": "EXPLICATIVO",
}



@registrar_paso_manejador("P25")
def procesar_p25_diseno_metodologico(ctx: ContextoEjecucionPaso) -> None:
    datos_p11 = _obtener_salida_paso_completado(ctx.proyecto, "P11")
    tipo_p11 = datos_p11.get("tipo_investigacion")
    expected_scope = SCOPE_EQUIVALENCE.get(tipo_p11)
    if expected_scope and ctx.salida_validada["nivel_alcance"] != expected_scope:
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            f"El nivel de alcance en P25 ({ctx.salida_validada['nivel_alcance']}) no coincide con "
            f"el tipo de investigación declarado en P11 ({tipo_p11})",
        )
    ctx.perfil.approach = APPROACH_MAP[ctx.salida_validada["enfoque"]]


def _crear_instrumento_versionado(proyecto: Project, tipo: str, nombre: str, poblacion: str, semilla_xor: int) -> Instrument:
    instrumento_anterior = Instrument.objects.filter(project=proyecto, kind=tipo).order_by("-version_no").first()
    return Instrument.objects.create(
        project=proyecto,
        lineage_key=instrumento_anterior.lineage_key if instrumento_anterior else UUID(int=proyecto.id.int ^ semilla_xor),
        version_no=(instrumento_anterior.version_no + 1) if instrumento_anterior else 1,
        name=nombre,
        kind=tipo,
        target_population=poblacion,
    )


@registrar_paso_manejador("P30")
def procesar_p30_cuestionario(ctx: ContextoEjecucionPaso) -> None:
    dimensiones_por_nombre = {
        d.name.casefold(): d
        for d in VariableDimension.objects.filter(variable__project=ctx.proyecto)
    }
    indicadores_por_clave = {
        (ind.dimension_id, ind.name.casefold()): ind
        for ind in Indicator.objects.filter(dimension__variable__project=ctx.proyecto)
    }
    validated_pairs = []
    seen_numbers = set()
    for elemento in ctx.salida_validada["banco_items"]:
        if elemento["numero"] in seen_numbers:
            raise ErrorDominio(
                "VALIDATION_ERROR",
                f"Número de ítem duplicado ({elemento['numero']}) en el cuestionario de P30",
            )
        seen_numbers.add(elemento["numero"])
        dim_obj = dimensiones_por_nombre.get(elemento["dimension_asociada"].casefold())
        if dim_obj is None:
            raise ErrorDominio(
                "RULE_CONSISTENCY_MISMATCH",
                f"La dimensión '{elemento['dimension_asociada']}' del ítem {elemento['numero']} en P30 "
                "no existe en la matriz de operacionalización (P12)",
            )
        ind_obj = indicadores_por_clave.get((dim_obj.id, elemento["indicador"].casefold()))
        if ind_obj is None:
            raise ErrorDominio(
                "RULE_CONSISTENCY_MISMATCH",
                f"El indicador '{elemento['indicador']}' del ítem {elemento['numero']} en P30 "
                f"no pertenece a la dimensión '{elemento['dimension_asociada']}' definida en P12",
            )
        validated_pairs.append((elemento, dim_obj, ind_obj))

    inst = _crear_instrumento_versionado(
        proyecto=ctx.proyecto,
        tipo=Instrument.Kind.QUESTIONNAIRE,
        nombre=ctx.salida_validada["nombre_instrumento"],
        poblacion=ctx.salida_validada["poblacion_objetivo"],
        semilla_xor=30,
    )
    for elemento, dim_obj, ind_obj in validated_pairs:
        elemento_instrumento = InstrumentItem.objects.create(
            instrument=inst,
            dimension=dim_obj,
            ordinal=elemento["numero"],
            prompt_text=elemento["enunciado_reactivo"],
            response_scale=elemento["tipo_escala"],
        )
        InstrumentItemIndicator.objects.create(instrument_item=elemento_instrumento, indicator=ind_obj)


@registrar_paso_manejador("P31")
def procesar_p31_guia_entrevista(ctx: ContextoEjecucionPaso) -> None:
    dimensiones_por_nombre = {
        d.name.casefold(): d
        for d in VariableDimension.objects.filter(variable__project=ctx.proyecto)
    }
    inst = _crear_instrumento_versionado(
        proyecto=ctx.proyecto,
        tipo=Instrument.Kind.INTERVIEW,
        nombre=ctx.salida_validada["nombre_guia"],
        poblacion=ctx.salida_validada["perfil_informante_clave"],
        semilla_xor=31,
    )
    for q in ctx.salida_validada["preguntas"]:
        dim_obj = dimensiones_por_nombre.get(q["eje_tematico"].casefold())
        InstrumentItem.objects.create(
            instrument=inst,
            dimension=dim_obj,
            ordinal=q["numero"],
            prompt_text=q["pregunta_principal"],
            probe_text=q["repregunta_profundizacion"],
        )


@registrar_paso_manejador("P32")
def procesar_p32_calibracion_piloto(ctx: ContextoEjecucionPaso) -> None:
    if (
        ctx.salida_validada["estado_instrumento"] == "CALIBRADO"
        and ctx.salida_validada["coeficiente_confiabilidad_obtenido"] < 0.70
    ):
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            "Un instrumento con coeficiente de confiabilidad menor a 0.70 no puede declararse CALIBRADO en P32",
        )
