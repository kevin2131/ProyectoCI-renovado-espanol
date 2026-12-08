# Implementación inicial de cuentas y acceso

> **Integración posterior, 08/11/2026:** el contenido de esta rama y el frontend de rutas ya están en el árbol de la carpeta madre `main`. La puerta integral pasó 8/8 controles y 260 pruebas sobre PostgreSQL desechable. La base activa no se migró y el correo SMTP externo no se probó. Ver [registro de integración](../07_desarrollo_prototipo/registro_integracion_main_2026-11-08.md). Los apartados de auditoría de la rama conservan su procedencia histórica.

**Rama de trabajo:** `codex/backend-cuentas-auth`, basada en `9609df7`. **Política de producto de esta entrega:** creación de cuentas por invitación; no hay registro público. El correo se procesa de forma síncrona y requiere trabajo adicional antes de exponer recuperación a Internet.

## Auditoría del corte base

La inspección de `backend/config/urls.py`, `backend/config/vistas_autenticacion.py`, `backend/config/settings.py`, `backend/thesis/models/cuentas.py`, `backend/thesis/servicios/acceso.py` y las pruebas existentes confirmó estas capacidades y brechas en el commit base `9609df7`:

| Capacidad | Estado en la base | Riesgo observado | Cambio de esta rama |
| --- | --- | --- | --- |
| Login y logout | Sesión Django existente; login JSON llama `authenticate(request, ...)`; middleware CSRF activo. | El login podía recibir intentos repetidos sin bloqueo por cuenta/IP. | Se conserva el contrato de sesión y se integra Axes en los backends y el middleware. |
| Alta de cuenta | No había endpoint de registro. Un administrador podía crear cuentas desde Django Admin o `createsuperuser`; no eran cuentas embebidas en código. | La incorporación dependía de intervención manual. | Invitación administrativa de un solo uso; sin registro libre. |
| Verificación de correo | No existía un marcador ni flujo de verificación. | No se distinguían cuentas invitadas que demostraron acceso al buzón de cuentas históricas. | `correo_verificado_en`; las invitaciones y la recuperación aceptada lo establecen. El login legado no se bloquea retroactivamente. |
| Recuperación de contraseña | No existía ruta HTTP ni pantalla navegable. | Una cuenta bloqueada por pérdida de contraseña dependía de administración manual. | Formularios/tokens nativos de Django detrás de dos endpoints JSON y pantallas React. |
| Protección de intentos | Axes no estaba instalado ni configurado. | El login web propio y `/admin/` no tenían bloqueo de intentos. | `django-axes` protege ambos recorridos; se comprueba HTTP 429 en pruebas. |
| Permisos entre proyectos | Los servicios existentes filtran por membresía `ProjectParticipant`. | Una cuenta creada no debe convertirse automáticamente en tesista o asesor de un proyecto. | Aceptar una invitación no crea membresías; pruebas comprueban lista vacía y 404 para un proyecto ajeno. |
| Navegación por enlace | El frontend activo cambiaba de pantalla con React state y no tenía enrutador. | Un correo no podía llevar a una pantalla identificable al abrir o recargar. | La integración posterior usa pathname con React Router y conserva la lectura de los fragmentos históricos `#/cuenta/...`; no añade páginas Django. |

La matriz combina inspección del código base y pruebas de esta rama; no representa un escaneo dinámico ni una prueba con correo externo.

## Decisión técnica

Se eligió Django para tokens de recuperación y `django-axes` para el bloqueo, con invitación mínima propia. La razón es mantener el modelo `User` actual (correo como `USERNAME_FIELD`, sin `username` obligatorio), el login JSON, sesiones/cookies y CSRF que ya consume React. Allauth headless tiene integración SPA y una guía para Django Ninja, pero también requeriría adaptar el usuario, el contrato de sesión/login y el correo; la política de invitación y las membresías seguirían siendo propias. No se instalan ambos flujos.

La documentación oficial de Django confirma que `PasswordResetForm` evita respuestas distintas por cuenta inexistente, inactiva o sin contraseña usable, y advierte que el envío sincrónico puede permitir enumeración por tiempo de respuesta. Axes documenta integración por backend/middleware y bloqueo de autenticación; el login existente ya entrega `request` a `authenticate`. La decisión no implica que el envío de correo esté listo para producción.

- [Autenticación y recuperación de contraseñas en Django 5.2](https://docs.djangoproject.com/en/5.2/topics/auth/default/)
- [Uso de django-axes](https://django-axes.readthedocs.io/en/stable/3_usage.html) y [configuración](https://django-axes.readthedocs.io/en/stable/2_installation.html)
- [Integración headless de allauth con Django Ninja](https://docs.allauth.org/en/latest/headless/integrations.html) y [opciones del usuario](https://docs.allauth.org/en/latest/account/advanced.html)
- [Versión publicada de django-axes](https://pypi.org/project/django-axes/)

Se añade `django-axes[ipware]>=9,<10`, compatible con el rango declarado de Django/Python de este proyecto según los metadatos y la documentación consultados para este corte. `dj-database-url`, Mailpit y ZAP se mantienen fuera de este cambio: no son necesarios para el contrato de invitación y su integración requiere validación específica.

## Contratos implementados

Todos los `POST` usan JSON, requieren CSRF y responden con `Cache-Control: no-store` y `Pragma: no-cache`.

| Método y ruta | Resultado |
| --- | --- |
| `POST /api/v1/auth/invitaciones/` | Solo `is_staff`; recibe `{"correo":"..."}`. Revoca invitaciones pendientes previas y crea invitación+outbox en la misma transacción. `201` incluye `invitacion_id`, `correo`, `expira_en` y `estado_entrega: "PENDING"`; no significa que el correo llegó. `503` se reserva para URL pública ausente o persistencia no confirmada. El worker envía/reintenta hasta cinco veces; la restricción única parcial limita cada correo a una invitación pendiente y una carrera inicial puede responder `409`. |
| `POST /api/v1/auth/invitaciones/{id}/revocar/` | Solo `is_staff`; no recibe cuerpo. Revoca/expira de forma idempotente y cancela un evento no enviado. Devuelve estado de invitación y entrega; una invitación aceptada responde `409`. |
| `POST /api/v1/auth/invitaciones/verificar/` | Recibe el token en JSON; responde `{"valida":true,"correo":"..."}` o `{"valida":false}`. El cuerpo evita incluir el secreto en la URL consultada al API. |
| `POST /api/v1/auth/invitaciones/aceptar/` | Requiere sesión anónima; recibe `token`, `nombre_visible` y `contrasena`. Consume el token dentro de una transacción y crea la cuenta activa, no administrativa y sin membresías. |
| `POST /api/v1/auth/recuperacion/solicitar/` | Recibe `correo`; aplica ventanas fijas compartidas en PostgreSQL (20 solicitudes por IP y 5 por correo normalizado cada 60 minutos por defecto). Si se supera el límite o falla la base de datos, conserva la respuesta genérica HTTP 200 y no consulta ni envía correo. |
| `POST /api/v1/auth/recuperacion/confirmar/` | Recibe `uid`, `token`, `contrasena`; el generador Django invalida el enlace cuando cambia la contraseña. |

La primera versión de las pantallas usó `#/cuenta/...`; la integración de rutas documentada al final conserva esos enlaces mientras cambia los nuevos a pathnames. Los tokens siguen viajando en el fragmento de la URL y en el cuerpo JSON de la verificación; no se incluyen en la petición HTTP inicial.

## Seguridad y límites

- Axes bloquea por IP y usuario después de cinco fallos durante quince minutos por defecto y devuelve HTTP 429. Las variables `TESISMCP_INTENTOS_LOGIN_MAXIMOS`, `TESISMCP_MINUTOS_BLOQUEO_LOGIN` y `TESISMCP_PROXIES_CONFIABLES` permiten configurarlo. El conteo usa `REMOTE_ADDR` si no se configura un número de proxies confiables; no se debe confiar en `X-Forwarded-For` sin validar la topología.
- El límite de recuperación comparte contadores entre procesos Gunicorn mediante PostgreSQL; conserva claves HMAC de IP/correo, nunca los valores en claro. `TESISMCP_RECUPERACION_LIMITE_IP`, `TESISMCP_RECUPERACION_LIMITE_CORREO` y `TESISMCP_RECUPERACION_VENTANA_MINUTOS` permiten configurar los valores. Cuando un proxy confiable no esté configurado, la clave IP sale de `REMOTE_ADDR` y se ignora `X-Forwarded-For`. Configurar `TESISMCP_PROXIES_CONFIABLES` solo de acuerdo con la cadena real de proxies y su sanitización de cabeceras.
- La solicitud de recuperación devuelve el mismo cuerpo y HTTP 200 si la cuenta existe, no existe o se alcanzó un límite. Guarda un evento en outbox y no busca usuarios ni realiza SMTP en la vista. Las invitaciones administrativas requieren `is_staff` y se persisten también en outbox.
- `limpiar_limites_recuperacion` elimina filas cuya ventana expiró hace al menos otra ventana. Debe programarse diariamente en despliegue; no se agenda automáticamente. Los fallos del contador usan la respuesta genérica y fail-closed, por lo que una indisponibilidad de PostgreSQL detiene la emisión de correos de recuperación hasta recuperarse.
- El backend SMTP queda fijado en Django y no puede cambiarse por variable de entorno al backend de consola. Producción requiere `TESISMCP_URL_APLICACION` HTTPS en host no local y `TESISMCP_EMAIL_HOST`, `TESISMCP_EMAIL_FROM` válidos; `TESISMCP_EMAIL_USE_TLS` o `TESISMCP_EMAIL_USE_SSL` debe activar transporte cifrado. Si se usan credenciales SMTP, `TESISMCP_EMAIL_USER` y `TESISMCP_EMAIL_PASSWORD` deben ir juntos. No se valida conexión, autenticación ni reputación del proveedor durante el arranque.
- Para pruebas manuales locales, usar `docker compose --env-file .env -f compose.yaml -f compose.local.yaml --profile app up --build`; Mailpit publica SMTP en `127.0.0.1:1025` y su interfaz web en `127.0.0.1:8025`. El correo local solo se persiste en la bandeja temporal de Mailpit. En producción se usa `compose.yaml` sin `compose.local.yaml`, se declara explícitamente `DJANGO_DEBUG=0` y se inyectan secretos desde el entorno. El Compose base no asume DEBUG activo: sin configuración local completa, Django arranca en modo seguro y falla si faltan los valores públicos o SMTP requeridos. Las pruebas automatizadas con `LocMemEmailBackend` no demuestran entrega a un proveedor externo.
- El token de invitación se almacena en outbox como ciphertext Fernet derivado de `DJANGO_SECRET_KEY`, junto al hash SHA-256 de validación; se borra al aceptar SMTP, cancelar o agotar intentos. Mantener `DJANGO_SECRET_KEY` estable mientras haya invitaciones en cola. El worker verifica invitación pendiente, vencimiento y hash justo antes de enviar, y mantiene bloqueada la invitación durante SMTP para serializar con revocación/reemplazo. Esto puede alargar la transacción si SMTP tarda. `SENT` solo significa que el backend de correo aceptó el mensaje. SMTP y PostgreSQL no comparten transacción: si el proceso cae después de aceptación, se puede reenviar el mismo enlace y no se garantiza exactamente una entrega.
- Las cuentas históricas mantienen `correo_verificado_en = NULL` hasta completar un reset enviado al buzón asociado. Su login se conserva durante la transición; esa compatibilidad no equivale a verificación retroactiva.
- El endpoint de invitación exige `is_staff`, que debe administrarse solo desde operadores confiables. Axes no limita por sí mismo solicitudes de invitación o recuperación.
- Las pruebas de proyectos usan datos sintéticos y servicios reales de autorización. No se cambió la política `OWNER`/`ADVISOR` ni se concedió acceso global.

## Verificación de esta rama

Las pruebas cubren aceptación, expiración, reutilización, SMTP fallido y reintento, caída antes/después de aceptar, token cifrado y repetido, agotamiento, revocación/reemplazo concurrentes, estado visible en Admin, CSRF, sesión administrativa caducada, límites por IP/correo, serialización con conexiones separadas, respuesta genérica, fallo del contador, login JSON/Admin y aislamiento entre proyectos. Usan correo sintético en memoria: la ruta de navegador y un proveedor SMTP externo no quedan validados. La puerta `python3 scripts/verificar_proyecto.py` se ejecuta sobre PostgreSQL desechable; también comprueba grounding, higiene, migraciones aplicadas y documentación.

## Integración frontend de cuentas y rutas (07/11/2026)

La navegación del frontend activo `TesisMCP/` ahora usa React Router en modo declarativo, `BrowserRouter` y el pathname como fuente única de pantalla. La ruta entra por la tabla `src/aplicacion/rutas.ts`; el estado local ya no selecciona la vista. React Router usa History API para atrás/adelante. La dependencia instalada en este corte fue `react-router@7.18.5` con React 19.

| Ruta | Pantalla |
| --- | --- |
| `/` | Redirección a acceso o proyectos según sesión. |
| `/acceso` | Login Django; después de autenticar vuelve al destino interno protegido que originó el acceso. |
| `/cuenta/solicitar-restablecimiento` | Solicitud genérica de recuperación. |
| `/cuenta/aceptar-invitacion#token=…` | Aceptación de invitación de cuenta. |
| `/cuenta/restablecer-contrasena#uid=…&token=…` | Cambio de contraseña. |
| `/proyectos` | Lista de proyectos autorizados. |
| `/proyectos/:projectId` | Redirección a la pantalla de tesis. |
| `/proyectos/:projectId/tesis` | Panel del proyecto. |
| `/proyectos/:projectId/editor` | Editor existente. |
| `/proyectos/:projectId/fuentes` | Fuentes. |
| `/proyectos/:projectId/recorrido` | Recorrido metodológico. |
| `/proyectos/:projectId/revision` | Revisión. |
| `/proyectos/:projectId/asesor` | Asesoría y apoyos. |
| `/proyectos/:projectId/ia` | Asistente de IA. |
| `/proyectos/:projectId/artefactos` | Datos y figuras. |
| `/apoyos/invitaciones/:invitationId#token=…` | Espacio puntual de una invitación de apoyo. |
| `/demostracion` | Demostración separada de una sesión real. |
| Ruta desconocida | Estado 404 visible. |

Al abrir una ruta de proyecto, el frontend consulta primero la sesión y luego el estado real del proyecto y el listado de membresías autorizadas. No muestra datos hasta que el ID, el estado y el resumen autorizado coinciden. Una respuesta 401 lleva al acceso; 403, 404, revocación o error de carga muestran estados sin conservar datos del proyecto anterior. El backend sigue siendo la autoridad de permisos. Crear una cuenta no crea membresías.

Los enlaces nuevos de cuenta usan `/cuenta/aceptar-invitacion#token=…` y `/cuenta/restablecer-contrasena#uid=…&token=…`. Se siguen leyendo los enlaces emitidos con `/#/cuenta/...`, normalizándolos a pathname. Los tokens no se colocan en la consulta ni en almacenamiento persistente; después de aceptar la invitación, cambiar la contraseña o consumir una invitación de apoyo, el fragmento se retira de la dirección. Los enlaces antiguos de apoyo `/?support_invitation=…&token=…` se convierten a `/apoyos/invitaciones/:invitationId#token=…`; las invitaciones nuevas ya usan la ruta visible y el fragmento.

### Envío de invitaciones de cuenta

No hay una pantalla frontend para invitar cuentas y la respuesta de sesión no publica una capacidad `is_staff` para construir una guarda de interfaz. Un operador con sesión Django de una cuenta `is_staff` puede enviar la invitación desde el mismo origen mediante la API. En la consola del navegador de TesisMCP:

```js
const sesion = await fetch("/api/v1/auth/session/", { credentials: "same-origin" }).then((r) => r.json())
const respuesta = await fetch("/api/v1/auth/invitaciones/", {
  method: "POST",
  credentials: "same-origin",
  headers: { "Content-Type": "application/json", "X-CSRFToken": sesion.csrf_token },
  body: JSON.stringify({ correo: "persona@institucion.edu" }),
})
```

El endpoint comprueba `is_staff` en backend, exige CSRF y manda el mensaje por el SMTP configurado. La respuesta no incluye el token; no existe alta pública. Django Admin permite administrar cuentas y `is_staff`, pero no se presenta como interfaz de envío de invitaciones.

### Fallback del alojamiento y rutas del backend

Vite recibe las rutas directas de la SPA en desarrollo y vista previa; su configuración enruta `/api/`, `/admin/`, `/health/` y `/static/` al backend para que no caigan en `index.html`. El alojamiento futuro debe aplicar una regla equivalente antes del fallback. Ejemplo conceptual de Nginx, donde `django` representa el upstream del backend:

```nginx
location ^~ /api/    { proxy_pass http://django; }
location ^~ /admin/  { proxy_pass http://django; }
location = /health/ { proxy_pass http://django; }
location ^~ /static/ { proxy_pass http://django; }
location ^~ /assets/ { try_files $uri =404; }
location / { try_files $uri $uri/ /index.html; }
```

El fallback de `index.html` corresponde solo a pantallas del frontend; no debe ocultar errores o respuestas del backend.

### Configuración de workers con `DJANGO_DEBUG=0`

`backend/config/settings.py` valida la URL pública y el transporte SMTP durante la carga de Django en cualquier proceso, aunque un worker no envíe correo. `compose.yaml` propaga ahora a `worker` y `ai_worker` la URL y las variables SMTP no secretas que Django valida. Las credenciales SMTP opcionales se quedan en `web`: ambos workers las dejan ausentes, por lo que Django las interpreta como par vacío y no amplía el acceso a esas credenciales. En despliegues con `DJANGO_DEBUG=0`, el host, URL, origen y TLS deben contener valores HTTPS/SMTP reales; los valores de desarrollo de `.env.example` no son aptos para producción. La prueba de configuración de Compose y `manage.py check` con cada entorno confirman el arranque de Django; no prueban conexión, autenticación ni entrega del proveedor SMTP externo.
