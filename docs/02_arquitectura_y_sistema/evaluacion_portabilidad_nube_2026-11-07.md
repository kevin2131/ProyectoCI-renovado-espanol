# Evaluación de portabilidad y despliegue en la nube de TesisMCP

> **Actualización de alcance al 08/11/2026:** la integración de cuentas, rutas React y configuración local de Compose pasó pruebas, pero no añadió un despliegue público ni validó correo SMTP externo, almacenamiento compartido, colas durables o migración de la base activa. El análisis de portabilidad que sigue continúa como evaluación por lectura de código del 07/11. Ver [registro de integración](../07_desarrollo_prototipo/registro_integracion_main_2026-11-08.md).

**Fecha de inspección:** 07/11/2026. **Alcance:** lectura del código y de la configuración versionada de esta copia. No se ejecutaron pruebas, contenedores ni despliegues para esta evaluación. Los resultados históricos de [B10](./paquete_b10_operacion_local_y_despliegue.md) no se presentan aquí como evidencia de un despliegue en la nube.

## Veredicto

La estructura permite **preparar un despliegue en una sola máquina virtual**: el backend tiene una imagen, la API y los trabajadores son procesos separados, y PostgreSQL y los archivos tienen volúmenes declarados. Sin embargo, el `compose.yaml` actual configura un entorno **local de desarrollo**. El repositorio no contiene todavía una configuración integral para publicar el frontend y la API con dominio, TLS, secretos y respaldos operados como servicio. Escalar la aplicación entre varias máquinas exige cambios adicionales, sobre todo en el almacenamiento de archivos.

Esta es una evaluación de portabilidad basada en código; no demuestra que el sistema funcione, sea seguro o esté disponible en un proveedor concreto.

## Evidencia en el código

| Área | Lo que ya facilita el traslado | Límite observado |
| --- | --- | --- |
| Procesos | El [Dockerfile](../../Dockerfile) instala las dependencias, recopila estáticos, ejecuta con un usuario no privilegiado y arranca Gunicorn. [Compose](../../compose.yaml) separa `web`, `worker`, `ai_worker` y PostgreSQL. | Compose no publica ni construye el frontend y no define un proxy de entrada o terminación TLS. La imagen no ejecuta migraciones al arrancar; estas necesitan un paso de despliegue controlado. |
| Configuración Django | [settings.py](../../backend/config/settings.py) toma `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DATABASE_URL` y la confianza en el proxy del entorno. Fuera de `DEBUG`, exige clave secreta y activa cookies seguras y redirección HTTPS. | En [Compose](../../compose.yaml), `DEBUG=1` y la creación del usuario demo están habilitados por defecto. La contraseña y la URL de PostgreSQL están fijadas para la base local. Los servicios se publican en `127.0.0.1`. No es una configuración de producción lista para usar. |
| PostgreSQL | [settings.py](../../backend/config/settings.py) acepta una URL PostgreSQL, por lo que la aplicación puede apuntar a otra instancia si se configura. | El analizador de `DATABASE_URL` solo extrae usuario, contraseña, host, puerto y nombre. No traslada parámetros de consulta como `sslmode` a la configuración de Django. No se ha verificado una base administrada ni su conexión TLS. |
| Archivos y modelos | [Compose](../../compose.yaml) declara volúmenes persistentes y comparte los archivos de usuario entre `web` y `worker`. | `STORAGES.default` usa `FileSystemStorage`, `MEDIA_ROOT` apunta al disco y servicios como [fuentes.py](../../backend/thesis/servicios/fuentes.py) trabajan con rutas `Path`. Esto requiere un volumen persistente accesible por los procesos que necesiten los archivos. Un almacén de objetos remoto requeriría adaptar esas operaciones; cambiar solo `STORAGES` no basta. |
| Frontend | El [cliente API](../../TesisMCP/src/api/cliente.ts) usa `/api/v1` en el mismo origen, una base adecuada para servir web y API bajo un dominio común. | El proxy de [Vite](../../TesisMCP/vite.config.ts) configura el servidor de desarrollo. Falta definir cómo construir y servir la aplicación compilada y cómo dirigir `/api/v1`, `/admin/` y `/health/` hacia Django. |
| Salud y capacidad | [urls.py](../../backend/config/urls.py) ofrece `/health/` y consulta PostgreSQL. Los trabajadores usan la base como cola. | `/health/` no informa el estado de los trabajadores. El [trabajador documental](../../backend/thesis/management/commands/run_document_worker.py) y el [trabajador de IA](../../backend/thesis/management/commands/run_ai_worker.py) toman bloqueos globales: crear más réplicas de esos comandos no aumenta automáticamente el número de procesos activos. |
| Recuperación | Existe [recuperacion_local.py](../../scripts/recuperacion_local.py) para respaldar conjuntamente PostgreSQL y media y ensayar una restauración aislada. | El propio script indica que requiere detener escritores y que no programa respaldos, conserva claves ni crea una copia fuera del disco. |
| Servicio GROBID | Puede ejecutarse como servicio opcional de [Compose](../../compose.yaml). | La integración de [grobid.py](../../backend/thesis/integraciones/grobid.py) admite solo HTTP hacia `localhost`, `127.0.0.1` o `grobid`; una instancia remota con otro nombre no funcionaría con la validación actual. |

## Trabajo mínimo antes de un piloto en una sola máquina virtual

1. Preparar configuración separada de producción: `DEBUG=0`, sin usuario demo, claves y credenciales externas al repositorio, dominios/orígenes reales y una URL de base de datos configurable en todos los procesos.
2. Construir el frontend y servirlo con un proxy que termine TLS y dirija las rutas de API, administración y salud. Configurar y comprobar el encabezado de protocolo que Django acepta del proxy; con la redirección HTTPS activa, un encabezado incorrecto puede causar redirecciones repetidas.
3. Definir almacenamiento persistente privado para `MEDIA_ROOT`, un procedimiento explícito de migraciones y una recuperación de PostgreSQL y media adecuada al servidor elegido.
4. Comprobar en ese entorno los recorridos de sesión, carga y descarga de archivos, trabajadores, restauración y comportamiento tras reinicios. Ninguna de estas comprobaciones se hizo para esta nota.

## Si se busca escalar entre varias máquinas

La principal decisión pendiente es cómo compartir o sustituir el almacenamiento local de archivos. También habría que revisar la coordinación y capacidad de los trabajadores, la conexión segura a una base administrada y la supervisión de la API y de las colas. No se debe interpretar la separación actual de servicios como prueba de que ya existe escalado horizontal.

El plan operativo y los criterios de cierre del proyecto están en [B10: operación local y despliegue](./paquete_b10_operacion_local_y_despliegue.md).
