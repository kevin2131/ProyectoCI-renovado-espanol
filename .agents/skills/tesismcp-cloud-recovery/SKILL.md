---
name: tesismcp-cloud-recovery
description: Diagnostica y recupera recorridos cloud de TesisMCP que funcionan localmente pero fallan o quedan sin probar entre Pages, Vercel, Neon y almacenamiento. Úsala ante errores de despliegue, Preview, proxy, autenticación o persistencia; no para cambios locales ajenos a la nube.
---

# Recuperación de recorridos cloud de TesisMCP

Trabaja hasta demostrar el recorrido solicitado o identificar un impedimento concreto. Encontrar el primer error es el inicio del diagnóstico, no el final de una tarea de reparación. Lee `AGENTS.md` y el informe vigente del corte; el estado real de código, plataformas y respuestas HTTP prevalece sobre resúmenes anteriores.

## Diagnóstico

1. Fija el recorrido y sus criterios observables: acción del navegador, Pages, API, base de datos, objetos y respuesta. Identifica cuenta, proyecto, entorno, rama, deployment y alias antes de operar. Distingue Production, Preview y recursos compartidos.
2. Reúne evidencia de solo lectura en la primera frontera rota: petición y respuesta completas (estado, cuerpo y cabeceras relevantes), logs, artefactos de build, rutas y variables por **nombre y entorno**, sin revelar valores secretos. Compara un deployment funcional con el fallido cuando exista. `READY`, una prueba local o una migración aplicada no prueban el recorrido completo.
3. Explica la causa solo cuando la evidencia la sostenga. Si falta una señal, busca una comprobación discriminante. Consulta documentación oficial actual para sintaxis, capacidades y límites del proveedor; no infieras que un HTTP 400 significa cuota, plan de pago o imposibilidad técnica.

## Recuperación autónoma dentro del alcance

- Corrige primero la causa demostrada. Si una vía falla, prueba una alternativa documentada **dentro de la autorización y del mismo nivel de riesgo**, después de verificar su destino efectivo. Ejemplos: revisar el cuerpo de error de una API de despliegue; evaluar Git o CLI para crear un Preview inequívoco. No repitas la misma llamada sin información nueva ni omitas un parámetro que pueda convertir Preview en Production.
- Conserva la versión funcional. Antes de cambiar un alias, exige build utilizable, pruebas directas de la versión candidata y plan de reversión. Si Preview y Production comparten base o bucket, aísla datos sintéticos antes de escribir; no confundas aislamiento de deployment con aislamiento de datos.
- Prefiere herramientas conectadas del proveedor cuando cubran la acción. Si faltan, usa la vía disponible y registra el motivo. Un rechazo de revisión automática es vinculante: no intentes la misma mutación por otro canal para eludirlo. Continúa con diagnóstico y trabajo seguro; solicita la autorización concreta solo si la acción restante la requiere.
- No actives facturación, amplíes permisos, envíes documentos reales, publiques datos, cambies Production o expongas credenciales por inferencia del objetivo general. La autorización previa se aplica solo a su alcance comprobable.

## Verificación y salida

- Después de implementar el conjunto de cambios, ejecuta pruebas dirigidas para la frontera reparada y la puerta de `AGENTS.md` cuando cambies código o documentación. Para una prueba cloud, comprueba el mismo recorrido desde navegador hasta respuesta y persistencia, con identidad de deployment y hashes cuando corresponda. Separa resultados locales, Preview y Production.
- No declares resuelto un corte por un build `READY`, por health aislado ni por un artefacto local. Registra qué funciona, qué falla, causa confirmada o hipótesis, acciones ejecutadas, costo medido o **NO MEDIDO**, y el siguiente paso exacto.
- Si el trabajo queda detenido por aprobación, acceso o un proveedor, entrega el resultado independiente ya preparado y explica la acción bloqueada y el motivo específico. No presentes ese bloqueo como fallo del producto ni como límite del plan gratuito sin evidencia.
