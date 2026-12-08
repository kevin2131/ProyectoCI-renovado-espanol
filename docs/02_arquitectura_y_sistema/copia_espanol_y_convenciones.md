# Copia en español: alcance y convenciones

Esta carpeta es una copia independiente de ProyectoCI-renovado. Se parte del estado local existente, incluidos sus cambios no confirmados. La carpeta fuente no se modifica.

> **Estado actual (2026-11-04):** traducción en curso. Ya se aplicaron cambios amplios a identificadores internos, comentarios, CSS y documentación en frontend y backend; quedan remanentes por auditar. No se ha ejecutado todavía la verificación funcional final. Para ver el progreso y sus límites, consultar [plan_traduccion_restante.md](./plan_traduccion_restante.md) y los inventarios específicos. No interpretar la lista «Traducido» como cierre de todo el código.

## Revisión del 2026-11-04

La ruta activa del frontend usa `src/aplicacion/` y `src/funcionalidades/`; el backend usa `thesis.servicios`, `thesis.integraciones`, `thesis.entornos_agente` y `materializadores_pasos`. La comprobación de TypeScript y `manage.py check` pasan tras estos renombrados. La traducción de variables privadas y nombres de pruebas continúa pendiente de una pasada semántica por símbolo; ver el plan de traducción. No se declara verificación integral completada.

## Traducido

- Tipos y funciones exportados por la API del frontend activo y sus usos en la aplicación.
- Esquemas de entrada/salida y nombres internos de controladores HTTP del backend.
- Identificadores internos camelCase comunes del frontend.

## Conservado por contrato

- Claves JSON como project_id, state_version y expected_version, y las rutas HTTP /api/v1/....
- Campos y nombres de modelos Django, migraciones, comandos y herramientas MCP ya establecidos.
- Palabras reservadas y símbolos que exigen Python, Django, React, TypeScript, Vite o bibliotecas de terceros.
- Protocolos y nombres externos: JSON, OAuth, DOI, OCR, PDF, DOCX, IEEE, Zotero, Semantic Scholar, OpenAlex y GROBID.

Django no traduce automáticamente las claves JSON: se definen en esquemas y serializadores. Esta copia cambia nombres internos de código de integración, pero conserva las claves que viajan por HTTP y no agrega una segunda capa de alias.

## Aislamiento local

- Compose project: tesismcp-espanol
- PostgreSQL: puerto anfitrión 5433, base tesismcp_espanol
- API Django: puerto anfitrión 8001
- GROBID: puerto anfitrión 8071
- Frontend activo: puerto 8444

La copia no contiene archivo .env, base local, documentos privados, entornos virtuales ni node_modules. Cada integrante debe instalar dependencias y configurar sus credenciales.

TesisMCP/ es el frontend activo. TesisMCP_Frontend/ se conserva como referencia histórica de Figma.

No se renombraron modelos/columnas ni cada variable privada de los servicios de dominio: hacerlo sin migraciones y revisión de persistencia podría cambiar la base de datos o contratos externos.
