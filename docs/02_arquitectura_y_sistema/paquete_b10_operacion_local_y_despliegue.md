# B10 — Operación local y despegue configurable

> **Corte posterior del código (08/11/2026):** `main` incluye migraciones `0050`–`0051`, aplicadas y comprobadas solo en PostgreSQL desechable. La base activa no se migró en esa integración. Los datos de la base local que siguen pertenecen al corte operativo anterior; ver el [registro actual](../07_desarrollo_prototipo/registro_integracion_main_2026-11-08.md).

**Estado operativo local actualizado (28/10/2026):** tras el registro histórico de las migraciones `0024`–`0044`, se respaldó la base `tesismcp` y media, se restauró en aislamiento, se ensayaron/aplicaron `0045`–`0048` y posteriormente `0049_reviewcomment_stable_block_anchors`. La base activa queda aplicada hasta `0049`. El bundle `var/backups/backup-20261028T200156Z-f1a2a0c0` contiene 70 tablas, 10 archivos y 9 referencias; la restauración aislada pasó. Este avance no cierra B10 ni el producto.

**Estado:** recuperación local implementada y ensayada mediante respaldo conjunto DB+media, restauración aislada, migración y lectura funcional. La base activa tiene aplicadas `0001`–`0049`. B10 sigue parcial: faltan política de ejecución automática/retención, copia independiente del disco y separación completa de parámetros de desarrollo/despliegue. No se afirma disponibilidad para usuarios externos. Las secciones 8–10 y 13 describen el procedimiento y su evidencia; la sección 2 conserva el hallazgo inicial.

## 1. Decisión de operación del equipo

Durante el desarrollo y el curso, TesisMCP corre localmente. El objetivo es conservar ese recorrido simple y reproducible y evitar decisiones que obliguen a usar un proveedor cloud antes de que el equipo lo elija. A la vez, configuración, almacenamiento y secretos deben poder cambiarse por entorno para preparar un despliegue posterior sin reescribir la lógica del dominio.

“Configurable para el despegue” significa que el entorno futuro puede especificar, sin cambiar reglas de negocio:

- conexión de PostgreSQL;
- modo debug, hosts, HTTPS, CSRF, cookies y proxy confiable;
- ubicación/backend de archivos privados;
- claves de aplicación e integraciones externas;
- número de workers y límites operativos;
- destino, horario y retención de backups;
- logs, health checks y monitoreo.

No significa que ya se pueda apuntar a cualquier hosting o storage cambiando una sola variable. Cada cambio de proveedor debe tener un adaptador/configuración compatible, una guía de operación y pruebas de despliegue/restauración.

## 2. Hallazgo inicial del 26/10/2026, antes de la reparación

### Ejecución y configuración

- `compose.yaml` define PostgreSQL 16 con pgvector y servicios opcionales mediante perfiles (`app`; GROBID usa su propio perfil). Los puertos publicados por esta configuración están ligados a `127.0.0.1`.
- La base usa el volumen persistente `tesismcp_postgres`; Compose declara volúmenes separados de media/modelos para la aplicación; no estaban creados ni montados en el inventario observado y solo PostgreSQL estaba activo. Se comprobó que el contenedor local `tesismcp-local-pg` monta `tesismcp_postgres` en `/var/lib/postgresql/data`.
- Django lee `DATABASE_URL`, pero en `compose.yaml` las credenciales de PostgreSQL y URLs de web/worker aún están fijadas al usuario `tesismcp` y contraseña de desarrollo `tesismcp_local`. `DJANGO_DEBUG` queda en modo de desarrollo por defecto. Esto no debe trasladarse a un entorno público.
- `MEDIA_ROOT` se deriva actualmente de una ruta de filesystem del proyecto. El almacenamiento Django configurado es `FileSystemStorage`; el Compose de aplicación declara un montaje para `/app/var/media`. No hay un backend de objeto remoto configurado.
- La configuración es **parcialmente portable** (por ejemplo, `DATABASE_URL` y varios ajustes se leen del entorno, pero el parser actual descarta parámetros de query como `sslmode`), pero Compose todavía necesita separar valores locales y futuros secretos/parámetros de despliegue. No existe `.env.example` en la raíz al corte de esta inspección.

### Backups PostgreSQL

Hay un helper heredado en `V1/scripts/respaldar_base.py`; no hay cron, timer o servicio Compose que lo ejecute automáticamente. El comando genera un dump PostgreSQL custom-format, valida que `pg_restore --list` pueda leer su catálogo y escribe una suma SHA-256. Su contenedor predeterminado es el antiguo `tesismcp-pg`, por lo que el contenedor actual se indicó explícitamente al crear la copia.

Durante la revisión se creó un dump de la base activa `tesismcp` en:

```text
V1/respaldos/tesismcp_respaldo_2026-10-26_222304.dump
```

El checksum de ese archivo se comprobó correctamente. También se comprobaron los checksums de cuatro dumps anteriores fechados el 21/10/2026. Esto prueba integridad respecto de sus sidecars y legibilidad del formato, pero **no equivale a una restauración probada** ni garantiza que las copias previas representen el estado actual.

Limitaciones de ese helper heredado y de ese primer dump (estado previo):

1. El comando es manual; no hay política de ejecución automática.
2. El dump protege solo PostgreSQL. No contiene PDFs, DOCX, datasets ni figuras bajo `MEDIA_ROOT`.
3. La copia recién creada reside en el mismo host y ruta de trabajo; no protege contra pérdida o daño de ese disco.
4. No se ha hecho restore drill a una instancia aislada.
5. No se ha fijado frecuencia ni retención. No purgar copias automáticamente hasta que el equipo defina esos valores.

Ese dump heredado fue una protección puntual; el respaldo conjunto y ensayo posterior se documentan en las secciones 8 y 9.

## 3. B10 por etapas

| Etapa | Resultado exigido | Alcance local/despliegue |
|---|---|---|
| B10.1 — Local reproducible | Arrancar DB, web y workers localmente mediante Compose; salud/errores visibles; puertos locales por defecto. | Mantener el camino de desarrollo local en Podman y documentar comandos comprobados. |
| B10.2 — Configuración por entorno | Variables documentadas, `.env.example` sin secretos, defaults seguros para desarrollo y validación que impida arrancar un entorno de despliegue con claves/defaults inseguros. | `DATABASE_URL`, secretos, hosts, HTTPS/proxy, storage y concurrencia se configuran sin cambiar código de dominio. Separar override local y perfil de despliegue si es necesario. |
| B10.3 — Backup/restauración local | Script explícito y reproducible para PostgreSQL y archivos de usuario; hashes/manifiesto; restauración hacia destino aislado; evidencia de que los documentos enlazados vuelven a leerse. | Destino configurable y fuera de la carpeta versionada. No fijar frecuencia/retención sin decisión del equipo. El backup no se considera válido hasta probar restore. |
| B10.4 — Piloto no local | Entorno controlado con HTTPS, secretos externos, storage privado, monitoreo, worker, límites y responsables operativos; aceptación funcional y recuperación. | Solo después de elegir infraestructura y responsable. Ningún usuario externo antes de superar controles de seguridad y restauración. |

El trabajo de configuración puede empezar mientras se integra el frontend. La etapa B10.4 se cierra cuando exista un destino y un piloto a probar; no es necesario esperar a construir toda posible función del producto para preparar B10.1–B10.3.

## 4. Requisitos de backup y recuperación

La unidad de protección no es solo la fila SQL. Debe inventariarse qué archivos almacenados son necesarios para abrir cada objeto y preservar la correspondencia entre DB y archivos.

El diseño de backup debe cubrir, según su ubicación efectiva:

- PostgreSQL (dump consistente, checksum y versión de herramienta/servidor registrada);
- archivos originales y derivados referenciados desde PostgreSQL bajo `MEDIA_ROOT`;
- claves/configuración necesarias para operar, almacenadas por separado y con control de acceso; tratar el dump como sensible: puede incluir hashes de contraseña y credenciales cifradas de la aplicación; no publicar dumps ni sus manifiestos;
- metadatos/manifiesto suficientes para asociar copias de DB y media compatibles.

`var/models` parece contener modelos/cache de inferencia y no debe copiarse automáticamente sin inventariar si el equipo conserva allí artefactos propios irremplazables. No confundir cache regenerable con datos de tesis.

Todo restore drill debe realizarse contra una base y carpeta de medios aisladas; nunca sobrescribir la base activa como parte de una prueba. Verificar migraciones y hashes después de restaurar, recorrer al menos la lectura/descarga de archivos y registrar comandos, versiones, tiempos, errores y resultado. Si el restore falla, el backup no satisface el criterio.

Una copia en el mismo host sirve frente a ciertos errores lógicos, pero no frente a pérdida del equipo/disco. Antes del piloto, seleccionar destino separado (por ejemplo, disco externo cifrado o servicio institucional autorizado), responsable, frecuencia y retención. No fijar plazos sin acuerdo y requisitos institucionales.

## 5. Seguridad y configuración

- Los valores actuales `tesismcp_local` y `DEBUG=1` son solo defaults de desarrollo. El perfil local debe permanecer enlazado a loopback; el perfil de despliegue no debe heredar contraseña/secret key de desarrollo ni publicar PostgreSQL.
- No poner secretos en archivos versionados, frontend, logs, volcados de troubleshooting o prompts. `.env.example` contiene únicamente nombres y ejemplos no válidos como credenciales; el archivo `.env` real queda ignorado.
- En despliegue, fallar temprano si faltan `DJANGO_SECRET_KEY`, hosts/orígenes, credenciales DB u opciones obligatorias; no degradar silenciosamente a defaults locales.
- Configurar `DATABASE_URL`, rutas de media/storage y parámetros de worker por entorno. Si se elige object storage, adaptar el backend `STORAGES` y probar permisos, URLs privadas, hashes y borrado; no asumir que el Django `FileSystemStorage` actual ya funciona con almacenamiento remoto.
- Los backups son material sensible: permisos de filesystem restrictivos, destino protegido y cifrado en reposo conforme a la política que decida el equipo. El SHA-256 detecta cambios; **no cifra** el dump ni controla quién lo lee.
- Antes del piloto, definir cómo se renuevan/revocan secretos y cómo se recupera el servicio sin mostrar credenciales en logs.

## 6. Criterio de cierre

B10 no queda cerrado por tener un volumen, Dockerfile, Compose, un dump suelto o por pasar `manage.py check`. El cierre requiere:

1. Entorno local reproducible y sin publicación accidental en la red.
2. Configuración por entorno documentada, defaults de desarrollo separados y guardas de seguridad verificadas.
3. Backups de DB **y media** con checksums y destino configurado.
4. Restauración comprobada en entorno aislado y lectura funcional de los objetos restaurados.
5. Política/responsable de ejecución, destino, frecuencia, retención y eliminación aprobada por el equipo.
6. Para piloto no local: HTTPS, secretos, storage privado, monitoreo, límites, aceptación y recuperación probados en ese despliegue.
7. Documentación y contratos alineados, y puerta integral del proyecto con código 0.

## 7. Relación con los bloques restantes

B10 es transversal: la configuración y el backup local pueden avanzarse en paralelo con frontend; la revisión final de aceptación requiere un recorrido funcional integrado. B9 continúa condicionado por permisos de proveedor y no forma parte de la estrategia de backup. La integración del editor/frontend B1+B2 y la aceptación con usuarios siguen siendo trabajos separados.

## 8. Procedimiento reproducible de recuperación local

Herramienta canónica: [scripts/recuperacion_local.py](../../scripts/recuperacion_local.py). Reemplaza al helper de `V1` para los nuevos respaldos conjuntos; no borra los dumps históricos. Ejecutar desde la raíz de ProyectoCI. Requiere Python con biblioteca estándar y Podman; `--runtime docker` selecciona Docker. El subcomando `check-app` requiere además las dependencias Django del proyecto.

### Preparar una copia

1. Identificar la base y el `MEDIA_ROOT` usados realmente. En la inspección local, base `tesismcp`, contenedor `tesismcp-local-pg` y archivos en `var/media`. Un volumen Compose de media distinto necesita su ruta montada/accesible explícita; no copiar ciegamente el directorio por defecto.
2. Detener los escritores durante todo el respaldo: web, workers, MCP y cualquier otro proceso conectado. Si se usan los servicios del Compose raíz, los nombres son `web`, `worker` y `ai_worker`; comprobar también procesos fuera de Compose. El script no los detiene ni instala un modo mantenimiento distribuido.
3. Ejecutar:

```bash
python3 scripts/recuperacion_local.py backup \
  --container tesismcp-local-pg \
  --database tesismcp --user tesismcp \
  --media-root var/media \
  --destination var/backups \
  --maintenance-confirmed
```

El destino debe ser un directorio privado (0700). El comando crea un bundle único con `database.dump`, `media/`, `manifest.json` y `manifest.sha256`; archivos 0600. No utiliza temporales de dump dentro de PostgreSQL. Valida el catálogo del dump, hashes de archivos, referencias DB→media, huellas de filas de las tablas públicas, secuencias y esquema antes/después; rechaza cambios durante la copia y elimina su staging incompleto. La comprobación de sesiones y huellas ayuda a detectar actividad, pero no sustituye detener los escritores. La copia de media contiene todos los archivos regulares existentes, incluidos los no referenciados; rechaza enlaces y archivos especiales.

El manifiesto registra imagen PostgreSQL, versión de servidor/pg_dump y extensiones. Guarda hashes de filas, no contenido de filas. El dump sí contiene los datos privados. Los hashes detectan cambios respecto al manifiesto: no cifran ni prueban autenticidad frente a alguien que pueda reemplazar ambos. Se mantienen secretos de configuración y claves de cifrado fuera de este bundle; sin esas claves, credenciales cifradas restauradas pueden seguir siendo inutilizables.

### Verificar y restaurar sin tocar la instancia activa

Usar la ruta exacta `backup` devuelta por el comando anterior:

```bash
python3 scripts/recuperacion_local.py verify <ruta_del_bundle>
python3 scripts/recuperacion_local.py restore-isolated <ruta_del_bundle>
```

`verify` comprueba integridad de archivos/manifiesto y permisos; **no acredita recuperación SQL**. `restore-isolated` exige formato 2, crea un contenedor nuevo con la misma imagen PostgreSQL local, contraseña temporal aleatoria, red `none`, sin puertos publicados y PGDATA en tmpfs de 1 GiB. Requiere memoria suficiente: este ensayo está diseñado para la base local, no para bases grandes. No reemplaza ningún contenedor existente. Restaura mediante `pg_restore --exit-on-error --single-transaction`, copia media a un directorio nuevo bajo `var/recovery` y compara datos, secuencias, restricciones, índices, funciones, triggers y referencias de archivos. En caso de fallo elimina únicamente el entorno temporal recién creado.

Las restricciones `CHECK` se comparan normalizando un caso concreto de PostgreSQL: cast de un array de literales `varchar` a `text[]`, equivalente al cast individual de cada literal. No se omiten restricciones ni se ignoran cambios de valores permitidos; esto tiene una prueba de regresión. No se afirma que el comparador demuestre equivalencia semántica general de cualquier SQL.

La salida indica `container`, `media_root` y el informe privado. El contenedor se deja vivo para el ensayo de migraciones y lectura funcional; su tmpfs es temporal y no constituye otro backup. Al terminar, comprobar la etiqueta `org.tesismcp.recovery=1` del nombre devuelto y eliminar **solo ese contenedor** con `podman rm --force <nombre_del_ensayo>`. No usar comandos de limpieza global ni volúmenes de la base activa. Conservar el bundle y el informe; la copia de media del ensayo puede retirarse tras guardar evidencia.

### Ensayar migraciones y lectura

Ejecutar el código vigente con `DATABASE_URL` apuntando al contenedor aislado. Si se usa la imagen de verificación, compartir exclusivamente su red mediante `--network container:<nombre_del_ensayo>`, montar ProyectoCI en solo lectura, ocultar `.venv` del host y montar la media restaurada. Leer la contraseña temporal desde la configuración local de ese contenedor sin imprimirla; pasar la URL mediante entorno, no pegarla en documentación o logs.

Orden de comandos dentro del entorno con dependencias:

```bash
python backend/manage.py migrate --check
python backend/manage.py migrate --plan
python backend/manage.py migrate --noinput
python backend/manage.py migrate --check
python scripts/recuperacion_local.py check-app --media-root <media_restaurada_montada>
```

El primer check debe fallar si el backup quedó antes de las migraciones actuales. Ese fallo esperado confirma que se está comprobando la base restaurada. `check-app` usa una transacción de solo lectura: lista fuentes y extractos mediante servicios con el tesista real, abre archivos a través del storage Django y comprueba los hashes; para PDFs también ejecuta `pdfinfo`. No inicia sesiones con escritura ni llama a proveedores externos. No equivale a un recorrido completo del frontend ni prueba OAuth, correo o IA real.

En el host:

```bash
python3 scripts/recuperacion_local.py comparar-legacy <ruta_del_bundle> \
  --container <nombre_del_ensayo> --media-root <media_restaurada>
```

Compara todas las columnas previas de cada tabla respaldada. Solo permite filas adicionales en `django_migrations`, `django_content_type` y `auth_permission`; ninguna fila previa puede desaparecer/cambiar. Si una migración futura transforma legítimamente columnas previas, este control fallará y se deberá inspeccionar y documentar la transformación; no relajar globalmente la comparación.

### Actualizar la base local y cerrar el ensayo

Solo después de un restore satisfactorio, ensayo de migraciones, preservación de datos y lectura funcional: comprobar que la base activa y media siguen en el estado respaldado, mantener escritores detenidos, aplicar las migraciones allí y repetir el check/lectura y comparación de datos previos. No restaurar el dump sobre la base activa para probarlo. Si la actualización falla, detenerse y diagnosticar; el backup probado permite preparar un entorno recuperado separado antes de decidir una sustitución controlada.

Finalmente ejecutar `TESISMCP_DB_CONTAINER=tesismcp-local-pg ./scripts/verificar_podman.sh`, que ejecuta `python3 scripts/verificar_proyecto.py` con dependencias y PostgreSQL reales. La comprobación de migraciones aplicadas debe consultar la base indicada por `DATABASE_URL`, no la base temporal de pytest. Un `makemigrations --check` exitoso solo comprueba correspondencia entre modelos y archivos.

Este procedimiento sigue siendo manual. No instala timer/cron, no fija retención, no elimina copias previas y no copia automáticamente a otro disco. Las políticas y el destino independiente siguen pendientes de decisión.

## 9. Registro de la reparación ejecutada

Corte: noche del 26/10/2026 (America/Lima); los nombres de los bundles usan UTC del 27/10/2026. Instancia activa: `tesismcp-local-pg`, base/usuario `tesismcp`. PostgreSQL y `pg_dump`: `16.15 (Debian 16.15-1.pgdg12+2)`; extensión vector `0.8.7`. No se activó un servidor público ni un planificador.

Se respetó el orden: corregir el estado documental → respaldar DB+media → restaurar en aislamiento → ensayar y aplicar migraciones → añadir el control de migraciones aplicadas. La instancia inicialmente tenía `thesis` hasta `0023`; los archivos llegaban a `0044`. No se crearon migraciones nuevas: se aplicaron las 21 ya existentes tras inspeccionar su plan y sus operaciones.

**Bundle de recuperación probado:** `var/backups/backup-20261027T041734Z-e1225083`. Contiene la base **anterior** a la actualización (`0023`) y sus nueve archivos. Para recuperar ese corte usando el código vigente se restaura primero y se aplica después el mismo plan de migraciones ensayado; no anunciar que este dump contiene el esquema `0044`. Los backups previos se conservaron. Los dumps/manifiestos son privados y están bajo rutas ignoradas; no adjuntarlos a prompts ni publicarlos.

| Evidencia ejecutada | Tiempo | Salida / resultado |
|---|---:|---|
| Auditoría previa `python3 -m core.grounding.auditoria_cli` | 6.22 s | 0; 9/9 documentos |
| `recuperacion_local.py backup --container tesismcp-local-pg --maintenance-confirmed` (formato 2) | 154.57 s | 0; 45 tablas, nueve archivos y nueve referencias comprobadas |
| `recuperacion_local.py verify` sobre el bundle probado | 0.04 s | 0; integridad/permisos correctos |
| `recuperacion_local.py restore-isolated` | 74.60 s | 0; datos, secuencias, esquema y media coinciden con el alcance declarado |
| `manage.py migrate --check` antes de migrar la copia | 5.46 s | 1 esperado: detecta migraciones pendientes |
| `manage.py migrate --plan` en la copia | 5.70 s | 0; plan `0024`–`0044` inspeccionado |
| `manage.py migrate --noinput` en la copia | 14.57 s | 0; 21 migraciones aplicadas |
| `manage.py migrate --check` después en la copia | 12.32 s | 0; sin pendientes |
| `recuperacion_local.py comparar-legacy` en la copia | 44.11 s | 0; preservadas filas/columnas previas de 45 tablas |
| `recuperacion_local.py check-app` en la copia | 9.11 s, incluido contenedor | 0; lectura de 15 proyectos, 25 fuentes y nueve archivos |
| Cotejo activo antes de migrar | 73.96 s | 0; DB/esquema/media iguales al backup y sin otras sesiones |
| `manage.py migrate --noinput` en la base activa | 27.25 s | 0; `0024`–`0044` aplicadas |
| `recuperacion_local.py comparar-legacy` en la base activa | 49.88 s | 0; preservadas filas/columnas previas de 45 tablas y nueve referencias |
| `recuperacion_local.py check-app` en la base activa | 10.02 s, incluido contenedor | 0; lectura de 15 proyectos, 25 fuentes y nueve archivos |
| Nuevo control `check_applied_migrations()` en base activa | 5.48 s, incluido contenedor | 0; 44 migraciones `thesis` aplicadas y tablas de búsqueda presentes |
| Nuevo control `check_applied_migrations()` contra base vacía aislada | 8.17 s, incluido contenedor | 1 esperado: rechaza estado sin migraciones |
| Pruebas de guardas `pytest backend/thesis/tests/test_recuperacion_local.py -q -p no:cacheprovider` | 1.56 s de pytest | 0; once pruebas |

Las primeras dos restauraciones fueron rechazadas por la representación de tres casts `varchar[]`→`text[]` en restricciones `CHECK`, no por pérdida de filas. La segunda ejecución duró 80.25 s; se diagnosticaron las definiciones completas y se incorporó la normalización acotada descrita en el procedimiento. Ambos contenedores fallidos se eliminaron sin tocar la instancia activa. Un ensayo diagnóstico adicional se eliminó al finalizar. No se ocultó el fallo ni se desactivó la comprobación de restricciones.

Evidencia operacional detallada en archivos privados bajo `var/recovery`: `execution-evidence.json`, `django-commands.jsonl` y el `restore-report.json` del ensayo. El reporte de restauración acredita el momento anterior a migrar la copia; las comprobaciones posteriores tienen registros separados. El control de datos previos permite filas nuevas de permisos/tipos/migraciones que Django crea, pero no elimina ni cambia ninguna fila previa.

El contenedor de ensayo satisfactorio y su media temporal se retiraron después de las comprobaciones; se conservaron el bundle y los informes privados. No quedan contenedores de recuperación en ejecución.

## 10. Ensayo y aplicación de migraciones BYOA (28/10/2026)

Se aplicaron las migraciones existentes `0045`–`0047` en la base local después de detener el `runserver`, crear un bundle privado nuevo y completar la restauración aislada. No se generaron migraciones adicionales ni se restauró sobre la base activa.

**Bundle DB+media:** `var/backups/backup-20261028T111135Z-332b230e`. El helper verificó el catálogo del dump, permisos, hashes, inventario de filas/esquema y referencias DB→media antes y después. Contiene 69 tablas, 10 archivos de media y 9 referencias comprobadas. Los registros previos documentan una base de 0044; este bundle representa la base local 0044 inmediatamente antes de la actualización 0045–0047.

| Evidencia | Resultado |
|---|---|
| `recuperacion_local.py backup ... --maintenance-confirmed` | Exit 0; bundle privado, 69 tablas, 10 archivos, 9 referencias; 209.08 s |
| `recuperacion_local.py restore-isolated` | Exit 0; filas, secuencias, esquema y media coinciden; aislamiento de red, sin puertos; 101.28 s |
| `migrate --check` en copia, antes de migrar | Exit 1 esperado; detectó actualizaciones pendientes |
| `migrate --plan` en copia y luego en la base activa | Exit 0; en ambos casos exactamente `0045`, `0046`, `0047` |
| `migrate --noinput` en copia | Exit 0; las tres migraciones se aplicaron |
| `migrate --check` en copia | Exit 0; sin migraciones pendientes |
| `recuperacion_local.py comparar-legacy` en copia | Exit 0; 69 tablas previas preservadas, 9 referencias verificadas |
| `recuperacion_local.py check-app` en copia (solo lectura) | Exit 0; servicios listaron 15 proyectos y 25 fuentes; Django leyó 9 archivos y validó los hashes |
| Cotejo de base activa y media antes de migrar | Exit 0; 69 tablas/9 referencias preservadas, 10 archivos de media iguales al bundle y 0 sesiones de aplicación |
| `migrate --noinput` en base activa | Exit 0; `0045`–`0047` aplicadas |
| `manage.py check` + `migrate --check` en base activa | Exit 0; 0 issues y sin pendientes |
| `recuperacion_local.py comparar-legacy` en base activa | Exit 0; 69 tablas previas preservadas, 9 referencias verificadas |
| `recuperacion_local.py check-app` en base activa (solo lectura) | Exit 0; 15 proyectos, 25 fuentes y 9 archivos leídos |
| Reinicio del backend y solicitudes GET | Exit 0; `GET /api/v1/auth/session/` y la página frontend respondieron HTTP 200 |

El contenedor PostgreSQL temporal se eliminó tras las comprobaciones; se conservó `var/recovery/tesismcp-recovery-c22241869f7b/restore-report.json` y se retiró su copia duplicada de media. El bundle de respaldo y los reportes permanecen bajo `var/`, directorios privados ignorados por Git. No se mostró ni documentó la contraseña temporal del contenedor.

La puerta integral posterior a esta actualización se ejecutó mediante `TESISMCP_DB_CONTAINER=tesismcp-local-pg ./scripts/verificar_podman.sh`, que ejecuta `python3 scripts/verificar_proyecto.py` contra PostgreSQL local: **8/8 controles, 223 pruebas, 411.61 s, exit code 0** (pytest 391.78 s). El log privado quedó en `var/recovery/verification-final-20261028.log`. **[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]** para el estado local comprobado. El gate no prueba Zotero OAuth, correo saliente, runtime BYOA externo ni despliegue cloud.

Las limitaciones operativas siguen vigentes: el respaldo está en el mismo equipo/disco, no hay horario ni retención automática, y no se ha demostrado recuperación ante pérdida del disco ni despliegue cloud.

## 11. Aplicación de `0048` para runtimes BYOA locales (28/10/2026)

Se detuvo el backend local para aplicar la migración de opciones de runtime de `AgentConnection`, después de confirmar con el usuario la ventana de mantenimiento. PostgreSQL se mantuvo activo. El servidor Django detenido no se encontró como contenedor al finalizar el respaldo; tras la migración se inició de nuevo desde el entorno `.venv` del repositorio en `127.0.0.1:8000`, puerto al que apunta Vite. El servidor preexistente en `127.0.0.1:8010` y el frontend en `8443` no se tocaron.

**Bundle DB+media:** `var/backups/backup-20261028T115057Z-4a21e7c9`. `verify` pasó; el manifiesto y los checksums cubren 70 tablas, 10 archivos de media y 9 referencias DB→media. Antes de cambiar la base activa, su inventario de filas, estructura y archivos coincidió con el bundle.

| Evidencia | Resultado |
|---|---|
| `recuperacion_local.py verify` | Exit 0; checksums verificados, 10 archivos |
| `recuperacion_local.py restore-isolated` | Exit 0; `restore_verified=true`, 9 referencias, red `none`, sin puertos; 90.37 s |
| `migrate --check` antes del ensayo aislado | Exit 1 esperado; base restaurada con migración pendiente |
| `migrate --plan` en copia | Exit 0; solo `thesis.0048_agentconnection_runtime_choices` |
| `migrate --noinput` en copia | Exit 0; `0048` aplicada |
| `migrate --check` y `manage.py check` en copia | Exit 0; sin pendientes, 0 errores del sistema |
| `recuperacion_local.py comparar-legacy` en copia | Exit 0; 70 tablas previas preservadas y 9 referencias; 55.07 s |
| Cotejo de la base activa y media antes de migrar | Exit 0; filas, esquema y media coinciden con el bundle; 9 referencias |
| Plan y aplicación en base activa | Exit 0; plan contenía solo `0048`; migración aplicada |
| `migrate --check`, `manage.py check`, `check-app` activos | Exit 0; 0 pendientes/errores; lectura de 15 proyectos, 25 fuentes y 9 archivos |
| `recuperacion_local.py comparar-legacy` activo | Exit 0; 70 tablas previas preservadas y 9 referencias; 52.89 s |
| Reinicio y `GET /health/` | Exit 0; HTTP 200, `{"status": "ok"}` en `127.0.0.1:8000` |

La copia PostgreSQL aislada se eliminó después de guardar `var/recovery/tesismcp-recovery-ec56e5302154/restore-report.json`; el bundle privado permanece. Los informes de backup, restauración y los datos de acceso no se publican ni se incluyen en Git. El ensayo cubre la migración y lectura local; no constituye una llamada de modelo Codex/OpenCode ni comprueba autenticación real de esos proveedores.

El backend local quedó levantado. La puerta integral posterior se ejecutó con `TESISMCP_DB_CONTAINER=tesismcp-local-pg ./scripts/verificar_podman.sh`, que invoca `python scripts/verificar_proyecto.py` dentro de la imagen de verificación y consulta la base local por `DATABASE_URL`.

| Puerta integral posterior a BYOA/0048 | Resultado |
|---|---|
| Grounded Truth | Exit 0; 9/9 PDF |
| Django `check` | Exit 0; 0 errores/advertencias |
| `makemigrations --check --dry-run` | Exit 0; 0 discrepancias |
| `migrate --check --database default` | Exit 0; sin migraciones pendientes |
| `pytest --reuse-db -q` | Exit 0; 227 pruebas; 400.06 s |
| Higiene de repositorio | Exit 0 |
| Consistencia doc-código | Exit 0; 59 modelos, 48 migraciones, 32 pasos, 34 herramientas MCP, 35 prompts; 95 Markdown y 0 enlaces rotos |
| Auditoría adversaria | Exit 0 |
| Total | **8/8 controles; 420.37 s; exit code 0** |

Veredicto `[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]` para el estado local comprobado en esta ejecución. El gate no demuestra una llamada real autenticada a Codex/OpenCode/Antigravity, ni OAuth Zotero, correo saliente, validez científica o disponibilidad cloud.

Después de sincronizar los documentos de estado, se ejecutó también el comando literal `python3 scripts/verificar_proyecto.py` con el Python del entorno `.venv` y la misma base `DATABASE_URL`: **8/8 controles, 227 pruebas, 386.76 s, exit code 0** (pytest 371.54 s). La consistencia doc-código volvió a comprobar 59 modelos, 48 migraciones y 0 enlaces rotos. Este es el resultado directo final que satisface la instrucción de `AGENTS.md`.

**Verificación integral del corte anterior a BYOA/0048:** `TESISMCP_DB_CONTAINER=tesismcp-local-pg ./scripts/verificar_podman.sh` ejecutó `python3 scripts/verificar_proyecto.py` con PostgreSQL real: **8/8 controles, 214 pruebas, exit code 0**, 508.47 s de gate (535.29 s incluido build/arranque; pytest 482.20 s). Salida completa en `var/recovery/verification-final.log` y resultado/tiempo en `var/recovery/verification-final.json`. Este resultado corresponde al corte anterior y no sustituye la puerta posterior a `0048` registrada arriba. El gate no prueba periodicidad de backups, pérdida del disco, secretos externos ni disponibilidad del frontend.

**Pendiente después de esta reparación:** definir horario y retención de copias, destino fuera del mismo disco, custodia/recuperación de secretos, configuración segura por entorno (incluido el tratamiento de parámetros TLS en `DATABASE_URL`), despliegue y aceptación integrada. B9 y las integraciones externas siguen con sus condiciones anteriores. B10 completo sigue abierto.

## 12. Validación B7 y runtime local (28/10/2026)

### Cierre de la validación de extracción estructural

Se ejecutó un recorrido real en un PostgreSQL temporal de prueba, independiente de `tesismcp-local-pg`:

| Etapa | Evidencia |
|---|---|
| Carga por `POST /api/v1/projects/{id}/sources/upload` | HTTP 202; PDF de 753 páginas; modo `LAYOUT`; selección física 52–53; progreso inicial `QUEUED` |
| Worker documental | `PDF_EXTRACT`, un intento, `SUCCEEDED`; progreso `COMPLETED`; 2/2 páginas estructuradas; 2 tablas; 0 páginas de layout fallidas |
| Persistencia/consulta por API | Excerpt disponible para páginas 52 y 53; segmentos `TABLE` accesibles con localizador físico y metadatos de celdas |
| Tabla página 52 | 3 columnas detectadas, 13 filas de datos, 42 celdas; requiere revisión visual |
| Tabla página 53 | 3 columnas detectadas, 9 filas de datos, 30 celdas; requiere revisión visual |
| Estado del documento | `OCR_REQUIRED`: el PDF contiene otras 10 páginas escaneadas fuera de la selección. No se marcó el libro completo como texto verificado. |
| Aislamiento | Migraciones y datos de prueba estuvieron en un contenedor PostgreSQL separado; se eliminó el contenedor temporal y el cache temporal de modelos al terminar. |

Esta validación demuestra el contrato API → cola/worker → PostgreSQL → API para el caso de tablas digitales seleccionado. No equivale a una evaluación de precisión de OCR en las 10 páginas escaneadas, ni a una prueba visual del navegador.

### Registro del 28/10/2026: runtime local de aquel corte

En este corte se continuó con Podman. `tesismcp-local-pg` estaba activo y su base y volumen no se tocaron. Docker seguía como alternativa futura. La validación B7 se ejecutó con un contenedor PostgreSQL aislado de Podman, que se retiró. La puerta integral estaba diferida en ese momento. Esta nota conserva el estado histórico y no describe las pruebas Compose posteriores.

## 13. Migración 0049 de anclas estables (28/10/2026)

- Se detuvieron Django y el worker documental para obtener una copia consistente. El primer intento de backup detectó una sesión activa y no se consideró válido; tras detener también al worker, el backup completó sin cambiar datos.
- Bundle DB+media: `var/backups/backup-20261028T200156Z-f1a2a0c0`. Incluye 70 tablas, 10 archivos y 9 referencias DB→media.
- `restore-isolated` devolvió `restore_verified: true`, 9 referencias verificadas, red `none` y sin puertos publicados. El contenedor temporal se retiró al terminar.
- `DJANGO_DEBUG=1 .venv/bin/python backend/manage.py migrate --noinput` aplicó `thesis.0049_reviewcomment_stable_block_anchors` correctamente. Es una migración aditiva de campos nullable y una restricción; no reescribe comentarios anteriores.
- Django y `run_document_worker` se reiniciaron. `/health/` respondió HTTP 200.
- `npm run build` pasó (81 módulos; bundle principal 575.70 kB comprimido 156.27 kB) con el aviso de tamaño de chunk >500 kB.
- Después de corregir cuatro fallos identificados, `python3 scripts/verificar_proyecto.py` pasó 8/8: 9/9 PDFs; Django check; `makemigrations --check`; `migrate --check`; 231 pruebas; higiene; consistencia (59 modelos/49 migraciones/0 enlaces rotos); auditoría adversaria. Tiempo total: 375.02 s; exit code 0.
- No se ejecutó la ronda visual de navegador autenticado. El estado del backend/web se comprobó con `/health/` HTTP 200; esto no equivale a validar el flujo completo con una sesión de tesista/asesor.

## 14. Actualización de operación local (04/11/2026)

- La copia española pasó una puerta integral posterior con 8/8 controles, 234 pruebas y exit code 0 en un entorno con dependencias instaladas y la base `tesismcp_espanol`. Esta evidencia es posterior a la migración `0049`.
- Se configuró localmente `podman-compose` 1.5.0 como proveedor de `podman compose` para Podman 5.7 mediante `~/.config/containers/containers.conf`. Esa configuración de usuario no forma parte del repositorio y cada integrante que use Podman debe instalar/configurar su proveedor.
- En una pila aislada de Podman se aplicaron migraciones, se inició `db` + `web` y `/health/` y `/api/v1/auth/session/` respondieron HTTP 200. Se retiraron los recursos de esa prueba.
- En otra pila aislada de Docker Compose se construyó la imagen `web`, se aplicaron migraciones, se inició `db` + `web` y ambas rutas respondieron HTTP 200. Se retiraron sus contenedores, volúmenes e imagen de prueba. Esto acredita arranque local de esos dos servicios, no el despliegue completo de `worker`, `ai_worker`, GROBID, frontend, OCR ni proveedores externos.
- Un intento posterior de ejecutar `python3 scripts/verificar_proyecto.py` directamente con `/usr/bin/python3` produjo 2/8 y exit code 1: el entorno anfitrión no tenía Django, pytest, MCP ni Pydantic. La puerta requiere el entorno Python del proyecto o su imagen de verificación. `scripts/verificar_podman.sh` usa Podman por defecto y admite `CONTAINER_RUNTIME=docker`, aunque esa variante integral con Docker aún no se ha ejecutado.
