# Guía para explicar TesisMCP al profesor

Esta guía acompaña la [presentación de avance 3](salidas/TesisMCP_Avance3_hasta_6_3.pptx). Explica qué comunica cada diapositiva y propone una forma natural de presentarla. El corte de la exposición llega hasta **6.3.2, requerimientos no funcionales**. Por indicación del equipo, no incluye antecedentes ni instrumentos.

La idea es explicar el proyecto, no leer las láminas. Durante la exposición conviene separar tres estados:

- **Lo que el prototipo contempla o ya tiene implementado.**
- **Lo que el equipo propone como hipótesis o planificación.**
- **Lo que todavía requiere prueba, aprobación o validación.**

Si el profesor pregunta algo que aún no está decidido, la respuesta más rigurosa es decirlo directamente y explicar qué falta confirmar.

## Antes de exponer: dos precisiones importantes

1. La imagen de Ishikawa de la diapositiva 12 todavía contiene la frase «contrastar con encuestas y entrevistas». Los instrumentos no están definidos en este corte. Antes de presentar, conviene quitar o reemplazar esa frase en la imagen. Si no se alcanza a corregir, aclara oralmente que es una nota heredada del gráfico preliminar, no una decisión metodológica aprobada.
2. El Gantt de la diapositiva 10 muestra semanas relativas y trabajo futuro. Aunque la presentación del informe termina en 6.3.2, el cronograma representa una planificación más amplia para completar el proyecto. No digas que esas actividades ya se ejecutaron.

## Apertura sugerida

> Buenos días, profesor. Nuestro proyecto renovado se llama TesisMCP. Proponemos una plataforma web para acompañar la elaboración y revisión de proyectos de tesis, reuniendo el recorrido metodológico, las fuentes, el manuscrito y la revisión académica. En esta exposición presentaremos la necesidad identificada, las decisiones de diseño y los requerimientos definidos hasta la sección 6.3.2. Todavía distinguiremos con claridad las funciones del prototipo de las integraciones y evaluaciones que faltan validar.

## Explicación diapositiva por diapositiva

### 1. Portada — TesisMCP

**Qué comunica:** el nombre del proyecto, su propósito general y el alcance de este informe.

**Cómo explicarla:**

> TesisMCP es una plataforma web pensada para acompañar el trabajo del tesista y la revisión del asesor. Hoy presentaremos el avance del informe hasta la sección 6.3.2.

#### Preguntas posibles del profesor

- **¿Qué es TesisMCP?**  
  Es el nombre del proyecto. En este avance lo presentamos como una plataforma web para acompañar la elaboración y revisión de proyectos de tesis.
- **¿Qué alcance tiene lo que exponen hoy?**  
  El informe llega hasta los requerimientos no funcionales de la sección 6.3.2. La presentación no incluye antecedentes ni instrumentos.

**Transición:** «Primero explicaremos qué necesidad buscamos atender.»

**Evita:** decir que el producto ya genera una tesis completa o que está validado por usuarios.

### 2. El trabajo de tesis reúne decisiones que deben seguir conectadas

**Qué comunica:** el problema de organización que motiva la propuesta: objetivos, fuentes, pasajes, borradores y observaciones pueden quedar repartidos en distintas herramientas.

**Cómo explicarla:**

> Al elaborar una tesis se toman decisiones sobre el problema, los objetivos, las fuentes y las versiones del manuscrito. Si cada cosa queda en un archivo o herramienta distinta, después cuesta identificar qué se decidió, qué evidencia respalda una afirmación y qué versión revisó el asesor. Esta necesidad la identificó el equipo; todavía no hemos medido con estudiantes su frecuencia ni su efecto.

**Si pregunta «¿cómo comprobaron que este problema afecta a los estudiantes?»:**

> En este avance lo planteamos como una necesidad del proyecto identificada por el equipo, no como un resultado de encuesta. La validación con usuarios debe definirse y realizarse en una etapa posterior.

#### Preguntas posibles del profesor

- **¿Qué evidencia concreta tienen de que las decisiones están dispersas?**  
  En este avance es una necesidad identificada por el equipo; todavía no tenemos una medición con estudiantes ni podemos afirmar su frecuencia.
- **¿El problema es que no existen herramientas para escribir o citar?**  
  No. La propuesta aborda la falta de continuidad entre el recorrido metodológico, las fuentes y pasajes, las versiones del manuscrito y la revisión.

**Transición:** «A partir de esa necesidad, proponemos reunir el trabajo y la revisión en una plataforma.»

### 3. Una web reúne el recorrido, las fuentes y la revisión

**Qué comunica:** el flujo principal entre tesista y asesor y el alcance del recorrido inicial.

**Cómo explicarla:**

> El tesista avanza por las tareas metodológicas, consulta fuentes y trabaja en el manuscrito. Cuando envía un capítulo, el asesor puede revisar una versión identificable, comentar y pedir cambios o tomar una decisión. La plataforma guarda el contexto y los permisos del proyecto. El catálogo contiene 32 pasos; la plantilla inicial activa P01–P25 y mantiene P26–P32 disponibles para configurar según las necesidades del proyecto.

**Si pregunta «¿entonces el sistema ya hace los 32 pasos?» :**

> El catálogo tiene 32 pasos, pero la plantilla inicial activa P01–P25. No estamos afirmando que todos los pasos estén configurados, aprobados metodológicamente o que el sistema produzca una tesis completa.

#### Preguntas posibles del profesor

- **¿Cómo sabe el asesor qué versión está revisando?**  
  El flujo prevé enviar una versión identificable del capítulo para revisión, de modo que los comentarios y decisiones se asocien a ese envío.
- **¿El tesista puede cambiar libremente el orden de los pasos?**  
  El catálogo y el recorrido están pensados para configurarse; cualquier orden concreto debe respetar dependencias y confirmarse metodológicamente. La plantilla inicial activa P01–P25.

**Transición:** «Para trabajar con evidencia y referencias, separamos la biblioteca bibliográfica del contexto académico de la tesis.»

### 4. Zotero organiza referencias; TesisMCP las relaciona con el manuscrito

**Qué comunica:** por qué el sistema se integra con un gestor bibliográfico y qué aporta TesisMCP alrededor de las fuentes.

**Cómo explicarla:**

> Zotero ya resuelve la organización de bibliotecas y registros bibliográficos; no buscamos replicarlo. TesisMCP se enfoca en el proyecto, los documentos, los pasajes localizados, su relación con las afirmaciones del manuscrito y la revisión del asesor. Tener un DOI o una referencia correcta no demuestra que el texto de esa fuente respalde una afirmación, por eso hace falta localizar el pasaje y mantener revisión humana.

> Scopus y Web of Science se consideran para buscar oficialmente y luego importar manualmente los resultados exportados. No afirmamos que TesisMCP haga una búsqueda institucional automática. OpenAlex, Semantic Scholar y ALICIA son vías adicionales de exploración.

**Si pregunta «¿Zotero ya está conectado con una cuenta real?» :**

> La integración está preparada en el producto, pero la autorización OAuth con una cuenta real y los campos activos de Zotero en un DOCX no se verificaron en vivo.

#### Preguntas posibles del profesor

- **¿Por qué no desarrollar un Zotero propio dentro de la plataforma?**  
  Porque Zotero ya resuelve la gestión bibliográfica. TesisMCP se concentra en relacionar el material con el proyecto, los pasajes y la revisión.
- **¿Tener el DOI confirma que una cita respalda el texto?**  
  No. El DOI ayuda a identificar una publicación; aún hay que localizar y revisar el pasaje que respalda la afirmación.
- **¿La búsqueda en Scopus y Web of Science es automática?**  
  En este flujo la búsqueda se hace en los sitios oficiales y los resultados se importan manualmente; no afirmamos acceso institucional automático.

**Transición:** «Además de la biblioteca, necesitamos explicar quién presenta el trabajo y quién conserva sus datos.»

### 5. El editor conserva el contexto; MCP conecta las herramientas del proyecto

**Qué comunica:** la diferencia entre la interfaz web, la API del proyecto y la conexión opcional BYOA/MCP.

**Cómo explicarla con una analogía sencilla:**

> La web es la pantalla desde donde el usuario trabaja. La API es la puerta que identifica al usuario, aplica permisos y guarda el estado del proyecto. Si el tesista conecta su propio agente, ese agente puede actuar como motor de IA; MCP funciona como un puente para que use herramientas autorizadas. La IA propone, el tesista decide y la plataforma guarda la decisión y la versión.

**Si pregunta «¿MCP es la inteligencia artificial?» :**

> No. MCP es el mecanismo de conexión con herramientas. El agente o modelo aporta la capacidad de análisis y la web presenta y coordina el trabajo mediante la API.

**Si pregunta «¿ya funciona cualquier agente de cualquier proveedor?» :**

> No lo afirmamos. El diseño BYOA busca conectar el runtime que el usuario autorice, pero la ejecución real autenticada de todos los proveedores todavía no se ha validado.

#### Preguntas posibles del profesor

- **¿En qué se diferencian la API y MCP?**  
  La API autentica y coordina operaciones de TesisMCP. MCP permite que un agente use herramientas autorizadas; no sustituye la API ni es un modelo de IA.
- **¿Qué ocurre si el usuario no conecta un agente?**  
  La asistencia de IA es opcional. Las funciones de proyecto, documentos, editor y revisión siguen siendo el centro de la plataforma.
- **¿Se comprobó la conexión con cuentas reales de proveedores?**  
  No para todos los runtimes. El código contempla BYOA, pero la ejecución real autenticada aún requiere validación.

**Transición:** «Con esas piezas definidas, resumimos el objetivo que guía el desarrollo.»

### 6. Objetivo: desarrollar una plataforma de acompañamiento metodológico

**Qué comunica:** el objetivo general y cuatro grupos de trabajo: analizar, configurar, trazar y revisar.

**Cómo explicarla:**

> El objetivo es integrar en una web el recorrido configurable, las fuentes trazables, la edición por versiones y la revisión entre tesista y asesor, con asistencia opcional de IA y decisión humana. Para concretarlo, el proyecto debe analizar el flujo, configurar tareas y prompts, conservar la procedencia de fuentes y permitir revisar versiones y observaciones.

#### Preguntas posibles del profesor

- **¿Cómo se comprobará que se alcanzaron los objetivos?**  
  Los objetivos describen lo que se construirá. Los indicadores, el método de evaluación y su aplicación con usuarios todavía deben definirse.
- **¿El objetivo es generar una tesis completa con IA?**  
  No es lo que afirma esta diapositiva. El objetivo es acompañar el proceso y ofrecer asistencia opcional bajo decisión humana.

**Transición:** «La siguiente diapositiva explica por qué proponemos desarrollar esta solución.»

### 7. La propuesta busca ordenar, hacer trazable y mantener revisable el trabajo

**Qué comunica:** la justificación práctica, académica y técnica.

**Cómo explicarla:**

> En lo práctico, queremos reunir el recorrido del tesista y las observaciones del asesor. En lo académico, queremos que las fuentes y sus pasajes puedan localizarse junto a las afirmaciones. En lo técnico, separamos la interfaz, las reglas, el almacenamiento y los conectores externos. Estas son razones para construir y evaluar el prototipo; todavía no son beneficios medidos.

**Si pregunta «¿cuánto tiempo ahorra?» :**

> No tenemos una medición de ahorro todavía. Ese beneficio debe evaluarse comparando tareas y condiciones definidas con usuarios.

#### Preguntas posibles del profesor

- **¿Qué aporta TesisMCP frente a usar solamente un editor de documentos?**  
  Busca conectar el recorrido metodológico con las fuentes, los pasajes, las versiones y la revisión del asesor. El beneficio esperado aún debe evaluarse.
- **¿Ya demostraron que mejora la calidad académica?**  
  No. La justificación explica por qué desarrollar el prototipo; no es un resultado de evaluación.

**Transición:** «La propuesta y sus supuestos se resumen en el Lean Canvas.»

### 8. Lean Canvas: hipótesis de la propuesta

**Qué comunica:** una vista de los usuarios, el problema, la solución, el valor propuesto y la forma de sostener el producto.

**Cómo explicarla:**

> El Canvas ordena varias hipótesis: quiénes usarían la plataforma, qué problema se intenta atender, qué solución ofrecemos, qué alternativas ya existen y qué indicadores habría que medir. También hace visibles los costos y que el modelo de ingresos todavía no está definido. Lo presentamos para discutir y validar, no como estudio de mercado terminado.

**Si pregunta «¿ya validaron que los estudiantes lo usarían?» :**

> No. Los segmentos, canales y adoptantes tempranos son hipótesis que deben contrastarse con estudiantes y asesores.

#### Preguntas posibles del profesor

- **¿Los segmentos del Canvas son clientes que ya entrevistaron?**  
  No. Identifican usuarios potenciales como tesistas y asesores; todavía son hipótesis.
- **¿El proyecto tendrá suscripción o cobrará a los usuarios?**  
  El modelo de ingresos no está definido. El Canvas lo deja explícito y no debe presentarse como una decisión comercial.

**Transición:** «El Canvas ayuda a explicar la propuesta; el acta organiza el alcance y las responsabilidades del equipo.»

### 9. Acta del proyecto: propósito, responsables y aceptación

**Qué comunica:** los elementos que el equipo necesita acordar: objetivo, alcance, límite, participantes, entregables y criterios de aceptación.

**Cómo explicarla:**

> Esta acta sirve para dejar claro qué se busca construir, hasta dónde llega el proyecto y qué entregables esperamos. La lámina está en estado de borrador. Falta confirmar responsables, fechas, recursos y aprobación; por eso no la presentamos como un documento formal ya aprobado.

**Si pregunta «¿quién aprobó el alcance o el presupuesto?» :**

> Aún debe confirmarlo el equipo y el docente. No hemos completado esos campos con datos supuestos.

#### Preguntas posibles del profesor

- **¿Por qué el acta no tiene responsables y fechas definitivas?**  
  Es un borrador que debe completarse con datos acordados por el equipo y confirmados por el docente; no debemos inventarlos.
- **¿Qué significa aceptación en esta acta?**  
  Son los criterios con los que el equipo y el docente acordarán que los entregables cumplen el alcance; falta formalizarlos.

**Transición:** «Con el alcance por formalizar, presentamos una planificación tentativa y sus costos pendientes.»

### 10. Cronograma relativo y rubros de presupuesto

**Qué comunica:** un plan de trabajo expresado en semanas relativas y las categorías que deben considerarse para calcular costos.

**Cómo explicarla:**

> El Gantt ordena tareas propuestas, pero las semanas no son fechas ejecutadas ni un registro de avance histórico. El gráfico contempla trabajo futuro para completar el proyecto. Este informe, en cambio, se detiene en la sección 6.3.2. Para el presupuesto habría que confirmar costos de equipo, IA/BYOA y servicios antes de asignar un total.

**Si pregunta «¿por qué el cronograma menciona capítulos I–VII si el informe llega a 6.3?» :**

> El corte actual del informe termina en 6.3.2. El cronograma es una propuesta más amplia para el trabajo pendiente del proyecto; todavía debe validarse con fechas y responsables.

#### Preguntas posibles del profesor

- **¿Las seis semanas del Gantt son fechas comprometidas?**  
  No. Son semanas relativas de una propuesta; no tienen fechas calendario confirmadas.
- **¿Cómo se calculó el presupuesto?**  
  No hay un total calculado. Primero se deben confirmar tarifas, consumos y supuestos para equipo, IA/BYOA y servicios.

**Transición:** «Después de planificar el trabajo, mostramos un diagnóstico preliminar de la situación del proyecto.»

### 11. FODA: capacidades internas y condiciones externas

**Qué comunica:** fortalezas y debilidades internas, y oportunidades y amenazas externas.

**Cómo explicarla:**

> Como fortalezas anotamos que ya existe una plataforma con recorrido, biblioteca, revisión y conexión local BYOA/MCP. Como debilidades, que sigue siendo un prototipo local y faltan pruebas externas y evaluación con usuarios. Las oportunidades y amenazas describen condiciones que el equipo considera relevantes, pero requieren validación contextual.

**Si pregunta «¿esto salió de encuestas?» :**

> No. Es un análisis cualitativo preliminar del equipo, no un resultado de encuesta ni un diagnóstico institucional validado.

#### Preguntas posibles del profesor

- **¿Cómo distingue fortalezas y debilidades de oportunidades y amenazas?**  
  Fortalezas y debilidades describen factores internos del proyecto; oportunidades y amenazas, condiciones externas que podrían influir.
- **¿Cuál de esos factores está comprobado con datos?**  
  La matriz es cualitativa y preliminar. No proviene de una encuesta ni de una validación institucional.

**Transición:** «El FODA presenta el contexto; el Ishikawa desglosa posibles causas del problema.»

### 12. Ishikawa: causas posibles que deben contrastarse

**Qué comunica:** una organización visual de causas hipotéticas vinculadas con método, herramientas, comunicación y capacitación.

**Cómo explicarla:**

> El diagrama nos ayuda a ordenar posibles causas de demoras y observaciones repetidas. Por ejemplo, propone revisar si el orden metodológico, la dispersión de archivos o la falta de un historial común podrían contribuir al problema. Son hipótesis del equipo: el diagrama no demuestra que ocurran ni cuánto influyen.

**Aclaración metodológica:** la imagen conserva una nota sobre contrastar causas con encuestas y entrevistas. Esa frase no debe presentarse como una decisión tomada, porque las técnicas e instrumentos siguen pendientes. Antes de exponer, conviene reemplazarla por una nota neutral. Si el profesor la señala, responde:

> Esa frase quedó en la versión preliminar del gráfico. No hemos aprobado todavía encuestas ni entrevistas; definiremos con el docente cómo contrastar estas causas.

#### Preguntas posibles del profesor

- **¿El diagrama demuestra que esas son las causas reales?**  
  No. Organiza causas posibles para discutirlas; no prueba que ocurran ni mide cuánto influyen.
- **¿Ya decidieron usar encuestas y entrevistas?**  
  No. La frase que aparece en la imagen es una nota preliminar y no una decisión metodológica. Las técnicas e instrumentos siguen pendientes de acuerdo.

**Transición:** «Además de entender el problema, identificamos riesgos que podrían afectar el prototipo.»

### 13. Riesgos del prototipo y controles preliminares

**Qué comunica:** posibles riesgos técnicos y académicos, con respuestas preventivas.

**Cómo explicarla:**

> La matriz considera riesgos como una propuesta de IA con referencias incorrectas, acceso indebido, fallos de servicios externos, errores al extraer PDFs, indisponibilidad del agente y baja adopción del flujo. Las respuestas propuestas son revisar fuente y localizador, aplicar permisos, conservar el original, informar fallos y evaluar la experiencia. Las valoraciones de probabilidad e impacto son preliminares, no estadísticas.

**Si pregunta «¿cómo calcularon los niveles de probabilidad?» :**

> Son estimaciones cualitativas del equipo para iniciar el análisis. Falta acordar una escala, responsables y riesgo residual antes de tratarlas como una matriz aprobada.

#### Preguntas posibles del profesor

- **¿La matriz de riesgos se calculó con una escala validada?**  
  No todavía. Las categorías de probabilidad e impacto son valoraciones cualitativas preliminares; faltan escala acordada, responsables y riesgo residual.
- **¿Cuál riesgo requiere más atención?**  
  El acceso indebido tiene impacto crítico en la matriz, aunque su probabilidad aparece como baja. La priorización global debe revisarse con una escala y responsables acordados.

**Transición:** «Con ese contexto, cerramos el corte con las funciones que el sistema debe ofrecer.»

### 14. Requerimientos funcionales — sección 6.3.1

**Qué comunica:** las acciones principales requeridas: acceso y recorrido; fuentes y documentos; manuscrito y revisión; asistencia y salidas.

**Cómo explicarla:**

> Estos requerimientos describen acciones que el usuario necesita realizar: entrar al proyecto y seguir tareas, consultar documentos, localizar pasajes, editar el manuscrito, enviar versiones, recibir comentarios y trabajar con propuestas de IA o exportaciones. La diapositiva los agrupa para exponer; el detalle RF-01–RF-11 está en el informe.

**Si pregunta «¿todos están probados en el flujo completo?» :**

> La tabla define el comportamiento esperado. El estado de validación varía por función; las integraciones externas y la evaluación con usuarios siguen pendientes.

#### Preguntas posibles del profesor

- **¿Los requerimientos funcionales ya están todos probados de extremo a extremo?**  
  No afirmamos eso. La diapositiva resume el comportamiento esperado; la validación varía por función y las pruebas con usuarios siguen pendientes.
- **¿Qué diferencia hay entre un requerimiento y una función ya terminada?**  
  El requerimiento declara lo que el producto debe permitir. Para llamarlo terminado hay que comprobar su implementación y los criterios de aceptación correspondientes.

**Transición:** «Las funciones dicen qué debe hacer el sistema; los requerimientos no funcionales describen las cualidades que deben comprobarse.»

### 15. Requerimientos no funcionales — sección 6.3.2

**Qué comunica:** seguridad, trazabilidad, recuperación, uso y operación como atributos que el producto debe cumplir.

**Cómo explicarla:**

> Además de permitir acciones, el sistema debe proteger los proyectos, conservar versiones y procedencia, manejar errores y recuperarse, y ser utilizable e interoperable. Que estos atributos aparezcan como requisitos no significa que todos ya hayan sido medidos. En este corte cerramos en 6.3.2; no estamos presentando instrumentos ni resultados de evaluación con usuarios.

#### Preguntas posibles del profesor

- **¿“Restauración probada” significa que ya se comprobó una recuperación completa?**  
  No. En la diapositiva se presenta como un atributo que se debe verificar; no es evidencia de una restauración integral ya demostrada.
- **¿Cómo medirán seguridad, rendimiento y accesibilidad?**  
  Hay que definir criterios, entorno y procedimientos para cada atributo. Este corte no presenta resultados de esas mediciones.
- **¿Qué sigue después de 6.3.2?**  
  El trabajo debe continuar según la estructura y las decisiones del docente. Esta exposición se limita al corte anunciado y no presenta técnicas o instrumentos como si ya estuvieran definidos.

**Cierre sugerido:**

> En resumen, TesisMCP busca reunir el recorrido metodológico, las fuentes y la revisión del asesor en un mismo espacio, manteniendo las decisiones del tesista y la trazabilidad. El prototipo ofrece una base para continuar, pero todavía debemos confirmar decisiones metodológicas, validar integraciones externas y evaluar su uso antes de afirmar beneficios.

## Preguntas generales que pueden surgir en varias diapositivas

### ¿Cuál es la novedad si ya existen Word, Google Docs y Zotero?

> No proponemos reemplazar cada herramienta especializada. TesisMCP integra el contexto del proyecto: pasos configurables, documentos y pasajes, versiones del manuscrito, revisión del asesor y conexiones opcionales con otras herramientas.

### ¿El sistema redacta automáticamente la tesis?

> No es la afirmación de este avance. La IA puede asistir con propuestas, pero el tesista conserva la decisión. La plantilla inicial activa P01–P25; los pasos posteriores siguen en el catálogo y su activación depende de la metodología acordada.

### ¿La conexión con Scopus o Web of Science ya es automática?

> No. En este flujo se busca en las plataformas oficiales y se importan manualmente los resultados. No presentamos una conexión institucional automática.

### ¿Qué falta demostrar?

> Falta completar pruebas en vivo de varias integraciones externas, confirmar algunas decisiones metodológicas y evaluar el recorrido con tesistas y asesores. Por eso no afirmamos aún ahorro de tiempo ni mejora de calidad.

### ¿Por qué el informe está en IEEE?

> IEEE es el estilo elegido para esta versión del informe. La pauta del curso que revisamos menciona APA 6 en una parte; conviene confirmar con el docente cuál formato debe regir la entrega.

## Consejos prácticos para presentarla

- No leas literalmente cada párrafo de la pantalla. Explica primero la idea central y señala uno o dos elementos.
- Usa «proponemos», «el prototipo contempla» y «queda pendiente» según el estado real.
- No digas «ya validamos», «ahorra tiempo» o «detecta cualquier cita incorrecta» sin resultados que lo demuestren.
- Si el profesor sugiere cambiar el orden de los pasos, puedes explicar que el catálogo es configurable, pero la secuencia final requiere aprobación metodológica.
- Si una respuesta no está definida, di qué falta confirmar y quién debe tomar esa decisión.
- Mantén la exposición dentro del alcance anunciado: hasta 6.3.2.

## Material relacionado

- [Presentación PowerPoint](salidas/TesisMCP_Avance3_hasta_6_3.pptx)
- [Guion resumido de las diapositivas](guion_diapositivas_hasta_6_3.md)
- [Informe de trabajo hasta 6.3](informe_avance3_tesismcp_IEEE.md)
- [Pendientes del informe](pendientes_informe_avance3.md)
- [Estructura del proyecto del curso](referencias/estructura_proyecto_final_CI1.pdf)
