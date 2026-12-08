# Plan de integración del frontend de cuentas y navegación por URL

> **Resultado posterior, 08/11/2026:** este plan ya se ejecutó en `TesisMCP/` y su código se incorporó a la carpeta madre `main`. React Router gobierna las pantallas por pathname; se corrigió la pérdida del token de invitación tras cerrar otra sesión. Pasaron TypeScript, build, 3 pruebas Playwright con API sintética y la puerta integral con 260 pruebas. El mapa real de rutas está en [`src/aplicacion/rutas.ts`](../../TesisMCP/src/aplicacion/rutas.ts); evidencia y límites en el [registro de integración](../07_desarrollo_prototipo/registro_integracion_main_2026-11-08.md). Las instrucciones de crear un worktree y las afirmaciones sobre `main` que siguen describen el estado anterior del 07/11, no una tarea pendiente.

**Corte de inspección:** 07/11/2026. **Naturaleza:** guía para un próximo trabajo; las rutas de esta tabla son una propuesta de implementación, no una función ya probada. La fuente de verdad durante la ejecución será el código de la rama y de cada worktree.

## Estado comprobado por lectura de código

- El frontend activo es `TesisMCP/`. `TesisMCP_Frontend/` es histórico y no debe recibir esta implementación.
- En `main` (`9609df7` al inspeccionar), [Aplicacion.tsx](../../TesisMCP/src/Aplicacion.tsx) selecciona pantallas con `vistaLocal` y `pantallaApp`. Los botones de [EspacioTrabajo.tsx](../../TesisMCP/src/aplicacion/EspacioTrabajo.tsx) cambian ese estado; la mayoría de las pantallas no tiene una URL propia. `main` también conserva modificaciones sin confirmar de otros trabajos.
- La rama `codex/backend-cuentas-auth` (`bce9d09` al inspeccionar) ya añade el cliente de invitaciones/recuperación, `PantallaCuenta.tsx` y enlaces `/#/cuenta/...` interpretados con `hashchange`. Hay que reutilizar esos contratos y componentes, no reconstruir el registro o el login desde cero. Esa rama aún no está integrada en `main`.
- El [cliente API](../../TesisMCP/src/api/cliente.ts) llama a `/api/v1` en el mismo origen y envía cookies. Django monta rutas de API en [config/urls.py](../../backend/config/urls.py); **las rutas HTTP de la API no controlan la URL visible de las pantallas React**.
- El enlace de invitación de apoyo vigente usa `/?support_invitation=...&token=...` en [PantallaAsesor.tsx](../../TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx). Una migración de navegación debe seguir aceptando los enlaces ya emitidos.

El plan de cuentas de la rama se encuentra en `docs/02_arquitectura_y_sistema/implementacion_cuentas_y_acceso.md` **dentro del worktree de `codex/backend-cuentas-auth`**; ese archivo no pertenece todavía al árbol de `main`.

## Decisión de navegación a implementar

Usar rutas de **pathname** para las pantallas, de modo que la barra muestre rutas como `/proyectos/<id>/fuentes` y que recarga, enlaces compartidos y atrás/adelante recuperen la vista correcta. Evaluar e instalar un enrutador React mantenido y compatible con las dependencias reales antes de modificar `package.json`; consultar su documentación oficial actual. La ruta debe ser la fuente de verdad para la pantalla activa, mientras que los datos de proyecto y sesión se vuelven a obtener del backend cuando haga falta.

Para enlaces de un solo uso, conservar `token` en el **fragmento** (`#token=...`) y mostrar el nombre de la pantalla en el pathname. Ejemplos de formato propuesto: `/cuenta/aceptar-invitacion#token=...` y `/cuenta/restablecer-contrasena#uid=...&token=...`. El fragmento no se envía al servidor en la petición inicial de la página. Retirar el secreto de la barra con `replaceState` tras consumirlo; no guardarlo en almacenamiento persistente, telemetría, mensajes de error ni logs. Cambiar el constructor de enlaces del backend solo en lo necesario y conservar la lectura de enlaces heredados `/#/cuenta/...` hasta que expiren. Para las invitaciones de apoyo, conservar también el formato heredado `/?support_invitation=...&token=...`; evitar generar nuevos enlaces con el token en la consulta si el nuevo flujo puede usar fragmento.

La aplicación compilada necesitará una respuesta de `index.html` para abrir directamente cualquier pathname de frontend. Verificar el comportamiento con el servidor usado en el ensayo y dejar documentada la regla de fallback requerida por el alojamiento futuro. Las rutas `/api/`, `/admin/`, `/health/` y los archivos estáticos del backend no deben ser capturados por el fallback de la SPA.

## Mapa de rutas propuesto

| Ruta visible | Pantalla / condición |
| --- | --- |
| `/` | Redirigir según estado de sesión a `/acceso` o `/proyectos`. |
| `/acceso` | Login real; después de autenticar, volver al destino interno permitido o a `/proyectos`. |
| `/cuenta/solicitar-restablecimiento` | Solicitud de recuperación con respuesta genérica. |
| `/cuenta/aceptar-invitacion#token=...` | Aceptación de invitación de cuenta; sesión anónima, CSRF y estados de enlace inválido, vencido o usado. |
| `/cuenta/restablecer-contrasena#uid=...&token=...` | Nueva contraseña; estados de token inválido, vencido o usado. |
| `/proyectos` | Lista de proyectos autorizados; una cuenta recién invitada puede verla vacía sin recibir membresía automática. |
| `/proyectos/:projectId` | Redirigir a la vista principal del proyecto tras verificar acceso. |
| `/proyectos/:projectId/tesis` | Panel principal del proyecto seleccionado. |
| `/proyectos/:projectId/editor`, `/fuentes`, `/recorrido`, `/revision`, `/asesor`, `/ia`, `/artefactos` | Vistas de proyecto ya existentes. Completar el prefijo `/proyectos/:projectId` para cada segmento. Mantener las autorizaciones del servidor y las capacidades según el rol real. |
| `/apoyos/invitaciones/:invitationId` | Espacio del invitado autorizado; migrar la generación del enlace y aceptar temporalmente el enlace antiguo de apoyo. |
| `/demostracion` | Modo demostración, claramente separado de una sesión real. |
| Ruta desconocida | Estado 404 visible con salida segura hacia acceso o proyectos. |

Los nombres finales de ruta pueden ajustarse al diseño real, pero deben ser consistentes en navegación, enlaces de correo, pruebas y documentación. No crear una ruta distinta por cada operación de la API: estas rutas representan **pantallas**.

## Contratos y casos que no se deben romper

1. Mantener sesión Django, cookies y CSRF. Una ruta protegida debe esperar la consulta de sesión antes de decidir; el componente React nunca sustituye las autorizaciones del backend.
2. En recarga o enlace directo a `/proyectos/:projectId/...`, recuperar el proyecto por ID y comprobar la respuesta real. Mostrar un estado accionable ante 401, 403, 404 o acceso revocado; no conservar en memoria datos de un proyecto anterior.
3. Cambiar la URL al navegar mediante la barra lateral, selección/cambio de proyecto, editor, fuentes, recorrido, revisión, IA y cierre de sesión. Respetar historial atrás/adelante y el botón «Volver» de cada pantalla.
4. Reutilizar `PantallaCuenta.tsx` y `src/api/autenticacion.ts` de la rama base. El alta sigue siendo **solo por invitación**, sin registro público. La cuenta nueva no recibe proyectos ni rol académico por crearla.
5. Comprobar si el administrador tiene una forma operativa de enviar invitaciones. Si se añade interfaz, obtener la capacidad desde el servidor y conservar la autorización `is_staff` en el endpoint; no inferir permiso por el aspecto de la interfaz. Si el envío queda por API/Admin, documentar el procedimiento y no presentar la interfaz como completa.
6. Tratar `429` de login y errores de cuenta sin mostrar HTML de Django ni secretos. Evitar redirecciones abiertas mediante parámetros `next` arbitrarios; aceptar solo destinos internos válidos.
7. Los cambios de configuración de correo y los problemas de arranque de workers en producción son un trabajo del backend. Esta tarea solo puede modificar el generador de enlaces de cuenta si es imprescindible para las rutas; registrar cualquier bloqueo adicional para coordinación.

## Aislamiento y entrega del próximo chat

Crear un **worktree nuevo** y la rama `codex/frontend-cuentas-rutas` a partir del commit comprobado de `codex/backend-cuentas-auth`, no de `main`, para incluir los contratos de cuentas y su UI parcial. La carpeta principal en `main` tiene cambios sin confirmar, incluidos `TesisMCP/src/aplicacion/EspacioTrabajo.tsx` y `TesisMCP/src/funcionalidades/recorrido/PantallaRecorrido.tsx`; no tocarlos, confirmarlos ni hacer stash. Este Markdown se creó en `main` y **no aparecerá automáticamente en el nuevo worktree**: leerlo por su ruta absoluta desde la carpeta principal, en modo lectura, antes de implementar. Informar rama, worktree y commit base reales.

Reproducir los fallos de navegación antes de corregirlos. Comprobar tipado, compilación y recorridos de navegador con servicios, base, puertos y usuarios de prueba aislados: enlace directo, recarga, atrás/adelante, autenticado/anónimo, rol y proyecto ajeno, enlaces de correo nuevos y heredados, enlace de apoyo antiguo, cierre de sesión, 404 y ausencia de secretos en URL final/logs. La compilación no sustituye un ensayo de navegador. Ejecutar las auditorías y `python3 scripts/verificar_proyecto.py` exigidos por `AGENTS.md` en el entorno aislado; reportar comandos, tiempos, códigos de salida y límites. Revisar `git diff` y `git status` y confirmar solo en la rama propia. No integrar ni subir `main`.
