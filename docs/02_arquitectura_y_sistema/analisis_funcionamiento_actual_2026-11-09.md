# Cómo funciona actualmente TesisMCP

**Corte de lectura:** 10 de noviembre de 2026. **Alcance:** código y configuración presentes en este repositorio; no describe una instalación en la nube ni certifica integraciones externas. Esta es una descripción del comportamiento implementado, no una especificación de funciones futuras. Los documentos históricos pueden describir cortes anteriores; ante discrepancias, prevalece el código enlazado aquí.

## 1. Resumen ejecutivo

TesisMCP combina una aplicación web para tesistas y asesores, un backend Django que aplica reglas académicas y permisos, PostgreSQL como almacén transaccional, binarios manejados mediante Django `Storage` (disco local por defecto), un trabajador de documentos, otro de generación de IA opcional y un servidor MCP local por `stdio`. El frontend activo es `TesisMCP/`; `TesisMCP_Frontend/` es una referencia anterior y no el cliente integrado actual ([guía](../../GUIA_AGENTE.md), [entrada del frontend activo](../../TesisMCP/src/main.tsx), [cliente HTTP](../../TesisMCP/src/api/cliente.ts)).

El sistema distingue **metadatos bibliográficos**, **texto extraído**, **pasajes candidatos**, **evidencia revisada**, **propuestas de IA** y **contenido aceptado por una persona**. Buscar un pasaje o importar una referencia no demuestra por sí mismo que respalde una afirmación ([búsqueda](../../backend/thesis/servicios/busqueda.py), [evidencia de citas](../../backend/thesis/servicios/evidencia_citas.py), [decisiones de IA](../../backend/thesis/servicios/decisiones_propuesta_ia.py)).

```mermaid
flowchart LR
    U[Usuario en navegador] --> F[React y Vite: TesisMCP]
    F -->|sesión, CSRF, HTTP| A[Django y Django Ninja]
    A --> P[(PostgreSQL y pgvector)]
    A --> M[(Django Storage: disco local por defecto)]
    W[Trabajador documental] --> P
    W --> M
    W --> X[Poppler, Tesseract, OCRmyPDF, Docling, GROBID, registros externos]
    I[Trabajador IA opcional] --> P
    I --> L[Proveedor LLM configurado]
    C[Conector BYOA local] -->|HTTPS o localhost| A
    C --> R[CLI del usuario y MCP stdio]
    R --> P
```

En desarrollo, Vite envía `/api`, `/admin`, `/health` y `/static` al backend mediante un **proxy local**. El cliente usa rutas relativas y `credentials: "include"`. En el corte G1 del 11/11 se añadió además una Cloudflare Pages Function en `TesisMCP/functions/api/[[path]].js`, con origen fijo en `TESISMCP_API_ORIGIN`; `TesisMCP/public/_routes.json` limita su ejecución a `/api/*`. La prueba local con Wrangler y navegador pasó; no se ha desplegado en Pages ni verificado su cuota en una cuenta. Véanse [configuración Vite](../../TesisMCP/vite.config.ts), [cliente HTTP](../../TesisMCP/src/api/cliente.ts) y [ensayo G1](./ensayo_piloto_g1_preparacion_2026-11-11.md).

## 2. Componentes que realmente se ejecutan

| Componente | Función actual | Entrada y dependencia principal | Código/configuración |
| --- | --- | --- | --- |
| `TesisMCP/` | Pantallas de acceso, proyectos, biblioteca, recorrido, editor, revisión, asesor, IA y artefactos | Navegador; API `/api/v1` con cookie de sesión | [rutas](../../TesisMCP/src/aplicacion/rutas.ts), [aplicación](../../TesisMCP/src/Aplicacion.tsx) |
| Pages Function (candidato) | Reenvía `/api/*` al origen API configurado y deja los assets estáticos fuera de Functions | `TESISMCP_API_ORIGIN`; ensayo con Wrangler local, sin cuenta Pages | [función](../../TesisMCP/functions/api/[[path]].js), [`_routes.json`](../../TesisMCP/public/_routes.json) |
| `web` | Sesión, API, administración, validación, reglas de dominio y respuestas HTTP | PostgreSQL; media local; SMTP para cuentas; servicios externos según la operación | [URLs](../../backend/config/urls.py), [API](../../backend/config/api.py), [Compose](../../compose.yaml) |
| `db` | Persistencia relacional, sesiones y vectores `pgvector` | Imagen `pgvector/pgvector:pg16` en Compose | [Compose](../../compose.yaml), [settings](../../backend/config/settings.py) |
| `worker` | Cola PostgreSQL de documentos; procesa un trabajo a la vez | La misma base y volumen `media` que `web`; volumen de modelos | [comando](../../backend/thesis/management/commands/run_document_worker.py), [despacho](../../backend/thesis/servicios/trabajos_documentales.py) |
| `ai_worker` | Cola separada para propuestas de IA y síntesis de lotes, con concurrencia configurada | PostgreSQL y proveedor opcional | [comando](../../backend/thesis/management/commands/run_ai_worker.py), [Compose](../../compose.yaml) |
| `grobid` | Servicio opcional de extracción TEI de PDFs | Contenedor Java con perfil `grobid`; el cliente solo acepta URL HTTP local | [Compose](../../compose.yaml), [cliente](../../backend/thesis/integraciones/grobid.py) |
| `mailpit` | Buzón SMTP local para desarrollo | Perfil `app`; no equivale a correo externo de producción | [Compose](../../compose.yaml), [settings](../../backend/config/settings.py) |
| Servidor MCP | Herramientas y prompts para cliente de IA local | `stdio`, Django, PostgreSQL y token MCP | [servidor](../../mcp_server/server.py), [puente](../../mcp_server/puente_django.py) |
| Conector BYOA | Consulta tareas asignadas, ejecuta una CLI del usuario y devuelve eventos/resultados | API, credenciales de conector y MCP, runtime local | [comando](../../backend/thesis/management/commands/run_byoa_connector.py), [adaptadores](../../backend/thesis/entornos_agente/registro.py) |

`compose.yaml` define base, web y trabajadores, pero **no sirve el frontend activo**. `compose.local.yaml` ajusta valores para desarrollo. El [Dockerfile](../../Dockerfile) produce por defecto un servidor Gunicorn; Compose cambia el comando para los trabajadores. La imagen instala Poppler, Tesseract, Ghostscript, `pngquant` y `unpaper`; Docling es una dependencia opcional de otra lista ([Dockerfile](../../Dockerfile), [dependencias Docling](../../requirements-pdf-layout.txt)).

## 3. Identidad, permisos y cuentas

1. El navegador consulta `GET /api/v1/auth/session/` y recibe estado de sesión y token CSRF; el login crea una sesión Django. Las escrituras usan cookie y `X-CSRFToken` ([vistas de sesión](../../backend/config/vistas_autenticacion.py), [cliente HTTP](../../TesisMCP/src/api/cliente.ts)).
2. No hay registro público de cuentas. Una sesión administrativa crea la invitación y su correo en `CorreoOutbox`; `run_email_outbox` entrega fuera de la petición, con token cifrado y cancelación al revocar/reemplazar. La recuperación también usa outbox y límites compartidos en PostgreSQL. SMTP externo y el worker desplegado siguen sin probarse ([vistas de cuentas](../../backend/config/vistas_cuentas.py), [outbox](../../backend/thesis/servicios/correo_outbox.py), [modelo](../../backend/thesis/models/correos_outbox.py), [worker](../../backend/thesis/management/commands/run_email_outbox.py)).
3. La autorización de proyecto se basa en participantes activos con rol `OWNER` o `ADVISOR`. Los servicios comprueban pertenencia, estado del proyecto y, para modificaciones reservadas al tesista, `owner_only`; una persona ajena recibe `NOT_FOUND` ([acceso](../../backend/thesis/servicios/acceso.py), [proyectos](../../backend/thesis/models/proyectos.py)). Las invitaciones de apoyo dan un espacio acotado, no una membresía general ([apoyos](../../backend/thesis/servicios/invitaciones_apoyo.py)).
4. MCP no confía en un `user_id` enviado por el modelo: obtiene el actor de `TESISMCP_MCP_TOKEN`. BYOA usa además un token de conexión para reclamar trabajos de su proyecto ([puente MCP](../../mcp_server/puente_django.py), [autenticación MCP](../../backend/thesis/servicios/autenticacion_mcp.py), [conexiones](../../backend/thesis/servicios/conexiones_agente.py)).

Fuera de desarrollo, `settings.py` exige secreto Django, URL pública HTTPS, host SMTP no local, transporte TLS o SSL y correo remitente válido. Configura cookies seguras y redirección HTTPS. **Corte 11/11/2026:** recuperación e invitaciones persisten en outbox PostgreSQL y se entregan por `run_email_outbox`, con leases y reintentos. Pruebas locales usan backend de correo en memoria; SMTP externo y despliegue del worker no están probados ([vistas](../../backend/config/vistas_cuentas.py), [outbox](../../backend/thesis/servicios/correo_outbox.py), [worker](../../backend/thesis/management/commands/run_email_outbox.py)).

## 4. Proyecto, recorrido y capítulos

**Proyecto.** El tesista crea un proyecto; `Project` guarda identidad/estado y `ProjectParticipant` conserva roles. `ResearchProfile`, pasos, capítulos y recorridos se relacionan con ese proyecto ([modelos de proyecto](../../backend/thesis/models/proyectos.py), [servicio](../../backend/thesis/servicios/proyectos.py)).

**Recorrido.** Existe un catálogo P01–P32 y un recorrido configurable por versiones con tareas, dependencias, prompts y tareas personalizadas `USR_...`. Se crea una plantilla publicada al consultar un proyecto sin recorrido, y el titular puede editar un borrador, validarlo, publicarlo o restaurar una versión ([catálogo](../../backend/thesis/catalogo_pasos.py), [recorridos](../../backend/thesis/servicios/recorridos.py), [validación](../../backend/thesis/servicios/validacion_recorrido.py), [modelos](../../backend/thesis/models/recorridos.py)). La plantilla inicial activa P01–P25; P26–P32 siguen disponibles pero inactivos para proyectos nuevos, según la [guía](../../GUIA_AGENTE.md) y la [plantilla](../../backend/thesis/servicios/plantilla_recorrido.py). Esto delimita el piloto: no se afirma que complete una tesis entera.

**Guardado metodológico.** `guardar_paso` comprueba pertenencia, contrato Pydantic del paso, reglas particulares, dependencias, `expected_version` y clave de idempotencia. Bloquea el perfil con `select_for_update()` para evitar sobrescrituras concurrentes, y conserva revisiones y progreso ([pasos](../../backend/thesis/servicios/pasos.py), [contratos](../../backend/thesis/servicios/contratos_pasos.py), [modelos de capítulos](../../backend/thesis/models/capitulos.py)). Una tarea personalizada registra salida validada en su propio historial; no debe confundirse con una llamada automática al LLM ([ejecución de recorrido](../../backend/thesis/servicios/ejecucion_recorrido.py)).

**Documento canónico.** El editor maneja un árbol de bloques por capítulo. El backend normaliza el árbol, genera una proyección Markdown, guarda revisiones versionadas y compara la versión esperada antes de escribir ([frontend del editor](../../TesisMCP/src/aplicacion/VistaEditor.tsx), [servicio documental](../../backend/thesis/servicios/documentos_capitulo.py), [modelos](../../backend/thesis/models/capitulos.py)). El flujo de IA que propone reemplazar el documento presenta una comparación y exige aceptación humana con versión/hash; otros resultados no se insertan silenciosamente ([decisiones de propuesta](../../backend/thesis/servicios/decisiones_propuesta_ia.py)).

**Asesoría.** El tesista envía un capítulo y el sistema congela una instantánea. El asesor comenta sobre ella, resuelve observaciones y decide cambios o aprobación; aprobar con observaciones abiertas está bloqueado. Las revisiones/eventos tienen reglas de inmutabilidad en PostgreSQL ([envío](../../backend/thesis/servicios/envio_capitulo.py), [revisiones](../../backend/thesis/servicios/revisiones.py), [modelos](../../backend/thesis/models/capitulos.py), [migraciones](../../backend/thesis/migrations)).

**Exportación.** El backend produce DOCX de borrador y de capítulo aprobado desde el contenido y, cuando corresponde, desde la instantánea congelada. Estas descargas se componen en las rutas web; el trabajo `DOCX` de la cola corresponde al **procesamiento de un manuscrito subido**, que es otro flujo. Hay rutas de composición APA 7 e IEEE y soporte para citas y artefactos tipados según el flujo ([exportaciones](../../backend/thesis/servicios/exportaciones.py), [rutas](../../backend/thesis/api/rutas_resumen.py), [manuscritos](../../backend/thesis/servicios/manuscritos.py)).

## 5. Investigación, fuentes y evidencia

**Descubrimiento y procedencia.** Hay adaptadores de OpenAlex, Semantic Scholar, ALICIA y búsqueda de artículos con filiación peruana; Crossref se consulta para cotejar DOI. El usuario también puede registrar estrategias versionadas y ejecuciones manuales de búsqueda. La importación bibliográfica admite RIS, BibTeX y CSV; Zotero integra una biblioteca mediante OAuth cuando se configuran credenciales. Una búsqueda de Scopus/WoS se registra como ejecución **declarada por el usuario**, no como consulta automática de esas plataformas ([integraciones](../../backend/thesis/integraciones), [estrategias](../../backend/thesis/servicios/estrategias_busqueda.py), [importación](../../backend/thesis/integraciones/importacion_bibliografica.py), [Zotero](../../backend/thesis/servicios/zotero.py)). La detección de posibles duplicados propone coincidencias; la decisión queda registrada por una persona ([duplicados](../../backend/thesis/servicios/decisiones_duplicado_fuente.py)).

**Subida de archivos.** El endpoint recibe PDF, DOCX, PPTX o XLSX. El backend escribe una copia original en `var/media/sources/...`, calcula SHA-256, valida cabecera/formato básico y guarda `storage_key` y estado `PENDING_EXTRACTION`. Después crea un `DocumentJob` de extracción; subir el archivo no equivale a extraerlo o verificar académicamente su contenido ([fuentes](../../backend/thesis/servicios/fuentes.py), [modelo](../../backend/thesis/models/fuentes.py), [rutas](../../backend/thesis/api/rutas_fuentes.py)). Los datasets de investigación CSV/XLSX siguen otro flujo de versiones, tablas y figuras ([datos](../../backend/thesis/servicios/datos_investigacion.py)).

**PDF digital y Office.** Poppler usa `pdfinfo` para obtener el número de páginas físicas y `pdftotext` para texto por página. El modo opcional `LAYOUT` usa Docling CPU en páginas seleccionadas, con extracción estructural de tablas, pero sus resultados requieren revisión visual. Para DOCX/PPTX/XLSX se extraen segmentos con localizadores propios; no se hace OCR de imágenes Office ni cálculo de fórmulas ([PDF](../../backend/thesis/integraciones/pdf.py), [fuentes](../../backend/thesis/servicios/fuentes.py), [Docling](../../backend/thesis/integraciones/disposicion_pdf.py), [Office](../../backend/thesis/integraciones/multiformato.py)).

**OCR.** Si quedan páginas sin texto, la fuente pasa a `OCR_REQUIRED`. El usuario solicita OCR de páginas faltantes; OCRmyPDF/Tesseract produce un PDF derivado y se vuelve a extraer texto. El original y su hash permanecen como referencia; la implementación admite procesamiento parcial por selección de páginas, pero **cada solicitud sigue ejecutando OCRmyPDF sobre el PDF de entrada** y el límite temporal configurado es de 1.800 segundos, por lo que no es todavía una tarea fragmentada para una función de pocos minutos ([OCR](../../backend/thesis/integraciones/ocr.py), [servicio](../../backend/thesis/servicios/fuentes.py)).

**GROBID.** Un trabajo opcional entrega el PDF a un GROBID local, recibe TEI XML y registra análisis/referencias. El cliente restringe el host a `localhost` o `grobid`, sin configuración actual para un servicio externo autenticado ([cliente](../../backend/thesis/integraciones/grobid.py), [servicio](../../backend/thesis/servicios/grobid.py), [Compose](../../compose.yaml)).

**Índice semántico.** El trabajador divide extractos y segmentos en pasajes, calcula embeddings FastEmbed de 384 dimensiones y los guarda en `pgvector`. La consulta vectoriza la pregunta con el mismo modelo y ordena por distancia coseno. Devuelve **candidatos**, con texto, hash y localizador físico cuando existe; el resultado declara que no verificó apoyo a una afirmación ([embeddings](../../backend/thesis/integraciones/incrustaciones.py), [búsqueda](../../backend/thesis/servicios/busqueda.py), [modelo vectorial](../../backend/thesis/models/fuentes.py)).

**Citas y evidencia.** El sistema conserva apariciones de citas, candidatos de evidencia, decisiones de revisión y propuestas de reemplazo. Las referencias IEEE se numeran a partir del documento y señalan metadatos faltantes; una coincidencia semántica no aprueba una cita ([apariciones](../../backend/thesis/servicios/apariciones_citas.py), [evidencia](../../backend/thesis/servicios/evidencia_citas.py), [IEEE](../../backend/thesis/servicios/citas_ieee.py), [reemplazos](../../backend/thesis/servicios/reemplazos_citas.py)).

**Artefactos de investigación.** Los CSV/XLSX se conservan versionados; una receta declarativa produce una tabla derivada y una figura genera un PNG con hash y metadatos de reproducción. Los artefactos aceptados se fijan a la revisión/snapshot del capítulo y pueden aparecer en el DOCX exportado ([datasets](../../backend/thesis/servicios/datos_investigacion.py), [tablas](../../backend/thesis/servicios/tablas_investigacion.py), [figuras](../../backend/thesis/servicios/figuras_investigacion.py), [exportaciones](../../backend/thesis/servicios/exportaciones.py)).

## 6. Colas y procesamiento en segundo plano

### Cola documental

La tabla `DocumentJob` guarda tipo, estado, intentos, actor, fuente/manuscrito y resultado/error. Sus tipos incluyen GROBID, INDEX, OCR, DOI_CHECK, DOCX, PDF_EXTRACT, OPENALEX_PDF y FORMAT_EXTRACT ([modelo](../../backend/thesis/models/documentos.py)). **En el estado analizado el 09/11/2026**, el comando sondeaba PostgreSQL, adquiría un bloqueo asesor global y procesaba a lo sumo un trabajo simultáneo; `--once` no filtraba ID/tipo. El 10/11/2026 ese diseño se sustituyó por reclamo con lease por fila; el estado vigente se documenta en la [matriz de optimización](./matriz_optimizacion_backend_2026-11-10.md) y el [plan de nube, sección 2.4](./plan_adaptacion_nube_costo_cero_2026-11-09.md).

En el corte del 09/11/2026, el reclamo usaba `select_for_update(skip_locked=True)` y marcaba `RUNNING`, pero la recuperación reencolaba todos los trabajos en ejecución al inicio. Esa limitación histórica ya no describe el código actual: la migración `0054` añade expiración/token, y el worker recupera solo leases vencidos, con fences para impedir que un dueño antiguo confirme datos. La documentación vigente incluye casos de concurrencia y límites que todavía faltan medir: memoria, CPU, duración y edad de cola.

### IA en servidor y BYOA

`ai_worker` tiene una cola separada de `AIGenerationJob`, límite de concurrencia y bloqueo global propio. El proveedor LLM de servidor está `DISABLED` por defecto; existe un adaptador Gemini opcional, sujeto a credenciales y pruebas reales de proveedor ([comando](../../backend/thesis/management/commands/run_ai_worker.py), [trabajos](../../backend/thesis/servicios/trabajos_ia.py), [fábrica](../../backend/thesis/integraciones/llm/fabrica.py), [settings](../../backend/config/settings.py)). Lotes y síntesis tienen servicios propios, con propuestas que requieren decisión humana ([lotes](../../backend/thesis/servicios/lotes_ia.py), [síntesis](../../backend/thesis/servicios/sintesis_lotes.py)).

BYOA es otra ruta: el backend crea un trabajo vinculado a una conexión de agente; un **conector local del usuario** lo reclama por API, ejecuta una CLI registrada y abre MCP `stdio` con token acotado para consultar herramientas autorizadas. El conector envía latidos, eventos y el resultado al backend. Los adaptadores registrados incluyen Antigravity CLI, Codex CLI y OpenCode CLI; esta vía necesita esas aplicaciones instaladas y autenticadas donde corre el conector. No significa que este chat de Codex sea automáticamente el runtime del proyecto ([conector](../../backend/thesis/management/commands/run_byoa_connector.py), [registro](../../backend/thesis/entornos_agente/registro.py), [trabajos BYOA](../../backend/thesis/servicios/trabajos_byoa.py), [rutas](../../backend/thesis/api/rutas_integraciones.py)).

## 7. Persistencia, seguridad operativa y límites actuales

**Base.** Solo se configura PostgreSQL. El Compose local usa PostgreSQL con `pgvector`; la base guarda usuarios, permisos, recorridos, capítulos, fuentes, pasajes, trabajos, versiones y decisiones. El esquema se gestiona mediante migraciones; `makemigrations --check` compara modelos/archivos y `migrate --check` comprueba por separado las migraciones aplicadas en la base configurada, sin aplicarlas ([settings](../../backend/config/settings.py), [migraciones](../../backend/thesis/migrations), [verificador](../../scripts/verificar_proyecto.py)).

**Archivos.** `STORAGES.default` se puede configurar con `TESISMCP_STORAGE_BACKEND` y sigue apuntando a `FileSystemStorage` por defecto. Los flujos de fuente, OCR, Office, manuscrito DOCX, dataset, tabla, figura, apoyo, GROBID y exportación consumen Django `Storage`; hashes/tamaños se leen por bloques y las librerías que requieren ruta POSIX reciben copias temporales verificadas. El adaptador S3-compatible, PUT firmado, sesión de carga, confirmación de tamaño/SHA-256 y migración/restauración DB+objetos ya se probaron localmente con SeaweedFS y datos sintéticos; un proveedor remoto no se ha configurado. Compose mantiene `tesismcp_media` para el backend local por defecto y comparte caché de modelos. PostgreSQL conserva claves y hashes, no los binarios ([settings](../../backend/config/settings.py), [Storage](../../backend/thesis/servicios/almacenamiento_archivos.py), [prueba S3 local](./prueba_storage_s3_local_2026-11-10.md), [Compose](../../compose.yaml)).

**Red y servicios externos.** El backend invoca registros bibliográficos, Zotero y, si se habilita, GROBID o un proveedor LLM. Las llamadas reales dependen de conectividad, credenciales y límites externos. La descarga pública de PDF exige HTTPS y direcciones globales, con validaciones para evitar destinos privados; el archivo original se verifica por hash antes de procesarse ([descarga PDF](../../backend/thesis/integraciones/pdf.py), [Zotero](../../backend/thesis/servicios/zotero.py), [integraciones LLM](../../backend/thesis/integraciones/llm)).

**Recuperación.** El script manual respalda **PostgreSQL más el directorio de media local** y prueba una restauración aislada para la configuración local. No respalda objetos de un backend remoto, no planifica copias, no guarda claves/roles ni crea copia fuera del disco. Antes de cambiar de backend se requiere migrar y verificar los binarios, y después diseñar un backup/restore coordinado DB+objetos. La base activa de un integrante no se infiere del estado de pytest ni de un corte histórico ([herramienta de recuperación](../../scripts/recuperacion_local.py), [guía](../../GUIA_AGENTE.md)).

**Observabilidad.** `GET /health/` solo comprueba una consulta `SELECT 1` a la base. No prueba el frontend, la cola, SMTP, GROBID, OCR, modelos ni integraciones externas ([URLs](../../backend/config/urls.py)). Los trabajos sí exponen estados y algunos progresos por API ([rutas de evidencia](../../backend/thesis/api/rutas_evidencia.py), [trabajos documentales](../../backend/thesis/servicios/trabajos_documentales.py)).

## 8. Qué está separado hoy y qué aún está acoplado

| Límite | Estado comprobado en el código | Consecuencia práctica |
| --- | --- | --- |
| Frontend ↔ backend | Cliente con API relativa, sesión y CSRF; proxy Vite de desarrollo; Pages Function same-origin y `_routes.json` probados localmente | El proxy local conserva cookies/CSRF y evita caché; falta deploy y verificación de headers/cuotas del proveedor. |
| Web ↔ trabajador documental | Procesos separados en Compose, una tabla `DocumentJob` compartida, reclamo por fila con lease y fences | Un proceso conserva ejecución única; múltiples trabajadores pueden reclamar trabajos distintos; falta perfil de carga. |
| Web/trabajador ↔ archivos | Django `Storage`; filesystem local por defecto; adaptador S3-compatible, carga firmada y restore DB+objeto probados localmente | El backend remoto real, su política/CORS y copias cloud no se han probado. |
| Trabajo largo ↔ plataforma por petición | OCR permite hasta 1.800 s y Docling puede cargar modelos; no hay medición de nube en este corte | Hace falta perfilar PDFs reales y fragmentar/reanudar donde proceda antes de elegir un runtime con timeout. |
| GROBID ↔ worker | Cliente HTTP solo local, servicio opcional Java | Separarlo entre proveedores requiere nueva conexión autenticada y prueba de recursos. |
| Embeddings ↔ índice | Modelo local FastEmbed y campo vectorial fijo de 384 dimensiones | Cambiar de proveedor/modelo exige validar calidad, esquema e indexación de corpus y consultas. |
| IA servidor ↔ BYOA | Colas, credenciales y ejecutores diferentes | Su costo y despliegue se evalúan por separado; BYOA deja el cómputo del agente en el equipo del usuario. |

Estas son **restricciones del código actual**, no una afirmación de que una plataforma concreta sea inviable. Para decidir alojamiento hacen falta pruebas por tipo de archivo/trabajo, tiempos, memoria, tamaño de artefactos y comportamiento ante corte/reintento.

## 9. Estado de verificación y alcance de este análisis

La [auditoría Grounded](../../core/grounding/auditoria_cli.py) comprueba físicamente los PDF académicos registrados; no verifica el rendimiento de la aplicación. La [barrera del proyecto](../../scripts/verificar_proyecto.py) reúne comprobación Django, esquema/migraciones, pytest, higiene y coherencia documental. Su resultado debe leerse en la ejecución **de este corte**, no extrapolarse de los registros de octubre o del 8 de noviembre ([estado histórico](../07_desarrollo_prototipo/estado_version_producto.md), [registro de integración](../07_desarrollo_prototipo/registro_integracion_main_2026-11-08.md)).

Para esta revisión, la auditoría física de PDF pasó sobre 9/9 documentos. El frontend activo pasó `npm run analizar`, `npm run build` y las tres pruebas Playwright de acceso usando Chrome del sistema. Esas pruebas interceptan la API con respuestas sintéticas: **no prueban login real contra Django** ([prueba de navegador](../../TesisMCP/tests/e2e/acceso.spec.ts)). El build emitió una advertencia porque el paquete JavaScript principal supera 500 kB. Las migraciones se aplicaron correctamente a una base PostgreSQL **desechable**; esto no indica el estado de la base personal.

Actualización G1 del 11/11/2026: el navegador local, con cuenta/proyecto sintéticos y PostgreSQL temporal, completó login/CSRF, creación, logout y persistencia de sesión/proyecto tras reiniciar Django. La imagen API seleccionada por `Dockerfile.vercel` se construyó localmente y respondió al endpoint de sesión por Pages local; ese contenedor no fue el backend del recorrido completo de navegador. No hubo cuenta ni despliegue de Cloudflare, Vercel o Neon. Tampoco se ejecutaron llamadas reales a Gemini, Zotero OAuth o runtimes BYOA. Las pruebas automatizadas y locales no sustituyen integración externa. No se afirma que la base activa esté migrada hasta el último archivo sin consultar `migrate --check` contra ella.

### Rutas de lectura para profundizar

- Contratos HTTP y orden de rutas: [fachada API](../../backend/thesis/api/proyectos.py), [routers](../../backend/thesis/api/enrutadores.py), [API raíz](../../backend/config/api.py).
- Modelos y estados: [paquete de modelos](../../backend/thesis/models), [migraciones](../../backend/thesis/migrations).
- Servicios de dominio: [carpeta de servicios](../../backend/thesis/servicios); adaptadores: [integraciones](../../backend/thesis/integraciones).
- Interfaz activa y referencia: [TesisMCP](../../TesisMCP), [TesisMCP_Frontend](../../TesisMCP_Frontend).
- Operación y pruebas: [Compose](../../compose.yaml), [Dockerfile](../../Dockerfile), [pytest.ini](../../pytest.ini), [verificador](../../scripts/verificar_proyecto.py).
