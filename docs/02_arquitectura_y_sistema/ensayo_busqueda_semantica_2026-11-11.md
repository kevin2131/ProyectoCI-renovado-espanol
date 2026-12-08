# Ensayo aislado de indexación y búsqueda semántica

**Fecha:** 11/11/2026. FastEmbed y PostgreSQL/pgvector reales en entorno local efímero; sin despliegue ni proveedor cloud. Salidas brutas completas: [JSON](./datos_brutos_ensayo_busqueda_semantica_2026-11-11.json). Ejecutor: [driver](../../scripts/ensayo_busqueda_semantica.py), [wrapper](../../scripts/ensayo_busqueda_semantica_local.sh). La corrida anterior al ajuste del `chown` recursivo de la imagen quedó en [JSON prechown](./datos_brutos_ensayo_busqueda_semantica_prechown_2026-11-11.json).

## Preparación, fijación e integridad

Se conserva `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, **384 dimensiones**, `fastembed==0.9.1`. El artefacto procede de `Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q`, revisión inmutable `faf4aa4225822f3bc6376869cb1164e8e3feedd0`. El lock versionado registra exactamente cinco archivos, tamaños y SHA-256; total 252,138,706 bytes. El preparador verifica commit/blob IDs publicados y hashes locales, y publica el directorio atómicamente. `--verify-only` comprobó la instalación sin red y devolvió `verified=true`, exit code 0.

En runtime, `incrustaciones.py` exige que manifiesto y lock coincidan, comprueba los cinco archivos por tamaño/SHA-256 y llama FastEmbed con `specific_model_path` y `local_files_only=True`; cualquier falta/corrupción falla cerrado con `EMBEDDING_UNAVAILABLE`. Los contenedores de ejecución tuvieron `HF_HUB_OFFLINE=1`, red interna Docker sin salida externa y el modelo ya preparado. El artefacto se obtiene durante build o preparación del volumen, antes de arrancar los trabajadores.

## Muestra y método

- PDF académico real local, 1,116,073 B, SHA-256 `e86b33fd430337669f7c4ae9c012412be6b73e3d5fb67de751ae3466d969140a`; `pdfinfo` confirmó 34 páginas físicas y `pdftotext` encontró texto en las 34. Se indexaron 120 pasajes conservando página física.
- 512 pasajes deterministas **sintéticos**, 128 por proyecto en cuatro proyectos; total final 632 pasajes. No es corpus de relevancia gold.
- PostgreSQL/pgvector 16 en contenedor efímero, `tmpfs`, red interna, sin puerto publicado ni base activa. Se clonó DB para variantes y se hizo `pg_dump -Fc`/`pg_restore` a tercera base.
- Dos procesos/contenedores nuevos, uno por variante. “Arranque frío” significa proceso nuevo; no se vació caché del SO/host ni la caché de disco. Se registró RSS pico y CPU de Python; PostgreSQL no se cuenta en esa memoria. Una indexación por variante y n=5 consultas por proyecto son observaciones de ruta, no estadística de producción.
- Las búsquedas devolvieron fuentes solo del proyecto filtrado; usuario externo recibió `NOT_FOUND`. Se comprobaron hash de PDF, hashes de segmentos y dimensión de vectores. Un trigger hizo fallar una reindexación y el índice previo quedó intacto; el retry produjo el mismo conjunto.

## Imagen con modelo frente a volumen preparado

| Variante | Tamaño medido | Preparación / inicio |
| --- | ---: | --- |
| Imagen API base (`docker image inspect .Size`) | 749,008,119 B | Build 14.21 s; BuildKit reutilizó capas. |
| Imagen API con modelo (`docker image inspect .Size`) | 1,221,986,372 B | Build 12.92 s; BuildKit reutilizó capas. Delta reportado: 472,978,253 B. |
| Archivos de modelo del lock | 252,138,706 B | Cinco archivos. |
| Volumen listo, incluido manifiesto | 252,140,347 B | Descargar y verificar: 41.98 s. Persiste fuera de la imagen. |

Una medición adicional `du -x -B1 -s /` vio 566,730,752 B en la imagen base y 819,003,392 B en la de modelo; `/opt/tesismcp` ocupó 252,174,336 B. Por tanto se publican tanto el tamaño total de `docker image inspect` como el filesystem visible; no son intercambiables. El delta de la medida total de la imagen excede los bytes del modelo, diferencia que no queda explicada por esta prueba y debe aclararse antes de seleccionar empaquetado. Los tiempos de build tuvieron cache hits y no representan build frío comparable.

| Medición de ejecución | Modelo en imagen | Volumen preparado |
| --- | ---: | ---: |
| Proceso nuevo a modelo listo | 4.443 s | 4.608 s |
| Hash + carga de modelo | 2.899 s | 3.166 s |
| RSS pico Python | 866,373,632 B (826.2 MiB) | 866,455,552 B (826.3 MiB) |
| Indexar PDF real, 120 pasajes | 7.729 s | 8.191 s |
| Indexar 128 pasajes por proyecto | Alfa 2.772; Beta 3.083; Gamma 2.971; Delta 2.825 s | Alfa 2.914; Beta 2.995; Gamma 2.872; Delta 2.912 s |
| Consulta, n=5, mediana y rango | Alfa 22.85 ms (20.45–25.93); Beta 22.99 ms (19.61–25.61) | Alfa 28.54 ms (21.46–30.61); Beta 32.25 ms (31.93–36.52) |

El wrapper totalizó 198.25 s, exit code 0. La diferencia de duraciones entre variantes no se interpreta como mejora: una corrida por opción, una sola máquina y corpus pequeño.

## `EXPLAIN (ANALYZE, BUFFERS)` y restauración

El JSON conserva el plan completo, parámetros, filas, tiempos y buffers para ambas variantes. En ambos planes se recorrieron secuencialmente los 632 registros de `source_passage`, se aplicó el filtro de proyecto mediante joins, se ordenó por distancia coseno (top-N) y se limitó a cinco resultados. En la consulta medida, el filtro descartó 384 filas. La raíz registró 1,666 shared-hit y 0 shared-read buffers, pues los datos estaban en caché.

| Plan | Planificación | Ejecución | Tabla `source_passage` |
| --- | ---: | ---: | ---: |
| Imagen | 0.611 ms | 2.917 ms | 632 filas; 1,826,816 B total, 1,433,600 B heap |
| Volumen | 1.024 ms | 4.738 ms | 632 filas; 1,826,816 B total, 1,433,600 B heap |

Este corpus pequeño solo permite verificar el SQL y aislamiento; no determina rendimiento a escala. **Calidad/recall semántico: NO MEDIDO** por falta de corpus gold. No añadí HNSW ni cambié modelo, dimensión, contrato o consulta. Toda decisión de índice vectorial requiere juicios de relevancia, espacio y plan con filtro real a escala declarada.

El dump restaurado conservó 632 pasajes, vectores 384D, SHA-256 del PDF y páginas físicas 1–34; una búsqueda de Beta recuperó cinco fuentes de ese proyecto. El PDF permaneció en el mismo `MEDIA_ROOT` temporal del ensayo, por tanto aquí se prueba restauración de DB/índice, no restore conjunto de objetos. El ensayo de C cubre aparte DB+archivos.

## Reproducción y límites

```bash
# requiere Docker; usar una imagen pgvector/pgvector:pg16 ya disponible para evitar pull
/usr/bin/time -f 'WRAPPER_ELAPSED_SECONDS=%e\nWRAPPER_EXIT_CODE=%x' ./scripts/ensayo_busqueda_semantica_local.sh

# verifica los archivos preparados localmente, sin red
.venv/bin/python scripts/preparar_modelo_embeddings.py --verify-only --output-dir var/models/fastembed/pinned
```

Para imagen con modelo: `docker build -f Dockerfile.api --build-arg TESISMCP_INCLUIR_MODELO_EN_IMAGEN=1 ...`. Para volumen persistente: `docker compose --profile model-prepare run --rm embedding_model_prepare`; este paso requiere red y corre antes del worker. Con el default del Compose, el path es `/app/var/models/fastembed/pinned` en `tesismcp_models`; montar el volumen en cada proceso consumidor. Luego la ejecución queda offline.

La batería no midió recall/precisión, concurrencia, corpus productivo, memoria de PostgreSQL ni cgroup del proveedor. **Nube, cuentas, cuotas/costos y despliegue: NO PROBADOS.** El éxito local demuestra la ruta de indexación y búsqueda con los artefactos disponibles, no que el sistema completo quepa gratis.
