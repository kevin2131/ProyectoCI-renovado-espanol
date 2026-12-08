# Continuidad del desarrollo: frontend y backend

> **Actualización del 08/11/2026:** las cuentas por invitación/recuperación y la navegación por pathname ya están incorporadas en la carpeta madre `main`; la puerta pasó 8/8 controles y 260 pruebas sobre una base aislada. Este documento conserva el plan y la evidencia del corte 04/11. Para estado, rutas y límites vigentes, leer el [registro de integración](./registro_integracion_main_2026-11-08.md).

**Corte:** 04/11/2026. **Repositorio:** `ProyectoCI-renovado-espanol`, rama `codex/traduccion-espanol`, base observada `9609df7`. Este documento es un mapa de trabajo para retomar el desarrollo; no certifica que un recorrido completo de usuario funcione hoy.

## 1. Fuente de verdad y alcance

- Leer `AGENTS.md` y `GUIA_AGENTE.md` de esta copia antes de modificarla. Inspeccionar el código físico antes de actuar: algunos apartados de `backend/README.md` y de las guías de octubre describen un estado anterior.
- El **frontend activo** es `TesisMCP/`. `TesisMCP_Frontend/` es una versión histórica: no implementar allí nuevas pantallas por accidente.
- El backend es Django con API y trabajadores separados. La última verificación integral documentada en `estado_version_producto.md` para esta copia registró **59 modelos, 49 migraciones, 234 pruebas y 8/8 controles**, en el entorno configurado. También se hicieron pruebas aisladas de `db` + `web` con Podman y Docker, pero esas pruebas no incluyeron todo el sistema.
- El catálogo P01–P32 está disponible. El **recorrido de demostración acordado termina antes de los instrumentos**; el corte exacto de P26/P27 requiere confirmación metodológica. No hay que eliminar los pasos posteriores ni presentar una tesis completa como producto ya validado.
- Hay tres niveles distintos de evidencia: **código existente**, **pruebas automáticas/compilación** y **recorrido auténtico con navegador, usuarios, trabajadores y servicios**. Un nivel no sustituye al siguiente.

## 2. Capacidades existentes que no deben reconstruirse

| Área | Base observable en esta copia | Límite de la afirmación |
| --- | --- | --- |
| Acceso y proyectos | Sesión Django, selección de proyecto, roles `OWNER`/`ADVISOR`, invitación administrativa, recuperación y rutas React en `TesisMCP/`. | No hay registro público. La recuperación SMTP es síncrona; falta validar envío externo y recorrido real con dos cuentas en el árbol integrado. |
| Recorrido metodológico | Pantalla de recorrido, catálogo editable/versionado y ejecuciones persistidas. | La publicación de un recorrido útil y su orden académico requieren prueba y revisión humana. |
| Biblioteca | Carga de fuentes, trabajos documentales, extractos/pasajes, búsqueda, importación bibliográfica, Zotero y controles de procedencia. | El resultado de extracción, OCR, búsqueda y OAuth en servicios reales no queda certificado por la presencia de pantallas. |
| Editor | Documento canónico por bloques, guardado/versiones, citas, tablas, figuras, comparación de propuestas, envío y snapshots. | La edición no equivale todavía a Word/Google Docs; ver §4. |
| Asesoría y apoyos | Comentarios/decisiones sobre capítulos e invitaciones con alcance restringido. | Probar el recorrido de asesor y de invitado de principio a fin. |
| IA/BYOA | Conexiones para Antigravity CLI, Codex CLI y OpenCode CLI; jobs, leases, propuestas, lotes y decisión humana. | No se ha acreditado una ejecución real autenticada de los tres runtimes. MCP expone herramientas autorizadas; la API controla trabajos y persistencia. |
| Salida | DOCX preliminar con opciones APA/IEEE y procedencia. | La vista del editor y el DOCX necesitan comparación visual; no hay campos Zotero activos ni tesis institucional terminada. |

Archivos guía: `docs/07_desarrollo_prototipo/estado_version_producto.md`, `docs/02_arquitectura_y_sistema/matriz_integracion_frontend_backend.md` y `docs/02_arquitectura_y_sistema/arquitectura_byoa_api_mcp.md`. Contrastar cualquier afirmación histórica con el código de esta copia.

## 3. Primera prioridad: recorrido real reproducible

Antes de agregar más pantallas o endpoints, preparar un entorno local aislado con **base de datos, API, frontend y trabajador documental**. Iniciar sesión como tesista real, crear o abrir proyecto, publicar un recorrido breve, subir un PDF digital, observar el job hasta resultado terminal, consultar un pasaje, crear/guardar contenido del capítulo, enviarlo al asesor, entrar como asesor, comentar/decidir, regresar como tesista y exportar/abrir el DOCX. Para BYOA, añadir luego una ejecución separada con un runtime realmente autenticado.

Registrar por cada paso: usuario/rol, acción, petición y respuesta HTTP, estado persistido, resultado visible, tiempo y error. Usar datos desechables y no mezclar esta prueba con la base personal. Los pantallazos anteriores mostraron errores genéricos de servidor, documentos detenidos en `PENDING_EXTRACTION`/`QUEUED`, búsqueda de pasajes vacía y un editor sin texto; **reproducirlos antes de declararlos errores vigentes o arreglados**. Un proyecto nuevo puede estar vacío legítimamente; el editor debe explicar cómo empezar y permitir guardar el primer párrafo.

**Criterio de cierre:** cada paso anterior tiene evidencia real, los estados de los jobs avanzan o muestran una falla accionable, y se puede volver a abrir lo guardado. Los casos fallidos pasan a incidencias con ruta, estado y causa verificada.

## 4. Pendientes del frontend

### F1. Navegación y estados de error

Revisar todas las vistas del shell activo (`TesisMCP/src/aplicacion/EspacioTrabajo.tsx`) para confirmar barra lateral estable, vuelta a «Mi tesis» y cambio de proyecto, especialmente asesoría, apoyos, recorrido, IA y datos. El usuario observó barras laterales inconsistentes; comprobar en la versión actual. Mostrar errores específicos y opciones de reintento cuando el backend falla, sin ocultar un 500 detrás de «inténtalo más tarde». Verificar estados vacíos, carga, permiso denegado y desconexión.

**Navegación por URL (observación posterior):** `TesisMCP/src/Aplicacion.tsx` cambia vistas con estado React (`vistaLocal` y `pantallaApp`), por lo que la barra de direcciones no identifica «Fuentes» o «Editor»; `TesisMCP/package.json` no declara un router de frontend. Django sí expone rutas `/api/v1/` mediante `backend/config/urls.py`, `backend/config/api.py` y los routers de `backend/thesis/api/`; esas llamadas no son rutas de pantalla. Si el flujo de invitación o recuperación necesita enlaces directos, definir rutas de frontend y comprobar recarga, historial, permisos y fallback del servidor. Ver [evaluación de herramientas para cuentas y enrutamiento](../02_arquitectura_y_sistema/evaluacion_herramientas_backend_cuentas_2026-11-07.md).

### F2. Biblioteca y trabajos documentales

En `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` y paneles de `TesisMCP/src/aplicacion/fuentes/`, mostrar claramente fuente registrada, extracción pendiente/en proceso/completada/fallida, páginas seleccionadas, método, extractos y localizador físico. El usuario debe ver el motivo y la acción disponible cuando un trabajo no avanza. La consulta tipo NotebookLM solo debe buscar pasajes indexados; no presentar metadatos como texto leído. Distinguir Scopus/WoS mediante importación de archivos de una búsqueda institucional directa, que no está implementada.

### F3. Editor académico

El editor actual (`TesisMCP/src/aplicacion/editor/BloqueArticulo.tsx`) renderiza texto con `textarea` por bloques y **desactiva la edición del párrafo que tiene citas ancladas** para proteger offsets. `PanelDocumento.tsx` muestra la instantánea histórica como Markdown en `<pre>`. Falta una experiencia de edición visual continua con cambios seguros alrededor de citas, selección y edición de listas/artefactos, paginación editable y doble columna utilizable al escribir. Si se adopta una biblioteca de editor, primero conservar el árbol canónico, las anclas de citas, tablas/figuras, snapshots, conflictos y la exportación: una maqueta visual sola no resuelve el contrato.

Comparar en documentos de muestra la vista APA/IEEE del editor con el DOCX abierto en un procesador real: columnas, saltos, fuente, tamaños, títulos, pies, tablas, figuras, numeración y bibliografía. Acordar qué es vista de edición y qué es vista de impresión; no declarar fidelidad WYSIWYG sin cotejo. Añadir controles de cambios o propuesta revisable solo después de decidir su modelo de persistencia y su relación con comentarios/snapshots.

### F4. Revisión de evidencia y citas

Los paneles de evidencia y reemplazo (`PanelEvidencia.tsx`, `PanelReemplazoCita.tsx`) existen. Probar desde una afirmación hasta el pasaje localizado, comparación de fuentes y decisión explícita de aceptar/rechazar. Mostrar nivel de verificación y no interpretar similitud semántica como prueba de respaldo. Completar los errores de fuente ausente, DOI no resuelto, pasaje insuficiente y cita retirada.

### F5. Asesor, invitado e IA

Probar permisos reales en `PantallaAsesor.tsx` y `PantallaEspacioApoyos.tsx`: el asesor ve lo enviado, comenta y decide; el invitado solo ve su tarea/fuentes autorizadas y entrega una contribución. En `PantallaAsistenteIA.tsx`, revisar conexión BYOA, lote, propuesta, diff, aceptación/rechazo, reintentos y estados de runtime fuera de línea. Mantener la aprobación humana como paso explícito.

## 5. Pendientes del backend e integraciones

### B1. Operación de trabajos documentales

Probar el trabajador real `backend/thesis/management/commands/run_document_worker.py` junto con la API y la base; verificar reclamación de jobs, progreso, reintento, estado terminal, fallo recuperable y aislamiento entre proyectos. Identificar si `QUEUED` persistente se debe a trabajador ausente, configuración, error de extracción o falta de actualización en la UI. Revisar logs y filas antes de modificar el algoritmo. Con PDF digitales grandes, medir tiempo, memoria, selección de páginas, continuidad y calidad de lectura; con escaneados, medir OCR por separado. No extrapolar precisión de OCR desde pruebas de PDF digitales.

### B2. Calidad de extracción y recuperación

La base de extracción/OCR/estructura está en `backend/thesis/integraciones/` y `backend/thesis/servicios/trabajos_documentales.py`. Evaluar con un corpus pequeño y versionado de PDF digital normal, libro extenso, tablas/columnas y escaneo. Comparar texto y páginas físicas con el original. Registrar qué motor falló y dónde se perdió orden semántico, tabla o localizador. Corregir solo los defectos observados; conservar el PDF original, hash y método.

### B3. Contratos del editor, revisión y exportación

Verificar que guardar, reabrir, enviar, comentar, aprobar y exportar preserven exactamente contenido, citas, tablas, figuras y versiones. Definir operaciones de edición que actualicen anclas de citas de forma segura; el bloqueo actual es una protección, no la experiencia final. Inspeccionar `backend/thesis/servicios/documentos_capitulo.py`, `apariciones_citas.py` y `exportaciones.py` antes de cambiar esquemas. Confirmar con DOCX reales la salida APA/IEEE por tipo de fuente y la diferencia entre referencia IEEE estática y campo Zotero editable. No dar por resuelta maquetación institucional ni carátula solo por generar un archivo.

### B4. IA, MCP y BYOA reales

Ejecutar al menos un job completo con una CLI autorizada y MCP: crear conexión, reclamar trabajo, consultar solo herramientas permitidas del proyecto, devolver resultado estructurado, validar, mostrar propuesta y aceptar/rechazar. Probar vencimiento de lease, cancelación/reintento, fallo de runtime y revocación. Nunca asumir que la sesión web de ChatGPT autentica Codex CLI. Medir latencia/costo de una vía de proveedor servidor solo si se decide usar esa vía opcional.

### B5. Zotero, búsquedas y evidencia

Probar OAuth Zotero con una aplicación y cuenta de prueba reales: conectar, listar, importar, desconectar/revocar; comprobar scopes y errores. Los campos activos Zotero en DOCX son trabajo distinto a generar referencias IEEE. Scopus/WoS se usan por importación bibliográfica autorizada; no describir una API institucional directa inexistente. Evaluar las propuestas de evidencia/citas contra casos reales con respuesta humana, falsos positivos y trazabilidad de pasajes.

### B6. Acceso, operación y nube

Para local: cuentas de prueba reproducibles sin secretos en Git, rol de asesor, CSRF, permisos de proyecto, backups/restauración y servicios Compose completos. Las pruebas aisladas de Docker/Podman confirmaron `db` + `web`, no workers/GROBID/frontend conjuntamente. Para nube futura: HTTPS, dominio/cookies, almacenamiento persistente compartido, colas y trabajadores escalables, secretos, observabilidad, límites/costos, recuperación de cuentas y política de respaldos. No convertir estos cambios de despliegue en requisito para la demo local.

## 6. Trabajo académico y decisiones pendientes

1. Revisar con el profesor el orden y contenido de prompts P01–P32 y fijar el corte del prototipo antes de instrumentos. Los prompts siguen siendo configurables por usuario, pero una edición no valida metodología automáticamente.
2. Decidir y verificar la plantilla aplicable al **informe del curso** y la salida APA/IEEE. IEEE no significa siempre dos columnas para cualquier documento; contrastar el formato de salida con el tipo de documento y la pauta institucional correspondiente.
3. Construir un conjunto de ejemplos reales para evaluar pertinencia de antecedentes, validez de citas y calidad de redacción. Las respuestas de IA y los resultados de búsqueda requieren revisión académica.
4. Antes de producto público: pruebas con tesistas/asesores, requisitos UTP de carátula/secciones/similitud, privacidad y costos operativos. P32 y resultados de tesis precisan datos de campo originales; no son una tarea automática del prototipo actual.

## 7. Orden propuesto para continuar

| Bloque | Resultado verificable | Dependencia |
| --- | --- | --- |
| 1. Entorno y recorrido | Registro de un recorrido autenticado completo, con incidencias reproducibles | Base aislada, API, frontend, trabajador, dos cuentas |
| 2. Documentos | PDF digital procesado, pasajes con páginas correctas y fallos claros en UI | Bloque 1 |
| 3. Editor y salida | Crear/editar/reabrir/enviar capítulo y comparar DOCX APA/IEEE con la vista | Bloques 1–2 |
| 4. Asesoría y evidencia | Comentario, decisión y cita revisable con procedencia | Bloque 3 |
| 5. BYOA/apoyos/Zotero | Un recorrido real por integración, con permisos y desconexión | Entornos/cuentas externos disponibles |
| 6. Calidad y preparación futura | Informe de límites medidos y tareas de nube priorizadas | Evidencia de bloques previos |

En cada bloque: inspeccionar código actual, cambiar solo lo necesario, ejecutar comprobaciones focalizadas durante la implementación y la puerta integral exigida por `AGENTS.md` antes de declarar el bloque terminado. No repetir cifras de una puerta histórica como si validaran cambios nuevos.

### Verificación de este documento en el entorno actual

La puerta `python3 scripts/verificar_proyecto.py` **no aprobó** al añadir esta guía. Con `/usr/bin/python3` faltaron dependencias; al usar el entorno virtual existente de `ProyectoCI`, el resultado fue **5/8, código 1**: aprobaron Django check, correspondencia de migraciones, higiene, consistencia documental y contratos. La auditoría de PDFs intentó escribir `docs/04_modulo_investigacion_y_busqueda/auditoria_grounded_resultados.json` y recibió `Read-only file system` en esta copia; `migrate --check` no pudo conectar con PostgreSQL; pytest alcanzó el límite de **600 s**. Estas tres fallas impiden afirmar que la copia pasó la puerta en este corte. Antes de repetirla, preparar un entorno escribible, base de datos accesible y dependencias propias de la copia; diagnosticar el tiempo de pytest en vez de aumentar el límite a ciegas. La puerta histórica 8/8 citada en §1 corresponde a una ejecución anterior.

## 8. Instrucción para el siguiente chat

> Trabaja en `/home/janr/Documentos/Universidad/Apuntes_Obsidian/Estudiando/Ciclo7/Curso Integrador 1/ProyectoCI-renovado-espanol`. Lee `AGENTS.md`, `GUIA_AGENTE.md` y este documento completo, incluida la ejecución nueva de §9. Verifica `git status`, rama y código actual antes de editar; conserva la guía sin rastrear que ya existía al inicio del bloque 1. Continúa con el **bloque 2**: evaluar extracción e indexación con PDFs variados, páginas físicas y fallas accionables. No reconstruyas funciones existentes ni trates evidencias históricas como prueba actual. Ejecuta la puerta exigida por el repositorio antes de afirmar que el siguiente bloque quedó terminado.

## 9. Ejecución local del bloque 1 — 04/11/2026

Este apartado registra una ejecución nueva en la rama `main` de esta copia. La guía presente ya estaba sin rastrear al empezar y se conservó. Se usó una base PostgreSQL en memoria (`tesismcp-block1-db`), dos cuentas `example.test` desechables, API en `127.0.0.1:18001`, Vite en `127.0.0.1:18444`, trabajador documental y directorios temporales compartidos de media y modelos. No se montaron los volúmenes PostgreSQL existentes. No se registran contraseñas aquí.

| Paso | Evidencia observada |
| --- | --- |
| Entorno y acceso | Migraciones aplicadas solo a la base efímera; `/health/` y `/api/v1/auth/session/` respondieron `200`. Inicio de sesión web de tesista y asesor distintos; cierre de sesión entre roles. |
| Proyectos | El tesista creó dos proyectos desechables, abrió ambos y volvió al primero mediante «Cambiar proyecto». A ancho de navegador reducido, ese control estaba oculto dentro de `.barra-lateral-proyecto`; se movió a la zona inferior visible. El asesor vio el primero como proyecto asignado. |
| Recorrido | Se publicó la versión 2 con siete tareas activas: P01–P04, P14, P16 y P20. El borrador se validó sin errores estructurales. P01–P04 se guardaron con contenido marcado explícitamente como demostración; el capítulo 1 exigía esos prerrequisitos para el envío. |
| PDF y biblioteca | Se cargó un PDF digital derivado de la primera página del PDF ARIA ya auditado. `pdfinfo` contó una página y `pdftotext` extrajo texto; el job `PDF_EXTRACT` avanzó de `QUEUED` a `SUCCEEDED`, intento 1, con `TEXT_CHECKED`, un extracto y página física 1. El job `INDEX` falló inicialmente por `/app/var/models` de solo lectura en el montaje ad hoc; al compartir un caché temporal escribible entre API y trabajador, un reintento terminó `SUCCEEDED`. La consulta `scientific research` devolvió cinco pasajes de página física 1, etiquetados como candidatos no evaluados semánticamente. |
| Editor y revisión | El estado vacío mostró «Empezar a escribir». Un párrafo se guardó, se abandonó la pantalla y se reabrió con el mismo texto. Tras guardar los pasos, el envío rechazó el documento anterior con `CONTEXT_STALE`; el editor mostró la advertencia, se guardó una versión sincronizada y el envío creó la instantánea #1 con estado `READY`. El asesor leyó la instantánea, ancló una observación y registró «Solicitar cambios»; el capítulo pasó a `CHANGES_REQUESTED`. El tesista volvió a ver la observación pendiente. |
| Exportación | El botón del editor descargó `capitulo-1-apa-7.docx`. La inspección ZIP de `word/document.xml` confirmó que contiene el párrafo guardado. Esto no certifica fidelidad visual APA. |

**Fallos de código reproducidos y corregidos.** `PUT /workflow/draft` devolvía `VALIDATION_ERROR` al recibir `P28.is_active=false` sin cambio del usuario: P28 está protegida pero inactiva en la plantilla piloto. `backend/thesis/servicios/recorridos.py` permite conservar ese estado y sigue prohibiendo desactivar una tarea protegida activa; se añadió una prueba de regresión. Después de publicar el recorrido, el frontend enviaba al guardar P01 una `expected_version` vieja desde `detalles`, produciendo `409`; `PantallaRecorrido.tsx` consulta ahora la versión del proyecto justo antes del guardado. El control de cambio de proyecto se hizo visible en ancho reducido en `EspacioTrabajo.tsx`.

**Entorno:** al montar el código de esta copia (raíz con permisos restrictivos) dentro de la imagen, el usuario de ejecución de la imagen no podía leer `/app/backend/manage.py`; el contenedor de prueba se ejecutó con un usuario que puede leer ese montaje. Los montajes de código fueron de solo lectura y media/modelos se aislaron en `/tmp`. Esto no se debe a la ausencia de registro público: el login de sesión Django existe y se comprobó. El fallo inicial de `INDEX` tampoco se debe a la ausencia de extractos: se resolvió al compartir el caché de modelo. El `compose.yaml` ya monta `tesismcp_models` en `web` y `worker`; este error pertenecía al arranque ad hoc.

**Verificación ejecutada:** la prueba `test_draft_preserves_initially_inactive_protected_task` pasó; `pnpm --dir TesisMCP exec tsc --noEmit` y `pnpm --dir TesisMCP build` retornaron 0. Vite advirtió que el paquete principal supera 500 kB. La puerta `python3 scripts/verificar_proyecto.py`, ejecutada dentro de la imagen con la base efímera accesible, aprobó 8/8 en 408.28 s, con 235 pruebas y salida 0. Es una ejecución de este bloque, distinta del 8/8 histórico de §1.

**Siguiente trabajo:** mantener el bloque 2 para evaluar extracción e indexación con un corpus más variado, incluidos PDFs extensos y escaneos. Después, los bloques 3 y 4 requieren cotejo visual DOCX y pruebas más amplias de edición, citas y anclas. BYOA autenticado, Zotero OAuth, proveedor IA, GROBID externo y nube siguen sin comprobarse en esta ejecución. No hay un defecto abierto reproducido en el recorrido mínimo tras las correcciones descritas; cualquier nueva falla debe reproducirse en el siguiente entorno antes de editar.
