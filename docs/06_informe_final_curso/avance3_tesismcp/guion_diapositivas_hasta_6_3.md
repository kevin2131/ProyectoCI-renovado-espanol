# Guion de exposición TesisMCP — avance hasta 6.3

La presentación tiene **15 diapositivas** y termina en **6.3.2, requerimientos no funcionales**. Por indicación del equipo, no incluye antecedentes. Describe el prototipo renovado y diferencia sus capacidades actuales de las integraciones o resultados aún no validados.

## Secuencia de diapositivas

### 1. Portada — TesisMCP
**Propósito:** presentar el sistema y el corte del informe.
**En pantalla:** plataforma web para acompañar la elaboración y revisión de proyectos de tesis; avance 3, hasta 6.3.
**Para decir:** «Presentaremos el problema, las decisiones principales de diseño y los requerimientos definidos para este corte.»

### 2. Problema del proyecto
**Propósito:** explicar la necesidad sin fingir mediciones con estudiantes.
**En pantalla:** problema y objetivos; fuentes y pasajes; borradores y versiones; observaciones del asesor.
**Para decir:** «Cuando estas piezas quedan repartidas entre archivos y herramientas, cuesta reconstruir qué se decidió, qué fuente lo respalda y qué versión se revisó. Esta necesidad fue identificada por el equipo; su frecuencia y efecto aún no se han medido.»

### 3. Flujo general de la plataforma
**Propósito:** mostrar cómo se relacionan tesista, asesor y sistema.
**En pantalla:** el tesista define avances, consulta fuentes y edita; el asesor recibe una versión identificable, comenta y solicita cambios o decide. La plataforma conserva permisos, datos y versiones.
**Para decir:** «El catálogo tiene 32 pasos. La plantilla inicial activa P01–P25; P26–P32 siguen disponibles en el catálogo. Esto no significa que el sistema genere una tesis completa.»

### 4. Biblioteca, Zotero y búsqueda
**Propósito:** explicar por qué se integra un gestor bibliográfico existente.
**En pantalla:** Zotero organiza biblioteca y referencias; TesisMCP mantiene proyecto, documentos, pasajes, citas y revisión. Metadatos no equivalen a evidencia textual.
**Para decir:** «Scopus y Web of Science se usan mediante búsqueda oficial e importación manual de resultados; no afirmamos una búsqueda institucional automática. OpenAlex, Semantic Scholar y ALICIA amplían la exploración. El usuario debe comprobar que el pasaje respalda la afirmación.»
**Límite visible:** OAuth de Zotero y campos activos de Zotero en DOCX no se han verificado en vivo.

### 5. Editor, API, BYOA y MCP
**Propósito:** aclarar la función de cada parte.
**En pantalla:** web para escritura, fuentes y decisiones; API para identidad, permisos y persistencia; runtime BYOA del usuario y herramientas autorizadas mediante MCP.
**Para decir:** «La IA propone; el tesista revisa y decide; el sistema registra la decisión y la versión. MCP conecta herramientas, pero no reemplaza la API ni autentica por sí solo al usuario.»
**Límite visible:** el código conectado no demuestra una ejecución real autenticada de todos los runtimes externos.

### 6. Objetivo general y específicos
**Propósito:** presentar qué busca construir el equipo.
**En pantalla:** integrar recorrido configurable, fuentes trazables, edición versionada y revisión entre tesista y asesor, con asistencia opcional de IA bajo decisión humana. Resumir: analizar, configurar, trazar y revisar.
**Para decir:** «Los objetivos describen lo que buscamos construir y verificar. Todavía no afirmamos ahorro de tiempo ni mejora de calidad.»

### 7. Justificación
**Propósito:** explicar las razones para desarrollar el prototipo.
**En pantalla:** justificación práctica, académica y técnica.
**Para decir:** «La propuesta busca reunir el recorrido y la revisión, asociar fuentes y pasajes a las afirmaciones, y separar interfaz, reglas, persistencia y conectores. Son beneficios esperados que aún deben evaluarse con usuarios.»

### 8. Lean Canvas
**Propósito:** presentar los supuestos de valor y operación del producto.
**En pantalla:** problema, solución, propuesta de valor, segmentos, alternativas, métricas, canales, costos e ingresos.
**Para decir:** «El Canvas organiza hipótesis para discutir y validar; no representa una validación de mercado ni un modelo de ingresos aprobado.»

### 9. Acta del proyecto
**Propósito:** identificar el acuerdo de propósito, alcance y responsabilidades que debe formalizarse.
**En pantalla:** objetivo, alcance, límites, participantes, entregables y aspectos no demostrados.
**Para decir:** «Esta acta es un borrador. El equipo debe confirmar responsables, fechas, recursos y aprobación antes de tratarla como acuerdo formal.»

### 10. Cronograma y presupuesto
**Propósito:** distinguir la planificación propuesta de la ejecución real.
**En pantalla:** Gantt expresado en semanas relativas y rubros de presupuesto.
**Para decir:** «Las semanas son una propuesta, no fechas ejecutadas. No asignamos un total de presupuesto sin precios, consumo y supuestos confirmados.»

### 11. Análisis FODA
**Propósito:** resumir factores internos y condiciones externas consideradas relevantes.
**En pantalla:** fortalezas, oportunidades, debilidades y amenazas.
**Para decir:** «Es un análisis cualitativo preliminar del equipo. Las oportunidades y amenazas requieren validación contextual; no son resultados de una encuesta.»

### 12. Ishikawa
**Propósito:** ordenar causas posibles relacionadas con el problema.
**En pantalla:** diagrama de causa y efecto.
**Para decir:** «El diagrama organiza hipótesis; no demuestra que esas causas ocurran ni con qué frecuencia. No se levantaron datos de campo para confirmar su importancia.»

### 13. Riesgos y controles
**Propósito:** mostrar riesgos preliminares del prototipo y posibles controles.
**En pantalla:** referencias no sustentadas, acceso indebido, errores de extracción y pérdida del contexto de revisión.
**Para decir:** «La probabilidad y el impacto son valoraciones cualitativas preliminares. Hay que revisar escalas, responsables y riesgo residual antes de aprobar la matriz.»

### 14. Requerimientos funcionales — 6.3.1
**Propósito:** resumir las acciones principales del producto.
**En pantalla:** acceso y recorrido; fuentes y documentos; manuscrito y revisión; asistencia y salidas.
**Para decir:** «Un ejemplo es el envío de un capítulo como versión identificable para que el asesor comente esa versión. La tabla RF-01–RF-11 se encuentra en el informe.»

### 15. Requerimientos no funcionales — 6.3.2 y cierre
**Propósito:** cerrar el alcance de esta presentación.
**En pantalla:** seguridad, trazabilidad, recuperación, uso y operación.
**Para decir:** «Estos requisitos describen atributos que deben verificarse. Las pruebas técnicas no demuestran usabilidad, rendimiento ni beneficios para estudiantes. Este corte termina en 6.3.2.»

## Límites que deben conservarse al exponer

- No presentar antecedentes en esta exposición.
- No afirmar que Scopus o Web of Science se consultan automáticamente con credenciales institucionales.
- No decir que Zotero OAuth o sus campos editables en DOCX se probaron con una cuenta real.
- No afirmar que la IA aprobó contenido ni que MCP es el motor de IA.
- No presentar las figuras de planificación y diagnóstico como resultados medidos.
- No inventar fechas, cotizaciones, integrantes, métricas de ahorro o validación con usuarios.
- Mantener la última diapositiva en 6.3.2; no agregar instrumentos ni capítulos posteriores.

## Revisión previa a la exposición

- Confirmar nombres de integrantes, docente y datos de portada si se agregan.
- Revisar objetivos contra la versión final del informe.
- Asegurar legibilidad de las figuras insertadas.
- Confirmar con el docente cualquier formato de citación exigido por el curso.
