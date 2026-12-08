---
name: tesismcp-prototype-delivery
description: Coordina la entrega integral del prototipo cloud de TesisMCP cuando el usuario pide avanzar varios cortes sin detenerse tras cada uno. Cubre implementación, verificación local, despliegue sintético y estado A–G; no se aplica a una consulta aislada.
---

# Entrega continua del prototipo TesisMCP

Usa esta skill para ejecutar un objetivo de varios cortes en una misma cadena de trabajo. Los cortes son puntos de control internos, no entregas finales que obliguen al usuario a volver a pedir continuidad. La meta exacta y las autorizaciones de la conversación prevalecen sobre cualquier plan histórico.

## Punto de partida

1. Lee `AGENTS.md`, `GUIA_AGENTE.md`, la matriz A–G y el plan de nube. Contrasta sus estados con el código, Git y los proveedores: una sección antigua o un resumen anterior no demuestra el estado actual. Define una lista de capacidades con criterio de aceptación **local y cloud** para cada una.
2. Identifica rama, archivos modificados, añadidos y sin seguimiento, trabajo ajeno, datos sintéticos y recursos cloud. Conserva ese punto de partida. Haz commits coherentes y acotados si son necesarios para desplegar desde Git; nunca agregues todo el árbol por comodidad.
3. Ordena el trabajo según dependencias reales. Para el prototipo actual, comienza por el recorrido cloud del lector de referencias; continúa con ficha bibliográfica elegida y confirmada por el tesista, búsqueda de respaldo para afirmaciones, herramientas MCP/IA sobre esos recorridos y operaciones necesarias para sostenerlos. Ajusta el orden si una prueba descubre una dependencia distinta.

## Ejecución sin pausas evitables

- Implementa cada capacidad completa antes de su prueba dirigida. Corrige fallos y ejecuta la puerta integral de `AGENTS.md` al cerrar cada conjunto de cambios, no después de cada archivo. Después comprueba el recorrido desde el navegador hasta API, base, objetos y respuesta cuando la capacidad se declare cloud.
- Reutiliza la infraestructura y contratos existentes antes de añadir servicios o microservicios. Conserva GROBID como opción separada; no lo introduzcas en el recorrido principal del prototipo. Presenta extracción, similitud, DOI y resultados de IA como **candidatos** hasta que el tesista revise y confirme.
- Si falla un despliegue o una integración, aplica `tesismcp-cloud-recovery`: captura el error completo, determina la frontera rota, corrige la causa y prueba otra vía documentada dentro del alcance autorizado. No termines el objetivo global por el primer bloqueo parcial; continúa el trabajo independiente posible.
- Mantén el piloto aislado y sintético. Antes de escribir en Preview, verifica rama de base, bucket, variables y destino efectivos. Antes de cambiar un alias funcional, prueba la versión candidata y prepara reversión. No uses documentos reales ni la base activa, ni habilites facturación por inferencia del objetivo de nube gratuita.
- Mide cuotas y consumo atribuibles cuando el proveedor lo permita. Un límite publicado no prueba que el producto quepa gratis; un costo ausente se reporta **NO MEDIDO**. Si una función pesada no cabe en una opción sin gasto, conserva el flujo útil del prototipo y documenta el alcance faltante sin anunciar esa función como disponible en cloud.

## Decisiones y cierre

- Resuelve decisiones técnicas rutinarias con evidencia y comunica avances breves. Pregunta solo si falta una autorización, credencial o preferencia que no pueda inferirse ni sustituirse de forma segura. Un rechazo de revisión automática no autoriza repetir la misma mutación por otro canal.
- Mantén una matriz final por capacidad: código local, prueba dirigida, puerta, despliegue, navegador, persistencia, costo y límites. No marques el objetivo integral como completo si queda una capacidad exigida sin demostrar o sin excluir explícitamente por decisión del usuario. Informa qué se entregó, qué sigue pendiente y por qué, con comandos y resultados reales.
