# Guía de corrección del informe de un compañero: entrega hasta 6.3

**Documento revisado:** `Informe 3.docx`, recibido en Descargas el 29 de octubre de 2026. Esta guía sirve para editar ese archivo; no constituye el informe final ni certifica sus referencias o el estado del software.

## Decisión de alcance antes de editar

El equipo indicó que **esta entrega termina en 6.3.2, requerimientos no funcionales**. La pauta general del curso contempla para el avance 3 llegar más lejos, hasta la fase 06, pero aquí rige el corte expresamente señalado por el equipo. La [estructura recibida](referencias/estructura_proyecto_final_CI1.pdf) sitúa el capítulo V, técnicas e instrumentos, antes del capítulo VI. Por ello, «hasta 6.3» no elimina automáticamente el encabezado V. Sí obliga a no desarrollar 6.4–6.7. El contenido del capítulo V necesita decisión metodológica: el borrador del compañero propone encuestas, entrevistas, preguntas y pruebas de tareas que no constan como acordadas. Hasta que se confirme, dejar 5.1 y 5.2 como apartados pendientes, sin afirmar que los instrumentos existen o se aplicaron. Si el docente permite omitir provisionalmente el capítulo V, hacerlo de forma explícita y actualizar el índice.

## Qué conservar y mejorar

- **Problema y propuesta general:** son una base útil. Conservar la idea de continuidad metodológica, fuentes trazables, versiones y revisión del asesor. Redactar las dificultades del proceso actual como hipótesis o diagnóstico del equipo mientras no haya datos de usuarios.
- **Antecedentes:** conservar candidatos y comparación temática, pero cotejar cada ficha con PDF físico/DOI y la [matriz de antecedentes](../../04_modulo_investigacion_y_busqueda/analisis_profundo_antecedentes.md). Atribuir resultados con página física; no trasladar resultados ajenos a TesisMCP.
- **Explicación de MCP, backend y revisión:** es útil como base. Actualizarla con [estado del producto](../../07_desarrollo_prototipo/estado_version_producto.md), [guía del agente](../../../GUIA_AGENTE.md) y código actual. Separar implementado, demostrado en navegador, probado automáticamente y objetivo futuro.
- **IEEE bibliográfico:** mantener citas numéricas y referencias consistentes si el equipo decidió IEEE. Confirmar con el docente la diferencia entre estilo de citas IEEE y maquetación de artículo a dos columnas: la estructura suministrada es la de un informe por capítulos.

## Correcciones obligatorias, en orden

| Prioridad | Lugar del borrador | Cambio concreto | Criterio de cierre |
|---|---|---|---|
| 1 | Portada y apéndice A | Sustituir nombres y docente ficticios por datos confirmados; si faltan, dejar marcadores visibles solo en el borrador interno. Revisar ciclo, curso, sede y fecha. | Ningún dato ficticio se presenta como real. |
| 2 | Índice y capítulo VII en adelante | Reordenar según la estructura recibida: I problema; II antecedentes y bases teóricas; III objetivos y justificación; IV planificación; V técnicas e instrumentos según decisión docente; VI metodología hasta 6.3.2; referencias. Retirar del cuerpo 6.4–6.7 y conclusiones/recomendaciones posteriores al corte o guardarlas para otra entrega. | Último apartado de desarrollo: 6.3.2. |
| 3 | Capítulo VI del borrador | Su «VI. Técnicas e instrumentos» corresponde al capítulo V de la estructura. Su «VII. Metodología» corresponde al capítulo VI. Renumerar todas las menciones cruzadas, figuras y tablas. | Ninguna remisión dice «instrumentos de la sección VI» por error de numeración. |
| 4 | Capítulo V | Quitar la elección no confirmada de encuestas a estudiantes de ciclos 7–10, entrevistas a asesores, cinco preguntas y prueba de tareas. Dejar la decisión pendiente o sustituir solo después de acuerdo metodológico. | No se afirman población, muestra, técnica o aplicación inexistentes. |
| 5 | Resumen, estado actual, alcance, tablas de inventario y conclusiones | Sustituir el corte histórico de 58 modelos/44 migraciones y «no existe web integral» por formulaciones cotejadas con código y documentación recientes. Las cifras solo entran con evidencia fechada; no copiar una puerta histórica como estado actual. | Cada capacidad lleva estado y fecha verificables; ninguna demo sintética se presenta como validación de usuarios. |
| 6 | Proceso manual y presupuesto | Retirar los tiempos de 720, 1440, 480, 360, 60, 7200 y 80 minutos y el total de 64 horas mientras no se midan. Revisar S/ 60 y demás importes con cotizaciones o supuestos fechados. | Las magnitudes tienen fuente o aparecen claramente como estimaciones de planificación justificadas. |
| 7 | Objetivos y requisitos | Alinear problema general, objetivos, alcance del prototipo y RF/RNF. Las tareas P01–P32 pueden existir en el catálogo/backend, pero la demostración académica acordada se detiene antes de elaborar o aplicar instrumentos. Evitar «capítulos 1–7 completados» como resultado de investigación. | La misma delimitación aparece en resumen, objetivos y 6.3. |
| 8 | Referencias y citas | Revisar portada, autores, año, título, URL/DOI y pasajes de los antecedentes. El enlace a la página principal de El Peruano no localiza por sí solo la resolución citada. Cada [n] del texto debe tener referencia y cada referencia debe estar usada. | Bibliografía IEEE verificable, sin datos completados por inferencia. |
| 9 | Documento Word | Ajustar portada, índice, títulos, numeración, leyendas y legibilidad de tablas/figuras al formato de informe solicitado. Verificar si el docente acepta cuerpo IEEE a dos columnas. | PDF exportado sin cortes, solapamientos ni texto ilegible. |

## Propuesta de contenido basada en el estado actual del proyecto

Este apartado ofrece texto de trabajo para que el compañero lo incorpore al informe **después de adaptarlo a la voz del equipo**. Se basa en el [estado del producto](../../07_desarrollo_prototipo/estado_version_producto.md), la [guía del agente](../../../GUIA_AGENTE.md) y las rutas y pantallas presentes en el checkout del 29/10/2026. El software ya tiene interfaz web, API y editor; siguen sin acreditarse en este material una evaluación con usuarios, ejecución real autenticada de todas las CLI y OAuth Zotero real. El alcance del **producto** puede ser amplio, mientras que el **contenido de esta entrega** se detiene en 6.3.2 y el **piloto metodológico inicial** activa P01–P25; P26–P32 quedan disponibles en el catálogo pero inactivos por defecto. No convertir esas tres delimitaciones en una sola.

### Capítulo I: problema y delimitación

**Situación problemática sugerida.** «Elaborar un proyecto de tesis implica mantener coherencia entre tema, problema, objetivos, antecedentes, fuentes y revisiones del asesor. En el proceso que motivó TesisMCP, el equipo identificó que distribuir esos elementos entre documentos, buscadores, chats y canales de comunicación dificulta conservar las decisiones y la procedencia de cada afirmación. Esta identificación procede del análisis de diseño del equipo; aún no establece frecuencia ni magnitud del problema entre estudiantes de la UTP.»

**Problema general sugerido.** «¿Cómo diseñar e implementar una plataforma web que integre el recorrido metodológico configurable, las fuentes trazables, la edición versionada y la revisión académica de proyectos de tesis, con asistencia opcional de IA sujeta a decisión humana?»

**Problemas específicos sugeridos.**

1. ¿Cómo representar tareas, dependencias, versiones y decisiones metodológicas para que el recorrido de cada proyecto pueda ajustarse sin perder trazabilidad?
2. ¿Cómo vincular fuentes y pasajes localizables con afirmaciones y citas del manuscrito, diferenciando metadatos de evidencia textual?
3. ¿Cómo conservar versiones de capítulos y observaciones del asesor sobre el contenido exacto enviado a revisión?
4. ¿Cómo ofrecer asistencia de IA desde la web y clientes compatibles con MCP sin permitir que una propuesta se incorpore automáticamente al manuscrito?

**Delimitación sugerida.** «La plataforma está orientada a tesistas y asesores. El producto incorpora backend Django/PostgreSQL, frontend web, biblioteca documental, recorrido configurable, editor, revisión y conectores opcionales de IA. El piloto inicial termina antes de elaborar y aplicar instrumentos. Los 32 pasos permanecen en el catálogo, pero la plantilla inicial activa P01–P25. Este informe de curso describe el proyecto únicamente hasta el análisis de requerimientos de la sección 6.3.»

### Capítulo III: objetivos y justificación

**Objetivo general sugerido.** «Desarrollar una plataforma web de apoyo a la elaboración y revisión de proyectos de tesis que integre un recorrido metodológico configurable, gestión trazable de fuentes, edición versionada de capítulos y supervisión del asesor, con asistencia opcional de IA bajo control del usuario.»

**Objetivos específicos sugeridos, alineados con las funciones reales.**

1. **Analizar** el flujo de elaboración y revisión del proyecto de tesis y definir participantes, decisiones, documentos y límites del piloto. *Producto del objetivo:* problema delimitado, actores y requerimientos.
2. **Diseñar** un recorrido metodológico versionado con tareas, dependencias, prompts configurables y un núcleo protegido. *Producto:* catálogo/plantilla inicial, reglas de cambio y criterios de aceptación.
3. **Implementar** una biblioteca que reúna documentos, metadatos, pasajes y localizadores y permita explorar antecedentes sin confundir resultados de búsqueda con fuentes leídas. *Producto:* cargas, consultas y trazabilidad de citas.
4. **Implementar** un editor web con versiones de capítulos, envío a revisión, observaciones ancladas y decisiones del asesor. *Producto:* flujo tesista–asesor y exportación de versiones identificables.
5. **Integrar** propuestas de IA mediante conexiones opcionales y una decisión humana de aceptación o rechazo. *Producto:* flujo web/API/MCP/BYOA con procedencia de la propuesta. La ejecución real de cada proveedor conectado debe indicarse como pendiente cuando no exista evidencia.
6. **Verificar técnicamente** los contratos, permisos, versiones y exportaciones implementados, y definir cómo se evaluará su uso con personas en una etapa posterior. *Producto:* resultados de pruebas técnicas identificadas y plan de evaluación, sin anunciar beneficios medidos.

**Nota de ajuste:** si el docente exige objetivos estrictamente hasta análisis/diseño para este avance, estos pueden conservarse como objetivos del *proyecto completo* y en 6.3 indicarse qué entregables se documentan ahora. No afirmar que «desarrollar toda la tesis» sea el objetivo medido. Evitar la meta de reducción de tiempo o tasa de titulación hasta contar con medición y diseño de evaluación.

**Justificación práctica sugerida.** «Concentrar recorrido, fuentes, borradores y observaciones en la web puede reducir la dispersión del trabajo de tesistas y asesores. La plataforma permite localizar la versión revisada y sus comentarios; cualquier ahorro de tiempo o mejora de resultados requiere una evaluación posterior.»

**Justificación técnica sugerida.** «La API y el servidor MCP usan servicios de dominio y permisos compartidos. PostgreSQL conserva relaciones, versiones y eventos; los trabajos documentales y de IA se ejecutan con estados visibles. Esta separación permite ampliar conectores y mantener una interfaz web propia sin trasladar las reglas académicas al cliente de IA.»

**Justificación académica sugerida.** «El proyecto propone un entorno donde antecedentes, citas y pasajes puedan inspeccionarse junto al texto que sustentan. Las validaciones estructurales y la aceptación humana buscan hacer revisable la asistencia de IA; no demuestran por sí mismas corrección metodológica o veracidad científica.»

**Justificación institucional/social sugerida.** «El prototipo nace en el contexto del curso y puede servir como caso de estudio sobre acompañamiento digital de tesis. No debe presentarse como herramienta oficial de UTP ni atribuir beneficios institucionales generalizados antes de una evaluación autorizada.»

### Capítulo VI, sección 6.3: requerimientos vinculados al código actual

Usar una tabla con **ID, enunciado verificable, actor, estado y evidencia**. Para cada estado, contrastar la ruta/pantalla actual y distinguir «implementado en código», «probado automáticamente», «observado en navegador» y «dependiente de integración externa». Ejemplos que el compañero puede adaptar:

| ID | Requerimiento propuesto | Evidencia local que se debe citar | Límite que debe constar |
|---|---|---|---|
| RF-01 | El usuario inicia sesión, consulta su identidad y selecciona un proyecto autorizado. | `TesisMCP/src/funcionalidades/acceso/`, `TesisMCP/src/Aplicacion.tsx`, API de sesión/proyectos. | No atribuir registro público o recuperación de contraseña si no existen. |
| RF-02 | El titular consulta y versiona el recorrido metodológico, incluidas tareas propias, con reglas para el núcleo protegido. | Pantalla `PantallaRecorrido`; servicios y contratos de workflow. | Plantilla inicial P01–P25; catálogo P01–P32. |
| RF-03 | El tesista carga documentos, consulta pasajes con localizador y distingue metadatos de texto extraído. | `PantallaBiblioteca`, rutas de fuentes y trabajos documentales. | Calidad general OCR y todas las fuentes externas no validadas en vivo. |
| RF-04 | El tesista edita un capítulo y conserva versiones sin sobrescritura silenciosa. | `VistaEditor`, rutas de documento/capítulo y `lock_version`. | No llamar al editor equivalente completo de Word sin demostrarlo. |
| RF-05 | El tesista envía un capítulo y el asesor revisa un snapshot, comenta y decide sobre esa versión. | `PantallaAsesor`, rutas de submit/snapshots/comments/decision. | La prueba automatizada no sustituye una prueba con asesores reales. |
| RF-06 | El usuario solicita una propuesta de IA y la acepta o rechaza después de verla. | `PantallaAsistenteIA`, rutas de jobs/propuestas y editor. | La CLI autenticada real de cada runtime sigue por comprobar. |
| RF-07 | El manuscrito muestra citas y evidencia con procedencia y permite proponer reemplazos revisables. | Rutas `citations/ieee`, `citation-evidence`, `replacement-proposals`. | Metadatos válidos no prueban que una fuente respalde la afirmación. |
| RF-08 | El sistema exporta borradores y versiones aprobadas a DOCX con el perfil de estilo seleccionado. | Rutas de exportación y servicios de exportación. | La conformidad completa con una plantilla institucional específica requiere revisión visual. |
| RF-09 | El titular puede invitar apoyos limitados a una tarea y materiales autorizados. | Rutas `support-invitations` y pantalla de asesor/apoyos. | El invitado no se convierte en asesor ni adquiere acceso general. |

**Requerimientos no funcionales sugeridos:** autorización y aislamiento por proyecto; integridad de versiones y snapshots; trazabilidad de fuentes; accesibilidad del editor; recuperación de trabajos largos y respaldos; tiempos de respuesta medidos por operación; interoperabilidad de formatos; protección de credenciales BYOA. Formular cada uno con un criterio comprobable, pero **no fijar umbrales numéricos** como «menos de 2 segundos» sin medición, requisito externo o acuerdo explícito. Para seguridad, distinguir pruebas de permisos de una auditoría de seguridad integral. Para rendimiento, reportar tiempos observados y entorno de medición cuando se haga la prueba.

**Correspondencia mínima:** problema específico 1 → objetivo 2 → RF-02; problema 2 → objetivo 3 → RF-03/RF-07; problema 3 → objetivo 4 → RF-04/RF-05; problema 4 → objetivo 5 → RF-06. El objetivo 1 sustenta diagnóstico/actores y el objetivo 6 la verificación técnica y evaluación futura. Esta matriz ayuda a evitar objetivos que desaparecen en los requerimientos.

## Figuras disponibles para aprovechar ahora

Las siguientes imágenes están en [figuras_renovado](figuras_renovado/README.md). Son **borradores gráficos**, no resultados empíricos. Antes de insertarlas, comprobar texto interno, leyenda, ubicación, relaciones y correspondencia con lo que dice el informe; una imagen generada puede contener una etiqueta o cifra equivocada. Preferir PNG monocromo para Word y conservar DOT/SVG como fuente editable cuando exista.

| Sección del informe | Imagen | Uso y revisión requerida |
|---|---|---|
| 4.1 Lean Canvas | `figuras_renovado/imagegen/12_lean_canvas.png` | Hipótesis de solución, usuarios y propuesta de valor; revisar cada casilla. |
| 4.2 Project Charter | `figuras_renovado/imagegen/13_project_charter.png` | Borrador del acta; confirmar responsables, fechas y recursos. |
| 4.3 Cronograma | `figuras_renovado/imagegen/10_gantt_propuesto.png` | Cronograma propuesto; distinguir semanas relativas de fechas ejecutadas. |
| 6.1.1 FODA | `figuras_renovado/imagegen/07_foda.png` | Análisis preliminar; revisar que los factores internos y externos estén bien clasificados. |
| 6.1.2 Ishikawa | `figuras_renovado/imagegen/08_ishikawa.png` | Causas hipotéticas; no presentarlas como frecuencia observada. |
| 6.1.3 Influencia causa–efecto | `figuras_renovado/metodo_01_influencia_causa_efecto.png` | Relaciones propuestas, sin afirmar efectos medidos. |
| 6.2.2 Matriz de riesgos | `figuras_renovado/imagegen/11_matriz_riesgos.png` | Revisar escalas y controles; las valoraciones son cualitativas. |

**Guardar para después de 6.3:** SIPOC, BPM, tortuga, UML, ER, arquitectura, secuencia BYOA y modelos físicos/lógicos detallados. Esos recursos pertenecen principalmente a 6.4–6.7. Si una figura de arquitectura se usa antes como contexto, debe justificarse explícitamente y evitar que anticipe una fase de diseño que aún no desarrolla el informe. El [inventario de figuras](figuras_renovado/README.md) identifica los archivos y sus límites.

## Secuencia práctica de edición

1. Duplicar el Word del compañero y marcar esta copia como borrador de trabajo; conservar el original para cotejar lo aprovechable.
2. Corregir alcance e índice antes de mover párrafos. Aplicar la numeración de capítulos y subapartados de la estructura recibida.
3. Eliminar datos ficticios y cifras sin fuente. Revisar los antecedentes uno por uno con sus documentos originales.
4. Reescribir el capítulo V conforme a la decisión del equipo/docente; no derivar técnicas o instrumentos de la mera existencia del encabezado.
5. Actualizar los apartados técnicos contra el checkout actual. Para afirmaciones de interfaz, comprobar la pantalla; para resultados de prueba, indicar la evidencia y fecha concretas.
6. Insertar solo las figuras pertinentes, con leyendas y mención en el texto. Comprobar visualmente cada imagen en el Word final.
7. Revisar citas y referencias IEEE, generar índice/listas actualizadas y exportar a PDF para inspección visual.

## Preguntas que requieren respuesta del equipo o docente

- Nombres oficiales, ORCID, docente, ciclo y fecha de entrega.
- Si el capítulo V se deja como pendiente metodológico en este corte o debe completarse ahora con técnicas aprobadas.
- Si «IEEE» se exige solo para citas/referencias o también para la maqueta de dos columnas.
- Cuál es la unidad de análisis y qué evidencia real se ha recogido sobre el proceso actual.
- Qué versión del sistema se demostrará y qué capturas o registros pueden respaldar las afirmaciones técnicas.

**Criterio de entrega:** el texto termina en 6.3.2; distingue plan, implementación y evidencia; no contiene personas o cifras inventadas; y sus figuras y referencias son comprobables.
