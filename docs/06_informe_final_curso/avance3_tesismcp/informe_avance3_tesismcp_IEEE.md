# INFORME DEL PROYECTO — CURSO INTEGRADOR I

## Escuela Profesional de Ingeniería de Sistemas e Informática

**Título provisional:** TesisMCP: Plataforma web para el acompañamiento metodológico y la revisión trazable de proyectos de tesis, con asistencia opcional de inteligencia artificial  
**Autores:** [COMPLETAR: nombres oficiales y códigos ORCID]  
**Docente:** [COMPLETAR]  
**Sede:** Piura, Perú  
**Fecha:** [COMPLETAR]  
**Entrega:** Avance del proyecto final 3 — 75 %

> **Estado del documento:** versión de trabajo para el avance 3. Se ha redactado con la estructura institucional recibida y el estilo IEEE solicitado por el equipo. Las propuestas, diagramas y supuestos se identifican como tales. No se atribuyen resultados de evaluación a usuarios ni beneficios cuantitativos al prototipo. Los campos entre corchetes requieren confirmación antes de entregar.

## Alcance de este avance

La pauta general del curso ubica el avance 3 en la semana 12 y contempla el capítulo VI hasta la fase 06; la fase 07 comienza en la semana 13 [1]. **Este documento, por indicación del equipo, se limita a los capítulos previos y al capítulo VI hasta la sección 6.3.** No desarrolla las fases 6.4–6.6 ni presenta implementación, validación o despliegue. El código existente se usa como contexto del proyecto; una función presente en el repositorio no equivale a una función evaluada con usuarios.

La estructura recibida coloca el capítulo V antes del VI y contiene apartados de técnicas e instrumentos de recolección de datos [2]. Se conserva el encabezado para no alterar el orden, pero no se inventa ni se afirma que exista un instrumento acordado o aplicado. La pauta menciona APA 6 para implementación; el equipo indicó IEEE para este informe. Se mantiene IEEE de forma uniforme y se recomienda confirmar este criterio con el docente antes de la entrega.

## Índices

### Contenido

1. Capítulo I: Descripción de la situación problema del proyecto  
2. Capítulo II: Antecedentes y bases teóricas  
3. Capítulo III: Objetivos y justificación  
4. Capítulo IV: Planificación del proyecto  
5. Capítulo V: Técnicas e instrumentos de recolección de datos (sin diseño ni aplicación de instrumentos en este corte)  
6. Capítulo VI: Metodología del proyecto, fases 01–03  
7. Referencias bibliográficas  

### Lista de figuras

1. Lean Canvas preliminar de TesisMCP  
2. Project Charter  
3. Cronograma relativo propuesto  
4. FODA preliminar  
5. Diagrama Ishikawa  
6. Modelo de influencia  
7. Matriz cualitativa de riesgos  

### Lista de tablas

1. Síntesis comparativa de antecedentes  
2. Presupuesto y supuestos por confirmar  
3. Matriz preliminar de riesgos  
4. Requerimientos funcionales  
5. Requerimientos no funcionales

[PENDIENTE: actualizar la paginación al cerrar la maquetación.]

# CAPÍTULO I: DESCRIPCIÓN DE LA SITUACIÓN PROBLEMA DEL PROYECTO

## 1.1 Contexto y delimitación del problema

El proyecto se desarrolla en el contexto académico del Curso Integrador I de Ingeniería de Sistemas e Informática de la Universidad Tecnológica del Perú, sede Piura. TesisMCP es una propuesta del equipo; no es un sistema institucional de la UTP ni implica aprobación, adopción o acceso a datos institucionales. La población y unidad de análisis específicas todavía deben definirse con el docente.

La preparación de un proyecto de tesis comprende decisiones relacionadas entre sí: formulación del problema, objetivos, delimitación, antecedentes, bases teóricas, método, fuentes y revisiones. En el trabajo del equipo, además, se identificó la necesidad de no perder el contexto entre sesiones, conservar fuentes y versiones, y reunir observaciones del asesor con el borrador al que corresponden. Esta formulación está sustentada por los requerimientos y conversaciones de diseño del propio proyecto, no por una encuesta representativa a estudiantes de UTP.

El problema de diseño se delimita así: **la elaboración y revisión de avances de tesis puede requerir coordinación manual entre documentos, fuentes, herramientas de escritura y canales de asesoría; el equipo necesita estudiar si una plataforma web configurable puede organizar ese flujo y conservar la relación entre contenido, fuente, versión y decisión de revisión.** Aún no se afirma con qué frecuencia ocurre en la población objetivo ni cuánto tiempo consume. Para afirmar prevalencia o impacto se requiere recoger datos en el contexto que se acuerde.

La propuesta busca atender cuatro necesidades que se desprenden del alcance funcional planteado:

1. **Continuidad metodológica:** guardar los pasos activos, sus dependencias, instrucciones y entregables, dejando que el usuario proponga cambios bajo reglas y versiones controladas.
2. **Trazabilidad documental:** reunir documentos, metadatos, consultas, extractos y localizadores, sin convertir automáticamente un resultado de búsqueda en una fuente leída o validada.
3. **Edición y revisión:** mantener borradores identificables, comentarios y decisiones del tesista y del asesor, con posibilidad de que una misma persona cumpla funciones temáticas y metodológicas.
4. **Asistencia revisable:** permitir que una IA conectada por el usuario formule propuestas, y que el usuario decida incorporarlas o rechazarlas. La IA no sustituye al asesor ni crea datos empíricos.

## 1.2 Formulación del problema

**Problema general.** ¿Cómo diseñar una plataforma web que organice el desarrollo metodológico de un proyecto de tesis, mantenga trazabilidad de sus fuentes y versiones, y facilite la revisión entre tesista y asesor con asistencia opcional de IA?

**Problemas específicos.**

- ¿Cómo representar un recorrido metodológico configurable con tareas, dependencias, instrucciones y resultados verificables, sin alterar silenciosamente proyectos ya iniciados?
- ¿Cómo conservar la procedencia de fuentes, archivos y pasajes utilizados en la elaboración del manuscrito?
- ¿Cómo relacionar versiones de capítulos, observaciones, respuestas y decisiones de revisión?
- ¿Cómo integrar propuestas de IA en el flujo del proyecto sin otorgarles aprobación automática ni permitir que inventen referencias o resultados?
- ¿Cómo evaluar de manera reproducible la funcionalidad y facilidad de uso del prototipo cuando se definan participantes y criterios?

## 1.3 Alcance y límites del proyecto

La visión de largo plazo de TesisMCP contempla una plataforma web que acompañe distintas etapas de investigación. Para este prototipo académico se propone priorizar el recorrido metodológico configurable, la biblioteca documental, el manuscrito editable, la revisión académica, la trazabilidad de fuentes y la asistencia opcional. La delimitación funcional acordada en la guía es detenerse antes de elaborar y aplicar instrumentos. Esto no fija automáticamente un número universal de paso: el propio material señala que P26/P27 mencionan instrumentos y deben decidirse dentro del recorrido concreto, mientras P30–P32 no son obligatorios para la demostración [3]. En consecuencia, este informe no afirma que el prototipo genere instrumentos como capacidad acordada ni declara excluidas todas las tareas posteriores en cualquier configuración.

**Incluye en el diseño:** tesista, asesor, apoyos invitados con alcance restringido; proyectos y participantes; metodología versionada; consulta e importación de fuentes; documentos con localizadores; editor web; comentarios y decisiones; propuestas de IA revisables; tablas/figuras derivadas de datos aportados; exportación como artefacto congelado; conectores opcionales, incluidos los agentes BYOA y MCP.

**Fuera de resultados demostrados en este avance:** eficacia o reducción de tiempo, aceptación por usuarios, precisión general de OCR, calidad académica de capítulos, cobertura completa de Scopus/Web of Science, ejecución real autenticada de todos los agentes externos, aprobación institucional UTP, aplicación de instrumentos, análisis de datos de campo, despliegue cloud y culminación automática de una tesis completa.

# CAPÍTULO II: ANTECEDENTES Y BASES TEÓRICAS

## 2.1 Antecedentes

Los siguientes trabajos se seleccionan por su relación con búsqueda de literatura, escritura asistida o gestión del proceso de tesis. Su pertinencia es funcional: ninguno demuestra que TesisMCP vaya a producir por sí mismo los mismos resultados. Se distingue entre inspección del texto completo y consulta de metadatos/resumen.

### 2.1.1 Antecedentes internacionales

**OpenScholar.** Asai et al. presentan un modelo de recuperación aumentada especializado en consultas científicas. El artículo describe recuperación de pasajes, síntesis con citas y evaluación en ScholarQABench; reporta resultados propios en ese benchmark y reconoce límites de cobertura y evaluación. Es pertinente como referencia técnica para mostrar documentos y pasajes vinculados a una síntesis, no como prueba de que toda cita generada por un RAG sea correcta. Se consultó el artículo de Nature a texto completo en su versión web; la publicación indica 45 millones de artículos de acceso abierto en el almacén usado por el estudio [4].

**VIRSCI.** Su et al. describen un sistema multiagente que genera, evalúa y refina ideas de investigación. El registro oficial de ACL confirma autoría, publicación y páginas. El trabajo apoya la posibilidad de separar funciones de ideación y evaluación; no estudia asesoría universitaria, no reemplaza decisiones del tesista y no valida una metodología de tesis local. Se revisó el resumen y los metadatos oficiales; las afirmaciones sobre resultados se limitan a la descripción publicada por ACL [5].

**CogWriter.** Wan et al. proponen planificación jerárquica y varios agentes de generación con revisión continua para texto largo sujeto a instrucciones. El artículo reporta un resultado comparativo en LongGenBench. Es relevante para justificar descomposición y revisión por etapas, pero el benchmark no equivale a una evaluación de tesis ni demuestra validez científica de un manuscrito. Se consultaron resumen y metadatos de ACL, no se hizo una auditoría independiente de todos los experimentos [6].

**PaperOrchestrator.** Yuan et al. presentan una cadena de siete etapas para escritura de artículos, desde el esquema hasta la conversión y renderizado LaTeX. En el experimento que reportan, 68 % de las entradas BibTeX evaluadas presentaron problemas de alucinación y 31 % de las salidas con campo de datos experimentales vacío incluyeron valores fabricados. Son proporciones de ese estudio y sus 60 artículos generados; no son tasas universales ni mediciones de TesisMCP. El artículo completo y su análisis de errores se inspeccionaron en la página editorial abierta [7]. Este antecedente respalda controles de procedencia y una prohibición explícita de inferir resultados ausentes.

### 2.1.2 Antecedentes nacionales

**Chauca Florian (2024).** La tesis titulada *Sistema web para optimizar la gestión de proyectos de tesis en la Facultad de Educación de una universidad pública, 2024* describe el control del avance de tesis y propone un sistema web. El PDF local tiene 243 páginas y se inspeccionó físicamente. En las tablas 7 y 8, pp. 22–23, el documento informa cambios de medias pre/post en porcentaje de avance y finalización; la primera diferencia es 19.00 puntos porcentuales (44.80 % a 63.80 %), y la segunda 25.71 puntos porcentuales (18.81 % a 44.52 %). El diseño preexperimental sin grupo de control no permite atribuir causalidad estricta ni generalizar automáticamente a otro curso o institución. Este antecedente se usa para justificar que el seguimiento digital es una alternativa estudiable, no como predicción del impacto de TesisMCP [8].

**Córdova Carrascal y Paulini Pereyra (2020).** El registro de ALICIA/URP describe un sistema web de gestión documental para tesis de Ingeniería Informática, con gestión de documentos y asesorías. La ficha institucional aporta metadatos y resumen; no se inspeccionó aquí el texto completo, así que no se atribuyen detalles de método ni resultados que no consten en ese registro. Su relación es directa con el seguimiento documental y las observaciones del asesor [9].

**Espejo Franco y Condori López (2026).** El repositorio oficial de la UNSAAC presenta un sistema web para el seguimiento del proceso administrativo de tesis, desde inscripción del plan hasta dictamen y programación de sustentación. La ficha y resumen institucionales fueron consultados; el PDF local se verificó en portada, pero no se hizo lectura completa de resultados. Se clasifica como antecedente directo de gestión de flujo académico, con límite importante: el sistema se centra en el proceso administrativo institucional y no en la elaboración metodológica asistida descrita por TesisMCP [10].

### 2.1.3 Antecedente local

**Rosales Rosas (2020).** El registro de ALICIA/CONCYTEC identifica el trabajo *Plataforma de interoperabilidad SOA, para la unidad de investigación en el trámite de desarrollo de tesis – pregrado de la Universidad Nacional de Piura*. El caso es local por el proceso estudiado en la UNP, aunque la ficha indica que el grado corresponde a USAT. Se consultó el registro y el resumen, no el documento completo; por tanto, aquí se usa solo como contexto de un trámite local que se buscó articular mediante interoperabilidad, no como evidencia de resultados ni como descripción institucional de UTP [11].

### 2.1.4 Síntesis y brecha delimitada

En los trabajos revisados se observan tres líneas complementarias: (i) recuperación/síntesis de literatura con citas, (ii) generación académica descompuesta en etapas y (iii) gestión del seguimiento documental o administrativo de tesis. La propuesta de TesisMCP combina esas necesidades en un flujo web con versiones y revisión humana. Esta brecha es una **inferencia limitada al conjunto consultado**, no la afirmación de que no existan otros productos o estudios que integren dichas capacidades.

| Línea | Aporte observado | Límite al trasladarlo al proyecto |
|---|---|---|
| Recuperación y síntesis científica [4] | Fuentes y pasajes pueden incorporarse al ciclo de respuesta. | Cobertura y atribución deben comprobarse; el rendimiento del estudio no se traslada al prototipo. |
| Agentes y escritura por etapas [5]–[7] | Planificación, especialización y revisión iterativa. | Un benchmark o pipeline no acredita validez metodológica ni calidad de tesis. |
| Seguimiento de tesis [8]–[10] | Control de entregables, documentos, etapas y asesoría. | Contextos institucionales, muestras y procesos difieren; los resúmenes no prueban causalidad. |
| Interoperabilidad local [11] | Contexto de digitalización de trámites de tesis en Piura. | Ficha/resumen solamente; institución otorgante y lugar del caso deben distinguirse. |

## 2.2 Bases teóricas y tecnológicas

**Sistema de información web.** Para este proyecto se entiende como una aplicación que recibe solicitudes de los usuarios, aplica reglas de negocio en servicios del servidor y persiste información relacionada con proyectos. La interfaz no decide por sí sola permisos ni estados. Esta definición es operacional para describir el diseño; el marco final debe complementarse con el texto metodológico que indique el docente.

**Gestión de flujo y versiones.** El recorrido metodológico representa tareas con entradas, dependencias y productos; las versiones permiten identificar qué contenido se envió o revisó. Se propone que los cambios a un capítulo y las decisiones del asesor estén vinculados a una versión concreta. Este modelo evita tratar una conversación o un archivo descargado como fuente única de verdad.

**Recuperación aumentada y procedencia.** Un sistema RAG busca fragmentos en un corpus y los proporciona como contexto para producir una respuesta. La recuperación mejora la posibilidad de rastrear una afirmación, pero no garantiza que la respuesta sea correcta ni que cada fuente la respalde. OpenScholar articula esta relación explícitamente entre respuesta, cita y pasaje [4]. En TesisMCP el diseño debe mostrar documento, localizador y estado de acceso, y permitir la revisión humana.

**Sistemas multiagente y trabajo por etapas.** La literatura revisada propone agentes especializados para producir, criticar o refinar contenido [5]–[7]. En TesisMCP, “agente” se refiere a una capacidad de software invocable, no a un rol obligatorio de una persona. La orquestación debe registrar las entradas, salidas y desacuerdos; tareas independientes pueden ejecutarse en paralelo y decisiones que condicionan el método deben esperar confirmación humana.

**API y Model Context Protocol.** La API web atiende solicitudes de la interfaz. MCP es una conexión para que un cliente de IA descubra e invoque herramientas autorizadas del proyecto. El diseño es web-first: la web presenta el trabajo, el backend autentica, autoriza y persiste, el agente conectado aporta razonamiento y MCP facilita acceso a capacidades del sistema. MCP no es por sí solo un motor de IA ni reemplaza el flujo API que inicia una tarea desde la web. La integración en nube queda fuera de la validación de este avance [12].

**IEEE.** El equipo seleccionó IEEE para citas y referencias numéricas en este informe. Las referencias se numeran por primera aparición y las fuentes consultadas se diferencian de los antecedentes leídos a texto completo. La pauta adjunta menciona APA 6 para implementación [1]; esa indicación y la preferencia IEEE del equipo deben reconciliarse con el docente.

# CAPÍTULO III: OBJETIVOS Y JUSTIFICACIÓN

## 3.1 Objetivo general

Diseñar una plataforma web de acompañamiento metodológico para proyectos de tesis que integre un recorrido configurable, gestión trazable de fuentes y documentos, edición versionada y revisión entre tesista y asesor, con asistencia opcional de IA bajo decisión humana.

## 3.2 Objetivos específicos

1. Analizar los problemas y necesidades del flujo de elaboración y revisión de avances de tesis en el contexto de aplicación que se delimite con el docente.
2. Especificar los participantes, permisos, tareas, dependencias, documentos y criterios de aceptación de la plataforma.
3. Diseñar una arquitectura web/API con biblioteca documental, recorrido versionado, editor, revisión académica y conexión opcional con agentes/MCP.
4. Diseñar mecanismos para vincular afirmaciones del manuscrito con fuentes y pasajes localizables, y para presentar propuestas de IA que el usuario pueda aceptar, editar o rechazar.
5. Definir un plan de evaluación del prototipo que permita observar tareas, errores, trazabilidad y percepción de uso, sin anticipar resultados.

Los objetivos son una formulación de trabajo y requieren aprobación del equipo y docente. Antes de fijarlos como objetivos de investigación, precisar población, unidad de análisis, variable o categorías pertinentes, periodo y diseño de evaluación. No imponer variables a un enfoque cualitativo si no corresponden.

## 3.3 Justificación

**Práctica.** La plataforma se propone reunir en un espacio web el recorrido, las fuentes, el manuscrito y las revisiones. La utilidad y el ahorro de tiempo deben medirse; no son resultados demostrados.

**Tecnológica.** El diseño separa la interfaz, la API, los servicios de dominio, la persistencia, el procesamiento asíncrono de documentos y las integraciones optativas. Esta separación permite ampliar conectores sin hacer que la interfaz dependa directamente de una base académica cerrada.

**Académica.** El proyecto plantea estudiar cómo presentar procedencia documental, versionado y asistencia de IA en un flujo de asesoría. La IA se limita a proponer; la decisión metodológica y la aprobación siguen en personas autorizadas.

**Institucional/social.** El proyecto se origina en un curso universitario y podría ser útil para tesistas y asesores si el prototipo satisface necesidades verificadas. No se atribuye a UTP una necesidad institucional general ni un beneficio social medido sin investigación local.

# CAPÍTULO IV: PLANIFICACIÓN DEL PROYECTO

## 4.1 Lean Canvas

![Lean Canvas preliminar de TesisMCP](figuras_renovado/imagegen/12_lean_canvas.png)

**Figura 1.** Lean Canvas de nueve bloques en español, adaptado a la propuesta de TesisMCP. Sus afirmaciones son hipótesis por validar con usuarios, equipo y docente; no son resultados de mercado. La composición corresponde a la plantilla clásica de Ash Maurya/LEANSTACK [13].

## 4.2 Project Charter

![Project Charter de TesisMCP](figuras_renovado/imagegen/13_project_charter.png)

**Figura 2.** Borrador del acta del proyecto. Responsables, fecha base, recursos, criterio formal de aceptación y aprobaciones deben completarse con el equipo y el docente antes de aprobar el acta.

## 4.3 Cronograma de actividades

![Cronograma relativo propuesto](figuras_renovado/imagegen/10_gantt_propuesto.png)

**Figura 3.** Cronograma relativo S1–S6 para cerrar y revisar el informe. No representa fechas calendario ni trabajo efectivamente realizado. El equipo debe asignar fechas, responsables, duración y dependencias; para el calendario oficial del curso prevalece la pauta recibida [1].

## 4.4 Presupuesto

No hay una cotización consolidada y vigente del equipo para completar montos. Presentar costos cero sería engañoso. La siguiente estructura permite registrar consumos cuando se confirmen recursos y condiciones:

| Rubro | Supuesto que debe registrarse | Situación actual |
|---|---|---|
| Desarrollo y documentación | Horas de trabajo por integrante y periodo | Pendiente de registro; no valorizado. |
| Equipo local | CPU, almacenamiento, respaldo y conectividad | El prototipo se ha desarrollado localmente; costo incremental no calculado. |
| Servicios de IA | Proveedor, modalidad (BYOA o servidor), cuota/tarifa y consumo | BYOA depende de cuenta/runtime del usuario; costo y ejecución real no medidos para este informe. |
| Servicios externos | Repositorios, OCR/GROBID, DOI, nube, dominio y correo | Conectores opcionales; cotización/entitlement por confirmar. |
| Mantenimiento y respaldo | Retención de archivos, copias y restauración | Especificación/operación y costo final por validar. |

**Total estimado:** [PENDIENTE: completar con cotizaciones, tarifas vigentes, consumos observados y supuestos aprobados].

# CAPÍTULO V: TÉCNICAS E INSTRUMENTOS DE RECOLECCIÓN DE DATOS

La estructura general del informe incluye este capítulo antes de la metodología del proyecto. Para el corte solicitado —hasta la sección 6.3— no se ha definido ni aplicado una técnica o instrumento de recolección de datos. No se reportan participantes, respuestas ni resultados de campo. Este encabezado se conserva por correspondencia con la estructura recibida; su contenido metodológico requiere una decisión explícita del equipo y del docente.

## 5.1 Técnica de recolección de datos

No definida ni aplicada en este corte.

## 5.2 Instrumentos de recolección de datos

No definidos ni aplicados en este corte.

# CAPÍTULO VI: METODOLOGÍA DEL PROYECTO

## 6.1 Fase 01: Diagnóstico

El diagnóstico de esta versión es preliminar. Se basa en los requisitos acordados por el equipo y en antecedentes seleccionados, no en encuestas o entrevistas locales ejecutadas. Las figuras de esta sección son hipótesis y deben contrastarse con usuarios.

### 6.1.1 Modelo FODA de tecnologías de la información

![FODA preliminar de TesisMCP](figuras_renovado/imagegen/07_foda.png)

**Figura 4.** FODA cualitativo del proyecto. Las fortalezas y debilidades se refieren al diseño/prototipo; las oportunidades y amenazas son hipótesis que deben validarse con contexto, recursos y usuarios.

### 6.1.2 Modelo Ishikawa

![Diagrama Ishikawa de causas hipotéticas](figuras_renovado/imagegen/08_ishikawa.png)

**Figura 5.** Hipótesis de causas de demoras y observaciones repetidas. No son causas comprobadas ni resultados de un diagnóstico de campo. Deben verificarse mediante técnicas del capítulo V.

### 6.1.3 Modelo de influencia (causa–efecto)

![Modelo de influencia propuesto](figuras_renovado/metodo_01_influencia_causa_efecto.png)

**Figura 6.** Relaciones esperadas entre recorrido, fuentes, editor, IA y trazabilidad. El efecto final aparece como expectativa no medida. La dirección y magnitud de las relaciones no se han validado.

## 6.2 Fase 02: Análisis de riesgos

La evaluación de probabilidad e impacto presentada a continuación es cualitativa y preliminar. No se interpreta como una matriz calculada a partir de incidencias históricas.

### 6.2.2 Matriz de riesgos de tecnologías de la información

![Matriz cualitativa preliminar de riesgos](figuras_renovado/imagegen/11_matriz_riesgos.png)

**Figura 7.** Riesgos del prototipo y respuestas preliminares. El equipo debe asignar responsables, revisar escalas y registrar estado residual antes de usarla como matriz aprobada.

| Riesgo | Efecto posible | Tratamiento propuesto | Evidencia/estado |
|---|---|---|---|
| La IA propone una cita no pertinente o un dato inexistente | Error académico y pérdida de confianza | Fuente y pasaje visibles, validación de metadatos, aceptación humana y prohibición de inventar resultados | Riesgo de diseño; evaluación pendiente. |
| Acceso a documentos de otro proyecto | Exposición de información | Autorización en backend por usuario/proyecto, mínimo privilegio y pruebas negativas | Especificado; auditoría de seguridad integral pendiente. |
| Procesamiento documental incompleto | Tabla, orden de lectura o texto erróneo | Conservar original, mostrar localizador/estado y permitir revisión visual | Calidad general con corpus representativo pendiente. |
| Runtime externo no disponible | Job detenido o sin respuesta | Estado visible, error recuperable, reintento controlado y alternativa manual | Ejecución externa real pendiente. |
| Comentarios o versiones fuera de contexto | Retrabajo y decisión sobre borrador equivocado | Enlazar comentario/decisión a versión identificable | Diseño y pruebas de código documentadas; uso con usuarios pendiente. |
| Sobrecarga de alcance | Retraso y producto difícil de evaluar | Fijar el corte de demostración antes de elaborar/aplicar instrumentos, confirmar tareas afectadas y versionar cambios | Decisión de alcance de trabajo; aprobar con docente. |

## 6.3 Fase 03: Análisis de requerimientos

Los requisitos de esta sección describen el diseño objetivo del prototipo. Su presencia en la documentación/código no constituye por sí sola aceptación funcional con usuarios.

### 6.3.1 Requerimientos funcionales

| ID | Requerimiento funcional | Actor principal | Criterio de aceptación del diseño |
|---|---|---|---|
| RF-01 | Iniciar y cerrar sesión y consultar identidad/rol vigente | Tesista, asesor | Las operaciones de proyecto requieren sesión y permisos válidos. |
| RF-02 | Crear, listar y seleccionar proyectos autorizados | Tesista | El usuario solo ve proyectos donde tiene membresía activa. |
| RF-03 | Configurar recorrido y prompts mediante versiones | Tesista autorizado | Cambios presentan diff, validan dependencias y se publican como nueva versión. |
| RF-04 | Consultar/importar fuentes y guardar procedencia y localizadores | Tesista | Cada registro distingue fuente, metadatos, archivo/pasaje y nivel de acceso. |
| RF-05 | Consultar documentos cargados por pregunta | Tesista | La respuesta enlaza pasajes disponibles y expresa cuando el corpus no contiene evidencia suficiente. |
| RF-06 | Editar contenido del proyecto y conservar versiones | Tesista | Conflictos de versión se comunican y no sobrescriben cambios en silencio. |
| RF-07 | Enviar un capítulo a revisión y recibir observaciones | Tesista, asesor | Envío crea una versión/snapshot identificable y la revisión señala su destino. |
| RF-08 | Solicitar propuesta de IA y decidir su incorporación | Tesista | La propuesta se compara con el texto y requiere aceptación/rechazo explícito. |
| RF-09 | Invitar apoyo externo a una tarea delimitada | Tesista, invitado | El acceso respeta alcance, recursos, expiración y permisos asignados. |
| RF-10 | Crear tablas/figuras desde datos estructurados y anexarlas a una versión | Tesista | El artefacto conserva receta, versión, fuente y hash; la exportación no se actualiza retroactivamente. |
| RF-11 | Exportar el borrador o versión aprobada según su contrato | Tesista, asesor | Se distingue borrador editable de exportación basada en versión congelada. |

### 6.3.2 Requerimientos no funcionales

| ID | Requerimiento no funcional | Criterio que deberá medirse/verificarse |
|---|---|---|
| RNF-01 | Seguridad de sesión y autorización por proyecto | Pruebas positivas/negativas de identidad, rol, pertenencia, CSRF y aislamiento documental. |
| RNF-02 | Integridad y trazabilidad | Cada versión, artefacto y propuesta conserva identificador/procedencia; cambios aprobados son auditables. |
| RNF-03 | Recuperabilidad de fallas | Jobs lentos muestran progreso, error y posibilidad segura de reintento; respaldos se restauran en prueba. |
| RNF-04 | Usabilidad | Participantes completan tareas predefinidas; métricas y umbrales se fijarán antes del estudio. |
| RNF-05 | Interoperabilidad | Formatos y conectores se enumeran con estados y límites; fallos externos no corrompen el proyecto. |
| RNF-06 | Rendimiento | Tiempo de respuesta/espera se medirá por operación y tamaño de archivo; no hay SLA establecido en este avance. |
| RNF-07 | Accesibilidad y claridad | Contraste, teclado, etiquetas, errores y localizadores se revisarán contra criterios acordados. |
| RNF-08 | Mantenibilidad | Separación interfaz/API/dominio/conectores y contratos versionados; evaluación técnica pendiente. |

# REFERENCIAS BIBLIOGRÁFICAS

[1] Universidad Tecnológica del Perú, *Pauta para Avances de Presentación y Exposición — Curso Integrador I*. Material de curso proporcionado por el equipo, s. f. [Material proporcionado por el equipo; la copia consultada no indica fecha de publicación].

[2] Universidad Tecnológica del Perú, *Estructura del Proyecto Final — Curso Integrador I*. Material de curso proporcionado por el equipo, s. f. [Material proporcionado por el equipo; la copia consultada no indica fecha de publicación].

[3] TesisMCP, “Guía Maestra para Agentes” y “Estado verificable del producto,” documentación interna del proyecto renovado, actualización 28 oct. 2026. [Fuentes internas para delimitar el prototipo, no evidencia académica independiente].

[4] A. Asai et al., “Synthesizing scientific literature with retrieval-augmented language models,” *Nature*, vol. 650, pp. 857–863, 2026, doi: 10.1038/s41586-025-10072-4. [En línea]. Disponible: https://www.nature.com/articles/s41586-025-10072-4

[5] H. Su et al., “Many Heads Are Better Than One: Improved Scientific Idea Generation by A LLM-Based Multi-Agent System,” en *Proc. 63rd Annual Meeting of the Association for Computational Linguistics*, vol. 1, pp. 28201–28240, 2025, doi: 10.18653/v1/2025.acl-long.1368. [En línea]. Disponible: https://aclanthology.org/2025.acl-long.1368/

[6] K. Wan et al., “A Cognitive Writing Perspective for Constrained Long-Form Text Generation,” en *Findings of the Association for Computational Linguistics: ACL 2025*, pp. 9832–9844, 2025, doi: 10.18653/v1/2025.findings-acl.511. [En línea]. Disponible: https://aclanthology.org/2025.findings-acl.511/

[7] C. Yuan et al., “PaperOrchestrator: An LLM-Orchestrated multi-agent pipeline for automated end-to-end scientific paper writing,” *Journal of King Saud University Computer and Information Sciences*, vol. 38, art. no. 296, 2026, doi: 10.1007/s44443-026-00708-4. [En línea]. Disponible: https://link.springer.com/article/10.1007/s44443-026-00708-4

[8] D. Chauca Florian, *Sistema web para optimizar la gestión de proyectos de tesis en la Facultad de Educación de una universidad pública, 2024*. Tesis para optar el título profesional, Universidad César Vallejo, Lima, Perú, 2024. [PDF local, 243 páginas; portada, metodología y tablas 7–8 inspeccionadas]. Disponible: https://hdl.handle.net/20.500.12692/156563

[9] E. E. Córdova Carrascal y J. L. J. Paulini Pereyra, *Desarrollar un sistema web de gestión documental para las tesis de la Escuela de Ingeniería Informática de la URP*. Tesis, Universidad Ricardo Palma, Lima, Perú, 2020. [Metadatos/resumen consultados; texto completo no verificado en este análisis]. Disponible: https://alicia.concytec.gob.pe/vufind/Record/URPU_3ebc890ea0b262fc41a483fc7e2c4e86/Details

[10] M. B. Espejo Franco y J. C. Condori Lopez, *Sistema de información para la gestión de proyectos de tesis en la Escuela Profesional de Ingeniería Informática y de Sistemas de la Universidad Nacional de San Antonio Abad del Cusco*. Tesis, Universidad Nacional de San Antonio Abad del Cusco, Cusco, Perú, 2026. [Registro y resumen consultados; PDF verificado en portada, no leído íntegramente]. Disponible: https://repositorio.unsaac.edu.pe/items/a03c4c8e-b239-4fbb-bdaf-c0a5df00d920

[11] H. Rosales Rosas, *Plataforma de interoperabilidad SOA, para la unidad de investigación en el trámite de desarrollo de tesis – pregrado de la Universidad Nacional de Piura*. Tesis, Universidad Católica Santo Toribio de Mogrovejo, Chiclayo, Perú, 2020. [Ficha/resumen de ALICIA consultado; texto completo no verificado]. Disponible: https://alicia.concytec.gob.pe/vufind/index.php/Record/USAT_267d25dddfec3fd74833f02636630c18

[12] Model Context Protocol, “Specification: Transports and Authorization,” documentación oficial del protocolo, [En línea]. Disponible: https://modelcontextprotocol.io/specification/2025-11-25/basic/transports y https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization. [Consulta: 29-oct-2026].

[13] A. Maurya, “Lean Canvas Template,” LEANSTACK, [En línea]. Disponible: https://leanstack.s3.amazonaws.com/templates/lean-canvas-v4.pdf. [Consulta: 29-oct-2026].
