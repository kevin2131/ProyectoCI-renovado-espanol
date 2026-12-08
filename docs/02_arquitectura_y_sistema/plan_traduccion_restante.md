# Trabajo restante de la copia en español

**Proyecto:** `ProyectoCI-renovado-espanol` (copia independiente de `ProyectoCI`).
**Fecha de corte:** 2026-11-03.
**Estado al 2026-11-04:** traducción del código propio **en curso**. La copia con la migración `0049` pasó después una puerta integral de 8/8 controles y 234 pruebas, más compilación y chequeo TypeScript del frontend activo; eso sustituye la antigua afirmación general de funcionamiento «sin verificar». Las pruebas aisladas de Docker/Podman solo cubrieron base, migraciones y web. Un intento posterior de la puerta con el Python del anfitrión falló por dependencias ausentes, no por un fallo funcional demostrado. Los inventarios detallados anteriores siguen siendo líneas base, no listas exactas de pendientes actuales. Este documento coordina el idioma y no sustituye el backlog funcional del producto.

## Dónde está el detalle comprobado

- [Inventario exclusivo del frontend](./inventario_traduccion_frontend.md): tipos, props, variables, dos rutas de editor, CSS y comentarios, con archivos y líneas.
- [Inventario exclusivo del backend](./inventario_traduccion_backend.md): funciones, locales, materializadores, modelos/contratos protegidos, API, MCP, adaptadores y scripts de soporte.
- [Inventario general](./inventario_traduccion_pendiente.md): visión cruzada y nombres de pruebas.
- [Convenciones de la copia española](./copia_espanol_y_convenciones.md): alcance y límites de compatibilidad.

Estos inventarios reflejan el checkout observado al crearlos. Antes de editar, comprobar que cada símbolo y línea siga existiendo. Actualizar la entrada correspondiente al resolverla; no abrir una nueva lista paralela.

## Regla de alcance

Traducir **nombres creados por este proyecto** cuando sea posible actualizar sus referencias sin modificar el contrato externo. Mantener palabras reservadas y nombres exigidos por Python, TypeScript, Django, React, CSS, bibliotecas, CLI o protocolos. Conservar claves JSON/HTTP, valores enumerados publicados, nombres de herramientas MCP, campos y modelos persistidos y firmas de adaptadores documentadas, salvo una migración explícita que no forma parte de este trabajo.

Un mismo texto puede ser seguro como variable local y estar protegido como campo. Por ejemplo, `source` en una asignación interna se puede renombrar tras revisar su ámbito; `source=` en un modelo Django y `source_id` en una respuesta no se sustituyen por estética.

## Secuencia concreta de trabajo

| Orden | Estado | Trabajo | Evidencia para cerrarlo |
|---:|---|---|---|
| 1 | MAYORMENTE RESUELTO; REAUDITAR | **Frontend: tipos, contextos y props propios.** Se tradujeron las familias principales del editor y props de pantallas; cotejar el inventario histórico con las declaraciones actuales. |
| 2 | MAYORMENTE RESUELTO; REAUDITAR | **Frontend: miembros internos y props.** Se coordinaron nombres de Zotero, asesoría, recorrido y editor; revisar solo candidatos que sigan existiendo en el checkout. |
| 3 | PARCIAL; REAUDITAR | **Frontend: variables, parámetros y dos rutas de editor.** Revisar candidatos por símbolo en las dos rutas activas, manteniendo intactas las claves de datos del backend. | Se revisaron ambas rutas del código y sus dependencias; no se declaró muerto un editor solo por su nombre. |
| 4 | PARCIAL | **Frontend: CSS, comentarios y nombres de rutas.** Las clases dinámicas de estados se traducen mediante mapas explícitos; revisar comentarios y nombres de módulos sin alterar claves API ni convenciones de herramientas. |
| 5 | PARCIAL; REAUDITAR | **Backend: variables locales.** Trabajar archivo por archivo en `servicios/`, `integraciones/`, `api/`, `core/`, `mcp_server/` y scripts de soporte. Empezar por los archivos con más nombres mixtos como `fuentes.py`, `exportaciones.py`, `datos_investigacion.py` y `documentos_capitulo.py`. | Cada candidato local del inventario backend traducido o marcado con motivo; no se alteraron campos ORM, palabras clave ni respuestas serializadas. |
| 6 | MAYORMENTE RESUELTO; REAUDITAR | **Backend: funciones y materializadores.** Se tradujeron campos del contexto, helpers y métodos internos LLM/BYOA con sus referencias. Quedan comentarios, argumentos locales y revisión de nombres aún mezclados. |
| 7 | PARCIAL; ESQUEMAS PROTEGIDOS | **Backend: clases, alias y constantes propias.** Se tradujeron errores, registros, adaptadores y tipos LLM. Se conservan esquemas Pydantic y la clase de autenticación por su posible efecto en esquemas del agente/OpenAPI. |
| 8 | PARCIAL; REAUDITAR | **Código auxiliar y pruebas.** Traducir comentarios/docstrings internos y nombres descriptivos de funciones de prueba cuando proceda, conservando `test_`. Mantener migraciones históricas sin cambios cosméticos. | Inventario general de pruebas revisado; documentación de la copia coherente con los nombres finales. |
| 9 | PENDIENTE | **Auditoría final de idioma.** Reextraer declaraciones TypeScript, propiedades de tipos, selectores CSS, declaraciones Python y funciones mixtas. Revisar abreviaturas y cadenas que los detectores léxicos no cubren. | Ningún candidato propio queda sin clasificación. Las excepciones se justifican por contrato o término técnico, no por cansancio ni por un conteo de palabras. |
| 10 | APLAZADO POR INDICACIÓN DEL USUARIO | **Verificación funcional posterior.** Cuando termine la traducción, comprobar TypeScript/build, Django, migraciones, pruebas e integración; aplicar la puerta exigida por `AGENTS.md`. | Resultados reales y códigos de salida registrados. Hasta entonces no afirmar que arranca ni que el hito está completo. |

## Riesgos que obligan a revisar referencias

1. **Renombrado de miembros internos:** `EditorCtx.loaded` y `Loaded.state` son propios, pero `DocumentoCapitulo.content_tree` y otros campos de `src/api/tipos.ts` representan respuestas del backend. La similitud del nombre no determina el contrato.
2. **Python:** cambiar `project` como variable local no implica cambiar `project=` en consultas ORM. En funciones llamadas con argumentos por nombre, la firma también puede ser un contrato interno o público.
3. **Materializadores:** los nombres de función pueden registrarse mediante decoradores y también importarse desde otros módulos. Conservar los identificadores de paso P01–P32.
4. **MCP y BYOA:** los nombres visibles de herramientas, parámetros, métodos del protocolo de adaptador y códigos de error pueden ser consumidos por clientes externos. Revisar antes de tocar.
5. **CSS:** hay selectores y variables propios con nombres ingleses; cambiar solo el selector o solo `className` rompe el estilo. Las clases dinámicas necesitan seguimiento adicional.
6. **Estado actual del repositorio:** la copia ya contiene numerosos cambios sin confirmar de traducciones anteriores. Conservarlos y revisar el diff de cada bloque; no reiniciar la copia ni sustituir archivos por versiones del proyecto madre.

## Cómo registrar cada decisión

Actualizar la fila del inventario especializado y anotar:

| Campo | Qué registrar |
|---|---|
| Archivo y símbolo original | Ruta y nombre que se inspeccionó físicamente. |
| Estado | `PENDIENTE`, `TRADUCIDO` o `CONSERVADO_POR_CONTRATO`. |
| Nombre nuevo o razón | Traducción aplicada, o contrato técnico concreto que exige conservarlo. |
| Referencias | Archivos consumidores, campos/keys protegidos y cualquier uso por cadena o `kwargs`. |
| Verificación | Solo la inspección estática durante esta fase; las pruebas quedan para el paso 10. |

## Criterio para decir que acabó la traducción

La traducción queda **candidata a cierre** solo cuando los pasos 1–9 estén resueltos y los inventarios especializados no tengan entradas sin decisión. Después se ejecuta el paso 10. Si falla una prueba o aparecen nombres propios omitidos, se corrige y se actualiza el inventario. No calcular un porcentaje global a partir de palabras inglesas: mezcla contratos protegidos con trabajo pendiente.


## Revisión adicional del checkout — 2026-11-04

La ruta activa del frontend pasó de `src/features/` a `src/funcionalidades/`, y de `src/app/` a `src/aplicacion/`. Sus subdirectorios internos de acceso, proyectos, recorrido, asesoría, apoyos, IA, artefactos y biblioteca quedaron en español. En Python, los paquetes propios `thesis.services`, `thesis.integrations`, `thesis.agent_runtimes` y `step_materializers` se renombraron con sus importaciones y rutas documentadas. No se cambiaron las URLs HTTP `/api/v1/integrations/...`.

También se tradujeron por símbolo las propiedades internas `state` y `document` de los capítulos cargados en ambas rutas del editor; las claves de los objetos HTTP conservan esos nombres. Se corrigieron referencias a valores de estado y pestañas que habían quedado desalineadas tras traducciones anteriores. Se tradujeron el hook local de Zotero, etiquetas de conjuntos de datos e instantáneas y variables del extractor PDF. En la capa de auditoría documental se corrigió una variable inexistente (`full_text`) y se renombraron identificadores de la clase de extracción.

**Comprobaciones parciales realizadas:** TypeScript `tsc --noEmit` y `manage.py check` devolvieron código 0 tras estos cambios. La auditoría documental ejecutada sin escalación leyó los PDFs, pero no pudo escribir su JSON en esta carpeta por permisos del sandbox; la puerta integral debe ejecutarse al cierre con acceso de escritura. Estas comprobaciones no sustituyen la puerta ni la prueba de PostgreSQL.

**Pendiente comprobado:** el inventario antiguo de 977 asignaciones Python es una base de candidatos, no un saldo exacto. Persisten variables privadas inglesas en servicios, integraciones, API y scripts; necesitan renombrado por alcance y verificación de llamadas por palabra clave. El AST de pruebas encontró 212 funciones `test_`; 204 contienen vocabulario inglés o mixto. No se aplicó una traducción mecánica palabra por palabra porque destruye la legibilidad semántica de los nombres. Quedan además referencias históricas y comentarios por revisar. Modelos/campos Django, migraciones, claves JSON, URLs HTTP, nombres MCP publicados y nombres impuestos por frameworks siguen conservados por contrato.

## Auditoría estática del 2026-11-04

Esta revisión no ejecutó pruebas ni el servidor. Los conteos léxicos son señales para clasificar, no cantidades exactas de nombres que necesariamente deban traducirse.

### Backend

- El analizador léxico detectó **977 asignaciones locales candidatas** (424 identificadores distintos) distribuidas en 88 archivos Python. Incluye nombres genéricos y homónimos de contratos —por ejemplo `source_id`, `content_md`, `status` o `chapter_no`—; no se deben tratar como 977 pendientes confirmados. La siguiente pasada debe resolverlos por alcance de función, empezando por nombres internos inequívocos y dejando intactas las claves ORM/JSON/HTTP.
- Permanecen métodos de interfaces propias que se pueden traducir en bloque: `generate_structured`, `build_command`, `build_input`, `parse_event`, `finalize_result` y `prepare_output_schema`. Cambiarlos exige actualizar Protocol/ABC, adaptadores, fábrica, pruebas y llamadas. `handle` de comandos Django y `redirect_request` heredado de urllib sí son nombres impuestos por sus frameworks.
- Quedan por clasificar clases propias como `AgentConnectionBearer`, adaptadores y tipos LLM (`LLMMessage`, `LLMResult`, errores), tipos de runtime (`RuntimeEvent`, `AgentRuntimeAdapter`) y modelos Pydantic (`P01Output`–`P32Output`, `BatchSynthesisOutput`). No son palabras reservadas: pueden localizarse coordinadamente, pero cambiar un modelo puede alterar el título generado del JSON Schema o el OpenAPI.
- `ContextoEjecucionPaso` ya fue traducido, pero sus campos y constructores todavía usan `project`, `profile`, `step_code` y `validated`; son internos y quedan pendientes de revisión conjunta.

### Frontend

- La búsqueda de vocabulario señaló **159 declaraciones candidatas**. Incluye falsos positivos en español (`PanelAsesor`, `Version...`), nombres DOM/React y campos de API; requiere clasificación manual, no reemplazo global. Candidatos internos claros observados: `preferredBatchId`, `reviewId`, `stepCode`, `segmentIndex`, `utf16Offset`, el parámetro `provider` de componentes y el export `ZoteroPanel`.
- En `src/aplicacion/editor/tipos.ts` y `src/funcionalidades/editor/PantallaEditorCapitulos.tsx`, el envoltorio propio del capítulo todavía usa `state`/`document`; se deben separar de las claves del objeto que llega del backend y valorar nombres internos como `estadoCapitulo`/`documentoCapitulo` sin tocar el contrato recibido.
- Hay clases CSS que reflejan directamente estados de trabajos (`queued`, `running`, `succeeded`, `failed`, `cancelled`) y aceptación (`pending_acceptance`, `accepted`, `rejected`). El backend debe conservar esos valores; si se traducen clases CSS, crear un mapa explícito estado→clase en el frontend.
- El CSS activo contiene 485 nombres de clase; la revisión léxica clasificó 3 sufijos como ingleses (`failed`, `accepted`, `pending_acceptance`), aunque los 3 pertenecen al grupo anterior de clases dinámicas derivadas de estados. Detectó 21 variables CSS y ninguna con tokens ingleses según ese vocabulario.
- Una búsqueda acotada de comentarios encontró y tradujo comentarios ingleses confirmados en `anclajeBloque.ts`, `index.css` y `generar_diagramas_informe.py`. La búsqueda de cadenas visibles no encontró frases inglesas comunes, pero no constituye revisión exhaustiva de toda la interfaz.

### Rutas y nombres de archivos

- Ya existe `scripts/verificar_proyecto.py`; no queda el nombre `verify_project.py` en ese punto.
- Permanecen carpetas internas con nombres ingleses, entre ellas `services`, `integrations`, `agent_runtimes`, `features`, `workflow`, `advisor`, `support`, `editor`, `library`, `projects`, `auth` y `ai`. No son todas sintaxis reservada; localizarlas es posible, pero requiere actualizar imports, configuración y documentación en conjunto.
- Mantener convenciones/framework donde aplican: `manage.py`, `settings.py`, `urls.py`, `wsgi.py`, `admin.py`, `apps.py`, `models` para descubrimiento Django, `management/commands`, el prefijo `test_` de pytest, `index.css`, `main.tsx`, `vite.config.ts` y `__init__.py`. Los sufijos ingleses de archivos de pruebas siguen siendo candidatos si se actualizan referencias del verificador.

### Límites y próximo orden

1. Cerrar primero los nombres internos obvios en frontend, el contexto `ContextoEjecucionPaso` y los métodos internos LLM/BYOA; actualizar referencias y documentos asociados.
2. Clasificar el resto de los candidatos Python por función, sin traducir claves de datos, campos ORM o parámetros de URL.
3. Decidir si los paquetes/rutas internos se localizan en esta copia; no confundirlos con nombres obligatorios de Django/pytest.
4. Reauditar comentarios, textos de interfaz, clases CSS derivadas de estados y nombres de archivos.
5. Solo cuando no queden candidatos propios sin decisión, ejecutar la verificación funcional solicitada. Hasta entonces, estado: **traducción incompleta; pruebas aplazadas**.


## Avance registrado — 2026-11-04

Se implementó una pasada coordinada sobre nombres internos de adaptadores LLM/BYOA, campos del contexto de materialización, helpers de los materializadores, nombres locales del frontend y etiquetas visibles de estados de IA. También se restauraron las cuatro transcripciones de antecedentes que habían recibido cambios accidentales: el texto extraído de una fuente se conserva literalmente y no se traduce.

La verificación integral se ejecutará después de terminar esta pasada de traducción, de acuerdo con la secuencia acordada. La revisión estática final debe confirmar declaraciones y usos, enlaces, artefactos fuera de alcance y nombres protegidos antes de declarar el cierre. No se publicará ni subirá la rama a un remoto.


## Verificación ejecutada después de la traducción — 2026-11-04

Se ejecutó la puerta del proyecto con el entorno virtual existente del proyecto madre porque la carpeta .venv de esta copia está vacía. La clave de Django utilizada fue temporal y solo se pasó en el entorno del comando; no se escribió en archivos.

- Puerta: scripts/verificar_proyecto.py — 44.09 s — código 1 — 6/8 comprobaciones aprobadas.
- Grounded: 9/9 documentos verificados.
- Django check y makemigrations --check --dry-run: aprobados.
- Higiene del repositorio, consistencia doc-código y auditoría adversaria: aprobadas.
- PostgreSQL: migrate --check no pudo conectar a 127.0.0.1:5433 (OperationalError: connection is bad). No se aplicaron ni inspeccionaron cambios destructivos.
- Suite completa: 74 pruebas pasaron y 157 terminaron en error al requerir la base PostgreSQL inaccesible; no quedaron fallos de aserción en los casos que pudieron ejecutarse.
- La primera ejecución con /usr/bin/python3 falló por no tener dependencias; no es el resultado usado para evaluar el código.

El resultado de la puerta es RECHAZADO_CON_HALLAZGOS por indisponibilidad de PostgreSQL. Por esa razón no se declara validación integral completa. Los cambios lingüísticos de esta pasada quedan guardados en la rama local de traducción, sin publicar.

## Puerta de la revisión adicional — 2026-11-04

Después de traducir las rutas de los paquetes y las propiedades del editor se ejecutó `python3 scripts/verificar_proyecto.py` con el intérprete virtual existente del proyecto original. Resultado: **código 1, 6/8 comprobaciones aprobadas, 45.96 s**. Pasaron la auditoría de los 9 PDF, `manage.py check`, `makemigrations --check --dry-run`, higiene, enlaces y consistencia doc-código, y auditoría adversaria. Fallaron `migrate --check` y la suite que requiere PostgreSQL porque la base configurada no está disponible. La recolección independiente de pytest halló 231 pruebas sin errores de importación. No se declara la traducción ni la verificación integral terminadas.

## Corrección posterior de referencias sueltas — 2026-11-04

Una revisión de símbolos Python con `symtable` sobre `backend/`, `core/`, `mcp_server/` y `scripts/` detectó identificadores internos usados sin definición tras renombrados anteriores. Se corrigieron en fuentes, tablas, figuras, lotes, trabajos documentales, decisiones de duplicados, exportación, adaptador OpenCode, conector BYOA, recuperación local, script de informe y una prueba de generación IA. Una nueva pasada del mismo detector no informó símbolos globales sin resolver; esto es una comprobación estática de nombres y no prueba la ejecución de todos los caminos. Se restauró además el método `Document.add_table` de python-docx que una traducción anterior había alterado.

## Verificación con PostgreSQL temporal — 2026-11-04

Se inició el contenedor local existente `tesismcp-local-pg-espanol` para distinguir los errores de conexión de fallos de código. La puerta completa terminó con **código 1, 7/8 comprobaciones aprobadas, 394.99 s**: migraciones activas al día y dos fallos de pytest. Ambos eran llamadas por nombre a funciones cuyos parámetros ya se habían traducido, en los materializadores de consistencia e instrumentos. Se actualizaron todas las llamadas de esas dos funciones sin cambiar los campos del ORM. La ejecución dirigida `pytest --reuse-db -q backend/thesis/tests/extended_steps` devolvió **código 0, 3 pruebas aprobadas** después de la corrección. No se volvió a ejecutar la suite completa de seis minutos; por ello el estado final de la puerta integral sigue **sin certificar**. El contenedor PostgreSQL se dejó detenido, como estaba antes de la prueba.
