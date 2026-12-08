# Preparación y evidencia local del piloto G1

**Fecha del corte:** 12/11/2026 (UTC de proveedores). **Estado vigente:** frontend sintético publicado en Cloudflare Pages; además del recorrido anterior, se reasignó el alias API Vercel a un segundo deployment y la misma sesión/proyecto persistieron en Neon aunque cambió el `instance_id`. Vercel logs capturados registraron health/session/projects HTTP 200. Observabilidad y consumo son parciales; la cuota posterior a los despliegues y el costo siguen **NO MEDIDOS**. Solo datos sintéticos; no se usó la base activa ni documentos académicos reales, y no se envió email externo.

Los registros anteriores de esta bitácora son cortes históricos. La sección final **G1 — sustitución de API, observabilidad y consumo** contiene el estado vigente y reemplaza los pendientes históricos que indiquen que aún no se publicó Pages o que falta probar la persistencia tras el reemplazo.

## Alcance

G1 se aceptó parcialmente como ensayo sintético: navegador → Pages → API Django → Neon, inicio/cierre de sesión, CSRF, creación/listado de proyecto y persistencia después de sustituir el deployment API. La prueba no selecciona una topología de producción. La discrepancia previa entre `docker image inspect` (1,221,986,372 B con modelo) y `du` (252,140,347 B de volumen preparado) permanece en el [ensayo semántico](./ensayo_busqueda_semantica_2026-11-11.md); no se resolvió ni se usó para posponer el ensayo cloud.

La observación de cuenta que sigue corresponde al estado inicial, antes del consentimiento de acceso Vercel. Los resultados posteriores constan en la actualización al final.

La observación siguiente corresponde al estado inicial anterior a la publicación. El estado vigente consta en la actualización final.

El párrafo siguiente es el estado inicial de Neon, antes de migrar el esquema e insertar la cuenta sintética. La base permanece aislada.

## Corrección de `DATABASE_URL`

En [`backend/config/settings.py`](../../backend/config/settings.py#L195-L287), `postgres_database()` descartaba la consulta de la URL. Así `sslmode`, el certificado CA y opciones de conexión que entrega un proveedor no llegaban a Django/psycopg. Ahora:

- Convierte parámetros libpq permitidos a `OPTIONS`, incluidos `sslmode`, `sslrootcert`, `sslcert`, `sslkey`, `channel_binding`, `connect_timeout` y `application_name`.
- Acepta `conn_max_age` y `conn_health_checks` como opciones Django; deja `CONN_MAX_AGE=0` y health checks desactivados por defecto.
- Rechaza opciones desconocidas, parámetros repetidos/vacíos, puerto/consulta inválidos y `sslmode` inválidos en vez de ignorarlos silenciosamente.
- No cambia esquema, contrato HTTP/MCP ni crea una migración.

Las cinco pruebas unitarias están en [`test_database_url.py`](../../backend/thesis/tests/test_database_url.py). Además, la configuración real se probó contra `pgvector/pgvector:pg16` en Docker con `/var/lib/postgresql/data` montado como `tmpfs`, base `tesismcp_g1`, contraseña sintética, CA y certificado generados dentro del contenedor, SAN para `127.0.0.1`, y solo el puerto temporal publicado en loopback. La URL usó `sslmode=verify-full`, `sslrootcert`, `channel_binding=require`, `connect_timeout=5` y `application_name=tesismcp-g1-local`. Se aplicaron las migraciones de ensayo; `SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid=pg_backend_pid()` devolvió `(True, 'TLSv1.3', 'TLS_AES_256_GCM_SHA384')`. **No se conectó ni migró la base configurada del usuario.**

## Registro de comandos y resultados

| Comando/acción | Resultado medido | Tiempo | Salida |
| --- | --- | ---: | ---: |
| `python3 -m core.grounding.auditoria_cli` | 9/9 PDFs auditados, éxito 100% | 7.448 s real | 0 |
| `DJANGO_DEBUG=1 .venv/bin/pytest -q backend/thesis/tests/test_database_url.py` | 5 pruebas unitarias del parser aprobadas | 1.52 s de pared (0.07 s reportado por pytest) | 0 |
| `docker run ... pgvector/pgvector:pg16` con `--tmpfs /var/lib/postgresql/data`, TLS y puerto loopback | PostgreSQL 16.15 quedó listo en un contenedor aislado; certificados y datos temporales; no hay tamaño de imagen/cuota cloud implicados | 8.3 s en la llamada de arranque | 0 |
| `DATABASE_URL='postgresql://…?sslmode=verify-full&sslrootcert=…&channel_binding=require&connect_timeout=5&application_name=…' .venv/bin/python backend/manage.py migrate --noinput` | Migraciones del proyecto aplicadas solo a la base vacía de prueba | 19.415 s real | 0 |
| `.venv/bin/python backend/manage.py shell -c '… pg_stat_ssl …'` | Conexión confirmada con TLSv1.3 y cipher TLS_AES_256_GCM_SHA384 | incluido en la llamada anterior, sin desglose independiente | 0 |
| Conexión psycopg a la misma base con `sslmode=verify-full` y una CA sintética distinta | Rechazo esperado: `SSL error: certificate verify failed` | 5.8 s incluyendo arranque Python | 0 |
| Navegador: abrir `https://vercel.com/dashboard` | Redirección observable a login de Vercel; no se rellenaron formularios ni se transmitieron datos | 12.69 s | Bloqueo: sesión requerida |
| `python3 scripts/verificar_proyecto.py` con `DATABASE_URL` apuntando a la PostgreSQL temporal TLS | 8/8 controles, 301 pruebas; auditoría 9/9, Django check, migraciones, suite, higiene y consistencia | 423.52 s registrados por la puerta; 7m04.045s de pared (`time`) | 0 |

La primera copia de la CA mediante `docker cp` falló porque se generó en `tmpfs` del contenedor. Se corrigió exportando con `docker exec ... cat`; la aplicación después conectó y migró correctamente. Este fallo fue del arnés de prueba, no de Django ni de TLS. CPU, memoria pico y tamaño del contenedor de prueba no se midieron porque la aceptación de este corte era la semántica de conexión/TLS, no una prueba de rendimiento.

También hubo dos comandos de diagnóstico iniciales con el entorno incompleto: pytest sin `DJANGO_DEBUG=1` terminó con código 1 porque producción requiere `DJANGO_SECRET_KEY`, y la primera prueba negativa sin `PYTHONPATH=backend` terminó con `ModuleNotFoundError`. Se corrigieron los comandos y se repitieron: la suite específica pasó 5/5 y la conexión con CA ajena fue rechazada como se esperaba. No se cambió código por esos errores de invocación.

## Límites y condiciones oficiales revisados

- [Vercel Functions](https://vercel.com/docs/functions/limitations) publica para Hobby 2 GB/1 vCPU, 4 CPU-h, 360 GB-h de memoria, 1 millón de invocaciones y payload HTTP de 4.5 MB; Python Functions estándar tienen máximo de bundle de 500 MB sin comprimir. Con Fluid compute el máximo Hobby es 300 s; sin Fluid, 60 s.
- El [Container Runtime de Vercel](https://vercel.com/kb/guide/docker) admite Dockerfile y está en beta en todos los planes; sirve OCI como Functions y usa `$PORT`. El [registro VCR](https://vercel.com/changelog/vercel-container-registry-now-supports-2-gb-compressed-image-layers-new) publica 2 GB por capa comprimida y 15 GB por imagen total. [Large Functions de hasta 5 GB](https://vercel.com/changelog/vercel-functions-can-now-be-up-to-5-gb-in-package-size-7yAwSyCig0IQDXUIDistvS/eadf06d6c3) es otra beta, para bundles de Functions; no se ha confirmado que aplique a este contenedor. `docker image inspect` informa 1.22 GB sin comprimir, no el tamaño por capa OCI comprimida. El tamaño del volumen `du` de 252,140,347 B sigue discrepando y no se ha explicado. Ninguna cuenta o build/push Vercel fue probado.
- Los [Términos de Vercel](https://vercel.com/legal/terms) limitan Hobby a uso personal/no comercial y autorizan, para Hobby/trial Pro, entrenamiento de IA con contenido. Vercel documenta [opt-out en Team Settings → Data Preferences](https://vercel.com/changelog/updates-to-terms-of-service-march-2026): la selección tiene efecto inmediato hacia adelante. En Hobby no hay exclusión de ciertos usos de mejora de producto que no implican entrenamiento. La configuración real de la cuenta no se verificó; no subir documentos reales.
- [Neon Free](https://neon.com/blog/neon-free-plan-1-gb-per-project) publica 1 GB, 100 CU-h por proyecto/mes y autoscaling hasta 2 CU. La extensión vector, límites/pausa de la cuenta, consumo, TLS cloud, restauración y cobro no se probaron.
- [Cloudflare Pages Free](https://developers.cloudflare.com/pages/platform/limits/) publica 500 builds/mes, una build concurrente, timeout de build de 20 minutos, hasta 20 000 archivos estáticos de 25 MiB cada uno y 100 dominios personalizados por proyecto. [Pages Functions](https://developers.cloudflare.com/pages/functions/pricing/) consumen el cupo Workers Free compartido con Workers: [100 000 solicitudes/día, 10 ms de CPU por petición HTTP, 128 MiB por isolate y 50 subrequests](https://developers.cloudflare.com/workers/platform/limits/); la carga HTTP entrante en Free tiene máximo de 100 MB. La documentación de routing aclara que las solicitudes estáticas son ilimitadas si no invocan Functions. El [`_routes.json`](../../TesisMCP/public/_routes.json) local invoca solo `/api/*`; esto no es una medición del contador cloud.
- [Vercel confirmó públicamente](https://vercel.com/changelog/deploy-a-container-from-a-plain-dockerfile) que `Dockerfile.vercel` prevalece sobre la detección Django/framework para el Container Runtime. Ese runtime corre sobre Functions y su uso es medido; la [página de límites](https://vercel.com/docs/functions/limitations) inspeccionada publica 2 GB/1 vCPU para Hobby con Fluid y un máximo Hobby de 300 s con Fluid compute, además del límite de 4.5 MB para solicitud y respuesta HTTP. Por ello, Pages Free no resuelve el límite de payload de una API Vercel: las subidas grandes deben usar la carga directa al storage con URL firmada (cuya compatibilidad/CORS remotos siguen **NO PROBADOS**) y las exportaciones grandes deben salir de la respuesta API.
- Cloudflare indica en su página pública de [IA responsable](https://www.cloudflare.com/en-ca/trust-hub/responsible-ai/) que no usa contenido de cliente para entrenar LLMs. Esto no sustituye los términos del servicio, el DPA ni el análisis de la cuenta concreta. En Vercel, los Términos actualizados el 19/10/2026 restringen Hobby a uso personal/no comercial y permiten entrenamiento sobre contenido; el opt-out de entrenamiento debe verificarse en Data Preferences. No se enviarán documentos académicos reales a Hobby.
- La cuenta Vercel está en Hobby y muestra uso de cuenta, sin invoice; la opción de entrenamiento de Data Preferences quedó apagada. La cuenta Cloudflare está en Workers Free, con el panel del día en 0/100 000 requests y 0/200 000 eventos, y el proyecto Pages de ensayo está vacío. Neon es Free; el proyecto aislado quedó en PostgreSQL 16, 0 tablas públicas y consumo reportado 0. No se inspeccionaron todas las condiciones contractuales ni elegibilidad académica, ni se desplegó el API.

Las publicaciones son límites generales. Las capturas del panel son observaciones puntuales de cuenta, no garantías de consumo futuro. No se activó facturación ni se aceptaron términos nuevos. No se probó aún el cargo de un deployment real, el build de Container Runtime ni el modo de fallo de Pages al agotar cuota.

## Pendiente para completar G1 después del despliegue del API

1. El usuario debe cargar y publicar manualmente /tmp/tesismcp-pages-direct-upload-20261111.zip. Tiene 207 529 B, 20 archivos y SHA-256 8492a4424d73146f77745b4cc0a972f14dbab4c4d6d7ad9403202af6ab627da4.
2. Tras publicar Pages, ejecutar en navegador login, POST CSRF negativo/positivo, crear/listar un proyecto ficticio, reiniciar API, comprobar persistencia y cerrar sesión.
3. Confirmar que proxy Pages alcanza el alias estable mediante el bypass cifrado y anotar cookies, headers y contadores reales de Workers.
4. Revisar el uso/costo de Vercel después del deployment; la API de cargos respondió 404 costs_not_found, así que el coste es NO MEDIDO.
5. SMTP externo y worker de correo siguen apagados. El usuario autorizó `smtp.example.com` solo como marcador de configuración en el API sintético; no se inició el worker ni se envió correo.
6. Antes de datos reales, revisar elegibilidad académica y privacidad. No usar DB activa ni archivos reales.
## Nuevo corte: selección explícita de imagen y proxy Pages local

**Alcance del corte:** preparar Vercel y Cloudflare Pages sin iniciar sesión, usar credenciales cloud ni transmitir datos a proveedores. Se añadieron el selector [`Dockerfile.vercel`](../../Dockerfile.vercel), que apunta a la imagen API [`Dockerfile.api`](../../Dockerfile.api), y la Function [`TesisMCP/functions/api/[[path]].js`](../../TesisMCP/functions/api/%5B%5Bpath%5D%5D.js). La regla [`_routes.json`](../../TesisMCP/public/_routes.json) incluye `/api/*` y no incluye rutas estáticas. El proxy usa un origen HTTPS fijo configurado por `TESISMCP_API_ORIGIN` (HTTP se acepta solo para loopback local), transmite el cuerpo en streaming, limita rutas y métodos, elimina cabeceras hop-by-hop y también los campos nominados por `Connection`, no sigue redirecciones, permite solo redirecciones al mismo origen dentro de `/api`, separa `Set-Cookie`, elimina `Domain` y fuerza respuestas privadas sin caché. La API externa debe seguir validando CSRF, sesión y host/origen; el proxy no sustituye esos controles.

### Evidencia y aceptación

| Comando/acción | Resultado | Tiempo | Salida |
| --- | --- | ---: | ---: |
| `python3 -m core.grounding.auditoria_cli` | 9/9 documentos PDF verificados antes de editar este corte | 11.82 s | 0 |
| `pnpm --dir TesisMCP install --frozen-lockfile` | Dependencias fijadas instaladas; incluidas reglas de scripts necesarias para esbuild/Workerd | 11.24 s | 0 |
| `pnpm --dir TesisMCP run pruebas:proxy` | 7/7 pruebas del proxy: origen, rutas/métodos, streaming, cabeceras de salto y nominadas por `Connection`, cookies múltiples con `Expires`, caché, redirecciones y errores genéricos | 1.10 s | 0 |
| `pnpm --dir TesisMCP run build` | Vite produjo `dist/` y `dist/_routes.json`; 77 módulos | 6.82 s de pared; Vite 2.29 s | 0 |
| `pnpm --dir TesisMCP run analizar` | TypeScript sin errores | 22.34 s | 0 |
| `docker build --pull=false --file Dockerfile.vercel --tag tesismcp-g1-api:local .` | La salida cargó explícitamente `Dockerfile.vercel`; imagen local sin modelo de embeddings, usuario no-root y comando Gunicorn | 94.98 s | 0 |
| `docker image inspect tesismcp-g1-api:local` | Tamaño OCI local sin comprimir informado por Docker: 749,049,717 bytes; no es tamaño comprimido de carga por capa | lectura inmediata | 0 |
| `python backend/manage.py migrate --noinput` con PostgreSQL 16 temporal en `tmpfs` | Migraciones hasta `0055` en la base aislada | 24.51 s | 0 |
| `wrangler pages dev dist ... --binding TESISMCP_API_ORIGIN=http://127.0.0.1:8001` | Pages local, sin cuenta, recibió `/` estático y encaminó `/api/v1/auth/session/`; `GET /` 200 (0.173 s), endpoint sesión 200 | sesión de ensayo | 0 |
| `curl GET /api/v1/auth/session/` pasando por Pages al contenedor `tesismcp-g1-api` | Smoke test de la imagen Docker API con la base temporal: 200 | 2.404 s | 0 |
| Navegador por Pages local → Django `runserver` en host → PostgreSQL temporal | Login, logout, creación de proyecto sintético, reinicio de Django y persistencia de sesión/proyecto comprobados | ensayo manual; no instrumentado | correcto |
| Navegador por Pages local → imagen `tesismcp-g1-api` → PostgreSQL temporal | Segundo recorrido: login, CSRF aceptado por los POST de la interfaz, creación de proyecto sintético, reinicio del contenedor API, recarga con sesión y proyecto persistidos, y logout | ensayo manual; no instrumentado | correcto |
| HTTP local a través de Pages: `GET /api/v1/auth/session/` y `POST /api/v1/auth/login/` sin token CSRF | sesión 200; POST sin token rechazado por Django con 403 | 0.086 s y 0.105 s | 0 |
| `python3 backend/manage.py migrate --noinput` contra `tesismcp_gate` en PostgreSQL/`tmpfs` | Preparación previa a la puerta; aplicadas migraciones hasta `0055` solo en la base temporal | 52.14 s | 0 |
| `python3 scripts/verificar_proyecto.py` con `DATABASE_URL` en `127.0.0.1:55432/tesismcp_gate` | 8/8 controles; 301 pruebas; 9/9 PDF, `check`, migraciones, higiene, consistencia y auditoría adversaria aprobados | 657.75 s de pared (656.95 s medidos por el gate; pytest 615.59 s) | 0 |
| Repetición final de `python3 scripts/verificar_proyecto.py` sobre el proxy con cabeceras nominadas por `Connection` | 8/8 controles; 301 pruebas; 9/9 PDF, `check`, migraciones, higiene, consistencia y auditoría adversaria aprobados | 521.74 s de pared (521.04 s medidos por el gate; pytest 494.21 s) | 0 |

El primer recorrido completo usó Django `runserver`; el segundo pasó por la imagen Docker API. Ambos se conectaron solo al PostgreSQL temporal. El POST negativo sin CSRF recibió 403 y el navegador inició sesión y creó el proyecto con la protección CSRF activa. No se midió el número real de invocaciones facturables de Cloudflare, CPU/RSS del API en esta vuelta ni el tamaño comprimido OCI por capa. Que las rutas estáticas no coincidan con `include: ["/api/*"]` es evidencia de configuración local; no es un contador de consumo del proveedor.

La primera invocación de Pages dev sin permisos de red del entorno de ejecución falló al enumerar interfaces (`uv_interface_addresses`); se inició localmente con los permisos de ejecución necesarios y no se usó autenticación cloud. El arnés del proxy inicialmente creó una petición Fetch `TRACE`, que Node rechaza antes de llegar al proxy; la prueba se corrigió para simular esa petición y verificar el 405 esperado. En la recarga del navegador tras reiniciar el contenedor, el primer selector de espera del guion visual no encontró el título por coincidencia estricta; una inspección DOM posterior mostró el título y todo el proyecto persistidos. Luego la prueba siguió hasta logout. Son fallas de los arneses/selectores corregidas por inspección; la suite proxy final pasó 7/7.

### Variables, despliegue y reversión

Configuración preparada, sin valores secretos documentados:

| Variable | Uso | Regla |
| --- | --- | --- |
| `TESISMCP_API_ORIGIN` | Origen fijo del API Django para la Function Pages | Obligatoria en Pages; URL HTTPS en despliegue. HTTP se permite solo en loopback durante el ensayo. |
| `DJANGO_SECRET_KEY` | Firma de sesiones/CSRF | Secret store del runtime API; nunca en el frontend ni en el repositorio. |
| `DATABASE_URL` | PostgreSQL del API, con parámetros TLS admitidos | Secret store; usar TLS validado y base aislada para el piloto. |
| `DJANGO_ALLOWED_HOSTS` | Hosts de la API | Incluir exclusivamente el hostname del servicio API. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Orígenes HTTPS del frontend Pages | Incluir solo hostname(s) concretos del piloto. |
| `TESISMCP_URL_APLICACION` | URL pública para enlaces/callbacks de aplicación | Valor HTTPS del proyecto Pages después de asignar dominio. |
| `TESISMCP_EMAIL_*` | Transporte/outbox de correo | Probar con SMTP de ensayo o deshabilitado; no poner credenciales en Git. |
| `DJANGO_TRUST_PROXY_SSL` | Confiar en la marca HTTPS del ingress | Activarla solo después de validar que el proxy sanea la cabecera de protocolo y el runtime no acepta tráfico directo no confiable. |

Para despliegue, configurar primero `TESISMCP_API_ORIGIN` en Pages y las variables de Django en el servicio API, desplegar el API y luego Pages apuntando a ese origen; verificar health, cookies, CSRF y rutas autenticadas con datos sintéticos. Reversión preparada: reactivar la versión Pages previa y su origen API previamente funcional; revertir la imagen API y volver a apuntar `TESISMCP_API_ORIGIN` a la versión anterior. No se probó la reversión en proveedor. No hay dependencias de credenciales cloud en el build local.

### Riesgos y estado

- **Código local:** proxy y reglas de rutas probados 8/8 en la ejecución actual; build TypeScript/Pages pasa; imagen API construida. La suite no equivale a deployment Pages.
- **Navegador local:** login/logout, POST aceptado con CSRF, POST sin CSRF rechazado (403), creación de proyecto y persistencia de sesión/proyecto tras reiniciar el contenedor API, todo detrás del proxy Pages y contra PostgreSQL temporal.
- **Integración externa:** build Vercel real y deployment READY; GET de sesión anónima 200 en alias estable y OpenAPI 200. Neon migrada hasta 0055; un user sintético, 0 proyectos/jobs. Pages guarda el origen API y bypass temporal cifrado, pero espera carga y Deploy manuales; login cloud aún no probado.
- **Servicio gratuito:** Cloudflare Workers Free, Vercel Hobby y Neon Free confirmados. Billing Vercel posterior al deployment es NO MEDIDO por respuesta 404; no afirmar que el uso completo cueste $0.
- **G1:** API y Neon probadas parcialmente con sintéticos; Pages pendiente de carga y Deploy manuales. Faltan login/CSRF/proyecto/reinicio en nube y medición de cargos/invocaciones.

## Actualización después de la autorización G1 (11/11/2026, hora local)

### Vercel API

El acceso MCP al equipo janr quedó autorizado. Se creó tesismcp-g1-api-sintetica con SSO de Vercel activo. El API se desplegó con target Production en el proyecto sintético, con variables de ensayo y sin documentos. Vercel reportó READY. Entre createdAt 1794457777091 y ready 1794457849267 transcurrieron 72.176 s. El build ejecutó la construcción Docker y Gunicorn.

Desde el navegador de la cuenta, el alias estable https://tesismcp-g1-api-sintetica.vercel.app respondió 200 a GET /api/v1/auth/session/ con authenticated=false y token CSRF; /api/v1/docs y /api/v1/openapi.json también respondieron 200. Runtime logs confirmaron los códigos. El hostname individual del deployment devuelve 400 porque no está en DJANGO_ALLOWED_HOSTS; Pages usa el alias estable. No se hizo login ni POST cloud.

La imagen no contiene FastEmbed descargado durante runtime. Tamaño OCI comprimido por capa, memoria pico y coste no se midieron. La API de cargos Vercel respondió 404 costs_not_found. Los logs Hobby muestran proceso Gunicorn y requests, pero no sustituyen una factura.

### Neon sintético

Proyecto purple-tree-66239154, branch br-bitter-paper-bfdmw0bd, independiente de la base local. Django aplicó migraciones hasta 0055; hay 78 tablas públicas y pgvector. Lectura SQL posterior verificó users=1, projects=0 y document_jobs=0. La cuenta g1-smoke@example.invalid es ficticia y sin permisos administrativos. Neon reportó al 12/11 04:35 UTC: 219 s compute, 864 s activo, 679 B transferidos, 0 B escritos y 0 storage-byte-hours. Son contadores, no precio.

### Cloudflare Pages y paquete pendiente

No hay servidor Cloudflare MCP en este entorno; se usó el navegador autenticado. Settings → Production muestra TESISMCP_API_ORIGIN con el alias estable y TESISMCP_VERCEL_PROTECTION_BYPASS como Secret cifrado. SSO de Vercel sigue activo. Pages no tiene deployment; `nodejs_compat` quedó descartado y sin guardar. El usuario confirmó que cargará manualmente el ZIP preparado y pulsará Deploy; esa acción todavía no se ha observado.

El ZIP preparado está en /tmp/tesismcp-pages-direct-upload-20261111.zip, 207 529 bytes, 20 archivos, SHA-256 8492a4424d73146f77745b4cc0a972f14dbab4c4d6d7ad9403202af6ab627da4. No se subió: el usuario hará la carga manual y pulsará Deploy site.

### Límites oficiales consultados

- Cloudflare Pages Free: 500 builds/mes, una build simultánea, timeout 20 min, 20 000 archivos de hasta 25 MiB. Workers Free: 100 000 requests/día, 10 ms CPU, 128 MiB/isolate, 50 subrequests y body HTTP entrante máximo 100 MB.
- Vercel Hobby: 2 GB/1 vCPU, máximo 300 s con Fluid; 4 CPU-h, 360 GB-h de memoria y 1 M invocaciones incluidos según documentación. Container Runtime está en beta y el coste de este deployment es NO MEDIDO.
- Neon Free: 1 GB/proyecto, 100 CU-h mensuales, autoscaling máximo 2 CU, 10 branches y restore hasta 6 h. Este ensayo configura 0.25 CU.
- Son cuotas publicadas, no capacidad ni precio medidos para TesisMCP. Presupuesto solicitado $0; no se afirma que el uso actual/futuro sea gratuito.

### Evidencia externa

| Acción | Resultado |
| --- | --- |
| Vercel deployment events/get_deployment | Dockerfile ejecutado; READY; createdAt→ready 72.176 s |
| Navegador a alias estable /api/v1/auth/session/ | Vercel runtime logs registran GET 200 y sesión anónima con CSRF |
| Navegador a /api/v1/docs y /api/v1/openapi.json | Runtime logs con 200 y 200; /api/docs dio 404 por ruta incorrecta |
| Neon describe_project y consultas SQL | 78 tablas, pgvector, migración 0055, 1 user sintético, 0 proyectos/jobs |
| Vercel list_billing_charges | 404 costs_not_found; costo posterior NO MEDIDO |
| Cloudflare Pages Settings → Production | Origin visible; bypass Secret/Value encrypted; sigue sin deployment a la espera de carga manual |

### Corte operativo posterior (12/11/2026)

Se comprobó el estado de Pages y del API tras preparar el ZIP para carga directa. En Pages, el proyecto sintético sigue sin versión publicada; se guardaron `TESISMCP_API_ORIGIN=https://tesismcp-g1-api-sintetica.vercel.app` y `TESISMCP_VERCEL_PROTECTION_BYPASS` como secreto cifrado. Vercel conserva SSO. Se descartó `nodejs_compat`; no quedó una modificación de compatibilidad sin guardar. Cloudflare MCP no aparece entre las herramientas disponibles, así que estas comprobaciones se hicieron en el navegador autenticado.

El ZIP que el usuario cargará manualmente es `/tmp/tesismcp-pages-direct-upload-20261111.zip`: 20 archivos, 207 529 bytes, SHA-256 `8492a4424d73146f77745b4cc0a972f14dbab4c4d6d7ad9403202af6ab627da4`. Contiene el frontend, la Function `/api/*` y `_routes.json`; no contiene credenciales. El usuario realizará la carga y pulsará Deploy. No se inició otra publicación.

La API Vercel estable respondió 200 en sesión anónima, documentación y OpenAPI; autenticación y POST desde Pages no están probados. La API de cargos devolvió `404 costs_not_found`; coste posterior al deployment **NO MEDIDO**. Neon solo contiene una cuenta ficticia y cero proyectos/trabajos. `smtp.example.com` es un marcador autorizado: no hay worker ni envío SMTP.

Siguen pendientes la ruta E2E Pages → API → Neon, login/logout, CSRF aceptado/rechazado, alta y listado de proyecto, persistencia después de reiniciar API, contadores de invocación y reversión cloud. El objetivo A–G permanece abierto.

| Evidencia del corte | Resultado | Tiempo | Código/estado |
| --- | --- | ---: | ---: |
| Vercel deployment y runtime logs | Dockerfile ejecutado; READY; sesión anónima, docs y OpenAPI con 200; hostname único no permitido recibió 400 | createdAt→ready 72.176 s; latencia individual **NO MEDIDO** | confirmado por proveedor |
| API de cargos Vercel | `404 costs_not_found`; coste posterior al despliegue no disponible | no aplica | 404 |
| Cloudflare Pages Settings → Production | Origen guardado, bypass como Secret cifrado, SSO upstream activo, sin versión publicada | observación UI, no instrumentada | sin Deploy |
| ZIP Pages preparado | 20 archivos, 207 529 bytes, SHA-256 indicado arriba; sin secretos | cálculo local, no cronometrado | 0 |
| ZIP Direct Upload | 207 529 B, 20 archivos, SHA-256 indicado arriba; preparado, no cargado |

El objetivo A–G sigue abierto. G1 solo se aceptará tras publicar Pages, completar en navegador login, CSRF, proyecto y persistencia tras reinicio, logout y medir consumo/costo disponible. No se probó SMTP externo, worker de correo, S3 remoto ni worker documental cloud.

## Publicación y recorrido cloud observado (12/11/2026)

Este corte sustituye el estado «Pages pendiente» de los apartados históricos anteriores. La documentación oficial de [Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/) indica que la carga por panel no compila el directorio `functions/`; admite un `_worker.js` ya compilado. Por eso se ejecutó `wrangler pages functions build`, se colocó su `index.js` como `dist/_worker.js` y se empaquetaron los estáticos con `_routes.json`. El ZIP publicado fue `/tmp/tesismcp-pages-compiled-20261112.zip`: 20 archivos, 205 196 B, SHA-256 `98e5a0099fc7b86f9fff198c3dac6c40d7392123acd3ad9b59485d8b3bf131ae`. El archivo no contiene credenciales. El ensayo local con Wrangler sirvió `/` y encaminó `/api/v1/auth/session/` a un API ficticio.

Con autorización expresa del usuario se cargaron los 20 archivos y se pulsó «Deploy site». Cloudflare confirmó `success` para el deployment de producción `6cd5fffd-f4f2-4eb8-b616-1783d549dd6f`, publicado en [tesismcp-g1-sintetico.pages.dev](https://tesismcp-g1-sintetico.pages.dev). Su alias de deployment es `6cd5fffd.tesismcp-g1-sintetico.pages.dev`.

En el navegador público, la aplicación abrió `/acceso`; `GET /api/v1/auth/session/` devolvió sesión anónima y token CSRF a través de Pages. Se creó una segunda cuenta exclusivamente ficticia, `g1-browser-20261112@example.invalid`, sin permisos de staff/superusuario, en la Neon aislada. El login desde la interfaz abrió `/proyectos`; la interfaz creó el proyecto ficticio `f927b0ed-d802-40b2-94b8-42f54b181aac` con rol `OWNER`. Tras recargar el navegador se conservó la sesión y se mostró el mismo proyecto. Una consulta de solo lectura a Neon confirmó ID, nombre, título, rol y usuario. El botón «Cerrar sesión» volvió a `/acceso`. Un POST independiente a `/api/v1/auth/login/`, sin CSRF, devolvió 403 y el cuerpo indicó fallo de verificación CSRF.

| Verificación | Resultado | Código/estado |
| --- | --- | --- |
| `python3 -m core.grounding.auditoria_cli` antes de editar | 9/9 documentos físicos | 0 |
| `pnpm run analizar`, `pnpm run pruebas:proxy`, `pnpm run build` | TypeScript correcto, proxy 8/8, build Vite correcto | 0 en cada comando |
| `wrangler pages functions build` y smoke local Pages | `_worker.js` compilado; `/` y `/api/v1/auth/session/` respondieron 200 con API ficticio | 0 |
| Panel Cloudflare y consulta Pages API | 20/20 archivos; deployment de producción `success` | confirmado |
| Navegador público y consulta Neon | Login, creación, lectura tras recarga, fila `project` y logout | confirmado |
| POST sin CSRF al login público | Django rechazó con «La verificación CSRF ha fallado» | HTTP 403 |

**Límites:** no se reinició el proceso Vercel ni se probó la persistencia después de ese evento. Recargar el navegador solo prueba una nueva lectura con la sesión actual. No se midieron contadores facturables posteriores, memoria, CPU ni costo; tampoco se probaron SMTP externo, storage remoto, OCR, GROBID o trabajadores cloud. El sitio sintético está públicamente accesible y Vercel conserva SSO; el bypass cifrado de Pages sigue activo para este piloto. El objetivo global A–G continúa abierto.

## G1 — sustitución de API, observabilidad y consumo (12/11/2026 UTC)

Esta sección supersede el pendiente de persistencia que aparece en cortes históricos anteriores. No reemplaza los límites de la prueba: todas las filas y consultas cloud usan cuentas/proyectos sintéticos; no se usaron documentos académicos reales, la base activa local, correo externo ni objetos reales.

### Cambio local y ensayo de sustitución

Se añadió a [`backend/config/urls.py`](../../backend/config/urls.py#L20-L54) el ID aleatorio del proceso, instante de inicio y uptime monotónico en `/health/` y `/api/v1/health/`. La vista conserva la comprobación de conexión a PostgreSQL y responde 503 si falla. [`test_estado.py`](../../backend/thesis/tests/test_estado.py#L1-L30) comprueba ambas rutas, formato de campos y fallo DB. El [ensayo local](../../scripts/ensayo_reinicio_api_local.sh) inicia un PostgreSQL/pgvector desechable en `tmpfs`, migra solo esa base, inicia Django, crea usuario/proyecto ficticios, inicia sesión por CSRF, sustituye el proceso API y vuelve a leer con el mismo cookie jar.

| Comando/acción | Resultado | Tiempo | Salida |
| --- | --- | ---: | ---: |
| `python3 -m core.grounding.auditoria_cli` | 9/9 PDFs físicos aprobados antes de esta ronda de ediciones | 22.85 s | 0 |
| `tar -czf /tmp/tesismcp_g1_global_update_prechange_20261112.tar.gz ...` | Respaldo previo de código y tres documentos; SHA-256 `2a25cce18b4302d75c2478c0d1a9056199943515bb5e46b47889eb797b2c5e20`; listado de seis archivos comprobado con `tar -tzf` | <1 s por comando | 0 |
| `./scripts/ensayo_reinicio_api_local.sh` | Sesión y proyecto sintéticos persisten después de reemplazar Django; nuevo `instance_id`; mismo contenedor PostgreSQL temporal | 35.43 s; migración 16.428 s; arranques 1.421 s y 1.669 s | 0 |

El ensayo local no escribe en la base configurada del usuario. La cookie se guarda temporalmente y el script borra contenedor/directorio al salir. El resultado comprueba persistencia por DB y firma estable de sesión; el ID de proceso cambia como se espera al sustituir API.

### Sustitución real del deployment con datos sintéticos

Se conservó la protección SSO de Vercel. El deployment previo `dpl_BkhSzmWYbjpW1UGdEcyvSPBWZNWU` se reemplazó por `dpl_57x1p65P5YoAxuexRQfXq1p1xBoH` en el alias estable `tesismcp-g1-api-sintetica.vercel.app`; ambos eran `Production` del proyecto sintético. El segundo pasó a `READY` en 74.712 s entre `createdAt` y `ready`. No se cambió la base asignada: es Neon Free aislada `purple-tree-66239154`, branch `br-bitter-paper-bfdmw0bd`, PostgreSQL 16.

Después de la reasignación, Pages → API → Neon devolvió HTTP 200 para `/api/v1/health/`, `/api/v1/auth/session/` y `/api/v1/projects`. Se reutilizó el cookie jar de login previo; la sesión siguió autenticada y el proyecto `6ab60c25-956b-43a6-8be7-8d208c8006c5` apareció con el mismo ID. `instance_id` cambió de `b9f0ee2da8c345f7943f054e735640af` a `5ce8e0a8e97249e88f079634f6cc630a`. Una consulta SQL de solo lectura encontró exactamente dos filas en `public.project`, tres en `public."user"`, y `pg_database_size` devolvió 14,254,080 bytes a las 17:17:19 UTC. No se guardó ni publicó el valor de ninguna cookie.

| Acción/fuente | Resultado | Tiempo/ventana | Código/estado |
| --- | --- | ---: | ---: |
| Vercel `get_deployment` del segundo deployment | `READY`, tipo `LAMBDAS`, target `Production`, alias estable asignado, región `iad1` | 74.712 s desde `createdAt` hasta `ready` | proveedor confirmó READY |
| Vercel runtime logs, consulta `since=30m` | Health 200, sesión 200, projects 200; la sesión/proyecto se consultaron aproximadamente a las 15:04 UTC; logs también muestran arranque y terminación de instancias Gunicorn | ventana de 30 min consultada a las 15:12 UTC | herramienta devolvió registros |
| Vercel runtime logs, consulta `since=60m` | Rechazada porque la ventana excede la retención de Hobby; no equivale a cero eventos | intento en el mismo corte | HTTP 400 `bad_request` |
| Vercel `list_billing_charges` | `404 costs_not_found`; no se recibió un importe | lectura en este corte | 404; costo **NO MEDIDO** |
| Cloudflare MCP `whoami` y `GET /accounts` | Identidad de perfil disponible; la ruta de cuentas devolvió lista vacía, sin datos de uso | lectura en este corte | API success, `total_count=0`; no inferir uso cero |
| Cloudflare dashboard, snapshot anterior a las últimas solicitudes de prueba | 26/100,000 requests, 0 errores, 26 subrequests; P50 0.205 s, P75 0.433 s, P99 1.016 s; no se refrescó tras el segundo deployment | periodo del panel de 24 h al momento de lectura; hora exacta no capturada | captura histórica, cuota actual post-prueba **NO MEDIDA** |
| Neon `describe_project` | `free_v3`, PostgreSQL 16, región `aws-us-west-2`, límite de DB 1 GiB, max compute 0.25 CU; 1,474 s compute, 5,828 s activo, 291,075 B transferencia, 0 B escritos y 0 storage-byte-hours | actualización del proveedor 17:15 UTC | datos/contadores, no precio |
| Neon SQL de solo lectura | 14,254,080 B; 2 proyectos; 3 usuarios | 17:17:19 UTC | resultado presente |

### Reconsulta de estado de cuentas (12/11/2026, 17:33 UTC)

La lectura MCP de Vercel confirmó que el deployment `dpl_57x1p65P5YoAxuexRQfXq1p1xBoH` sigue `READY`, en target Production y con los alias estables asignados; `get_project` confirmó SSO activo. La consulta de cargos volvió a fallar con `404 costs_not_found`. En Cloudflare, `whoami` funcionó pero `GET /accounts` devolvió `total_count=0`; por tanto, el MCP existe y está autenticado, pero este acceso no puede leer la cuenta ni refrescar uso. El intento de consulta de runtime logs para `since=1h` indicó que los eventos del ensayo exceden la retención Hobby; no lo interpreto como ausencia de peticiones. El navegador integrado no abrió el dashboard en esta reconsulta. El último contador Cloudflare disponible sigue siendo la captura histórica 26/100,000 de la tabla anterior; invocaciones actuales, cuota posterior al despliegue y costo quedan **NO MEDIDOS**.

Los registros de Vercel solo se conservaron una hora en Hobby. En la captura de dashboard de equipo previa a estos deployments figuraban 35 invocaciones/1 M, 58 s CPU activa/4 h, 1.5 GB-h memoria/360 GB-h, 278.19 kB transferencia de salida/100 GB, 70.1 kB origin transfer/10 GB, 52 CDN requests/1 M y 2 MB de almacenamiento de deployment; no se pudo actualizar esa captura después de las dos builds. No es una medición atribuible únicamente al proyecto ni un costo.

La llamada de cargos de Vercel no entrega importes y la lectura de cuentas Cloudflare disponible no entrega métricas. Para Neon, los contadores son unidades de uso sin moneda. Con estos datos no se puede afirmar que el hosting de la aplicación cuesta $0 ni predecir el siguiente ciclo.

### Opciones por función y siguiente corte

El [plan de nube](./plan_adaptacion_nube_costo_cero_2026-11-09.md#evaluación-por-responsabilidad-12112026) incorpora los límites oficiales actuales y el mapa API, PostgreSQL, objetos, correo, colas/workers, PDF/Office, OCR, Docling/GROBID, embeddings/búsqueda y exportaciones. La opción de menor costo/riesgo para seguir es un ensayo **Neon Object Storage** privado porque el adaptador Django S3 ya pasó localmente. Neon documenta 5 GB/proyecto Free, pero el proyecto actual está en `aws-us-west-2` y los objetos solo están en cuatro regiones distintas. No se creó un proyecto nuevo ni un bucket: para continuar hace falta autorización explícita para crear un recurso sintético en región compatible. Cloudflare R2 tiene cuota publicada, pero exige checkout de suscripción y método de pago con posible preautorización, así que no se selecciona para el presupuesto actual.

El objetivo global A–G permanece abierto. No se ha probado en nube almacenamiento de usuario, correo, worker documental/IA, OCR, Office, Docling, GROBID, indexación semántica ni exportación grande. No se ha probado restauración remota ni el sistema completo a costo cero.

### Corte de archivos sintéticos (13/11/2026, America/Lima)

Este corte actualiza la recomendación histórica anterior: sí se creó en la cuenta Neon Free un proyecto aislado en región compatible con Object Storage y un bucket `private` vacío. La prueba local del recorrido Storage → `DocumentJob.PDF_EXTRACT` → extracto con página física → descarga original, y la restauración aislada DB+objetos, se documentan en [ensayo_corte0_corte1_storage_neon_2026-11-13.md](./ensayo_corte0_corte1_storage_neon_2026-11-13.md). TesisMCP todavía no está configurado para usar el bucket ni subió archivos allí.

La revisión automática rechazó transferir la nueva credencial S3 al proyecto Vercel Production porque la aprobación previa solo cubría `DATABASE_URL`. No hubo Deploy nuevo, SSO sigue activo, el bucket remoto permanece vacío y el costo/consumo de este corte es **NO MEDIDO**. La ruta cloud browser → API → Neon Storage sigue pendiente de autorización específica y prueba; el objetivo A–G no está cerrado.
