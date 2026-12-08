# Registro de integración local en `main` — 08/11/2026

Este registro describe el árbol de la carpeta madre `ProyectoCI-renovado-espanol` tras incorporar las cuentas del backend y las rutas del frontend. Los documentos fechados antes de esta integración conservan evidencia de sus propios cortes; para el estado vigente, contrastar este registro con el código y la puerta de verificación.

## Procedencia y conservación

- Base de `main` antes de integrar: `9609df7`. El trabajo de cuentas procedía de `codex/backend-cuentas-auth` (`bce9d09`); `codex/frontend-cuentas-rutas` (`b49c14e`) desciende de esa rama y, por tanto, ya incluía el backend.
- La carpeta madre tenía 26 entradas modificadas o sin seguimiento antes de integrar. Se conservaron mediante una resolución de tres vías de los ocho archivos solapados. Los 16 archivos locales sin solape se compararon byte por byte con el respaldo y permanecieron idénticos.
- Respaldo previo local, excluido de Git: `var/backups/pre-integracion-main-20261108-103423.tar.gz`. SHA-256: `014c1780b27f51050f748652464d1281845d8ae6a1de392871f4e7630dea25de`.
- El contenido de ambas ramas `codex/` ya está incorporado al árbol de `main`; no volver a fusionar `codex/frontend-cuentas-rutas` a ciegas. El commit local de integración debe revisarse antes de enviar `main` a GitHub. No se ejecutó `git push` en esta entrega.

## Resultado funcional incorporado

- Sesión Django con CSRF y cookies; alta cerrada mediante invitación administrativa, aceptación de un solo uso y correo verificado. No existe registro público ni asignación automática a un proyecto.
- Recuperación de contraseña con token Django y límites compartidos por IP y correo en PostgreSQL. `django-axes` limita intentos de acceso. El envío SMTP sigue siendo síncrono; no se declara listo para exposición pública hasta resolver el canal temporal de enumeración y disponer de una cola durable.
- React Router usa pathnames para `/acceso`, las pantallas de cuenta, `/proyectos`, las vistas de proyecto, el espacio de apoyo y la demostración. La tabla exacta está en `TesisMCP/src/aplicacion/rutas.ts`. Los tokens de enlaces nuevos viajan en el fragmento de URL; se mantienen lectores para enlaces históricos de cuenta y apoyo.
- El botón «Cerrar sesión y continuar» de una invitación conserva el enlace y su token. Playwright cubre este caso con respuestas sintéticas de la API.
- La configuración Compose base y local validan con `docker compose config --quiet`. Web y workers reciben las mismas variables de URL y SMTP; el perfil local usa Mailpit. Esto no acredita un despliegue público ni entrega en un proveedor SMTP externo.
- Las migraciones `0050` y `0051` se aplicaron **solo** en un PostgreSQL desechable para verificar esta integración. La base personal o activa no se migró ni se comprobó como actualizada a `0051`.

## Inventario de archivos nuevos incorporados a Git

Las siguientes rutas aparecían como archivos nuevos sin seguimiento antes de este registro. Deben quedar incluidas en el commit local de `main`, junto con las modificaciones de archivos ya rastreados y este Markdown:

```text
.pre-commit-config.yaml
TesisMCP/playwright.config.ts
TesisMCP/src/aplicacion/RutasAplicacion.tsx
TesisMCP/src/aplicacion/rutas.ts
TesisMCP/src/funcionalidades/acceso/PantallaCuenta.tsx
TesisMCP/tests/e2e/acceso.spec.ts
backend/config/vistas_cuentas.py
backend/thesis/management/commands/limpiar_limites_recuperacion.py
backend/thesis/management/commands/probar_correo_local.py
backend/thesis/migrations/0050_cuentas_invitadas_y_correo_verificado.py
backend/thesis/migrations/0051_limites_recuperacion.py
backend/thesis/models/invitaciones_cuenta.py
backend/thesis/models/limites_recuperacion.py
backend/thesis/tests/test_configuracion_cuentas.py
backend/thesis/tests/test_correo_local.py
backend/thesis/tests/test_cuentas_web.py
compose.local.yaml
docs/02_arquitectura_y_sistema/evaluacion_herramientas_backend_cuentas_2026-11-07.md
docs/02_arquitectura_y_sistema/evaluacion_portabilidad_nube_2026-11-07.md
docs/02_arquitectura_y_sistema/herramientas_calidad_y_seguridad.md
docs/02_arquitectura_y_sistema/implementacion_cuentas_y_acceso.md
docs/02_arquitectura_y_sistema/plan_frontend_cuentas_y_rutas_2026-11-07.md
docs/07_desarrollo_prototipo/continuidad_frontend_backend_2026-11-04.md
pyproject.toml
requirements-calidad.txt
scripts/escanear_seguridad_web.sh
scripts/verificar_calidad.sh
```

`var/`, `.env`, `.venv`, `node_modules`, `dist` y resultados temporales de Playwright permanecen fuera de Git. El respaldo no equivale a una copia remota.

## Evidencia ejecutada en la carpeta madre

Todas las pruebas de base utilizaron el contenedor desechable `tesismcp-integracion-main-1108`, eliminado al finalizar. Los tiempos y códigos corresponden a las ejecuciones observadas, no a estimaciones.

| Comprobación | Resultado observado | Tiempo | Código de salida |
| --- | --- | ---: | ---: |
| `python -m core.grounding.auditoria_cli` | 9/9 documentos físicos comprobados | 21.11 s | 0 |
| `manage.py check` | Cero incidencias Django | 23.63 s | 0 |
| `manage.py migrate --noinput` en PostgreSQL desechable | Migraciones hasta `0051` aplicadas en esa base | 79.83 s | 0 |
| `pnpm exec tsc --noEmit -p tsconfig.json` | Tipos sin errores | 36.83 s | 0 |
| `pnpm build` | Compilación de producción | 9.55 s | 0 |
| `TESISMCP_CHROMIUM_EXECUTABLE=/usr/bin/google-chrome pnpm pruebas:e2e` | 3/3 pruebas, incluidas invitación y CSRF simulados | 23.03 s | 0 |
| `docker compose -f compose.yaml -f compose.local.yaml config --quiet` | Sintaxis de Compose local válida | No cronometrado | 0 |
| `python3 scripts/verificar_proyecto.py` | 8/8 controles; 260 pruebas pytest; 61 modelos, 51 migraciones, 32 pasos, 34 herramientas MCP, 35 prompts y enlaces locales comprobados | 621.73 s | 0 |
| `git diff --check` | Sin errores de espacio en cambios rastreados | No cronometrado | 0 |

Una primera pasada de la puerta devolvió `exit code 1`: el test de configuración detectó valores SMTP distintos entre web y workers después de combinar Compose. Se corrigieron las variables compartidas, pasó el test puntual y la segunda pasada integral devolvió `exit code 0`.

### Revisión de documentación y seguimiento (08/11/2026)

Se actualizaron los Markdown de entrada, arquitectura, backend, frontend y continuidad afectados por la integración. Los planes de cortes anteriores conservan sus hallazgos originales, con una nota que remite al estado actual cuando podían confundirse con trabajo pendiente. `git add -A` incorporó **78 archivos cambiados**, incluidos los 27 archivos nuevos enumerados arriba y este registro. `git diff --cached --check` pasó, la inspección de patrones de claves privadas y tokens en los 78 contenidos preparados halló **0 coincidencias**, y la comprobación puntual de higiene y consistencia pasó con **116 Markdown y 0 enlaces locales rotos** (13.57 s, exit code 0).

Para la revisión final se inició un PostgreSQL desechable distinto (`tesismcp-registro-main-1108`). El primer intento de conexión desde el sandbox falló por aislamiento de red (4.82 s, exit code 1); el mismo comando, autorizado contra ese contenedor local, aplicó hasta `0051` (55.99 s, exit code 0). La puerta integral posterior a las actualizaciones de documentación pasó **8/8 controles y 260 pruebas**, con **116 Markdown y 0 enlaces locales rotos** (617.79 s internos; 618.55 s de reloj, exit code 0). Ninguno de estos comandos migró la base activa.

**Veredicto de la puerta del corte integrado:** `[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]`. La puerta y las pruebas con respuestas sintéticas no validan entrega real de correo, servicios externos, permisos en un despliegue público ni migraciones de la base activa.

## Handoff de GitHub

El contenido se registra en un commit local de `main`; GitHub sigue sin actualizarse. Antes de publicar, el siguiente agente debe inspeccionar `git status`, `git log -1` y la diferencia de `main` respecto de `origin/main`, confirmar que las migraciones y archivos nuevos figuran en el commit y comprobar que el remoto no haya avanzado. No usar `reset --hard`, `clean`, `stash` ni `push --force` para resolver diferencias con otro trabajo.
