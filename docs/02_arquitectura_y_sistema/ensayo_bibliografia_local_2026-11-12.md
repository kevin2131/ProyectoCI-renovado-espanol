# Evaluación por etapas de extracción bibliográfica: ruta local y GROBID

**Fecha del informe:** 13 de noviembre de 2026 (corte inicial: 12 de noviembre; los ensayos nuevos registran UTC).  
**Rama:** `codex/bibliography-extractor-ab`  
**Decisión:** mantener GROBID como motor explícito opcional y mantener la ruta local como extracción de candidatos con procedencia. Los resultados respaldan la ruta local para localizar referencias en PDFs digitales sencillos; no demuestran calidad suficiente para reemplazar GROBID en general.

## Conclusión ejecutiva

La auditoría de los resultados brutos confirma el hallazgo inicial: las 20 anclas de referencia de ARIA aparecen en 20 entradas distintas del extractor local, aunque 14 de los 20 títulos gold no están en el campo estructurado `title`. En UDEP, las 43 anclas aparecen dentro de 36 entradas: siete entradas contienen dos referencias y las siete uniones revisadas manualmente corresponden a los pares gold correctos. Estos son resultados distintos de la extracción de campos y de la segmentación. Por ello, los F1 del informe anterior (ARIA 0.30 y UDEP 0.911 para el local) se **retiran como medidas de calidad general**: se obtuvieron con `RapidFuzz token_set_ratio >= 90` y asignación voraz, mezclaban localización con extracción de campos, y no resolvían correctamente las uniones. El JSON anterior se conserva sin modificar para trazabilidad.

La mejora de disposición con `pdfplumber` localiza la sección de CogWriter en la columna derecha de la página física 9, y el producto genera 61 candidatos en las páginas 9–12. En la muestra manual estratificada de diez referencias, solo seis anclas se localizan y cuatro textos completos son idénticos al gold. GROBID localiza ocho de esas diez anclas. El fallback ayuda a no perder el bloque completo, pero no resuelve su segmentación: entre ambos motores persisten omisiones, fragmentos o referencias fusionadas.

En los dos gold exhaustivos, la ruta local localiza las 20/20 anclas de ARIA y las 43/43 de UDEP; GROBID localiza 14/20 y 40/43, respectivamente. El holdout adicional UCV localiza 6/6 anclas para ambos, pero tiene solo seis referencias anotadas. La localización de un ancla no prueba que la entrada sea una referencia completa ni que sus metadatos sean ciertos. GROBID ofrece campos semánticos más completos en ARIA y una extracción robusta en CogWriter; la ruta local conserva páginas físicas, y en UDEP ofrece los DOI exactos anotados. No hay un ganador general a partir de este corpus.

En las ejecuciones de trabajo completo, la ruta local tuvo tiempos observados menores. El PSS no se pudo medir de forma completa para GROBID, por lo que no se afirma una relación de PSS. Sí se registró RSS por separado. No se midieron cargas sostenidas ni concurrencia de alto volumen. La salida de ambos motores sigue siendo `MACHINE_EXTRACTED_UNVERIFIED`; no se fabricó TEI ni se sustituyó el contrato histórico de GROBID.

La prueba adicional del híbrido confirma que el parser de campos debe evaluarse por separado de la segmentación. AnyStyle mejoró título y autor principal en ARIA, pero redujo campos exactos en UDEP, CogWriter y el holdout UCV; los siete pares fusionados de UDEP permanecieron fusionados. Por esas regresiones y las licencias transitivas GPL/AGPL observadas, se mantiene como experimento aislado. OpenParse no superó el fallback de columnas y pypdf no recuperó ningún DOI ausente del texto. No se incorporó una nueva dependencia ni se modificó el motor del producto.

El corte adicional del 13 de noviembre ejecutó Citeprobe local y Hallucinator `PdfExtractor` sobre los mismos PDF completos. Citeprobe fue preciso en ARIA para anclas y año, pero no segmentó CogWriter y falló en UDEP y UCV. Hallucinator encontró 20/20 anclas en ARIA y 9/10 en CogWriter (7/10 citas completas exactas), pero devolvió 132 candidatos en UDEP con 17/43 anclas y 366 en el holdout UCV sin localizar ninguna de las seis anclas anotadas. bibr no entregó extracción en 90 segundos bajo configuración local y caché de modelos offline; no tiene puntuación de calidad. La evidencia no justifica integrar ninguno.

## Alcance, fuentes y verificación del gold

Se inspeccionaron las fuentes locales mediante `pdfinfo`, `pdftotext -layout` y renderizado de páginas. Los números siguientes son páginas físicas del PDF, no números impresos en el documento.

| PDF inspeccionado | Páginas físicas | Sección bibliográfica física | Alcance del gold |
|---|---:|---:|---|
| [ARIA](../antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf) | 34 | 18–19 | Lista completa, 20 referencias |
| [Tesis UDEP](../antecedentes_descargados/LOC3_UDEP_Piura_Repositorio_Digital_Proyectos_2025.pdf) | 54 | 51–54 | Lista completa, 43 referencias |
| [CogWriter](../antecedentes_descargados/INT3_CogWriter_Cognitive_Writing_2025.pdf) | 13 | 9–12; dos columnas | Muestra estratificada manual, 10 referencias; inspección visual de páginas 9–12 |
| [Tesis UCV LOC1](../antecedentes_descargados/LOC1_UCV_Piura_Sistema_Web_Ingenieria_2024.pdf) | 96 | 39; página impresa 29 | Holdout de seis referencias, separado del ajuste del extractor |

Los gold originales no se sobrescribieron. El nuevo [gold por etapas](datos_gold_bibliografia_etapas_2026-11-12.json) agrega la muestra y el holdout; la transcripción de cita completa existe solo para las diez referencias de CogWriter. Título, autor principal, año, DOI y página física se anotaron según la evidencia disponible en las páginas inspeccionadas. La anotación la hizo una persona: no se calculó acuerdo entre evaluadores. En el UCV, `pdfinfo` emitió avisos XRef recuperables; el conteo físico de 96 páginas fue leído de `pdfinfo` y la p. 39 renderizada e inspeccionada.

ARIA y UDEP aportan 63 referencias gold exhaustivas; CogWriter aporta una muestra no exhaustiva de 10; UCV, seis referencias de holdout. La representatividad por disciplina, idioma, formato y tipo de PDF es limitada. Las métricas de campo usan solo gold con valor y ancla localizada de forma única; sus denominadores no deben confundirse con el tamaño total del gold.

## Método de evaluación por etapa

El nuevo evaluador evita `RapidFuzz` y el emparejamiento voraz. Para medir localización, busca cada ancla/título gold con normalización Unicode y espacios dentro de cada entrada candidata y permite relaciones muchos-a-muchos. Esta prueba indica **dónde aparece el ancla**, no si la referencia es completa o correcta. Los campos se comparan exactamente una vez que el ancla identifica una entrada única. Las citas completas solo se puntúan donde hay transcripción gold completa, con igualdad textual estricta después de normalizar Unicode y espacios; conserva puntuación y mayúsculas.

Las uniones se marcan cuando una entrada candidata contiene anclas de más de una referencia gold. La lista automática se inspecciona por separado con [revisión manual de uniones](datos_revision_manual_uniones_bibliografia_2026-11-12.json). Para UDEP, las siete señales locales revisadas coinciden con los pares gold (7/7). Las dos señales GROBID y las cuatro AnyStyle no se revisaron manualmente. ARIA AnyStyle y el holdout UCV local también presentan señales sin revisión. Cero señales automáticas de fragmentación no demuestra que no haya fragmentos: el detector depende de que un ancla exacta vuelva a aparecer en más de una entrada.

La detección de sección y página es propia de la ruta TesisMCP. GROBID devuelve TEI bibliográfico, pero el comparador no proporciona una predicción de la sección física. Los modos `gold_section_pages` de `refextract` y AnyStyle reciben como entrada las páginas físicas conocidas del gold. Son un diagnóstico del parser sobre la región de referencia, con límites oracle; **no** miden detección autónoma de sección ni constituyen un flujo final equivalente.

## Localización, segmentación y campos

`anclas/candidatos` indica cuántas anclas gold aparecieron en alguna entrada candidata y cuántas entradas produjo el motor. `Uniones` son señales automáticas; la revisión manual se indica aparte. En campos, `exactos/únicos` divide el número exacto entre referencias gold cuyo ancla se pudo asignar a una única entrada. `página` es páginas físicas exactas entre anclas únicas con localizador candidato.

| PDF y motor | Candidatos | Anclas localizadas / gold | Anclas en varias entradas / señales de unión; revisión | Título exacto / único | Autor principal exacto / único | Año exacto / único | DOI exacto / único | Página física exacta / evaluable | Cita completa exacta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ARIA · TesisMCP local | 20 | 20/20 | 0 / 0 | 0/14 | 3/20 | 17/20 | No aplica | 20/20 | No gold completo |
| ARIA · GROBID | 20 | 14/20 | 0 / 0 | 10/12 | 13/14 | 0/14 | No aplica | Sin página | No gold completo |
| ARIA · refextract, documento completo | 23 | 20/20 | 3 / 0 | 1/13 | 17/17 | 16/17 | No aplica | Sin página | No gold completo |
| ARIA · AnyStyle, documento completo | 20 | 20/20 | 0 / 1; no revisada | 12/14 | 18/20 | 15/20 | No aplica | Sin página | No gold completo |
| UDEP · TesisMCP local | 36 | 43/43 | 0 / 7; 7/7 exactas tras revisión | 35/43 | 36/43 | 36/43 | 13/13 | 43/43 | No gold completo |
| UDEP · GROBID | 41 | 40/43 | 0 / 2; no revisadas | 36/40 | 38/40 | 0/40 | 11/13 | Sin página | No gold completo |
| UDEP · refextract, documento completo | 0 | 0/43 | 0 / 0 | No evaluable | No evaluable | No evaluable | No evaluable | Sin página | No gold completo |
| UDEP · refextract, páginas gold | 45 | 41/43 | 1 / 0 | 0/40 | 31/40 | 40/40 | 10/11 | Sin página | No gold completo |
| UDEP · AnyStyle, documento completo | 39 | 43/43 | 0 / 4; no revisadas | 33/43 | 41/43 | 34/43 | 13/13 | Sin página | No gold completo |
| CogWriter · TesisMCP local | 61 | 6/10 | 0 / 0 | 6/6 | 6/6 | 6/6 | No aplica | 6/6 | 4/10 |
| CogWriter · GROBID | 56 | 8/10 | 0 / 0 | 7/8 | 8/8 | 0/8 | No aplica | Sin página | 0/10 |
| CogWriter · refextract, páginas gold | 40 | 2/10 | 1 / 0 | 0/1 | 0/1 | 1/1 | No aplica | Sin página | 0/10 |
| CogWriter · AnyStyle, documento completo | 12 | 1/10 | 0 / 0 | 0/1 | 1/1 | 0/1 | No aplica | Sin página | 0/10 |
| CogWriter · AnyStyle, páginas gold | 0 | 0/10 | 0 / 0 | No evaluable | No evaluable | No evaluable | No aplica | Sin página | 0/10 |
| UCV holdout · TesisMCP local | 65 | 6/6 | 0 / 1; no revisada | 5/6 | 5/6 | 5/6 | 4/4 | 6/6 | No gold completo |
| UCV holdout · GROBID | 82 | 6/6 | 0 / 0 | 4/6 | 5/6 | 0/6 | 4/4 | Sin página | No gold completo |
| UCV holdout · refextract, páginas gold | 12 | 6/6 | 0 / 0 | 0/6 | 5/6 | 6/6 | 4/4 | Sin página | No gold completo |
| UCV holdout · AnyStyle, documento completo | 64 | 6/6 | 0 / 0 | 4/6 | 5/6 | 6/6 | 2/4 | Sin página | No gold completo |

La columna “anclas en varias entradas” cuenta referencias gold cuyo ancla aparece en múltiples candidatos; es una señal observable de duplicación/fragmentación, no un juicio humano de fragmentación. El evaluador no produjo `fragmentation_signals` automáticas en estos datos; ello no descarta fragmentos que carezcan de ancla completa. Las filas `refextract`/AnyStyle documentales se presentan cuando son informativas; la tabla completa, incluidos ambos modos, los casos sin oro, señales, detalles de campo y el output de cada parser, está en los JSON. Los campos de AnyStyle y refextract no equivalen a extracción de página, y los candidatos pueden ser fragmentos o material ajeno a la bibliografía.

### Lectura de los errores

- **ARIA:** el local ofrece localización y página completas en el gold, pero falla al representar 14 títulos y 17 autores como campos exactos. No se debe describir como 20 referencias completas correctas. GROBID produce campos de título y autor más exactos entre las anclas localizadas, aunque localiza seis anclas menos. `pdfinfo` devolvió literalmente “Science Manuscript Template” y `bhanson`; la portada física contradice esos metadatos candidatos y muestra otro título y tres autores.
- **UDEP:** el local ubica las 43 anclas en solo 36 entradas; siete entradas fusionan dos citas. Con revisión manual se confirmó el par de oro en las siete señales. Esto no repara automáticamente las salidas ni transforma los campos incorrectos en válidos. El local conserva página física exacta para las 43. AnyStyle localiza todas las anclas, con 39 entradas y cuatro uniones detectadas aún no revisadas. GROBID localiza 40 anclas, pero tiene dos señales de unión y su salida de año no aporta valores exactos al evaluador.
- **CogWriter:** el fallback de columnas es materialmente útil para encontrar referencias que la versión anterior no detectaba, pero solo localiza seis de diez anclas. El local obtiene cuatro citas completas exactamente iguales a la transcripción; GROBID localiza ocho anclas, pero ninguna de las diez citas completas coincide textualmente. Ni la localización de GROBID ni la igualdad de texto limitada a cuatro casos validan las otras referencias.
- **UCV holdout:** las dos rutas principales localizan las seis anclas, con campos de calidad mixta. El local da seis páginas exactas y cuatro DOI exactos entre los cuatro con DOI anotado. Son seis referencias de una tesis y no establecen generalización. El resultado se separó del ajuste, pero no tiene segunda anotación independiente.

## Ensayos aislados adicionales

### AnyStyle como parser de campos sobre candidatos TesisMCP

Se enviaron a `AnyStyle.parse` las 182 entradas candidatas ya producidas por TesisMCP, una por llamada: 20 ARIA, 36 UDEP, 61 CogWriter y 65 UCV. AnyStyle no ejecutó `find`, no vio el PDF completo y no pudo modificar detección de sección, texto bruto, orden, ID, páginas ni columnas. Los invariantes de candidato y localizador se comprobaron en cada documento y pasaron. La puntuación usa el mismo gold y evaluador por etapas; el campo de autor mide presencia exacta del autor principal, no corrección de la lista completa.

| Documento y alcance del gold | Candidatos / anclas TesisMCP = híbrido | Título local → AnyStyle | Autor principal local → AnyStyle | Año local → AnyStyle | DOI local → AnyStyle | Unión local → híbrido | Texto completo local → híbrido |
|---|---:|---:|---:|---:|---:|---:|---:|
| ARIA · exhaustivo, n=20 | 20 / 20/20 | 0/14 → 11/14 | 3/20 → 18/20 | 17/20 → 15/20 | No aplica | 0 → 0 | No gold completo |
| UDEP · exhaustivo, n=43 | 36 / 43/43 | 35/43 → 28/43 | 36/43 → 38/43 | 36/43 → 29/43 | 13/13 → 12/13 | 7 → 7; las 7 revisadas siguen iguales | No gold completo |
| CogWriter · muestra, n=10 | 61 / 6/10 | 6/6 → 5/6 | 6/6 → 6/6 | 6/6 → 6/6 | No aplica | 0 → 0 | 4/10 → 4/10 |
| UCV · holdout, n=6 | 65 / 6/6 | 5/6 → 4/6 | 5/6 → 5/6 | 5/6 → 4/6 | 4/4 → 1/4 | 1 → 1; señal sin revisar | No gold completo |

La sustitución directa de campos no ofrece una mejora consistente: ARIA gana 11 títulos y 15 autores principales exactos, pero pierde dos años; UDEP pierde siete títulos, siete años y un DOI; CogWriter pierde un título; UCV pierde un título, un año y tres DOI. La localización, los 61 candidatos de CogWriter, el 4/10 de citas completas y todas las páginas físicas se mantienen iguales porque provienen de TesisMCP. El híbrido no repara segmentación ni uniones.

Los tiempos AnyStyle incluyen CLI de Docker, inicio del contenedor y parseo por candidato; excluyen construcción de imagen. Se midieron una vez por documento con el mismo muestreador de proceso, intervalo de 0.1 s. PSS quedó incompleto; RSS sí se observó:

| Documento | Tiempo de pared (s) | CPU aprox. (s) | RSS máx. (KiB) | PSS |
|---|---:|---:|---:|---|
| ARIA | 12.970 | 1.16 | 82,796 | NO MEDIDO · muestreo incompleto |
| UDEP | 8.264 | 1.28 | 81,176 | NO MEDIDO · muestreo incompleto |
| CogWriter | 4.983 | 1.02 | 81,792 | NO MEDIDO · muestreo incompleto |
| UCV | 6.059 | 1.42 | 81,264 | NO MEDIDO · muestreo incompleto |

El contenedor usó AnyStyle 1.6.0, imagen local fijada por ID, 1 GiB y 2 CPU, con `--network none`. La licencia BSD-2 del proyecto no describe por sí sola el conjunto: en runtime se cargaron `bibtex-ruby` y `latex-decode` GPL-3.0-or-later, y `namae` AGPL-3.0. Además de las regresiones medidas, este conjunto requiere revisión de distribución; AnyStyle queda fuera del producto.

### OpenParse frente al fallback actual de columnas

La comparación se limitó al caso concreto de dos columnas, CogWriter, páginas físicas 9–12. Ambos lados se midieron con el mismo `run_sampled` de árbol de proceso. La ruta actual llama al extractor local con su fallback `pdfplumber`; el ensayo OpenParse leyó elementos `pdfminer` y sus coordenadas, conservó las columnas como unidades separadas y pasó el texto al detector/segmentador local, sin llamar al fallback PDFPlumber.

| Ruta en CogWriter | Tiempo (s) | CPU aprox. (s) | PSS máx. (KiB) | RSS máx. (KiB) | Candidatos | Anclas | Uniones | Cita completa | Página exacta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| TesisMCP + pdfplumber actual | 3.160 | 0.85 | 71,085 | 75,416 | 61 | 6/10 | 0 | 4/10 | 6/6 |
| OpenParse 0.7.0 · pipeline NoOp | 6.070 | 5.68 | 90,133 | 94,508 | 2 | 6/10 | 1 señal con 5 anclas | 0/10 | 2/6 |

OpenParse encontró el inicio de la sección en la página física 9, pero la segmentación colapsó muchas referencias en dos candidatos, con una señal de unión. No mejora el recall de anclas, pierde las cuatro citas completas exactas del fallback y conserva menos páginas exactas; además consume más tiempo, CPU y memoria en esta observación. OpenParse tiene licencia MIT, pero la instalación probada incluye PyMuPDF 2.1, cuya distribución declara GNU AGPL 3.0 o licencia comercial Artifex. No se integra.

El pipeline predeterminado de OpenParse calcula tokens con `tiktoken` y, en su primera ejecución, intentó obtener el vocabulario estático `cl100k_base` desde `openaipublic.blob.core.windows.net`; la resolución DNS falló. No se transmitió PDF ni texto. Para respetar la ejecución local, la métrica anterior usa `processing_pipeline=None` (NoOp), que omite la agrupación predeterminada. La salida negativa aplica a esa configuración medida; el pipeline predeterminado no tiene resultado válido en este entorno y queda **NO MEDIDO**.

### Enlaces DOI con pypdf

`pypdf` 6.21.4 (BSD-3-Clause) examinó las anotaciones de enlaces URI en los cuatro PDF y comparó cada DOI destino con candidatos de TesisMCP por página y texto bruto. No hubo consulta a Crossref, OpenAlex o DataCite; todo registro tiene `verified: false` y `registry_lookup: NOT_PERFORMED`.

| Documento | Enlaces URI con patrón DOI | Hallazgo y asociación local | DOI faltante recuperado |
|---|---:|---|---:|
| ARIA | 0 | Ninguno | 0 |
| UDEP | 0 | Ninguno | 0 |
| CogWriter | 0 | Ninguno | 0 |
| UCV holdout | 1 | DOI candidato `10.30534/ijatcse/2020/111912020`, p. física 43, coincide con el texto bruto de `ref-0040` | 0; ya estaba en el texto |

La anotación UCV se puede asociar por DOI textual exacto con `ref-0040`; la página tiene varios candidatos. Ese enlace no demuestra por sí solo que el DOI sea correcto ni que esté verificado.

| Documento | Tiempo (s) | CPU aprox. (s) | PSS máx. (KiB) | RSS máx. (KiB) |
|---|---:|---:|---:|---:|
| ARIA | 0.610 | 0.18 | 34,273 | 37,292 |
| UDEP | 0.406 | 0.14 | 36,022 | 39,040 |
| CogWriter | 0.305 | 0.19 | 35,128 | 38,144 |
| UCV | 0.508 | 0.39 | 40,842 | 43,820 |

No hubo mejora de extracción, por lo que pypdf no se añade al motor.

### Candidatos secundarios

`refparse` 0.5.0 se midió solo en los 20 candidatos ARIA, que concentran el fallo de campos y son referencias ya separadas. En su modo documentado `scopus`, devolvió 0/20 resultados no vacíos y 0 campos exactos. El paquete declara MIT, sin dependencias de ejecución, pero estado Alpha; no ayuda con el estilo de esas referencias y no se integra. La ejecución duró 0.102 s, con CPU aproximada de 0.00 s (resolución de ticks de 0.01 s), PSS 1,213 KiB y RSS 2,664 KiB.

**Corrección verificable (13 de noviembre de 2026):** la afirmación anterior fue falsa. La documentación oficial de los *Python Bindings* expone `PdfExtractor.extract(PDF)` y describe explícitamente las etapas `extract_text` → `find_section` → `segment` → `parse_reference`; también documenta estrategias de segmentación Python personalizadas. La URL correcta del repositorio es [`gianlucasb/hallucinator`](https://github.com/gianlucasb/hallucinator); el informe anterior omitía la “s” final del usuario y enlazaba a un repositorio equivocado. Esta evidencia prueba que Hallucinator sí ofrece una ruta de extracción integral; **no** prueba su calidad en TesisMCP. El ensayo nuevo usó solo `PdfExtractor.extract(PDF)`, sin `Validator`, índices ni consultas externas. Véase el resultado empírico separado abajo y la [API oficial de Python](https://github.com/gianlucasb/hallucinator/blob/main/hallucinator-rs/PYTHON_BINDINGS.md).

### Corte adicional: extractores completos sobre PDF (13 de noviembre)

Se ejecutaron Citeprobe `extract_pdf_report(backend="local")` y Hallucinator `PdfExtractor.extract()` en procesos aislados. Cada llamada recibió el PDF completo; no recibió el tramo de páginas gold, texto previamente extraído ni referencias separadas. Se corrió una primera llamada y una repetición en el mismo worker. Las cuatro entradas se cotejaron con el gold vigente sin alterarlo y con las salidas locales y GROBID ya guardadas en el JSON anterior. Las anclas indican localización de texto; no prueban una cita completa correcta. Los campos se puntúan solo para anclas localizadas de forma única. `T/A/Y/DOI` significa exactos/únicos para título, autor principal, año y DOI. `NO APLICA` indica que el gold no tiene transcripción completa para ese documento.

| Documento | Motor | Candidatos | Anclas gold | Señales de unión | Cita completa exacta | Título / autor / año / DOI exactos |
|---|---|---:|---:|---:|---:|---|
| ARIA | TesisMCP local | 20 | 20/20 | 0 | NO APLICA | 0/14 · 3/20 · 17/20 · NO APLICA |
| ARIA | GROBID | 20 | 14/20 | 0 | NO APLICA | 10/12 · 13/14 · 0/14 · NO APLICA |
| ARIA | Citeprobe local | 19 | 20/20 | 1 | NO APLICA | 0/14 · 16/20 · 20/20 · NO APLICA |
| ARIA | Hallucinator `PdfExtractor` | 19 | 20/20 | 1 | NO APLICA | 8/14 · 15/20 · NO EXPONE AÑO · NO APLICA |
| ARIA | bibr local NER | NO MEDIDO | NO MEDIDO | NO MEDIDO | NO MEDIDO | NO MEDIDO |
| UDEP | TesisMCP local | 36 | 43/43 | 7 | NO APLICA | 35/43 · 36/43 · 36/43 · 13/13 |
| UDEP | GROBID | 41 | 40/43 | 2 | NO APLICA | 36/40 · 38/40 · 0/40 · 11/13 |
| UDEP | Citeprobe local | ERROR | NO MEDIDO | NO MEDIDO | NO APLICA | NO MEDIDO |
| UDEP | Hallucinator `PdfExtractor` | 132 | 17/43 | 0 | NO APLICA | 12/16 · 10/16 · NO EXPONE AÑO · 1/2 |
| UDEP | bibr local NER | NO MEDIDO | NO MEDIDO | NO MEDIDO | NO MEDIDO | NO MEDIDO |
| CogWriter | TesisMCP local | 61 | 6/10 | 0 | 4/10 | 6/6 · 6/6 · 6/6 · NO APLICA |
| CogWriter | GROBID | 56 | 8/10 | 0 | 0/10 | 7/8 · 8/8 · 0/8 · NO APLICA |
| CogWriter | Citeprobe local | 1 | 1/10 | 0 | 0/10 | 0/1 · 0/1 · 0/1 · NO APLICA |
| CogWriter | Hallucinator `PdfExtractor` | 58 | 9/10 | 0 | 7/10 | 9/9 · 9/9 · NO EXPONE AÑO · NO APLICA |
| CogWriter | bibr local NER | NO MEDIDO | NO MEDIDO | NO MEDIDO | NO MEDIDO | NO MEDIDO |
| UCV holdout | TesisMCP local | 65 | 6/6 | 1 | NO APLICA | 5/6 · 5/6 · 5/6 · 4/4 |
| UCV holdout | GROBID | 82 | 6/6 | 0 | NO APLICA | 4/6 · 5/6 · 0/6 · 4/4 |
| UCV holdout | Citeprobe local | ERROR | NO MEDIDO | NO MEDIDO | NO APLICA | NO MEDIDO |
| UCV holdout | Hallucinator `PdfExtractor` | 366 | 0/6 | 0 | NO APLICA | NO ÚNICOS · NO ÚNICOS · NO ÚNICOS · NO ÚNICOS |
| UCV holdout | bibr local NER | NO MEDIDO | NO MEDIDO | NO MEDIDO | NO MEDIDO | NO MEDIDO |

Las señales de unión son automáticas y no se trataron como confirmación manual. Los parsers Citeprobe y Hallucinator no entregaron una página física por cada candidato; por tanto, **fragmentos y página exacta por referencia = NO EVALUABLE** aunque el detector no haya emitido una señal de fragmentación. Citeprobe sí informó página física inicial de bibliografía para ARIA (18). En CogWriter no encontró el encabezado: devolvió un fallback en página 11, marcado con `bibliography_heading_not_found`, y solo una referencia. Hallucinator encontró sección con su función pública `find_section()` en una pasada diagnóstica separada sobre el texto del PDF completo, pero no devuelve la página física inicial; el hallazgo de sección no compensa el exceso de candidatos en UDEP/UCV. El objeto público `Reference` de Hallucinator no expone campo `year`; por eso se reporta `NO EXPONE AÑO`, no se interpreta `0 exactos` como año incorrecto.

Citeprobe devolvió `Local PDF extraction could not find a bibliography heading or a numbered reference sequence` para UDEP y UCV. No se obtuvo salida estructurada y sus métricas de calidad y ejecución caliente son **NO MEDIDO**; el fallo reproducible no se trata como una puntuación cero.

#### Entrada local, dependencias y licencias

| Candidato | Capacidad y ruta comprobada | Versión, Python, licencia | Dependencias/modelos y operación | Decisión |
|---|---|---|---|---|
| [Citeprobe](https://github.com/Imanm02/citeprobe) | API instalada sobre PDF completo; `backend="local"` usó `pypdf-layout`, sin GROBID, OCR ni cotejo de metadatos. No usar `auto`: ante una segmentación fallida puede remitir el PDF al GROBID configurado, según su [README oficial](https://github.com/Imanm02/citeprobe). | 0.1.0, commit `c3842797ee99785a6b4d80884e0cd5d886487ddf`; Python ≥3.10; MIT. | `pypdf` (extra PDF), `pybtex`, `rapidfuzz`, `httpx`, `defusedxml`; sin modelos. Instalación aislada: 25,256,717 bytes en `site-packages`; descargas de modelos durante extracción: 0 bytes. | No integrar: falla en dos PDF, y falla la segmentación de dos columnas. Mantener como opción diagnóstica local si se necesitan campos de autor/año. |
| [Hallucinator](https://github.com/gianlucasb/hallucinator) | `PdfExtractor.extract(PDF)` recorrió la ruta local completa; `find_section`, `segment` y `parse_reference` están disponibles públicamente. No se llamó a `Validator`, que es el módulo de cotejo externo. | 0.2.2; Python ≥3.9; AGPL-3.0-or-later. | Binding nativo Rust/PyO3 con backend MuPDF; dependencias Python declaradas: ninguna; sin modelos descargados. Instalación aislada: 32,230,866 bytes en `site-packages` (módulo nativo 30,311,847 bytes); descargas de modelos durante extracción: 0 bytes. | No integrar: mejora CogWriter (9/10 anclas, 7/10 citas exactas) pero fracasa en UCV y produce una salida muy sobresegmentada en UDEP. Revisar AGPL si se reconsidera. |
| [bibr](https://github.com/scienceverse/bibr) | API Python intentada con PDF completo, `refs="ner"`, `ref_seg="geom"`, `no_llm=True`, `crossref=False`; ambos fallbacks LLM desactivados. No se ejecutó OCR. Su CLI combina `--no-llm` con `refs disabled`, por lo que esa combinación CLI no sirve para este ensayo; el intento usó la API. | 0.5.0; Python ≥3.11,<3.15; AGPL-3.0-or-later. | `onnxruntime`, `huggingface-hub`, `pypdfium2`, `scikit-learn`, `tokenizers` y modelos locales de layout, segmentación y NER. Instalación aislada: 707,275,431 bytes en `site-packages`; 0 bytes de modelo descargados. El tamaño de los pesos requeridos quedó **NO MEDIDO**. La [guía oficial](https://bibr.org/guides/configuration/) documenta las estrategias locales y la [instalación](https://bibr.org/getting-started/install/) advierte que el primer uso puede descargar modelos. | No evaluable por calidad/consumo: API sin resultado tras 90 s en modo offline; no demuestra que bibr sea malo, pero su despliegue local no quedó validado en este entorno. |

#### Consumo medido

Cada fila es un proceso nuevo por documento. `Frío/caliente` son segundos de la primera llamada (incluye carga del módulo) y segunda llamada en el mismo proceso; CPU es tiempo aproximado del árbol de procesos. PSS y RSS se muestrearon cada 0.02 s con `/proc`, y se mantienen como métricas distintas. Los fallos de Citeprobe muestran solo el consumo hasta el error; no tienen medición caliente.

| Motor | Documento | Frío / caliente (s) | CPU árbol frío / caliente (s) | PSS frío / caliente (KiB) | RSS frío / caliente (KiB) |
|---|---|---:|---:|---:|---:|
| Citeprobe | ARIA | 7.03 / 4.47 | 5.41 / 4.21 | 42,941 / 43,413 | 52,212 / 52,684 |
| Citeprobe | UDEP | 9.29 / NO MEDIDO (error) | 8.61 / NO MEDIDO | 44,428 / NO MEDIDO | 53,868 / NO MEDIDO |
| Citeprobe | CogWriter | 2.80 / 1.60 | 2.59 / 1.55 | 41,765 / 42,893 | 51,236 / 52,364 |
| Citeprobe | UCV holdout | 11.77 / NO MEDIDO (error) | 10.35 / NO MEDIDO | 50,737 / NO MEDIDO | 60,008 / NO MEDIDO |
| Hallucinator | ARIA | 7.22 / 6.95 | 6.30 / 6.07 | 52,521 / 59,212 | 61,196 / 68,200 |
| Hallucinator | UDEP | 1.41 / 1.04 | 1.34 / 0.94 | 52,519 / 56,327 | 61,136 / 64,952 |
| Hallucinator | CogWriter | 2.75 / 2.30 | 2.52 / 2.11 | 49,718 / 53,506 | 58,396 / 62,184 |
| Hallucinator | UCV holdout | 22.64 / 23.60 | 19.92 / 19.69 | 55,376 / 66,000 | 64,044 / 74,668 |
| bibr | ARIA | 90.00 (timeout) / NO MEDIDO | NO MEDIDO / NO MEDIDO | NO MEDIDO / NO MEDIDO | NO MEDIDO / NO MEDIDO |

El tiempo de Citeprobe/Hallucinator incluye carga de PDF y proceso standalone, no espera de cola. El baseline de TesisMCP local y GROBID conserva las mediciones de trabajo ya documentadas arriba; GROBID no tuvo PSS completo. Esos tiempos no se equiparan a servicio completo: el árbol aislado de los candidatos no incluye aplicación ni base de datos. El tamaño de `site-packages` describe solo el entorno instalado, no memoria en ejecución. En consecuencia, estos extractores reducen el RSS frente al worker GROBID en esta muestra, pero no superan consistentemente la latencia y calidad de TesisMCP local; tampoco se puede recomendar bibr por falta de ejecución válida.

**Decisión del corte:** conservar TesisMCP local como extracción de candidatos y GROBID como comparador/fallback explícito. No integrar Citeprobe, Hallucinator ni bibr. Hallucinator queda como candidato abierto para una evaluación mayor de formatos donde la segmentación sea crítica, siempre con página física por referencia y licencia revisada; su resultado CogWriter no basta para sustituir el flujo. La muestra sigue siendo pequeña, CogWriter es una muestra parcial y el holdout UCV contiene seis referencias anotadas: no se fijan umbrales de producción ni se generaliza a otros idiomas o disciplinas.

### Comparación del híbrido con GROBID sobre el mismo gold

La columna AnyStyle conserva segmentación y página local; la columna GROBID proviene de la evaluación anterior por etapas sobre los mismos PDF y gold. Las cifras son exactos entre anclas únicas (excepto anclas y página, que muestran sus propios denominadores). GROBID no informa página física en el evaluador.

| Documento | Híbrido AnyStyle: candidatos, anclas, título/autor/año/DOI, página y texto completo | GROBID: candidatos, anclas, título/autor/año/DOI, página y texto completo |
|---|---|---|
| ARIA | 20; 20/20; 11/14, 18/20, 15/20, no aplica; 20/20; sin gold completo | 20; 14/20; 10/12, 13/14, 0/14, no aplica; sin página; sin gold completo |
| UDEP | 36; 43/43; 28/43, 38/43, 29/43, 12/13; 43/43; sin gold completo; 7 uniones locales siguen | 41; 40/43; 36/40, 38/40, 0/40, 11/13; sin página; sin gold completo; 2 uniones GROBID sin revisar |
| CogWriter | 61; 6/10; 5/6, 6/6, 6/6, no aplica; 6/6; 4/10 | 56; 8/10; 7/8, 8/8, 0/8, no aplica; sin página; 0/10 |
| UCV holdout | 65; 6/6; 4/6, 5/6, 4/6, 1/4; 6/6; sin gold completo; 1 unión local sin revisar | 82; 6/6; 4/6, 5/6, 0/6, 4/4; sin página; sin gold completo |

La puntuación no convierte a GROBID en gold ni compara porcentajes con denominadores distintos como si fueran equivalentes. En ARIA, los campos híbridos superan algunos conteos de GROBID pero todavía tienen dos años menos exactos que el extractor local; UDEP muestra regresiones directas del híbrido; CogWriter conserva menos anclas que GROBID; UCV conserva página pero pierde tres DOI respecto del resultado local y GROBID. Se mantienen el contrato TEI, GROBID explícito y la revisión humana.

## Herramientas, aporte y licencias

| Herramienta probada | Evidencia y decisión |
|---|---|
| Poppler + reglas TesisMCP | Conserva extracción física existente, produce `raw_text`, anclas y páginas, y ejecuta por la cola. Versión del producto medida: `tesismcp-poppler-regex-pdfplumber-layout` 1.2.0. Mantener como candidato local, con revisión humana. |
| `pdfplumber` 0.11.10 | Licencia MIT; se añadió `pdfplumber>=0.11.10,<0.12` a requisitos backend. El fallback recorta columnas físicas al no reconocer el encabezado en el flujo Poppler y señala `LAYOUT_BOUNDARIES_HEURISTIC`. En CogWriter recupera el bloque de pp. 9–12 y el producto genera 61 candidatos; no convierte el orden/segmentación heurísticos en evidencia verificada. |
| `refextract` 1.1.7 | Ejecutado aisladamente sobre texto de Poppler (documento completo y región gold), sin convertirlo en dependencia del producto. PyPI declara GPL-2.0-or-later. Runtime medido y resultados incluidos en la tabla/raw. Dependencias observadas: `inspire-utils` GPL-3.0-or-later, `pypdf` BSD-3-Clause, `python-magic` MIT, `requests` Apache-2.0 y `Unidecode` GPL. Se requiere revisión de compatibilidad antes de distribuirlo; la licencia no impidió este ensayo aislado. |
| AnyStyle 1.6.0 | Ejecutado de forma aislada en contenedor Docker con red deshabilitada. El proyecto tiene BSD-2-Clause; entre gemas cargadas en runtime se observaron `bibtex-ruby` GPL-3.0-or-later, `latex-decode` GPL-3.0-or-later y `namae` AGPL-3.0, además de dependencias MIT/BSD. Se debe revisar el conjunto transitivo y su modo de distribución antes de integrarlo. No se añadió como servicio ni dependencia del producto. |
| [OpenParse 0.7.0](https://pypi.org/project/openparse/0.7.0/) | MIT; su instalación probada declara dependencias de PyMuPDF, pypdf, pdfminer.six, tiktoken y openai. PyMuPDF 2.1 declara GNU AGPL 3.0 o licencia comercial Artifex ([documentación de licencia](https://pymupdf.readthedocs.io/en/latest/about.html)). Pipeline NoOp medido en CogWriter; pipeline predeterminado sin resultado en ejecución offline. No se integra por falta de mejora y revisión de licencia pendiente. |
| [`pypdf` 6.21.4](https://pypi.org/project/pypdf/) | BSD-3-Clause. Ensayo local de URI/DOI en los cuatro PDF; encontró un DOI que ya estaba en el texto bruto. Sin verificación registral y sin dependencia del producto. |
| [`refparse` 0.5.0](https://pypi.org/project/refparse/) | MIT, sin dependencias directas, estado Alpha según PyPI. Modo Scopus probado sobre ARIA; 0/20 resultados no vacíos. No se integra. |
| [Hallucinator `PdfExtractor`](https://github.com/gianlucasb/hallucinator) | API oficial integral comprobada; ejecutada localmente en los cuatro PDF, sin `Validator` ni servicios externos. 20/20 anclas en ARIA, 9/10 y 7/10 citas completas exactas en CogWriter, 17/43 en UDEP y 0/6 en UCV. Véase la corrección y tabla del corte del 13/11. |
| [Citeprobe](https://github.com/Imanm02/citeprobe) | API local `backend="local"` sobre PDF completo. 20/20 anclas ARIA, 1/10 CogWriter, falló UDEP y UCV. MIT; no se integra. |
| [bibr](https://github.com/scienceverse/bibr) | Se verificó API local NER y se intentó ejecución con LLM/Crossref apagados, fallbacks LLM desactivados y modelos offline. Timeout de 90 s sin resultado; calidad y recursos NO MEDIDO. AGPL-3.0-or-later; no se integra por falta de resultado ejecutable. |
| GROBID 0.9.1-crf | Comparador disponible en localhost; imagen `docker.io/grobid/grobid:0.9.1-crf`, digest `sha256:223957791ac2bbe48609dcc58a689b16b60baeae13a8734ef440ae6bfb38f4cd`. Licencia de proyecto Apache-2.0. Se conserva su integración TEI explícita. |
| Crossref / OpenAlex / DataCite | Piloto separado de conectividad/lookup con cuatro DOI introducidos manualmente; se transmitieron solo identificadores, nunca PDFs ni fragmentos. Un DOI UDEP obtuvo HTTP 200 en Crossref y OpenAlex, con título devuelto igual al gold; los otros DOI solicitados devolvieron 404, salvo el ejemplo DataCite `10.6084/m9.figshare.21545982` (200). El JSON incluye respuestas y duraciones. Son cuatro consultas de prueba, no evaluación de exactitud completa, cuota ni SLA. `TESISMCP_BIBLIOGRAPHY_CROSSREF=0` durante los benchmarks y componentes. |

El output de `pdfinfo` (`Title`, `Author`) permanece como metadato candidato, nunca como verificación de autoría o título. En la consulta manual a registro se enviaron DOI solamente. En la operación habitual del producto, los cotejos se etiquetan como candidatos, con hash y longitud del texto remitido; este ensayo deshabilitó la red de cotejo en su pipeline local.

## Rendimiento y recursos

El ensayo de extremo a extremo emparejó ocho casos (frío y luego caliente) sobre los mismos cuatro PDF para TesisMCP local y GROBID. Todos los ocho grupos terminaron `SUCCEEDED`, y se comprobaron hash original intacto, páginas físicas almacenadas y páginas/localizadores de referencias dentro del PDF. PostgreSQL 16.15 estuvo en contenedor aislado con `tmpfs`; Crossref estaba deshabilitado. Imagen de GROBID fijada por digest, límite 3500m y 2 CPU. JVM: `-Xms256m -Xmx1024m -XX:ActiveProcessorCount=2`. El arranque del servicio GROBID del ensayo gold fue 32.354 s; RSS máximo de árbol durante arranque 3,198,580 KiB. PSS de ese arranque no disponible.

`frío` significa worker nuevo, no caché de disco vacía. `caliente` es otra ejecución en el mismo proceso después de calentamiento. Espera de cola, duración del trabajo, CPU, RSS y PSS son mediciones separadas. CPU y memoria del árbol se muestrearon; los hijos más breves que 0.02 s pueden faltar. PostgreSQL queda fuera del árbol.

| PDF | Motor | Frío: cola / trabajo / CPU / RSS | Caliente: cola / trabajo / CPU / RSS |
|---|---|---|---|
| ARIA, 34 p. | TesisMCP local | 0.714 s / 0.322 s / 0.12 s / 106,652 KiB | 0.991 s / 0.183 s / 0.03 s / 107,704 KiB |
| ARIA, 34 p. | GROBID | 1.001 s / 39.246 s / 43.18 s / 3,020,460 KiB | 5.026 s / 3.866 s / 5.43 s / 3,051,336 KiB |
| UDEP, 54 p. | TesisMCP local | 0.785 s / 0.584 s / 0.19 s / 107,752 KiB | 1.188 s / 0.256 s / 0.03 s / 110,012 KiB |
| UDEP, 54 p. | GROBID | 1.698 s / 44.451 s / 51.19 s / 3,580,816 KiB | 6.682 s / 5.969 s / 8.73 s / 3,520,324 KiB |
| CogWriter, 13 p. | TesisMCP local | 0.865 s / 1.927 s / 1.08 s / 136,880 KiB | 2.028 s / 1.290 s / 1.06 s / 158,728 KiB |
| CogWriter, 13 p. | GROBID | 0.794 s / 40.226 s / 47.32 s / 3,673,764 KiB | 6.420 s / 4.785 s / 6.68 s / 3,631,832 KiB |
| UCV holdout, 96 p. | TesisMCP local | 0.822 s / 0.829 s / 0.16 s / 109,668 KiB | 1.790 s / 0.860 s / 0.08 s / 110,208 KiB |
| UCV holdout, 96 p. | GROBID | 0.814 s / 46.681 s / 59.74 s / 3,628,172 KiB | 9.049 s / 8.317 s / 13.67 s / 3,601,156 KiB |

RSS y PSS **no se comparan entre sí**. El PSS agregado fue completo para las cuatro observaciones calientes locales: ARIA 81,469 KiB, UDEP 82,935 KiB, CogWriter 131,911 KiB y UCV 83,451 KiB. Para CogWriter local frío fue 121,576 KiB. Los otros tres PSS locales fríos fueron incompletos. PSS de GROBID fue `null` en las ocho observaciones por muestreo incompleto; por eso no se presenta cifra de PSS para él ni se sustituye por RSS. PSS del contenedor Ruby AnyStyle también quedó `null`; un sondeo aislado de `/proc/<host-PID>/smaps_rollup` dio `Permission denied`. Su RSS medido se mantiene en una columna/campo distinto en [raw de componentes](datos_brutos_componentes_bibliografia_2026-11-12.json).

El tiempo frío incluye el arranque del worker Python, medido aproximadamente entre 0.69 y 0.88 s. No es el arranque de GROBID. El ensayo inicia cada contenedor GROBID y espera la respuesta de salud antes de lanzar el trabajo; el arranque desde `docker run` hasta `/api/isalive` (32.354 s en el registro del evaluador) se reporta separado y no forma parte de la duración del job. No se controló la caché de páginas del sistema operativo. La muestra es una observación fría y caliente por documento y motor; no permite inferencia estadística ni afirmar capacidad máxima o coste de producción.

### Concurrencia

En PostgreSQL efímero se ejecutaron dos pruebas existentes de carrera de la cola: pasaron ambas (`2 passed`). Afirmaron que no haya más de un trabajo bibliográfico `RUNNING` y que otro tipo de trabajo pueda reclamarse mientras está activo ese límite. El JSON íntegro de [concurrencia](datos_brutos_concurrencia_bibliografia_2026-11-12.json) registra `sustained_throughput_measured: false`. Esto verifica exclusión/convivencia de clases de trabajo; no es una prueba de carga sostenida, latencia p95, varios usuarios ni capacidad del plan de despliegue.

## Contratos y recomendación para selección/escalada

El producto conserva la ruta explícita GROBID y su TEI. La ruta local devuelve su identificador y versión de motor, hash de entrada, texto bruto, campos candidatos, DOI candidato, páginas físicas, estado y `MACHINE_EXTRACTED_UNVERIFIED`. La incorporación de `pdfplumber` ayuda a recuperar límites aproximados de columnas, pero los límites se advierten como heurísticos. La generación se mantiene tras la cola documental y no dentro de la petición HTTP; límites de cantidad/tamaño, caché por hash+versión y aislamiento de fuente/proyecto siguen vigentes. No se envió documento a la nube ni se desplegó código.

La evidencia disponible permite proponer una selección **operativa y medible**, no una garantía de exactitud:

1. Ejecutar la ruta local primero en PDFs digitales con encabezado de sección detectable y conservar anclas y páginas para revisión.
2. Escalar explícitamente a GROBID cuando falte la sección, haya señales de unión, se detecte disposición de dos columnas, falte texto digital, o los campos/anclas esperados no cumplan umbrales acordados. En el fallback de columnas, marcar candidatos heurísticos y no interpretar el alto conteo como alta calidad.
3. Registrar por documento motivo y resultado de escalamiento para poder evaluar la política con un conjunto mayor. No se establecen aquí umbrales de producción: esta muestra no está diseñada para calibrarlos.

Por los resultados actuales, la clase más favorable a ruta local es PDF digital de una columna con encabezado reconocible y localizadores físicos necesarios para auditoría. Para dos columnas, la ruta local puede recuperar candidatos mediante `pdfplumber`, pero el caso CogWriter indica que se necesita revisión o escalamiento; GROBID localizó más anclas en esa muestra. Aun en documentos simples, ARIA muestra que disponer de anclas no significa disponer de título y autores estructurados correctos. GROBID tampoco constituye gold ni exime la revisión humana. La conclusión general permanece abierta hasta ampliar y anotar un corpus más diverso con doble revisión.

## Reproducción y archivos

El pipeline principal se reproduce con `./scripts/ensayo_bibliografia_local.sh`. Orquesta pruebas, mediciones de trabajo, los parsers aislados, PostgreSQL temporal, concurrencia y re-score. El evaluador puede volver a calcular las etapas desde salidas guardadas sin inferencia nueva mediante:

```bash
python3 scripts/evaluar_bibliografia_etapas.py --reuse-engine-outputs
```

Ensayos específicos:

```bash
./scripts/ensayo_bibliografia_componentes.sh
./scripts/ensayo_concurrencia_bibliografia.sh
```

Los componentes están aislados: `requirements-bibliografia-experimento.txt` fija refextract y dependencias; AnyStyle usa `scripts/AnystyleExperiment.Dockerfile` con red `none`. El pipeline de trabajo usa PostgreSQL temporal; no migra la base activa. Las salidas históricas continúan disponibles y sin edición.

Los ensayos nuevos se repiten con `python3 scripts/ensayo_bibliografia_hibrido_anystyle.py` (o `--reuse-measurement docs/02_arquitectura_y_sistema/datos_brutos_hibrido_anystyle_bibliografia_2026-11-12.json` para volver a puntuar el parseo ya medido), `python3 scripts/ensayo_bibliografia_componentes_avanzados.py` y `python3 scripts/ensayo_bibliografia_refparse_secundario.py`. OpenParse, pypdf y refparse se instalaron en `/tmp/tesismcp-bib-extras`, un entorno desechable; no se añadieron a requisitos del producto.

El corte de extractores completos se reproduce, con los entornos temporales ya instalados, escribiendo la nueva salida fuera de los datos conservados:

```bash
python3 scripts/evaluar_extractores_completos_bibliografia.py \
  --output /tmp/tesismcp-full-pdf-extractors-20261113/replay.json
```

**Anomalía de la puerta anterior:** la transcripción del primer `python3 scripts/verificar_proyecto.py` registró 2 errores y 3 fallas tras 375.84 s. No se conservó el detalle por prueba ni el traceback; la búsqueda en `/tmp`, el árbol del proyecto y `.pytest_cache/v/cache/lastfailed` no recuperó los nombres (el cache actual está vacío). El único log posterior recuperable, `/tmp/tesismcp_bibliography_pytest_failures.log`, es de pytest directo y termina con 316 aprobadas y 6 omitidas en 328.92 s. Esto acredita esa ejecución de pytest, pero no reconstruye las cinco fallas de la puerta ni demuestra que la causa haya desaparecido. **Causa raíz e intermitencia: NO DETERMINADAS; el fallo inicial no se considera resuelto por repetición.**

- [Datos brutos de evaluación por etapas, motores, DOI y enlaces a rendimiento](datos_brutos_evaluacion_bibliografia_etapas_2026-11-12.json)
- [Datos brutos nuevos de Citeprobe, Hallucinator y preflight bibr](datos_brutos_extractores_completos_bibliografia_2026-11-13.json)
- [Datos brutos de trabajos de extremo a extremo](datos_brutos_ensayo_bibliografia_etapas_2026-11-12.json)
- [Datos brutos de refextract, AnyStyle y componentes](datos_brutos_componentes_bibliografia_2026-11-12.json)
- [Datos brutos del parser híbrido AnyStyle por candidato](datos_brutos_hibrido_anystyle_bibliografia_2026-11-12.json)
- [Datos brutos de pypdf, OpenParse y recursos/licencias](datos_brutos_bibliografia_extras_2026-11-12.json)
- [Datos brutos de refparse en ARIA](datos_brutos_refparse_aria_bibliografia_2026-11-12.json)
- [Datos brutos de pruebas de concurrencia](datos_brutos_concurrencia_bibliografia_2026-11-12.json)
- [Gold nuevo por etapas y holdout](datos_gold_bibliografia_etapas_2026-11-12.json)
- [Revisión manual de uniones UDEP](datos_revision_manual_uniones_bibliografia_2026-11-12.json)
- [Gold y JSON de la evaluación anterior, conservados](datos_gold_bibliografia_2026-11-12.json), [resultados anteriores sin modificar](datos_brutos_evaluacion_bibliografia_2026-11-12.json) y [ensayo anterior sin modificar](datos_brutos_ensayo_bibliografia_2026-11-12.json)
- [Extractor local](../../backend/thesis/integraciones/bibliografia_local.py)
- [Pruebas dirigidas](../../backend/thesis/tests/test_bibliografia_local.py)
- [Evaluador por etapas](../../scripts/evaluar_bibliografia_etapas.py)
- [Runner de extractores completos](../../scripts/evaluar_extractores_completos_bibliografia.py)
- [Runner del ensayo end-to-end](../../scripts/ensayo_bibliografia_local.sh) y [runner de rendimiento documental](../../scripts/ensayo_documental.py)
- [Runner de componentes](../../scripts/ensayo_bibliografia_componentes.sh), [imagen aislada AnyStyle](../../scripts/AnystyleExperiment.Dockerfile), [probe refextract](../../scripts/bibliografia_refextract_probe.py) y [probe AnyStyle](../../scripts/bibliografia_anystyle_probe.rb)
- [Runner de AnyStyle híbrido](../../scripts/ensayo_bibliografia_hibrido_anystyle.py), [runner pypdf/OpenParse](../../scripts/ensayo_bibliografia_componentes_avanzados.py), [probe OpenParse](../../scripts/bibliografia_openparse_layout_probe.py) y [probe pypdf](../../scripts/bibliografia_pypdf_links_probe.py)
- [Runner secundario refparse](../../scripts/ensayo_bibliografia_refparse_secundario.py) y [probe refparse](../../scripts/bibliografia_refparse_probe.py)
- [Runner de concurrencia](../../scripts/ensayo_concurrencia_bibliografia.sh)
- [Requisitos aislados del experimento](../../requirements-bibliografia-experimento.txt)

