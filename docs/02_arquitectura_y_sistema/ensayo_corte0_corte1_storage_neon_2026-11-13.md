# Corte 0/1: preparación y ensayo de archivos sintéticos

**Fecha:** 13 de noviembre de 2026 (America/Lima).

**Alcance:** fijar un respaldo verificable del estado existente y preparar/probar localmente el recorrido de un PDF digital hacia storage privado, trabajo de extracción, texto con página física y reapertura del original.

**Estado vigente (14/11/2026 UTC):** Corte 0 completado; Corte 1 probado localmente con S3-compatible y en la ruta cloud sintética para un PDF digital de 606 bytes. Se verificaron la carga, la confirmación, `PDF_EXTRACT`, la página física y la reapertura del original. No demuestra que TesisMCP completo se aloje por $0. La actualización cloud más reciente de la sección 11 sustituye los estados históricos de las secciones 3, 7, 9 y 10.

## 1. Punto de partida y respaldo

Se trabajó sobre `codex/bibliography-extractor-ab`, HEAD `a90e5efdd161eac3f8b524b51e42a63f7e2e5b1f`. El inventario inicial encontró 72 archivos versionados modificados y 91 nuevos sin seguimiento (163 paths). Se revisaron otros worktrees y no había otro agente trabajando en este checkout. Los cambios existentes quedaron intactos.

El archivo `/tmp/tesismcp_corte0_1_previo_20261113.tar.gz` guarda los paths cambiados, parche contra HEAD y metadatos. Mide 1,252,129 bytes, contiene 168 entradas y su SHA-256 es `e219d3520c39a6105217aea25b4fed864efd77aada9fa75841eb953377ddbc5a`. La verificación repetida usó `sha256sum /tmp/tesismcp_corte0_1_previo_20261113.tar.gz` y `tar -tzf /tmp/tesismcp_corte0_1_previo_20261113.tar.gz | wc -l`. Se excluyeron `.git`, `var/` y secretos.

Antes de las ediciones se ejecutó `python3 -m core.grounding.auditoria_cli`; aprobó los 9/9 documentos base. `git diff --check` también pasó al inicio. El estado completo cambió después únicamente por las modificaciones de este corte, sin checkout/reset ni borrado de trabajo previo.

## 2. Criterios de aceptación

1. La carga PUT se autoriza por usuario y proyecto; el objeto no se lee anónimamente.
2. La confirmación valida tamaño y SHA-256 antes de crear el registro y su trabajo.
3. Una entrega repetida no crea duplicados; una colisión de nombre usa claves distintas; una carga incompleta/reintento no activa un registro prematuro.
4. El trabajo usa el reclamo/lease del worker documental existente y no admite tipos distintos a `PDF_EXTRACT` en la ruta bajo demanda.
5. La extracción registra página física y conserva el original byte por byte con su hash.
6. Un miembro puede volver a abrir el original privado; un actor de otro proyecto no puede hacerlo ni ejecutar el trabajo.
7. Migración y restauración de objetos se prueban junto con PostgreSQL aislado.
8. El estado cloud, el consumo y el costo se distinguen de las pruebas locales.

## 3. Proveedor y cuenta revisados

Neon Object Storage oficial documenta S3-compatible, direcciones path-style, PUT/GET presignados y soporte CORS; permite buckets `private` cuya lectura/escritura exige credenciales. El nivel de acceso no se cambia después de crear el bucket, por lo que se creó privado desde el inicio. El límite documentado es 5 GiB por objeto simple, 10 GiB multipart y 5 GB de almacenamiento por proyecto Free; las cuatro regiones publicadas son `aws-us-east-2`, `aws-us-east-1`, `aws-eu-central-1` y `aws-ap-southeast-1` ([límites y regiones](https://neon.com/docs/storage/overview), [buckets y privacidad](https://neon.com/docs/storage/buckets), [compatibilidad S3/CORS](https://neon.com/docs/storage/s3-compatibility)). La página de precios publica Free a $0, sin tarjeta, 100 CU-h/mes y 1 GB de PostgreSQL por proyecto, además de 5 GB de object storage ([precios Neon](https://neon.com/pricing)). Son cuotas oficiales, no prueba de capacidad ni costo del producto completo.

Estado observado en la cuenta Neon: plan `Free`; proyecto de ensayo `orange-cloud-03196308`, branch `br-gentle-mode-be1uo8cp`, PostgreSQL 16, región `aws-us-east-2`; bucket `tesismcp-corte1-documentos`, acceso `private`. `list_storage_objects` devolvió `objects=[]`, `folders=[]`. No se subió ni borró ningún objeto remoto. El proyecto G1 anterior `purple-tree-66239154` permanece separado y no se usó como base de este ensayo.

Vercel muestra el equipo en Hobby y el panel Billing mostró que no hay método de pago añadido. El plan oficial Hobby es personal/no comercial; los límites publicados incluyen 4 CPU-h y 360 GB-h de memoria al mes. Sus funciones tienen 2 GB/1 vCPU y máximo de 300 s con Fluid Compute; la carga directa es necesaria porque cuerpo de request/response de Function tiene límite de 4.5 MB ([Hobby](https://vercel.com/docs/plans/hobby), [límites de Functions](https://vercel.com/docs/functions/limitations)). La consulta de cargos dio `404 costs_not_found`; consumo/costo del proyecto para este corte **NO MEDIDO**. No se activó facturación.

Se creó una credencial sintética de Neon Storage con alcance de lectura/escritura. La revisión automática rechazó guardarla como variable de Production de `tesismcp-g1-api-sintetica`: la autorización anterior permitía enviar `DATABASE_URL` de Neon, no esta credencial nueva ni ese destino. La lectura posterior de variables de Vercel mostró que no se agregaron variables S3 ni `TESISMCP_STORAGE_BACKEND`. SSO continúa activo, no se desplegó otra versión y la credencial no aparece en código, archivo ZIP, logs ni esta documentación. No se hace otro intento de transferencia sin aprobación específica.

## 4. Cambios locales

- [fuentes.py](../../backend/thesis/servicios/fuentes.py): agrega `obtener_pdf_original()`. Comprueba membresía de proyecto, que el registro sea un PDF cargado, storage key y hash SHA-256 antes de abrirlo. El nombre original se reduce a basename.
- [rutas_fuentes.py](../../backend/thesis/api/rutas_fuentes.py): agrega `GET /api/v1/projects/{project_id}/sources/{source_id}/file`, con `application/pdf`, `Content-Disposition: inline`, `Cache-Control: private, no-store` y `X-Content-Type-Options: nosniff`.
- [trabajos_documentales.py](../../backend/thesis/servicios/trabajos_documentales.py): agrega una operación bajo demanda para un único `PDF_EXTRACT`, con owner, proyecto, tipo de trabajo y ruta del worker compartido/reclamación por lease.
- [rutas_evidencia.py](../../backend/thesis/api/rutas_evidencia.py): agrega `POST /api/v1/projects/{project_id}/jobs/{job_id}/run-pdf-extraction`; rechaza trabajos de otro tipo y devuelve estado del job.
- [fuentes.ts](../../TesisMCP/src/api/fuentes.ts) y [PantallaBiblioteca.tsx](../../TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx): agregan la llamada bajo demanda para el owner y un enlace para abrir el PDF original.
- [test_cargas_archivos_s3.py](../../backend/thesis/tests/test_cargas_archivos_s3.py): agrega el flujo PDF sintético y controles de autorización, CSRF, idempotencia, tipos de trabajo y descarga. Reutiliza el arnés local existente.

El trabajo de extracción bajo demanda se ejecuta dentro de la petición Django pero llama el servicio de worker común (incluye lease/heartbeat/fences). Sirve para probar un PDF digital pequeño; no equivale a desplegar un worker separado durable. No se cambió el modelo de datos ni una migración en este corte.

## 5. Recorrido local observado

El archivo se genera en el test, no procede de una tesis o servicio externo: PDF 1.4, 606 bytes, SHA-256 `51cc294bb4a9dc6fda2d454b129db53c4b1c04ed71aeced82222e5005f77a298`, texto `ENSAYO TESISMCP PAGINA FISICA 1`, una página física.

1. Django crea una sesión de carga ligada al owner y proyecto, con clave S3 temporal aleatoria y URL firmada PUT.
2. Un cliente HTTP ejecuta PUT a SeaweedFS. La confirmación vuelve a leer el objeto, comprueba tamaño y SHA-256, lo copia a la clave final y después crea `DocumentoFuente` con `DocumentJob.PDF_EXTRACT`.
3. Se verificó que una persona externa y el owner de otro proyecto reciban 404. Un asesor del mismo proyecto puede abrir el original, pero no ejecutar el trabajo; el owner sí.
4. La ruta bajo demanda ejecuta el trabajo mediante el worker documental común. El resultado quedó `SUCCEEDED`; `DocumentoFuente.page_count == 1`, el extracto apunta a `page_no == 1` y contiene el texto sintético esperado.
5. Volver a abrir el original devolvió bytes idénticos al PDF generado y el SHA-256 persistido. El objeto anónimo recibió 401/403. La descarga se marcó `private, no-store` y `inline`.
6. El test comprobó CSRF rechazado sin token y aceptado con token. Las pruebas existentes del mismo arnés cubren misma sesión/idempotencia, dos confirmaciones concurrentes, carga incompleta, tamaño/hash erróneos, colisión de nombre, limpieza segura de huérfanos y migración/restauración de bundle.
7. Para restauración combinada, el script hizo `pg_dump` del PostgreSQL temporal y backup de objetos; borró un objeto, restauró la DB en otra base del mismo contenedor y restauró el bundle en ella. La clave en DB, tamaño y SHA-256 volvieron a verificarse.

Contenedores aislados: `pgvector/pgvector:pg16` (PostgreSQL 16.15) y `ghcr.io/chrislusf/seaweedfs:4.53`; volúmenes temporales `tmpfs` (1.5 GiB DB, 1 GiB S3), puertos loopback 55439/18333 y base de ensayo `tesismcp_s3_probe`. El script elimina bases, contenedores y temporales al salir. El `MEDIA_ROOT` de la prueba estaba en una ruta inexistente y se comprobó que no se creó.

## 6. Fallos y correcciones

- La primera ejecución no pudo crear configuración Podman porque `/run/user/1002` era solo lectura. Podman tampoco tenía `crun`; el socket Docker estaba fuera del sandbox. La prueba final se autorizó con acceso al daemon Docker y un shim de Podman temporal en `/tmp`; no se modificó la configuración del daemon ni se accedió a la base activa.
- La primera versión del caso para rechazar `INDEX` intentó crear un `DocumentJob` sin fuente/manuscrito y chocó con `document_job_single_target`. Se corrigió el fixture para crear una fuente y luego un job INDEX válido que la ruta debe rechazar.
- La primera prueba de reapertura encontró `NameError` porque `abrir_archivo` no se había importado y el servicio lo devolvía como `PDF_UNREADABLE`. Se agregó el import; la prueba E2E posterior comprobó apertura y hash con éxito.
- La puerta integral falló una vez en `test_expired_attempt_cleans_orphan_object_and_preserves_referenced_object`: un cambio temporal del resolver al `StorageHandler` directo saltó el proxy `default_storage` que la prueba sustituye. Se revirtió ese cambio y se conserva el proxy Django original; la prueba dirigida y la puerta final deben pasar antes de cerrar.
- La primera repetición del arnés S3 tras esa reversión también encontró que faltaba importar `storages`, requerido por el adaptador `almacenamiento_s3`; se restauró el import junto con `default_storage`, manteniendo el proxy en el helper. La ejecución completa posterior pasó 8/8.
- La primera puerta integral falló solo en la prueba del resolver descrita arriba. Tras corregirla, la puerta completa pasó: 8/8 controles y 316 pruebas, exit code 0, en PostgreSQL temporal.

## 7. Qué faltaba para el recorrido cloud al cierre local (13/11; histórico)

Cloudflare Pages (`tesismcp-g1-sintetico.pages.dev`) y Vercel API ya se probaron antes con sesión, CSRF, proyecto y sustitución de instancia; eso no prueba archivos. La versión API desplegada no contiene las rutas de descarga ni de ejecución bajo demanda que se agregaron aquí. En la cuenta Vercel todavía no existen variables `TESISMCP_STORAGE_BACKEND` ni `TESISMCP_S3_*`.

Para completar el corte cloud se requiere autorización concreta para introducir en Production del proyecto sintético `tesismcp-g1-api-sintetica` el endpoint, región, bucket y credenciales S3 del proyecto Neon de ensayo; luego desplegar el código local preparado, conservar SSO y ensayar con el PDF sintético de 606 bytes. No se moverá ningún archivo real, no se usará la base activa, no se enviará correo y no se activará facturación. Después hay que comprobar en navegador PUT del PDF, confirmación, extracción, página física, reapertura, persistencia tras reemplazar la API y consumo visible. CORS real y consumo/cargos siguen **NO MEDIDOS**.

El límite de request/response Vercel de 4.5 MB no afecta al PUT directo a Neon, pero las llamadas de confirmación y extracción siguen pasando por Function. La prueba local no establece que una extracción larga o una carga concurrente quepan en Hobby. Si la autorización de credencial no se concede, el corte local queda completo pero C1 cloud permanece bloqueado y el objetivo de hosting $0 sigue abierto.

## 8. Comandos y evidencia

| Comando | Tiempo | Resultado |
| --- | ---: | --- |
| `python3 -m core.grounding.auditoria_cli` antes del primer cambio de código | 7.339 s | exit 0; 9/9 PDFs |
| `python3 -m core.grounding.auditoria_cli` antes de editar documentación | 6.090 s | exit 0; 9/9 PDFs |
| Auditoría Grounded posterior al fallo integral y antes de corregirlo | 5.976 s | exit 0; 9/9 PDFs |
| `python3 -m core.grounding.auditoria_cli` antes de actualizar este informe | 6.316 s | exit 0; 9/9 PDFs |
| `./scripts/probar_storage_s3_local.sh` (repetición final) | 67.255 s real | exit 0; 8/8 pruebas, migraciones hasta 0056, restore DB+objeto; pytest 26.72 s |
| `pnpm run analizar` (en `TesisMCP`) | 23.779 s | exit 0 |
| `pnpm run pruebas:proxy` (en `TesisMCP`) | 2.387 s | exit 0; 8/8 |
| `pnpm run build` (en `TesisMCP`) | 14.564 s | exit 0; build Vite 2.80 s |
| `git diff --check` | <1 s | exit 0 |
| `python3 scripts/verificar_proyecto.py` (PostgreSQL temporal en Docker, loopback + tmpfs; migrado antes de la puerta) | 343.467 s de pared; puerta 342.91 s; pytest 329.47 s | exit 0; 8/8 controles, 316 pruebas, 9/9 PDFs, sin migraciones pendientes, higiene y consistencia aprobadas |

Las salidas completas del ensayo S3 permanecen fuera del repositorio en `/tmp/tesismcp_corte1_s3_pass_final.log`, SHA-256 `2a872851a15529236cd2759abdbf7186915362fe94c7249b2757f541f8daa1cd`; la puerta está en `/tmp/tesismcp_corte1_verificar_final.log`. Ambos logs permanecen fuera del repositorio. No se imprimieron valores de credenciales.

## 9. Estado intermedio del piloto cloud (14/11/2026 UTC; histórico, antes de la carga)

Esta sección reemplaza el estado anterior de las secciones 3 y 7 respecto de la autorización de credenciales, variables y despliegue. La persona usuaria autorizó la credencial S3 del proyecto sintético `orange-cloud-03196308` solo como variables Production del proyecto Vercel `tesismcp-g1-api-sintetica`, y autorizó desplegar el código de ensayo y probar únicamente el PDF sintético de 606 bytes. No se autorizó facturación, documentos reales ni la base activa.

| Verificación | Resultado observado |
| --- | --- |
| Base API frente a bucket | PostgreSQL del API: proyecto `purple-tree-66239154`, branch `br-bitter-paper-bfdmw0bd`; storage: proyecto `orange-cloud-03196308`, branch `br-gentle-mode-be1uo8cp`. Son ramas/proyectos separados. |
| Bucket y credencial | Bucket `tesismcp-corte1-documentos`, privacidad `private`. Se guardó en Production una credencial nueva con alcance Neon Storage `read/write` para la rama sintética, sin valores secretos en el repositorio ni en este informe. El listado de objetos seguía vacío en la consulta de las 14:04 UTC. |
| CORS | Se mantuvo la configuración previa y se confirmó una regla que permite solo origen `https://tesismcp-g1-sintetico.pages.dev`, método `PUT` y cabecera `content-type`, con `MaxAgeSeconds=600`. No implica que el navegador haya completado un PUT. |
| Build y protección | El primer deployment de esta tanda terminó READY sin construir la imagen contenedor (build de 44 ms) y se restauró el alias anterior. El segundo se creó con preset Container, ejecutó Buildah, construyó/pusheó la imagen y quedó READY; alias estable asignado. SSO sigue activo; no se cambió la protección ni el bypass temporal autorizado que ya existía. |
| Navegador y API | Pages `/acceso` cargó; la llamada anónima a `GET /api/v1/auth/session/` respondió 200 y el formulario de login permaneció visible. No había sesión propietaria en el navegador, así que no se inició carga. Los `GET /` directos a hostname de deployment respondieron 400 por `ALLOWED_HOSTS`; no son la URL estable de Pages. |
| Uso y costo | Vercel devolvió `404 costs_not_found`. La documentación oficial vigente reserva Query de Observability para Pro/Enterprise; en Hobby se observaron logs de runtime, pero no una consulta de consumo agregada. Neon branch consumption devolvió 403 indicando que requiere un plan v3 pagado. Uso/costo de esta prueba **NO MEDIDO**. No se habilitó facturación. |

**Resultado:** configuración y build cloud probados; el recorrido Pages → login → PUT directo → confirmación/hash → `PDF_EXTRACT` → página física → reapertura sigue **PENDIENTE**. El último estado visible requería que el owner sintético iniciara sesión; no se cambió contraseña ni se intentó autenticar por otro medio. No se subió el PDF y el bucket estaba vacío. No se afirma que el recorrido esté aprobado ni que el sistema funcione gratis.

Fuentes oficiales de la condición de plan: [Vercel Query](https://vercel.com/docs/query) indica disponibilidad de Query en Pro/Enterprise; [Vercel Observability](https://vercel.com/docs/observability) describe los eventos básicos disponibles en todos los planes. Los errores de cargos/consumo citados son respuestas observadas en las cuentas conectadas, no deducciones de esas páginas.

### Comandos de verificación de esta actualización

| Comando | Duración | Código | Resultado |
| --- | ---: | ---: | --- |
| `python3 -m core.grounding.auditoria_cli` | 4.35 s | 0 | 9/9 PDFs verificados antes de esta edición documental. |
| `docker run ... pgvector/pgvector:pg16` (PostgreSQL temporal en loopback/tmpfs) | 7.8 s | 0 | Contenedor aislado creado para la puerta; sin volumen del usuario. |
| `docker exec ... pg_isready` | 2.6 s | 0 | PostgreSQL temporal aceptando conexiones. |
| `DATABASE_URL=postgresql://...@127.0.0.1:55461/tesismcp_verifier .venv/bin/python backend/manage.py migrate --noinput` | no medido por separado | 0 | Migraciones hasta `0056` aplicadas únicamente a la base temporal. |
| `DATABASE_URL=postgresql://...@127.0.0.1:55461/tesismcp_verifier python3 scripts/verificar_proyecto.py` | 340.33 s | 0 | 8/8 controles; 316 pruebas; Grounded 9/9; migraciones sin pendientes; consistencia, higiene y auditoría adversaria aprobadas. |
| `docker rm --force tesismcp-verifier-pg-20261114` | 2.42 s | 0 | Contenedor temporal eliminado. |

La puerta acredita solo el código y pruebas locales presentes en el worktree. No prueba que el proveedor haya aceptado el PDF, ni mide el costo o recursos agregados del servicio cloud.

## 10. Recorrido Pages → API → Neon con PDF sintético (14/11/2026 UTC)

Esta actualización reemplaza los estados pendientes de carga que aparecen en las secciones históricas 3, 7 y 9. Se usó únicamente el usuario/proyecto de ensayo y el PDF sintético autorizado; no se usaron documentos académicos, la base activa ni SMTP real. No se activó facturación.

| Paso | Evidencia observada | Límite |
| --- | --- | --- |
| Despliegue Pages | Cloudflare reportó como exitoso el deployment Production `3e2d2976-4575-485a-9279-5fdb41d3f19c`. El proxy `_worker.js` publicado es JavaScript compilado válido (`node --check` local, exit 0) y mantiene el origen API fijo. | Una carga anterior etiquetó un bundle multipart como `_worker.js`; Cloudflare la marcó `failure` por sintaxis. Se identificó el formato equivocado, se compiló con `wrangler pages functions build --outdir`, y el deployment correcto pasó. El alias productivo no se dejó apuntando a ese intento fallido. |
| Carga y confirmación | Desde la sesión sintética del navegador se hizo PUT directo desde Pages y la API confirmó tamaño 606 B y SHA-256 `51cc294bb4a9dc6fda2d454b129db53c4b1c04ed71aeced82222e5005f77a298`. El registro de fuente fue creado/activado en la base sintética `purple-tree-66239154` / `br-bitter-paper-bfdmw0bd`; el storage es el proyecto separado `orange-cloud-03196308` / `br-gentle-mode-be1uo8cp`. El objeto final `uploads/1e/1e44eb97e8e24cf8bcaea61162bcc386.pdf` se listó en el bucket `tesismcp-corte1-documentos`, `private`, con tamaño 606 B. | El objeto no fue leído anónimamente con una prueba separada de credenciales; la privacidad del bucket se comprobó en configuración. No se probó restore remoto ni limpieza posterior de objetos de staging firmados. |
| Extracción PDF | La API procesó el ID específico `fa5f867a-88b5-4432-af16-86cbaedc39eb` mediante `POST /api/v1/projects/{project_id}/jobs/{job_id}/run-pdf-extraction`. PostgreSQL registró `PDF_EXTRACT`, `SUCCEEDED`, intento 1 y `extraction_state=EXTRACTED`. La interfaz mostró páginas 1/1 y un extracto en `physical_page=1`, texto `ENSAYO TESISMCP PAGINA FISICA 1`, SHA-256 `197d636e3a20b5a369597c34297a468c7190c34fbf951034c466c2ee9e6dc141`. La duración registrada en DB fue 1,873.58 ms. | La duración de DB no representa latencia completa del navegador, CPU ni RSS. Se probó un único PDF digital de una página, no escaneos, OCR, Office o PDF grande. |
| Reapertura original | La interfaz mostró `Abrir PDF original`; al abrirlo desde Pages, el endpoint autenticado devolvió HTTP 200. La ruta de servicio verifica el SHA-256 antes de responder. El objeto listado conserva tamaño 606 B y la fuente conserva el hash confirmado. | El registro de runtime Vercel informa streaming de cero bytes, por lo que ese campo no sirve como contador de payload; no se afirma verificación visual de renderizado del visor PDF ni un hash recalculado sobre la respuesta descargada. |
| Identidad y alcance | El proxy Pages → alias API respondió las rutas del trabajo y del original. El trabajo ejecutado fue el ID sintético exacto; no se lanzó el comando daemon ni un worker continuo. | No se ensayó acceso con una segunda cuenta/proyecto en cloud ni sustitución de la instancia API después de crear el archivo. La persistencia de sesión/proyecto probada en el corte G1 anterior no sustituye esa prueba con objetos. |

**Despliegue observado:** Cloudflare Pages deployment `3e2d2976-4575-485a-9279-5fdb41d3f19c`, Production, etapa final `success`, URL estable `https://tesismcp-g1-sintetico.pages.dev`. Los logs Vercel muestran HTTP 200 en la ejecución bajo demanda, lectura de estado y reapertura. El dashboard Cloudflare mostró 202/100,000 solicitudes y 0/200,000 eventos de observabilidad a nivel de cuenta; no son contadores atribuibles exclusivamente a este piloto. La consulta de cargos Vercel sigue devolviendo `404 costs_not_found`; el consumo/costo Vercel y Neon para el ensayo son **NO MEDIDOS**. No se afirma costo total de $0.

La ejecución bajo demanda llama el servicio documental compartido para un ID, dentro de la petición HTTP autenticada. No se desplegó un daemon: el CLI `--kind PDF_EXTRACT` puede reclamar cualquier PDF elegible de la base compartida y no ofrece aislamiento por proyecto. Un worker persistente, recuperación cloud, prueba de caída/lease en proveedor, restore remoto, limpieza de staging y prueba posterior a reemplazo de API permanecen pendientes. El flujo cloud cubierto aquí no incluye OCR, Office, Docling, GROBID, embeddings/búsqueda, correo ni exportaciones.

### Comandos locales y observaciones del proveedor

| Comando/acción | Duración disponible | Código/resultado |
| --- | ---: | --- |
| `pnpm build` en `TesisMCP` | 3.82 s de pared | exit 0; Vite generó el bundle `index-CZXqqnwy.js`. |
| `pnpm pruebas:proxy` en `TesisMCP` | 0.51 s | exit 0; 8/8 pruebas. |
| `wrangler pages functions build functions --outdir /tmp/tesismcp-pages-worker-out --project-directory . --build-output-directory dist --minify` | no medido | exit 0; emitió Worker JS puro de 10,978 B. |
| `node --check dist/_worker.js` | no medido | exit 0; el archivo solo referencia nombres de variables de entorno, no sus valores. |
| Deployment Cloudflare `3e2d2976-4575-485a-9279-5fdb41d3f19c` | 2 s entre creación y éxito reportadas por proveedor | Production, `success`. |
| Navegador: Pages → carga → job exacto → página 1 → abrir original | no medido como cronómetro extremo a extremo | Carga/estado/extracto visibles; job `SUCCEEDED`; endpoint de reapertura HTTP 200. |

La puerta integral y `git diff --check` se ejecutarán después de esta actualización documental, sobre PostgreSQL temporal aislado. Sus resultados no sustituyen las observaciones externas anteriores ni prueban capacidad/costo en la nube.

## 11. Sustitución de API y verificación del build Container (14/11/2026 UTC)

Esta sección actualiza el resultado de persistencia que quedó pendiente en la sección 10. Solo se usó el proyecto de ensayo, la sesión sintética y el PDF de 606 bytes. No se ejecutó otro trabajo PDF, no se usó la base activa, no se subieron documentos reales ni se habilitó facturación.

### Comparación de deployments

| Evidencia | Deployment funcional previo | Dos deployments fallidos | Canary aprobado antes de mover alias |
| --- | --- | --- | --- |
| ID | `dpl_wp5id4ktLbvvY3KJ96yLxcBqfQ96` | `dpl_ADwihSKzy6D2NpxNpbifjiowCjaC`, `dpl_3Jbj38MLyyrfacVpwMAcBVaJYxP6` | `dpl_BAPZDdSV19ME9WujGBL7PrJkiN17` |
| Fuentes | Contiene Dockerfile de Vercel; build Container | Cada uno recibió los mismos 24 archivos del deployment funcional, incluido `src/Dockerfile.vercel` | Se partió de la fuente funcional, con selección Container explícita |
| Build | Buildah 1.43.4, pasos de construcción y push de imagen | 44 ms y 60 ms; no hay Buildah, no se generaron archivos preparados y no aparece `out/container` | Buildah 1.43.4; 15 pasos, imagen publicada; `out/container` existe como `lambda` |
| `project.framework` | `null` | `null` | El campo del proyecto no se usó como diagnóstico; la petición de creación del canary fijó `projectSettings.framework=container` |
| Resultado | `READY` con contenedor | `READY` sin contenedor utilizable | `READY` con contenedor; creación a listo en 110.305 s y build reportado por Vercel como `[1m]` |

La evidencia no sostiene que faltara `Dockerfile.vercel` en los dos fallidos: sí llegó en ambos. El primer canary preparado con `rootDirectory="src"` falló en aproximadamente 1.4 s porque Vercel indicó literalmente que ese directorio no existe; no llegó a construir contenedor. Se corrigió el canary usando el root por defecto (`rootDirectory=null`) y `projectSettings.framework="container"`. Ese build sí generó la imagen y `out/container`. Por ello, la causa operativa comprobada para esta secuencia es que el despliegue debe seleccionar explícitamente el runtime Container; la mera presencia del Dockerfile y un `READY` no garantizan un artefacto. La hipótesis no depende de `project.framework=null`, valor que también se observó en el deployment funcional.

El repositorio ahora contiene [vercel.json](../../vercel.json) con `{"framework":"container"}` para que la selección del build forme parte de la fuente versionada. [Dockerfile.api](../../Dockerfile.api) define la imagen, [Dockerfile.vercel](../../Dockerfile.vercel) es el nombre de entrada de Vercel enlazado a ese archivo y [requirements-api.txt](../../requirements-api.txt) contiene las dependencias que la imagen instala. Estos cuatro archivos y este informe se añadieron explícitamente al índice Git; los demás cambios preexistentes no se agregaron. Todavía no se creó un commit ni se probó un despliegue construido desde un commit de Git.

### Respuestas HTTP directas y cambio de alias

La petición directa a la URL del deployment fallido `dpl_3J...` devolvió HTTP 404 con cuerpo de plataforma `NOT_FOUND`, `content-type: text/plain; charset=utf-8`, `server: Vercel` y `x-vercel-error: NOT_FOUND`. En contraste, las rutas directas del canary (`/api/v1/health/` y `/api/v1/auth/session/`) devolvieron HTTP 400 con cuerpo HTML `Bad Request (400)`, `content-type: text/html; charset=utf-8`, `X-Content-Type-Options: nosniff` y sin `x-vercel-error`. La misma respuesta 400 apareció al probar los hostnames dinámicos del deployment funcional anterior. Esto es rechazo de `ALLOWED_HOSTS` por Django para el hostname dinámico, no una respuesta 404 de Vercel; no se amplió el allowlist ni se incluyó un wildcard.

Una vez comprobados Buildah y `out/container`, el alias estable se promovió a `dpl_BAPZDdSV19ME9WujGBL7PrJkiN17`. La promoción quedó `completed`, la protección SSO continuó habilitada y no se cambió el bypass temporal autorizado. A través del alias estable, `/api/v1/health/` y `/api/v1/auth/session/` respondieron HTTP 200 en Django. No se registran tokens CSRF ni cookies en este informe.

### Persistencia después de sustituir la API

| Comprobación | Antes del reemplazo | Después del reemplazo | Resultado |
| --- | --- | --- | --- |
| Health por Pages | `instance_id=fde085affac84c44b3eeda5f35660a6d` | `instance_id=6693e800f431458daf58d6c3875d8a8d`; health `ok` | Cambió la instancia de API; el proxy Pages respondió desde la versión promovida. |
| Sesión sintética | Sesión previamente autenticada en navegador | `authenticated=true`, sesión del usuario sintético conservada | HTTP 200 por Pages; no se expone el identificador personal ni el token. |
| Proyecto y trabajo en PostgreSQL de ensayo | Ya existían antes del reemplazo | Proyecto `80ace5a0-9ae4-4972-874c-dfe6c0121815`; trabajo `fa5f867a-88b5-4432-af16-86cbaedc39eb`, tipo `PDF_EXTRACT`, estado `SUCCEEDED`, intento 1 | Mismos registros; no se repitió el trabajo. La base sigue en `purple-tree-66239154` / `br-bitter-paper-bfdmw0bd`. |
| Resultado académico | Fuente `cdddcf87-f167-415a-a7c3-d9a18fc73b55`; una página física | Página física 1, `TEXT_CHECKED`, texto `ENSAYO TESISMCP PAGINA FISICA 1`; SHA-256 del texto `197d636e3a20b5a369597c34297a468c7190c34fbf951034c466c2ee9e6dc141` | Se recuperó el mismo extracto y localizador físico. |
| Original en almacenamiento privado | Original de 606 bytes en Neon Object Storage sintético | Reabierto y descargado mediante Pages; `pdfinfo` confirma PDF 1.4 de una página; SHA-256 de los bytes recibidos `51cc294bb4a9dc6fda2d454b129db53c4b1c04ed71aeced82222e5005f77a298` | Tamaño y hash son idénticos al artefacto sintético confirmado al cargarlo. Se demostró persistencia de fila, extracto y objeto tras el reemplazo de la API. |

El proceso de descarga mediante la herramienta de navegador duró 404.219 s; la verificación local posterior con `stat`, `sha256sum` y `pdfinfo` terminó en 0.2 s y exit 0. El archivo descargado fue el sintético autorizado. La comprobación HTTP de la ruta de reapertura se hizo autenticada a través de Pages; el hash se calculó sobre el archivo descargado, no se infirió del contador de bytes de Vercel.

### Uso, límites y pendientes

- No hay una medida atribuible de CPU, memoria, transferencia o costo para esta ejecución. Vercel había respondido `404 costs_not_found`; Cloudflare mostró métricas agregadas de cuenta sin atribución a este corte. El costo sigue **NO MEDIDO** y no se afirma que el sistema completo funcione a $0.
- Esta prueba demuestra sustitución de API con estado persistido en dos servicios Neon independientes. No demuestra un respaldo/restauración coordinado de la base `purple-tree-66239154` y el bucket del proyecto `orange-cloud-03196308`.
- La URL directa dinámica responde desde Django con 400 por `ALLOWED_HOSTS`. El recorrido funcional usa el alias estable autorizado; corregir el hostname dinámico exigiría un cambio explícito de configuración y no fue necesario para el corte Pages → alias.
- El ensayo cubre solo una fuente PDF digital sintética de 606 bytes y una página. No valida concurrencia, OCR, archivos grandes, correo, workers persistentes, Office, Docling, GROBID, embeddings ni búsqueda.

### Comandos y acciones de esta actualización

| Comando/acción | Duración | Resultado |
| --- | ---: | --- |
| Comparación MCP de eventos, logs y archivos de los tres deployments | consultas individuales; no se conservó un cronómetro agregado | funcional con Buildah y `out/container`; dos `READY` sin artefacto; canary Container con artefacto |
| `vercel_create_deployment` de canary con `framework=container`, root por defecto | 110.305 s hasta `READY` | Buildah 1.43.4, 15 pasos, imagen publicada, `out/container` presente |
| `vercel_web_fetch_vercel_url` a los dos endpoints directos del canary y del deployment fallido | no medido | failed: HTTP 404 plataforma; canary: HTTP 400 de Django, no `x-vercel-error` |
| Promoción del alias estable y comprobaciones HTTP desde Pages | no medido como cronómetro único | promoción `completed`; health/session HTTP 200; proyecto, trabajo y página física persistieron |
| Descarga del original por navegador; `stat`, `sha256sum`, `pdfinfo` locales | 404.219 s + 0.2 s | descarga exitosa; 606 B, SHA-256 verificado, 1 página física |
