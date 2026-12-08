# Figuras del proyecto renovado

El informe actual de avance 3 termina en la sección 6.3. Por tanto, solo inserta las siete figuras que corresponden a los capítulos IV y VI.1–VI.2. Los diagramas de procesos, UML, datos detallados y diseño permanecen como material de trabajo para secciones posteriores; no se incorporan en esta edición.

## Figuras incluidas en el informe actual

| Figura | Sección | Archivo | Estado |
|---|---|---|---|
| 1 | IV.4.1 Lean Canvas | `imagegen/12_lean_canvas.png` | Hipótesis por validar; no es validación de mercado. |
| 2 | IV.4.2 Project Charter | `imagegen/13_project_charter.png` | Borrador; responsables, fechas, recursos y aceptación pendientes. |
| 3 | IV.4.3 Cronograma | `imagegen/10_gantt_propuesto.png` | Semanas relativas; no son fechas históricas. |
| 4 | VI.1.1 FODA | `imagegen/07_foda.png` | Análisis cualitativo preliminar. |
| 5 | VI.1.2 Ishikawa | `imagegen/08_ishikawa.png` | Causas hipotéticas, no resultados de campo. |
| 6 | VI.1.3 Modelo de influencia | `metodo_01_influencia_causa_efecto.png` | Efectos esperados no medidos. |
| 7 | VI.2.2 Matriz de riesgos | `imagegen/11_matriz_riesgos.png` | Probabilidad/impacto cualitativos pendientes de revisión. |

## Material conservado para fases posteriores

- `imagegen/09_sipoc.png` y `metodo_02_bpm_propuesto.png`, `metodo_03_tortuga_proceso.png`.
- `metodo_04_casos_uso.png` a `metodo_08_eriksson_penker.png`.
- `figura_01_arquitectura`, `figura_03_secuencia_byoa`, `figura_04_modelo_logico` y `fisico_01`–`fisico_05` en `.dot`, `.svg` y `.png`.
- Las figuras rasterizadas ImageGen de arquitectura, secuencia y datos se apartaron para evitar duplicar vistas derivadas del código.

Los PNG son monocromos. Los `.dot` son fuentes editables de Graphviz. Los diagramas físicos derivan de modelos Django y no de una introspección de todos los objetos de la base activa; cotejarlos con migraciones, constraints e índices antes de una entrega técnica.
