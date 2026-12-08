# TesisMCP — Borrador de informe del proyecto renovado

> **Estado:** borrador académico de trabajo, 28/10/2026. Sigue la estructura física de *Estructura del Proyecto_Final_CI 1.pdf*. El estilo de citas y referencias acordado es **IEEE**. No sustituye al informe anterior ni acredita resultados de evaluación con usuarios. Las indicaciones `[PENDIENTE]` señalan datos que requieren sustento antes de entregar.

## Portada

**Universidad Tecnológica del Perú — Escuela Profesional de Ingeniería de Sistemas e Informática**  
**Curso:** Curso Integrador I  
**Título de trabajo:** TesisMCP: plataforma web de acompañamiento metodológico, gestión de fuentes y revisión de tesis con apoyo de agentes de IA  
**Autores, ORCID, docente y sede:** [PENDIENTE: completar con los datos oficiales del equipo y del curso]  
**Lugar y fecha de entrega:** [PENDIENTE]

> El título anterior figura en [la ficha técnica](../../01_vision_y_alcance/ficha_tecnica_proyecto.md); este título de trabajo describe el alcance renovado y requiere aprobación del equipo y del docente.

## Índices

[PENDIENTE: generar índice general, índice de figuras e índice de tablas al cerrar el documento y su paginación.]

## CAPÍTULO I: DESCRIPCIÓN DE LA SITUACIÓN PROBLEMA DEL PROYECTO

La elaboración de una tesis exige mantener la relación entre tema, problema, objetivos, antecedentes, fuentes y decisiones del asesor. En un proceso disperso entre chats, archivos y mensajes, seguir las versiones y verificar el respaldo de cada afirmación requiere trabajo manual. TesisMCP se plantea como una plataforma web para reunir el recorrido metodológico, los documentos de trabajo, las fuentes consultadas y la revisión académica en un proyecto identificable. Esta formulación describe el **problema de diseño abordado**; aún no constituye una medición de tiempos, calidad o satisfacción en una población estudiantil.

El sistema renovado distingue al tesista titular y al asesor. Permite crear proyectos, configurar tareas metodológicas, conservar documentos y sus revisiones, incorporar fuentes, preparar propuestas asistidas y registrar observaciones y decisiones. El agente de IA puede conectarse mediante mecanismos propios del usuario; la plataforma conserva reglas, permisos y trazabilidad del proyecto. El alcance del prototipo se detiene antes de elaborar y aplicar instrumentos; las tareas posteriores permanecen disponibles como parte de un recorrido configurable, según la [guía actual del proyecto](../../../GUIA_AGENTE.md).

**Situación que se busca mejorar:** dispersión de materiales y decisiones, dificultad para rastrear el origen de afirmaciones y versiones, y trabajo repetitivo de organización metodológica. [PENDIENTE: añadir evidencia local de estudiantes y asesores, con técnica, instrumento y resultados verificables, si se afirmará frecuencia o magnitud del problema.]

## CAPÍTULO II: ANTECEDENTES Y BASES TEÓRICAS

### 2.1. Antecedentes

La [matriz de antecedentes](../../04_modulo_investigacion_y_busqueda/analisis_profundo_antecedentes.md) reúne trabajos internacionales sobre búsqueda y síntesis con fuentes, generación de ideas y escritura prolongada, además de sistemas nacionales de seguimiento de tesis y un estudio del trámite en Piura. Se identifican como candidatos PaperQA2, VIRSCI y CogWriter; Córdova y Paulini, Espejo y Condori, Tuanama y Vasquez; y Rosales Rosas para el contexto local. Su utilidad para el proyecto es distinta: unos orientan las funciones de búsqueda y asistencia, y otros aportan antecedentes sobre gestión de entregables y revisión. No se trasladan sus resultados experimentales a TesisMCP.

**Estado de esta sección:** los candidatos y enlaces están en la matriz heredada. Antes de la versión de entrega se debe verificar cada título, autoría, fecha, tipo de trabajo, método, resultado y limitación en la fuente primaria, seleccionar los antecedentes que correspondan al alcance renovado y redactar sus referencias IEEE en orden de primera cita. No se incorporan aquí porcentajes ni afirmaciones de eficacia tomados de resúmenes sin esa revisión.

#### 2.1.1. Antecedentes internacionales

[PENDIENTE: fichas narrativas verificadas de los trabajos internacionales seleccionados, con citas IEEE.]

#### 2.1.2. Antecedentes nacionales

[PENDIENTE: fichas narrativas verificadas de los trabajos nacionales seleccionados, con citas IEEE.]

#### 2.1.3. Antecedentes locales

[PENDIENTE: ficha local verificada. Precisar el lugar del estudio y la institución que otorgó el grado; no tratarlos como equivalentes.]

### 2.2. Bases teóricas

Para explicar el producto se requieren, al menos, los conceptos de sistema de información web, gestión de versiones y revisión académica, recuperación de información y procedencia documental, interacción con agentes de IA mediante MCP, y validación programática de datos. La [arquitectura global](../../02_arquitectura_y_sistema/arquitectura_global.md), la [arquitectura BYOA/API/MCP](../../02_arquitectura_y_sistema/arquitectura_byoa_api_mcp.md) y la [especificación de evidencia](../../02_arquitectura_y_sistema/especificacion_busqueda_y_revision_de_evidencia.md) describen las decisiones internas. [PENDIENTE: sustentar cada base teórica con fuentes académicas o técnicas primarias y citas IEEE; los documentos internos sirven para describir el sistema, no para probar teoría general.]

## CAPÍTULO III: OBJETIVOS Y JUSTIFICACIÓN

### 3.1. Objetivo general

**Propuesta para revisión del equipo:** desarrollar y evaluar un prototipo web de acompañamiento metodológico de tesis que integre recorrido configurable, fuentes trazables, edición de documentos y revisión del asesor, con apoyo opcional de agentes de IA conectados al proyecto.

### 3.2. Objetivos específicos

1. Definir el recorrido, los participantes, permisos, documentos y reglas de revisión que necesita el prototipo.
2. Implementar una plataforma web y servicios para administrar proyectos, fuentes, tareas metodológicas y versiones del manuscrito.
3. Integrar la asistencia de IA como propuesta revisable y mantener la decisión de incorporación en manos del usuario autorizado.
4. Proporcionar al asesor observaciones y decisiones vinculadas a versiones identificables del capítulo.
5. Evaluar las funciones implementadas mediante un protocolo y criterios previamente definidos. [PENDIENTE: precisar criterios, participantes y método de evaluación.]

### 3.3. Justificación

**Práctica:** centraliza actividades que hoy se documentan en medios separados. **Técnica:** relaciona contenido, fuente, versión y decisión de revisión. **Académica:** permite estudiar la utilidad de ese flujo integrado en un caso concreto. Estas son razones para desarrollar y evaluar la solución; no son beneficios cuantitativos demostrados. [PENDIENTE: justificar con evidencia del contexto de aplicación y precisar beneficiarios.]

## CAPÍTULO IV: PLANIFICACIÓN DEL PROYECTO

### 4.1. Lean Canvas

![Lean Canvas preliminar de TesisMCP](figuras_renovado/imagegen/12_lean_canvas.png)

**Figura 1.** Lean Canvas preliminar de TesisMCP. Sus bloques son hipótesis de trabajo; usuarios, métricas, costos y canales deben validarse con el equipo. No representa resultados de mercado.

### 4.2. Project Charter

![Project Charter del prototipo TesisMCP](figuras_renovado/imagegen/13_project_charter.png)

**Figura 2.** Borrador del Project Charter. Objetivo y alcance reflejan el proyecto documentado; responsables, fechas, recursos y aceptación final requieren validación del equipo y docente.

### 4.3. Cronograma de actividades (diagrama de Gantt)

![Cronograma relativo propuesto para completar el informe](figuras_renovado/imagegen/10_gantt_propuesto.png)

**Figura 3.** Cronograma relativo propuesto para completar el informe. S1–S6 no son fechas calendario ni un registro histórico; el equipo debe asignar responsables y confirmar duración y dependencias.

### 4.4. Presupuesto

[PENDIENTE: registrar recursos, horas, infraestructura, servicios externos y supuestos de costo comprobables. No atribuir costo cero a agentes, nube o conectores sin evidencia.]

## CAPÍTULO V: TÉCNICAS E INSTRUMENTOS DE RECOLECCIÓN DE DATOS

### 5.1. Técnica de recolección de datos

[PENDIENTE: definir si se emplearán observación de tareas, entrevista, encuesta, revisión documental u otra técnica, así como población, selección de participantes y resguardo de datos.]

### 5.2. Instrumentos de recolección de datos

[PENDIENTE: anexar instrumentos reales, variables o criterios observados, escala, procedimiento y validación. El módulo del producto para planificar instrumentos de tesis no equivale a los instrumentos usados para evaluar este proyecto.]

## CAPÍTULO VI: METODOLOGÍA DEL PROYECTO

### 6.1. Fase 01: Diagnóstico

#### 6.1.1. Modelo FODA de tecnologías de la información

![FODA cualitativo de TesisMCP](figuras_renovado/imagegen/07_foda.png)

**Figura 4.** FODA cualitativo preliminar. Los factores son una síntesis del alcance y estado documentado del prototipo; deben contrastarse con evidencia del contexto y el equipo.

#### 6.1.2. Modelo Ishikawa

![Diagrama Ishikawa de causas hipotéticas](figuras_renovado/imagegen/08_ishikawa.png)

**Figura 5.** Diagrama de hipótesis causales sobre demoras y observaciones repetidas. No presenta causas comprobadas; requiere contraste mediante la técnica de diagnóstico que defina el equipo.

#### 6.1.3. Modelo de influencia (causa–efecto)

[PENDIENTE: definir variables y relaciones justificadas por el diagnóstico.]

### 6.2. Fase 02: Análisis de riesgos

#### 6.2.2. Matriz de riesgos de tecnologías de la información

![Matriz cualitativa preliminar de riesgos](figuras_renovado/imagegen/11_matriz_riesgos.png)

**Figura 6.** Matriz cualitativa preliminar. Probabilidad, impacto y tratamiento propuestos deben ser revisados por el equipo; no son mediciones derivadas de una evaluación formal.

### 6.3. Fase 03: Análisis de requerimientos

#### 6.3.1. Requerimientos funcionales

**Inventario inicial que debe convertirse en requisitos trazables:** acceso por sesión, gestión de proyectos y participantes, recorrido editable, biblioteca documental, consulta de fuentes y pasajes, editor versionado, comentarios/decisiones del asesor, propuestas de IA revisables, datos/figuras y exportación. El [estado del producto](../../07_desarrollo_prototipo/estado_version_producto.md) y la [matriz de integración](../../02_arquitectura_y_sistema/matriz_integracion_frontend_backend.md) describen funciones y límites actuales. [PENDIENTE: numerar RF, indicar actor, entrada, salida y criterio de aceptación.]

#### 6.3.2. Requerimientos no funcionales

**Candidatos de especificación:** seguridad de sesión y permisos, trazabilidad de cambios y fuentes, integridad de versiones, capacidad de procesar documentos, accesibilidad y tiempos de respuesta. [PENDIENTE: umbrales medibles y evidencia de cumplimiento; no declararlos satisfechos por su presencia en código.]

### 6.4. Fase 04: Procesos

#### 6.4.1. Procesos de mejora BPM

[PENDIENTE: modelar proceso actual y proceso propuesto con actores y puntos de revisión. Como flujo de referencia del sistema propuesto, está el borrador [02_flujo_principal.mmd](figuras_renovado/02_flujo_principal.mmd); no reemplaza el BPM comparativo.]

#### 6.4.2. Procesos de mejora SIPOC

![SIPOC del flujo propuesto de TesisMCP](figuras_renovado/imagegen/09_sipoc.png)

**Figura 7.** SIPOC del flujo propuesto en la plataforma. Debe validarse con tesistas y asesores; describe el proceso objetivo del prototipo, no un proceso institucional ya aprobado.

#### 6.4.3. Procesos de mejora de tortuga

[PENDIENTE: recursos, responsables, controles, indicadores, entradas y salidas del proceso elegido.]

### 6.5. Fase 05: Modelos UML y de datos

La carpeta [figuras renovadas](figuras_renovado/README.md) contiene la arquitectura, el proceso propuesto, la secuencia BYOA, un modelo lógico resumido y cinco vistas físicas por dominio, renderizadas en blanco y negro. Las figuras heredadas y el [diccionario físico anterior](../../02_arquitectura_y_sistema/modelo_datos_fisico.md) requieren cotejo con el código actual.

#### 6.5.1. Diagrama de casos de uso

[PENDIENTE: actualizar actores y casos del tesista, asesor, apoyo invitado y servicios externos, respetando sus permisos reales.]

#### 6.5.2. Diagrama de secuencias

[PENDIENTE: seleccionar operaciones representativas y actualizar participantes, llamadas, respuestas y condiciones de error.]

#### 6.5.3. Diagrama de clases

[PENDIENTE: definir alcance del diagrama y derivarlo de las clases/módulos actuales; evitar representar cada tabla como clase de análisis sin criterio. El [modelo lógico resumido](figuras_renovado/figura_04_modelo_logico.svg) es una vista de entidades, no un diagrama de clases.]

#### 6.5.4. Diagrama de estados

[PENDIENTE: actualizar estados y transiciones de capítulo/revisión con los contratos actuales.]

#### 6.5.5. Diagrama de paquetes

[PENDIENTE: representar módulos reales de frontend, backend, integraciones y MCP.]

#### 6.5.6. Diagrama entidad–relación

[PENDIENTE: generar versiones conceptual, lógica completa y física coherentes con los modelos/migraciones actuales, indicando qué se simplifica para legibilidad. El [modelo lógico resumido](figuras_renovado/figura_04_modelo_logico.svg) y los cinco renders físicos por dominio ya existen como borradores técnicos; no sustituyen un ER conceptual validado ni muestran todos los constraints SQL.]

#### 6.5.7. Diagrama de Eriksson–Penker

[PENDIENTE: definir el proceso de negocio que se modelará y sus objetos de información.]

### 6.6. Fase 06: Diseño

La arquitectura documentada separa interfaz web, API y servicios de dominio, almacenamiento relacional, procesamiento de documentos y puente MCP. Las propuestas del agente se presentan al usuario para aceptación o rechazo. La [arquitectura](figuras_renovado/figura_01_arquitectura.svg) y la [secuencia BYOA](figuras_renovado/figura_03_secuencia_byoa.svg) están renderizadas. [PENDIENTE: cotejar cada flecha con la implementación vigente y añadir diagramas de despliegue, navegación y diseño visual.]

### 6.7. Fase 07: Implementación, validación y despliegue

#### 6.7.1. Implementación

El repositorio renovado contiene frontend en `TesisMCP/`, backend Django en `backend/` y servidor MCP en `mcp_server/`. El [estado documentado](../../07_desarrollo_prototipo/estado_version_producto.md) registra proyectos, biblioteca, editor, revisión, datos/figuras y conexiones BYOA locales. [PENDIENTE: fechar el corte de código elegido, inventariar funciones por evidencia observable y capturas, y excluir funciones que solo estén previstas.]

#### 6.7.2. Validación

Existen verificaciones técnicas documentadas en el repositorio. **No equivalen a evaluación de usabilidad ni de impacto con tesistas y asesores.** [PENDIENTE: tabla de casos, ambiente, resultados reproducibles, incidencias y evaluación con participantes, si se realiza.]

#### 6.7.3. Despliegue

El trabajo actual se presenta como prototipo local. [PENDIENTE: describir entorno reproducible, dependencias, configuración sin secretos, respaldo y restauración; documentar despliegue público solo si se realiza y verifica.]

## CAPÍTULO VII: CONCLUSIONES Y RECOMENDACIONES

[PENDIENTE: redactar después de contrastar objetivos, implementación y resultados de validación. No afirmar reducción de tiempo, mejora de calidad o aceptación de usuarios sin medición.]

## REFERENCIAS BIBLIOGRÁFICAS

[PENDIENTE: construir lista IEEE exclusivamente con las fuentes primarias efectivamente citadas en el texto, numeradas por primera aparición. Revisar títulos y autorías de los antecedentes y de las bases teóricas antes de trasladar las referencias del informe anterior.]

## Control editorial de este borrador

- La estructura principal y sus fases proceden del PDF entregado por el usuario, inspeccionado a texto completo (7 páginas físicas). Se conserva su peculiar numeración `6.2.2` para no cambiar unilateralmente la plantilla.
- El estilo IEEE procede de la instrucción explícita del usuario. La pauta de avances adjunta menciona APA 6, pero no se adopta en este borrador.
- Los documentos internos enlazados sirven como inventario de trabajo. Sus afirmaciones técnicas deben cotejarse con el checkout vigente antes de convertirlas en resultados del informe.
- El informe previo de `docs/06_informe_final_curso/` es histórico: su encabezado describe un estado del 18/10/2026 que ya no corresponde a la copia renovada.
