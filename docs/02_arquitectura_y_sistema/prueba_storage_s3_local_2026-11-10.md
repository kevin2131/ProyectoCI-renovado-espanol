# Ensayo local de carga, migración y restauración S3-compatible

**Fecha:** 10/11/2026. **Resultado local:** aprobado, 6/6 pruebas y script exit 0. **Alcance:** solo archivos sintéticos en contenedores temporales. No se usaron credenciales de producción, archivos académicos reales, cuentas cloud ni un proveedor externo. Esto no es un despliegue ni demuestra que el sistema completo pueda alojarse gratis.

## Implementación probada

- Django usa la interfaz STORAGES; TESISMCP_STORAGE_BACKEND conserva FileSystemStorage por defecto y permite activar storages.backends.s3.S3Storage. La configuración S3 deja default_acl=None, autenticación en query string, firma SigV4, file_overwrite=False y Cache-Control: private, no-store. No hace público el bucket: el operador del proveedor real aún debe aplicar una política privada.
- Las rutas POST inician una sesión de carga, renuevan el PUT temporal o confirman el archivo. La sesión registra usuario, proyecto, propósito, tamaño, tipo y claves aleatorias de staging/final. Requiere propietario del proyecto.
- El cliente sube por PUT a staging. La aplicación comprueba Content-Length, tipo declarado y SHA-256 leyendo por bloques. Después copia el objeto a una clave final no expuesta y llama el servicio de dominio con esa clave verificada. El registro no se crea/activa antes de verificar. El lease serializa confirmaciones y el resultado guardado hace idempotente el retry.
- SOURCE, MANUSCRIPT, DATASET y DATASET_VERSION usan los servicios de dominio existentes, preservando sus campos y hashes. Se limita el tiempo de la URL PUT a 15 minutos; la sesión dura hasta 24 horas.
- El migrador enumera claves referenciadas por fuentes, derivados, manuscritos, versiones de datasets y figuras; copia en streaming y compara tamaño/SHA-256 sin cambiar claves de PostgreSQL. Por defecto hace dry-run; --apply realiza la copia y conserva el origen.
- El comando de respaldo empaqueta solo objetos referenciados, registra clave/tamaño/hash y crea el archivo con permiso local 0600 sin sobrescribir uno existente. La restauración valida manifiesto, nombres, tamaños y SHA-256 y conserva la clave exacta. El dump/restore PostgreSQL es un paso separado y debe corresponder a la misma ventana de respaldo.

## Entorno y comando

Comando reproducible:

    ./scripts/probar_storage_s3_local.sh

El script levanta SeaweedFS 4.53 y PostgreSQL/pgvector 16 con Podman. Los puertos se enlazan a loopback; los datos de ambos servicios están en tmpfs y los contenedores/configuración temporal se eliminan al salir. Crea credenciales aleatorias exclusivas de la prueba. El frontend permitido para CORS se limita a localhost:5173 y 127.0.0.1:5173.

## Evidencia del último ensayo

| Comprobación | Resultado |
| --- | --- |
| Migraciones Django en la base temporal, incluidas 0052 y 0053 | Aplicadas; no se conectó ni migró la base activa. |
| Suite backend/thesis/tests/test_cargas_archivos_s3.py | **6 passed in 28.53s**, sin advertencias de teardown. |
| PUT firmado, preflight CORS | PUT completado con firma; OPTIONS devolvió origen permitido y método PUT. No hubo prueba de navegador. |
| Bucket privado | GET anónimo rechazado (401/403) en SeaweedFS local. |
| Colisiones de nombre, permisos y proyecto | Mismo nombre genera claves/URL distintas; usuario ajeno y proyecto ajeno reciben 404. |
| Interrupción, tamaño y hash | Confirmación sin PUT queda incompleta; tamaño o hash distinto no activa registro; una nueva URL permite reintentar. |
| Concurrencia e idempotencia | La segunda confirmación durante un lease recibe 409 UPLOAD_IN_PROGRESS; una sola versión se crea y el retry devuelve el mismo resultado. |
| Huérfanos | Limpieza expira sesión primero, conserva staging mientras la URL PUT siga vigente y borra staging/final cuando ya es seguro. |
| Migración | Copia un archivo sintético desde alias local a S3-compatible, verifica bytes y mantiene su clave DB. |
| Respaldo/restauración | pg_dump custom-format restaurado a una segunda base temporal; se borró el objeto, se restauró el bundle y DB+objeto conservaron la clave, el tamaño y SHA-256. |
| Duración total | **64 s**, medida por el propio script hasta antes de terminar la limpieza de contenedores. |
| Código de salida del comando | **0**. |

Los archivos son una tabla CSV sintética, un DOCX creado en memoria y bytes de fixture PDF para el flujo de alta. El fixture PDF solo valida almacenamiento/hash/registro de origen: no prueba extracción PDF, OCR, GROBID, Office en nube ni consumo de memoria. El tamaño de archivo y el perfil CPU/RSS tampoco son representativos.

## Qué falta con el proveedor real

SeaweedFS prueba una implementación local compatible con parte de la API S3; no sustituye una prueba con R2, B2, AWS u otro proveedor. Antes de usar documentos reales debe verificarse en un bucket privado de ensayo:

1. Firma PUT, cabecera de longitud/tipo, expiración, endpoint visible para el navegador y CORS del dominio real; repetir el flujo en un navegador.
2. Política del bucket, permisos IAM mínimos, denegación anónima, lectura/HEAD/copy/delete, consistencia y límites de tamaño/operaciones del plan contratado.
3. Reanudación desde cero con URL renovada (no se implementó multipart ni reanudación por partes), objetos tardíos tras expirar una URL y lifecycle de staging.
4. Copia de respaldo cifrada, retención fuera del bucket principal y restauración en cuenta/proyecto separado. El bundle local se limita con modo 0600, pero no cifra sus contenidos.
5. Rendimiento con tamaños y tipos representativos y sin datos sensibles: consultas, latencia, CPU, memoria pico, tamaño de objetos/tabla y crecimiento. Todo eso sigue **NO MEDIDO**.

No se recomiendan aquí cuotas gratuitas ni un proveedor cloud: el ensayo no consulta una cuenta, no demuestra elegibilidad sin pago ni límites vigentes de una cuenta real. La matriz global A–G continúa abierta; el estado de esta prueba es solo la fila C local.
