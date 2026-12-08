"""Directivas maestras de arquitectura retórica de párrafos y coherencia por etapa (P01–P32)."""

ARQUITECTURA_PARRAFOS_POR_ETAPA: dict[str, str] = {
    "PUNTO_CERO": (
        "Directiva de calidad Punto 0 (Definición del Tema — Ingeniería de Sistemas e Informática UTP):\n"
        "- Cada propuesta de tema, criterio de factibilidad, alineación ODS y delimitación debe ser concreta, medible y ejecutable en una organización o contexto real verificable.\n"
        "- Justifica viabilidad tecnológica y acceso a datos sin inventar estadísticas ni nombres de empresas ausentes en el contexto del tesista.\n"
        "- Asegura continuidad exacta: el tema ganador de P02 debe reflejarse en P03 y cristalizarse en el título ≤ 20 palabras y variables de P04."
    ),
    "INTRODUCCION": (
        "Directiva de calidad de párrafos para Introducción (P05):\n"
        "- Estructura la prosa continua con embudo lógico: contexto internacional → contexto nacional (Perú) → contexto local/organizacional → vacío de conocimiento → propósito y alcance de la tesis.\n"
        "- Cada párrafo debe tener entre 130 y 210 palabras y cumplir 4 movimientos: (1) oración tópica clara, (2) sustento bibliográfico verificado `[N]` o `[N, p. X]`, (3) análisis crítico vinculado a las variables confirmadas y (4) transición natural al párrafo siguiente.\n"
        "- Prohibido insertar listas de temas de Punto 0, encabezados pegados sin espacio (ej. `1.1Realidad`) o viñetas telegráficas donde corresponde prosa académica."
    ),
    "PROBLEMA_JUSTIFICACION": (
        "Directiva de calidad de párrafos para Planteamiento del Problema, Justificación y Aporte (P06–P08):\n"
        "- Articula explícitamente causa → problema central → consecuencias verificables, manteniendo fidelidad absoluta a las variables confirmadas y unidad de análisis de P04.\n"
        "- En justificación (P07) desarrolla argumentos diferenciados y sustantivos para las 4 dimensiones (teórica, práctica, metodológica y social), evitando fórmulas repetitivas.\n"
        "- En originalidad y aporte (P08) contrasta el vacío detectado con la solución propuesta en Ingeniería de Sistemas sin sobreprometer resultados empíricos aún no ejecutados."
    ),
    "CONSISTENCIA": (
        "Directiva de calidad para Matriz de Consistencia, Objetivos, Hipótesis y Operacionalización (P09–P12):\n"
        "- Mantén correspondencia biunívoca estricta 1 a 1 entre problema general/específicos, objetivo general/específicos e hipótesis general/específicas.\n"
        "- Emplea exclusivamente verbos medibles de la Taxonomía de Bloom en infinitivo y respeta literalmente los nombres exactos de variables, dimensiones e indicadores.\n"
        "- Cada definición conceptual y operacional debe vincularse a sustento teórico verificado `[N]` y permitir medición empírica concreta en P25–P30."
    ),
    "LITERATURA": (
        "Directiva de calidad de párrafos para Revisión de Literatura y Antecedentes (P13–P20):\n"
        "- Redacta cada antecedente en prosa académica integrada (autor/año `[N]`, propósito, diseño metodológico, muestra real si figura en el extracto, hallazgo clave y vínculo crítico con esta tesis).\n"
        "- Prohibido resumir antecedentes en frases telegráficas de 3 líneas o inventar muestras, estadísticos o conclusiones ausentes en los extractos.\n"
        "- Concluye la síntesis temática y la brecha (P17–P19) conectando explícitamente las limitaciones de los estudios previos con la propuesta de la tesis."
    ),
    "MARCO_TEORICO": (
        "Directiva de calidad de párrafos para Marco Teórico y Conceptual (P21–P24):\n"
        "- Desarrolla cada base teórica y constructo comparando autores verificados `[N]`, evitando definiciones de diccionario o párrafos aislados sin hilo argumentativo.\n"
        "- Demuestra cómo las teorías seleccionadas fundamentan la relación entre la variable independiente y la variable dependiente confirmadas en P11–P12.\n"
        "- Si generas un diagrama Mermaid (P23), usa nodos claros con etiquetas en español y relaciones consistentes con las proposiciones derivadas (P24)."
    ),
    "METODOLOGIA": (
        "Directiva de calidad de párrafos para Metodología de la Investigación (P25–P29):\n"
        "- Justifica metodológicamente cada decisión (enfoque, tipo, nivel/alcance, diseño, población/muestra, técnicas, validez, confiabilidad y ética) citando referentes verificados `[N]`.\n"
        "- Mantén coherencia absoluta con el tipo de estudio de P11 y la operacionalización de P12; si los datos de campo o piloto aún no se aplicaron, redáctalo en futuro/diseño planificado y declara la brecha sin inventar resultados.\n"
        "- En P29 integra los subcapítulos con transiciones académicas fluidas y encabezados limpios (`##` y `###` con espacio correcto)."
    ),
    "INSTRUMENTOS": (
        "Directiva de calidad para Instrumentos de Recolección y Piloto (P30–P32):\n"
        "- Cada ítem del cuestionario o pregunta de entrevista debe trazarse de forma exacta a una variable, dimensión e indicador existente en P12.\n"
        "- Redacta ítems claros, unidimensionales y libres de sesgo; nunca fabriques resultados de prueba piloto ni coeficientes de confiabilidad ficticios."
    ),
}

TONOS_REDACCION_ACADEMICA: dict[str, str] = {
    "ACADEMICO_FORMAL": (
        "Tono Académico Formal UTP: redacción impersonal en tercera persona, precisa, objetiva, con conectores lógicos clásicos y vocabulario científico estándar."
    ),
    "ANALITICO_CRITICO": (
        "Tono Analítico-Crítico: contrasta activamente posturas, limitaciones metodológicas y vacíos empíricos entre fuentes verificadas, priorizando la argumentación profunda."
    ),
    "TECNICO_APLICADO": (
        "Tono Técnico-Aplicado (Ingeniería de Sistemas): énfasis en arquitectura, trazabilidad, criterios de ingeniería, métricas verificables y pertinencia operativa sin perder formalidad universitaria."
    ),
}


def etapa_de_paso(task_id: str) -> str:
    codigo = str(task_id or "").strip().upper()
    if codigo in {"P01", "P02", "P03", "P04"}:
        return "PUNTO_CERO"
    if codigo == "P05":
        return "INTRODUCCION"
    if codigo in {"P06", "P07", "P08"}:
        return "PROBLEMA_JUSTIFICACION"
    if codigo in {"P09", "P10", "P11", "P12"}:
        return "CONSISTENCIA"
    if codigo in {"P13", "P14", "P15", "P16", "P17", "P18", "P19", "P20"}:
        return "LITERATURA"
    if codigo in {"P21", "P22", "P23", "P24"}:
        return "MARCO_TEORICO"
    if codigo in {"P25", "P26", "P27", "P28", "P29"}:
        return "METODOLOGIA"
    return "INSTRUMENTOS"


def obtener_directiva_parrafos_paso(task_id: str) -> str:
    return ARQUITECTURA_PARRAFOS_POR_ETAPA[etapa_de_paso(task_id)]
