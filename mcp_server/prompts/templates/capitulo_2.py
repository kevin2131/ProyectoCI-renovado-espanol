"""Plantillas de prompts para el Capítulo 2: Problema y Justificación (P06 a P08)."""

CHAPTER_2_TEMPLATES = {
    "P06": {
        "step_code": "P06",
        "prompt_name": "paso_p06_arbol_problema",
        "titulo": "P06: Árbol del Problema y Preguntas de Investigación",
        "descripcion": "Construye el problema central, causas, efectos y formula la pregunta general y específicas con signos ¿?",
        "guia_metodologica": """
En la formulación extensa del problema de investigación:
1. Problema central: desarrolla ampliamente en prosa académica (~1,500 a 2,200 palabras en modo extenso, estructurado en dimensión internacional, realidad nacional/local y delimitación crítica) sustentado con citas [N] / (Autor, Año, p. X) e insertando [COMPLETAR CON DATO EMPÍRICO LOCAL] donde falten mediciones de campo.
2. Causas directas: identifica entre 2 y 5 raíces causales precisas.
3. Efectos directos: identifica entre 2 y 5 impactos negativos observables.
4. Pregunta general: debe iniciar obligatoriamente con '¿', terminar con '?' e incluir textualmente las variables confirmadas en P04 en el contexto del estudio.
5. Preguntas específicas: entre 2 y 4 interrogantes con signos '¿' y '?' que descomponen el problema por dimensiones o fases.
""",
        "esquema_json_ejemplo": {
            "problema_central": "Dispersión metodológica y alta tasa de alucinación bibliográfica en borradores de tesis",
            "causas_directas": [
                "Uso de modelos de lenguaje sin restricciones deterministas de validación",
                "Falta de trazabilidad física entre las citas redactadas y los PDFs primarios",
                "Revisiones docentes manuales asíncronas sobrecargadas por errores de forma"
            ],
            "efectos_directos": [
                "Rechazo reiterado de planes de tesis por inconsistencia en variables",
                "Pérdida de tiempo lectivo en subsanación de observaciones de formato",
                "Riesgo de fraude académico involuntario por citas sintéticas inexistentes"
            ],
            "pregunta_general": "¿De qué manera un sistema web con protocolo MCP influye en la formulación metodológica de tesis en estudiantes de la UTP Piura, 2026?",
            "preguntas_especificas": [
                "¿Cómo influye la arquitectura desacoplada en la consistencia de la matriz metodológica de tesis?",
                "¿En qué medida el protocolo MCP reduce las alucinaciones bibliográficas en la formulación de antecedentes?",
                "¿Cómo impacta el circuito determinista en el tiempo de revisión docente de los capítulos de tesis?"
            ]
        }
    },
    "P07": {
        "step_code": "P07",
        "prompt_name": "paso_p07_justificacion",
        "titulo": "P07: Justificación de la Investigación (4 Dimensiones)",
        "descripcion": "Argumenta la justificación en las cuatro dimensiones requeridas: Teórica, Práctica, Metodológica y Social.",
        "guia_metodologica": """
Para la justificación extensa de una tesis de ingeniería se exigen exactamente cuatro dimensiones sin duplicados ni elementos adicionales (~1,800 a 2,800 palabras en total):
1. TEORICA: Argumentación extensa (~450–600 palabras) sobre el aporte a la literatura científica, arquitecturas de software, protocolos de IA y evidencia comparativa citada.
2. PRACTICA: Argumentación extensa (~450–600 palabras) sobre la solución tangible a problemas reales de estudiantes y docentes universitarios, marcando [COMPLETAR CON DATO EMPÍRICO LOCAL] si faltan cifras institucionales locales.
3. METODOLOGICA: Argumentación extensa (~450–600 palabras) sobre procedimientos reproducibles, validadores deterministas y trazabilidad de instrumentos.
4. SOCIAL: Argumentación extensa (~450–600 palabras) sobre el impacto en la titulación oportuna, democratización técnica y ética académica.
5. Resumen ejecutivo consolidado (~300–450 palabras) que articule de forma coherente las cuatro dimensiones.
""",
        "esquema_json_ejemplo": {
            "justificaciones": [
                {
                    "dimension": "TEORICA",
                    "argumento": "Aporta evidencia sobre la efectividad de separar la inferencia generativa probabilística de la validación formal en bases de datos relacionales."
                },
                {
                    "dimension": "PRACTICA",
                    "argumento": "Resuelve la sobrecarga operativa de asesores universitarios mediante un panel con observaciones ancladas y bloqueo de aprobación por guardas."
                },
                {
                    "dimension": "METODOLOGICA",
                    "argumento": "Introduce una secuencia verificable de treinta y dos contratos Pydantic que garantizan consistencia biunívoca entre problemas, objetivos e instrumentos."
                },
                {
                    "dimension": "SOCIAL",
                    "argumento": "Promueve la titulación universitaria oportuna y la integridad académica reduciendo el abandono de tesis por frustración metodológica."
                }
            ],
            "resumen_ejecutivo": "La investigación se justifica integralmente al articular rigor teórico en protocolos abiertos de inteligencia artificial con soluciones prácticas y éticas para la educación superior."
        }
    },
    "P08": {
        "step_code": "P08",
        "prompt_name": "paso_p08_originalidad_aporte",
        "titulo": "P08: Originalidad y Aporte del Estudio",
        "descripcion": "Define con precisión la brecha detectada en la literatura y el aporte innovador propuesto.",
        "guia_metodologica": """
Define la novedad científica y contribución de la tesis (~1,000 a 1,600 palabras en modo extenso):
1. Brecha detectada: fundamenta ampliamente en prosa académica (~550–800 palabras) qué limitaciones empíricas y técnicas persisten en las fuentes internacionales y nacionales revisadas, citando páginas físicas reales e insertando [COMPLETAR CON DATO EMPÍRICO LOCAL] si faltan mediciones locales.
2. Aporte propuesto: desarrolla extensamente (~550–800 palabras) cómo tu solución cubre esa brecha de forma diferenciada, medible y auditable sin atribuir beneficios futuros aún no medidos.
3. Estado de evidencia: se establece en 'PENDING_EVIDENCE' hasta corroborarse en la revisión sistemática del Capítulo 4.
""",
        "esquema_json_ejemplo": {
            "brecha_detectada": "Los repositorios universitarios existentes solo almacenan documentos finales estáticos y los asistentes de IA comerciales carecen de validación determinista de reglas metodológicas.",
            "aporte_propuesto": "Desarrollo de un servidor MCP con arquitectura Zero-LLM que audita la consistencia interna y la procedencia física de citas en tiempo real antes de persistir.",
            "estado_evidencia": "PENDING_EVIDENCE"
        }
    }
}
