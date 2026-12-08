import { useEffect, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import {
  asistirPaginasBibliografiaIA,
  asistirReferenciaBibliografiaIA,
  confirmarFichaBibliograficaFuente,
  cotejarRevisionBibliograficaFuente,
  crearRevisionBibliograficaFuente,
  guardarDecisionCotejoBibliograficoFuente,
  listarExtractosFuente,
  listarCotejosBibliograficosFuente,
  listarRevisionesBibliograficasFuente,
  obtenerAnalisisBibliograficoFuente,
  urlPdfOriginal,
} from "../../api/fuentes"
import type {
  AnalisisBibliografico,
  CandidatoCotejoBibliografico,
  CotejoBibliografico,
  DocumentoFuente,
  ExtractoFuente,
  ItemReferenciaBibliograficaIA,
  RespuestaAsistenciaBibliografiaIA,
  RevisionBibliografica,
} from "../../api/tipos"

type Props = {
  proyectoId: string
  fuente: DocumentoFuente
  analisis: AnalisisBibliografico
  puedeRevisar: boolean
  tokenCsrf: string
  alActualizarFuente?: (actualizada: DocumentoFuente) => void
}

type BorradorRevision = {
  texto: string
  referenceId?: string
  excerpt?: ExtractoFuente
  startChar?: number
  endChar?: number
  idempotencyKey: string
}

function extraerSugerenciaDesdeTexto(textoCrudo: string): {
  title: string
  publicationYear: string
  doi: string
} {
  const limpio = textoCrudo.replace(/\s+/g, " ").trim()
  const matchDoi = limpio.match(/(?:https?:\/\/(?:dx\.)?doi\.org\/|doi\s*:\s*)?(10\.\d{4,9}\/[^\s<>"{}|\\^`]+)/i)
  const doi = matchDoi ? matchDoi[1].replace(/[.,;:)\]}]+$/, "") : ""
  const matchAnio = limpio.match(/\b((?:18|19|20|21)\d{2})\b/)
  const publicationYear = matchAnio ? matchAnio[1] : ""
  return { title: limpio.slice(0, 500), publicationYear, doi }
}

const PATRON_MES_ANIO_PARENTESIS =
  /(?:\(\s*(?:(?:\d{1,2}\s+(?:de\s+)?)?(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre|january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\.?\s+(?:de\s+|del\s+|,\s*)?)?(?:18|19|20|21)\d{2}[a-z]?\s*\)|\(\s*s\.?\s*f\.?\s*\)|\[\s*sin\s+fecha\s*\])/gi

function posibleReferenciaMultiple(rawText: string): boolean {
  if (rawText.length > 450) return true
  const anios = rawText.match(PATRON_MES_ANIO_PARENTESIS)
  return (anios?.length ?? 0) >= 2
}

function interpretarPaginasLoteIA(valor: string, totalPaginas: number | null | undefined): number[] {
  const paginas = new Set<number>()
  for (const token of valor.split(",").map((p) => p.trim()).filter(Boolean)) {
    const coincidencia = token.match(/^(\d+)(?:\s*-\s*(\d+))?$/)
    if (!coincidencia) throw new Error("Indica hasta 3 páginas físicas, por ejemplo: 54-55 o 18, 19.")
    const inicio = Number(coincidencia[1])
    const fin = Number(coincidencia[2] || coincidencia[1])
    if (inicio < 1 || fin < inicio || (totalPaginas && fin > totalPaginas)) {
      throw new Error(`Las páginas deben estar entre 1 y ${totalPaginas ?? "el total del PDF"}.`)
    }
    if (fin - inicio + 1 > 3) throw new Error("El análisis IA por lote admite como máximo 3 páginas físicas.")
    for (let p = inicio; p <= fin; p += 1) paginas.add(p)
  }
  if (!paginas.size) throw new Error("Indica al menos una página física para analizar con IA.")
  if (paginas.size > 3) throw new Error("Selecciona como máximo 3 páginas físicas por consulta IA.")
  return Array.from(paginas).sort((a, b) => a - b)
}

function textoTokensUsage(usage?: Record<string, unknown>): string {
  if (!usage || typeof usage !== "object") return ""
  const total = usage.total_tokens ?? usage.totalTokens
  return typeof total === "number" ? ` · ${total} tokens` : ""
}

export function LectorReferenciasFuente({ proyectoId, fuente, analisis, puedeRevisar, tokenCsrf, alActualizarFuente }: Props) {
  const [resultado, establecerResultado] = useState(analisis)
  const [revisiones, establecerRevisiones] = useState<RevisionBibliografica[]>([])
  const [cotejos, establecerCotejos] = useState<CotejoBibliografico[]>([])
  const [consultandoRevisionId, establecerConsultandoRevisionId] = useState<string | null>(null)
  const [guardandoDecisionId, establecerGuardandoDecisionId] = useState<string | null>(null)
  const [correcciones, establecerCorrecciones] = useState<Record<string, {
    title: string; authors: string; year: string; doi: string; publication_venue: string; url: string
  }>>({})
  const [fichaConfirmada, establecerFichaConfirmada] = useState(() => ({
    title: fuente.confirmed_bibliography?.title || fuente.title || analisis.extracted_title || "",
    authors: (fuente.confirmed_bibliography?.authors ?? fuente.authors ?? analisis.extracted_authors ?? []).join("; "),
    publication_year: fuente.confirmed_bibliography?.publication_year
      ? String(fuente.confirmed_bibliography.publication_year)
      : (fuente.publication_year ? String(fuente.publication_year) : ""),
    doi: fuente.confirmed_bibliography?.doi || fuente.doi || "",
    publication_venue: fuente.confirmed_bibliography?.publication_venue || fuente.publication_venue || "",
    landing_page_url: fuente.confirmed_bibliography?.landing_page_url || fuente.landing_page_url || "",
    note: fuente.confirmed_bibliography?.note || "",
    confirmation_origin: (fuente.confirmed_bibliography?.confirmation_origin as "MANUAL" | "PDF_EXTRACT" | "EXTERNAL_LOOKUP") || "MANUAL",
    lookup_id: fuente.confirmed_bibliography?.lookup_id ?? null,
  }))
  const [guardandoFicha, establecerGuardandoFicha] = useState(false)
  const [borrador, establecerBorrador] = useState<BorradorRevision | null>(null)
  const [pagina, establecerPagina] = useState(analisis.analysis_details.section_start_page || 1)
  const [paginaVisible, establecerPaginaVisible] = useState<number | null>(null)
  const [entradaPagina, establecerEntradaPagina] = useState(String(analisis.analysis_details.section_start_page || 1))
  const [extractos, establecerExtractos] = useState<ExtractoFuente[]>([])
  const [modoManual, establecerModoManual] = useState(!analisis.analysis_details.section_found)
  const [offset, establecerOffset] = useState(analisis.reference_offset)
  const [cargando, establecerCargando] = useState(false)
  const [guardando, establecerGuardando] = useState(false)
  const [asistenciaIaPorClave, establecerAsistenciaIaPorClave] = useState<Record<string, RespuestaAsistenciaBibliografiaIA>>({})
  const [cargandoIaClave, establecerCargandoIaClave] = useState<string | null>(null)
  const [paginasLoteIa, establecerPaginasLoteIa] = useState(
    String(analisis.analysis_details.section_start_page || 1),
  )
  const [asistenciaIaLote, establecerAsistenciaIaLote] = useState<RespuestaAsistenciaBibliografiaIA | null>(null)
  const [cargandoIaLote, establecerCargandoIaLote] = useState(false)
  const [error, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)

  useEffect(() => {
    establecerResultado(analisis)
    establecerOffset(analisis.reference_offset)
    establecerPagina(analisis.analysis_details.section_start_page || 1)
    establecerPaginaVisible(null)
    establecerEntradaPagina(String(analisis.analysis_details.section_start_page || 1))
    establecerPaginasLoteIa(String(analisis.analysis_details.section_start_page || 1))
    establecerModoManual(!analisis.analysis_details.section_found)
    establecerBorrador(null)
    establecerExtractos([])
    establecerRevisiones([])
    establecerCotejos([])
    establecerCorrecciones({})
    establecerAsistenciaIaPorClave({})
    establecerAsistenciaIaLote(null)
    establecerAviso(null)
  }, [analisis])

  function cargarEnFichaCapa3(datos: {
    title?: string
    authors?: string[]
    year?: string | null
    doi?: string | null
    venue?: string | null
    rawText?: string
    origin?: "PDF_EXTRACT" | "EXTERNAL_LOOKUP"
    lookupId?: number | null
  }) {
    const respaldo = datos.rawText ? extraerSugerenciaDesdeTexto(datos.rawText) : { title: "", publicationYear: "", doi: "" }
    const tituloFinal = datos.title?.trim() || respaldo.title
    const anioFinal = (datos.year ?? "").trim() || respaldo.publicationYear
    const doiFinal = (datos.doi ?? "").trim() || respaldo.doi
    establecerFichaConfirmada((actual) => ({
      ...actual,
      title: tituloFinal || actual.title,
      authors: datos.authors?.length ? datos.authors.join("; ") : actual.authors,
      publication_year: anioFinal || actual.publication_year,
      doi: doiFinal || actual.doi,
      publication_venue: datos.venue?.trim() || actual.publication_venue,
      confirmation_origin: datos.origin || "PDF_EXTRACT",
      lookup_id: datos.lookupId ?? actual.lookup_id,
    }))
    establecerAviso("Campos cargados en el formulario de Ficha Confirmada (Capa 3). Revísalos y confirma abajo.")
  }

  async function asistirConIaPuntual(
    clave: string,
    rawText: string,
    physicalPage: number,
    referenceId?: string | null,
  ) {
    if (!puedeRevisar || cargandoIaClave || cargandoIaLote) return
    establecerCargandoIaClave(clave)
    establecerError(null)
    establecerAviso(null)
    try {
      const respuesta = await asistirReferenciaBibliografiaIA(
        proyectoId,
        fuente.source_id,
        {
          input_sha256: resultado.input_sha256,
          output_sha256: resultado.output_sha256,
          reference_id: referenceId ?? null,
          raw_text: rawText,
          physical_page: physicalPage,
        },
        tokenCsrf,
      )
      establecerAsistenciaIaPorClave((actual) => ({ ...actual, [clave]: respuesta }))
      establecerAviso(
        `Asistencia IA completada (${respuesta.items.length} referencia(s) propuesta(s) · ${respuesta.provider}/${respuesta.model}${textoTokensUsage(respuesta.usage)}).`,
      )
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo ejecutar la asistencia IA sobre la referencia.")
    } finally {
      establecerCargandoIaClave(null)
    }
  }

  async function asistirConIaPorPaginas() {
    if (!puedeRevisar || cargandoIaLote || cargandoIaClave) return
    establecerError(null)
    establecerAviso(null)
    let paginas: number[]
    try {
      paginas = interpretarPaginasLoteIA(paginasLoteIa, totalPaginas)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Rango de páginas inválido.")
      return
    }
    establecerCargandoIaLote(true)
    try {
      const respuesta = await asistirPaginasBibliografiaIA(
        proyectoId,
        fuente.source_id,
        {
          input_sha256: resultado.input_sha256,
          output_sha256: resultado.output_sha256,
          pages: paginas,
        },
        tokenCsrf,
      )
      establecerAsistenciaIaLote(respuesta)
      establecerAviso(
        `Extracción IA de páginas [${respuesta.pages_analyzed.join(", ")}] completada: ${respuesta.items.length} referencia(s) candidata(s)${textoTokensUsage(respuesta.usage)}.`,
      )
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo analizar las páginas seleccionadas con IA.")
    } finally {
      establecerCargandoIaLote(false)
    }
  }

  function renderListaItemsIA(items: ItemReferenciaBibliograficaIA[], referenceIdFallback?: string) {
    if (!items.length) {
      return <p className="fuente-revision-nota">La IA no detectó referencias estructuradas en este texto.</p>
    }
    return (
      <div style={{ display: "grid", gap: "8px", marginTop: "8px" }}>
        {items.map((item, idx) => (
          <div
            key={`${item.physical_page}-${idx}-${item.title.slice(0, 20)}`}
            style={{ padding: "8px 10px", border: "1px solid var(--ed-border)", borderRadius: "6px", background: "var(--ed-surface-subtle)" }}
          >
            <p style={{ margin: "0 0 4px", fontSize: "12px" }}>
              <strong>Ítem IA #{idx + 1} · pág. física {item.physical_page}</strong>{" "}
              <small>({item.verification_level})</small>
            </p>
            <p style={{ margin: "0 0 4px", fontSize: "12px" }}>
              <strong>Título:</strong> {item.title || "Sin título"} ·{" "}
              <strong>Autores:</strong> {item.authors.length ? item.authors.join("; ") : "Sin autores"} ·{" "}
              <strong>Año:</strong> {item.year || "s. f."}
              {item.doi ? ` · DOI: ${item.doi}` : ""}
            </p>
            <blockquote style={{ margin: "4px 0" }}>{item.raw_text}</blockquote>
            {puedeRevisar && (
              <div className="recorrido-tarea-acciones">
                {referenceIdFallback && (
                  <button
                    type="button"
                    className="boton boton-secundario"
                    onClick={() => editarSugerencia(referenceIdFallback, item.raw_text)}
                  >
                    Seleccionar o corregir este texto
                  </button>
                )}
                <button
                  type="button"
                  className="boton boton-secundario"
                  onClick={() =>
                    cargarEnFichaCapa3({
                      title: item.title,
                      authors: item.authors,
                      year: item.year,
                      doi: item.doi,
                      venue: item.publication_venue,
                      rawText: item.raw_text,
                      origin: "PDF_EXTRACT",
                    })
                  }
                >
                  Cargar campos en Ficha Capa 3
                </button>
                {!referenceIdFallback && hayTextoParaRevisar && (
                  <button
                    type="button"
                    className="boton boton-secundario"
                    onClick={() => {
                      establecerModoManual(true)
                      void cargarPagina(item.physical_page)
                    }}
                  >
                    Abrir página física {item.physical_page}
                  </button>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    )
  }

  useEffect(() => {
    let activo = true
    listarRevisionesBibliograficasFuente(proyectoId, fuente.source_id, analisis)
      .then((respuesta) => { if (activo) establecerRevisiones(respuesta.reviews) })
      .catch((causa) => { if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las revisiones humanas.") })
    return () => { activo = false }
  }, [proyectoId, fuente.source_id, analisis.input_sha256, analisis.output_sha256])

  useEffect(() => {
    let activo = true
    listarCotejosBibliograficosFuente(proyectoId, fuente.source_id, analisis)
      .then((respuesta) => { if (activo) establecerCotejos(respuesta.lookups) })
      .catch((causa) => { if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar los cotejos externos.") })
    return () => { activo = false }
  }, [proyectoId, fuente.source_id, analisis.input_sha256, analisis.output_sha256])

  useEffect(() => {
    if (!cotejos.some((cotejo) => cotejo.status === "PENDING")) return
    let activo = true
    const intervalo = window.setInterval(() => {
      listarCotejosBibliograficosFuente(proyectoId, fuente.source_id, analisis)
        .then((respuesta) => { if (activo) establecerCotejos(respuesta.lookups) })
        .catch(() => undefined)
    }, 1500)
    return () => { activo = false; window.clearInterval(intervalo) }
  }, [cotejos.some((cotejo) => cotejo.status === "PENDING"), proyectoId, fuente.source_id, analisis.input_sha256, analisis.output_sha256])

  async function cargarPagina(numero: number) {
    const cantidad = analisis.analysis_details.physical_page_count ?? fuente.physical_page_count
    if (!cantidad || !Number.isInteger(numero) || numero < 1 || numero > cantidad) {
      establecerError(`Indica una página física entre 1 y ${cantidad ?? "el total del PDF"}.`)
      return
    }
    establecerCargando(true)
    establecerExtractos([])
    establecerPaginaVisible(null)
    establecerAviso(null)
    establecerError(null)
    try {
      const respuesta = await listarExtractosFuente(proyectoId, fuente.source_id, numero, 50)
      establecerExtractos(respuesta.excerpts)
      establecerPagina(numero)
      establecerPaginaVisible(numero)
      establecerEntradaPagina(String(numero))
      establecerAviso(respuesta.excerpts.length ? null : "Esta página no tiene texto extraído. Si es un escaneo, el OCR sigue pendiente.")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el texto de esa página.")
    } finally {
      establecerCargando(false)
    }
  }

  function capturarSeleccion(contenedor: HTMLParagraphElement, extracto: ExtractoFuente) {
    if (!puedeRevisar) return
    const seleccion = window.getSelection()
    if (!seleccion || seleccion.isCollapsed || seleccion.rangeCount === 0) return
    const rango = seleccion.getRangeAt(0)
    if (!contenedor.contains(rango.startContainer) || !contenedor.contains(rango.endContainer)) return
    const prefijo = document.createRange()
    prefijo.selectNodeContents(contenedor)
    prefijo.setEnd(rango.startContainer, rango.startOffset)
    const textoSeleccionado = seleccion.toString()
    // JavaScript Range expone offsets UTF-16; el contrato Django usa índices de puntos Unicode.
    const inicio = Array.from(prefijo.toString()).length
    const fin = inicio + Array.from(textoSeleccionado).length
    if (inicio < 0 || fin <= inicio || Array.from(extracto.text).slice(inicio, fin).join("") !== textoSeleccionado) {
      establecerError("Selecciona el texto dentro de un solo bloque extraído.")
      return
    }
    establecerError(null)
    establecerBorrador({
      texto: textoSeleccionado, excerpt: extracto, startChar: inicio, endChar: fin,
      idempotencyKey: crypto.randomUUID(),
    })
  }

  function editarSugerencia(referenceId: string, texto: string) {
    establecerError(null)
    establecerBorrador({ texto, referenceId, idempotencyKey: crypto.randomUUID() })
  }

  async function guardarRevision() {
    if (!puedeRevisar || !borrador || !borrador.texto.trim() || guardando) return
    establecerGuardando(true)
    establecerError(null)
    try {
      const revision = await crearRevisionBibliograficaFuente(proyectoId, fuente.source_id, {
        input_sha256: resultado.input_sha256,
        output_sha256: resultado.output_sha256,
        ...(borrador.referenceId ? { reference_id: borrador.referenceId } : {
          excerpt_id: borrador.excerpt?.excerpt_id,
          excerpt_sha256: borrador.excerpt?.text_sha256,
          start_char: borrador.startChar,
          end_char: borrador.endChar,
        }),
        reviewed_text: borrador.texto,
        idempotency_key: borrador.idempotencyKey,
      }, tokenCsrf)
      establecerRevisiones((actual) => actual.some((item) => item.review_id === revision.review_id) ? actual : [...actual, revision])
      establecerBorrador(null)
      establecerAviso(revision.idempotent_replay ? "La selección ya se había guardado." : "Revisión humana guardada; no verifica la referencia contra su fuente oficial.")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo guardar la revisión.")
    } finally {
      establecerGuardando(false)
    }
  }

  function actualizarCotejo(cotejo: CotejoBibliografico) {
    establecerCotejos((actuales) => {
      const indice = actuales.findIndex((elemento) => elemento.lookup_id === cotejo.lookup_id)
      if (indice < 0) return [...actuales, cotejo]
      const copia = [...actuales]
      copia[indice] = cotejo
      return copia
    })
  }

  async function consultarCrossref(revision: RevisionBibliografica) {
    if (!puedeRevisar || consultandoRevisionId) return
    establecerConsultandoRevisionId(revision.review_id)
    establecerError(null)
    establecerAviso("Se enviará al registro externo únicamente el texto revisado; el PDF y otros registros no se envían.")
    try {
      const cotejo = await cotejarRevisionBibliograficaFuente(
        proyectoId, fuente.source_id, revision.review_id, crypto.randomUUID(), tokenCsrf,
      )
      actualizarCotejo(cotejo)
      establecerAviso(cotejo.status === "PENDING"
        ? "La consulta puntual sigue en curso. El resultado no se marcará como verificado."
        : `${cotejo.provider} respondió: ${cotejo.status}. Revisa diferencias y campos faltantes; el resultado sigue sin verificar.`)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo consultar el registro bibliográfico externo para esta revisión.")
    } finally {
      establecerConsultandoRevisionId(null)
    }
  }

  async function guardarDecision(
    cotejo: CotejoBibliografico,
    decision: "ACCEPT_CANDIDATE" | "REJECT_CANDIDATES" | "CORRECT_METADATA",
    candidato?: CandidatoCotejoBibliografico,
  ) {
    if (!puedeRevisar || guardandoDecisionId) return
    establecerGuardandoDecisionId(cotejo.lookup_id)
    establecerError(null)
    try {
      const correccion = candidato ? (correcciones[candidato.candidate_id] ?? {
        title: candidato.title,
        authors: candidato.authors.join("; "),
        year: candidato.year === null ? "" : String(candidato.year),
        doi: candidato.doi,
        publication_venue: candidato.publication_venue,
        url: candidato.url,
      }) : null
      const decisionGuardada = await guardarDecisionCotejoBibliograficoFuente(
        proyectoId, fuente.source_id, cotejo.lookup_id,
        {
          decision,
          ...(decision === "ACCEPT_CANDIDATE" && candidato ? { candidate_id: candidato.candidate_id } : {}),
          ...(decision === "CORRECT_METADATA" && correccion ? {
            candidate_id: candidato?.candidate_id,
            corrected_metadata: {
              title: correccion.title,
              authors: correccion.authors.split(";").map((autor) => autor.trim()).filter(Boolean),
              year: correccion.year,
              doi: correccion.doi,
              publication_venue: correccion.publication_venue,
              url: correccion.url,
            },
          } : {}),
          idempotency_key: crypto.randomUUID(),
        },
        tokenCsrf,
      )
      actualizarCotejo({ ...cotejo, decisions: [...cotejo.decisions, decisionGuardada] })
      establecerAviso("Decisión humana guardada con su procedencia. Puedes usarla o confirmar la ficha bibliográfica canónica en Capa 3.")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo guardar la decisión humana.")
    } finally {
      establecerGuardandoDecisionId(null)
    }
  }

  async function confirmarFichaCanonica() {
    if (!puedeRevisar || guardandoFicha) return
    establecerGuardandoFicha(true)
    establecerError(null)
    try {
      const anioNum = fichaConfirmada.publication_year.trim() ? Number(fichaConfirmada.publication_year.trim()) : null
      const actualizada = await confirmarFichaBibliograficaFuente(
        proyectoId,
        fuente.source_id,
        {
          title: fichaConfirmada.title.trim(),
          authors: fichaConfirmada.authors.split(";").map((autor) => autor.trim()).filter(Boolean),
          publication_year: anioNum,
          doi: fichaConfirmada.doi.trim(),
          publication_venue: fichaConfirmada.publication_venue.trim(),
          landing_page_url: fichaConfirmada.landing_page_url.trim(),
          confirmation_origin: fichaConfirmada.confirmation_origin,
          lookup_id: fichaConfirmada.lookup_id,
          note: fichaConfirmada.note.trim(),
        },
        tokenCsrf,
      )
      alActualizarFuente?.(actualizada)
      establecerAviso("Ficha Bibliográfica Confirmada (Capa 3) guardada en el documento fuente.")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo confirmar la ficha bibliográfica de la fuente.")
    } finally {
      establecerGuardandoFicha(false)
    }
  }

  async function cambiarPaginaReferencias(nuevoOffset: number) {
    establecerCargando(true)
    establecerError(null)
    try {
      const paginaAnalisis = await obtenerAnalisisBibliograficoFuente(proyectoId, fuente.source_id, nuevoOffset, 20)
      establecerResultado(paginaAnalisis)
      establecerOffset(nuevoOffset)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo cargar la página de referencias.")
    } finally {
      establecerCargando(false)
    }
  }

  const totalPaginas = resultado.analysis_details.physical_page_count ?? fuente.physical_page_count
  const hayTextoParaRevisar = fuente.verification_status === "TEXT_CHECKED"

  return (
    <section className="lector-referencias" aria-label="Lector de referencias">
      <header className="lector-referencias-cabecera">
        <div>
          <h3>Lector de referencias</h3>
          <p>Extracción local a partir del texto persistido. Los límites son sugerencias heurísticas y requieren cotejo con el PDF.</p>
        </div>
        <a href={urlPdfOriginal(proyectoId, fuente.source_id)} target="_blank" rel="noopener noreferrer">Abrir PDF original</a>
      </header>

      <ol className="flujo-verificacion-3pasos" aria-label="Flujo de verificación de referencias">
        <li className="paso-activo">1. Texto físico PDF (C2)</li>
        <li className={revisiones.length > 0 ? "paso-activo" : ""}>2. Contraste Crossref/DataCite (C3)</li>
        <li className={fuente.bibliography_confirmed ? "paso-confirmado" : ""}>3. Ficha confirmada por el investigador</li>
      </ol>

      <p><strong>Hash del PDF:</strong> <code>{resultado.input_sha256}</code></p>
      <p><strong>Hash del texto extraído:</strong> <code>{resultado.analysis_details.extracted_text_sha256 || "No registrado en este análisis histórico"}</code></p>
      {resultado.analysis_details.extracted_excerpt_manifest_sha256 && <p><strong>Hash del manifiesto de extractos:</strong> <code>{resultado.analysis_details.extracted_excerpt_manifest_sha256}</code></p>}
      {resultado.analysis_details.section_found ? (
        <p role="status">Sección detectada desde la página física {resultado.analysis_details.section_start_page}. Referencias: {resultado.reference_count}.</p>
      ) : (
        <div className="fuente-revision-nota" role="note">
          No se detectó la sección «Referencias». Puedes navegar las páginas físicas y seleccionar un fragmento manualmente.
        </div>
      )}
      <div className="fuente-revision-nota" role="note">
        Cada límite es incierto. La selección/corrección solo conserva texto y procedencia; no confirma DOI, autoría, título ni validez académica.
      </div>

      {(resultado.references ?? []).length > 0 && <div className="lector-referencias-candidatos">
        {(resultado.references ?? []).map((referencia) => {
          const claveIa = `ref:${referencia.reference_id}`
          const resultadoIa = asistenciaIaPorClave[claveIa]
          const revisionGuardada = revisiones.find((rev) => rev.reference_id === referencia.reference_id)
          const posibleUnion = !revisionGuardada && posibleReferenciaMultiple(referencia.raw_text)
          return (
            <article className="fuente-analisis-resultado" key={referencia.reference_id}>
              <p>
                <strong>Posible referencia ({referencia.reference_id}) · páginas físicas {(referencia.physical_pages ?? []).join(", ") || referencia.physical_page}</strong>
                {revisionGuardada && <>{" "}<span className="insignia-estado-recurso">Revisión humana registrada</span></>}
              </p>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 12px", fontSize: "12px", marginBottom: "6px", padding: "6px 8px", background: "var(--ed-surface-subtle)", borderRadius: "6px", border: "1px solid var(--ed-border)" }}>
                <span><strong>Título:</strong> {referencia.title || "No aislado automáticamente"}</span>
                <span><strong>Autores:</strong> {referencia.authors?.length ? referencia.authors.join("; ") : "No aislados"}</span>
                <span><strong>Año:</strong> {referencia.year || "s. f."}</span>
                <span><strong>DOI:</strong> {referencia.doi || "Sin DOI en texto"}</span>
              </div>
              {posibleUnion && (
                <p className="fuente-revision-nota" role="note">
                  Posible referencia múltiple o extensa ({referencia.raw_text.length} caracteres): verifica si agrupa más de una cita o usa <strong>Asistir con IA</strong>.
                </p>
              )}
              {referencia.context_before && <p><small>Texto cercano anterior: {referencia.context_before}</small></p>}
              <blockquote>{referencia.raw_text}</blockquote>
              {referencia.context_after && <p><small>Texto cercano posterior: {referencia.context_after}</small></p>}
              <p>
                <small>
                  {revisionGuardada
                    ? `Revisión humana registrada (${revisionGuardada.decision === "CORRECTED" ? "texto corregido" : "texto seleccionado"} · pág. física ${revisionGuardada.physical_page})`
                    : `Frontera sugerida: ${referencia.boundary_confidence || "heurística histórica"} · no verificada`}
                </small>
              </p>
              {puedeRevisar && <div className="recorrido-tarea-acciones">
                <button type="button" className="boton boton-secundario" onClick={() => editarSugerencia(referencia.reference_id, referencia.raw_text)}>
                  Seleccionar o corregir este texto
                </button>
                <button
                  type="button"
                  className="boton boton-secundario"
                  onClick={() =>
                    cargarEnFichaCapa3({
                      title: referencia.title,
                      authors: referencia.authors,
                      year: referencia.year ?? null,
                      doi: referencia.doi ?? null,
                      rawText: referencia.raw_text,
                      origin: "PDF_EXTRACT",
                    })
                  }
                >
                  Cargar campos en Ficha Capa 3
                </button>
                <button
                  type="button"
                  className="boton boton-secundario"
                  disabled={cargandoIaClave !== null || cargandoIaLote}
                  onClick={() => void asistirConIaPuntual(claveIa, referencia.raw_text, referencia.physical_page, referencia.reference_id)}
                >
                  {cargandoIaClave === claveIa ? "Analizando con IA…" : "Asistir con IA (separar / estructurar)"}
                </button>
              </div>}
              {resultadoIa && (
                <div className="fuente-revision-nota" style={{ marginTop: "8px" }}>
                  <p style={{ margin: 0 }}>
                    <strong>Sugerencia IA ({resultadoIa.provider}/{resultadoIa.model}{textoTokensUsage(resultadoIa.usage)})</strong> ·{" "}
                    <small>{resultadoIa.verification_level}</small>
                  </p>
                  {renderListaItemsIA(resultadoIa.items, referencia.reference_id)}
                </div>
              )}
            </article>
          )
        })}
        {(offset > 0 || offset + resultado.references.length < resultado.reference_count) && <div className="fuente-pagina-navegacion">
          <button type="button" className="boton boton-secundario" disabled={cargando || offset === 0} onClick={() => void cambiarPaginaReferencias(Math.max(0, offset - 20))}>Referencias anteriores</button>
          <span>{offset + 1}–{Math.min(offset + resultado.references.length, resultado.reference_count)} de {resultado.reference_count}</span>
          <button type="button" className="boton boton-secundario" disabled={cargando || offset + resultado.references.length >= resultado.reference_count} onClick={() => void cambiarPaginaReferencias(offset + 20)}>Más referencias</button>
        </div>}
      </div>}

      {puedeRevisar && hayTextoParaRevisar && (
        <details className="fuente-analisis-resultado" style={{ marginTop: "10px" }}>
          <summary>Asistencia IA por páginas (máx. 3 páginas físicas por consulta · usa tu API key personal)</summary>
          <p style={{ margin: "6px 0", fontSize: "12px" }}>
            Útil cuando una página tiene doble columna compleja o el extractor local no aisló la sección. Solo se envían las páginas elegidas.
          </p>
          <div className="fuente-pagina-navegacion">
            <label htmlFor={`ia-batch-pages-${fuente.source_id}`}>Páginas físicas (máx. 3)</label>
            <input
              id={`ia-batch-pages-${fuente.source_id}`}
              type="text"
              value={paginasLoteIa}
              onChange={(evento) => establecerPaginasLoteIa(evento.target.value)}
              placeholder="Ej.: 54-55 o 139, 140, 141"
            />
            <button
              type="button"
              className="boton boton-secundario"
              disabled={cargandoIaLote || cargandoIaClave !== null}
              onClick={() => void asistirConIaPorPaginas()}
            >
              {cargandoIaLote ? "Analizando páginas con IA…" : "Analizar páginas con IA"}
            </button>
          </div>
          {asistenciaIaLote && (
            <div style={{ marginTop: "8px" }}>
              <p style={{ margin: 0, fontSize: "12px" }}>
                <strong>Resultado IA páginas [{asistenciaIaLote.pages_analyzed.join(", ")}]</strong> ·{" "}
                {asistenciaIaLote.provider}/{asistenciaIaLote.model}{textoTokensUsage(asistenciaIaLote.usage)} ·{" "}
                <small>{asistenciaIaLote.verification_level}</small>
              </p>
              {renderListaItemsIA(asistenciaIaLote.items)}
            </div>
          )}
        </details>
      )}

      <div className="fuente-pagina-navegacion">
        <button type="button" className="boton boton-secundario" aria-expanded={modoManual} onClick={() => establecerModoManual((actual) => !actual)}>
          {modoManual ? "Ocultar navegación manual" : "Buscar manualmente por página"}
        </button>
        {modoManual && totalPaginas && <>
          <label htmlFor={`bibliografia-page-${fuente.source_id}`}>Página física</label>
          <input id={`bibliografia-page-${fuente.source_id}`} type="number" min={1} max={totalPaginas} value={entradaPagina} onChange={(evento) => establecerEntradaPagina(evento.target.value)} />
          <button type="button" className="boton boton-secundario" disabled={cargando} onClick={() => void cargarPagina(Number(entradaPagina))}>Mostrar página</button>
          <span>{paginaVisible === null ? (cargando ? <IndicadorCarga>Cargando página física…</IndicadorCarga> : "No hay una página física abierta.") : `Mostrando página ${paginaVisible} de ${totalPaginas}`}</span>
        </>}
      </div>

      {!hayTextoParaRevisar && <p className="fuente-revision-nota" role="status">
        Este PDF no tiene texto completo listo para revisar ({fuente.extraction_state}). El corte 2 no ejecuta OCR; procesa el OCR y vuelve a abrir el lector.
      </p>}
      {modoManual && hayTextoParaRevisar && <div className="lector-referencias-pagina">
        {extractos.map((extracto) => <article key={extracto.excerpt_id} className="fuente-analisis-resultado">
          <p><strong>Página física {extracto.physical_page}</strong> · extracto #{extracto.excerpt_id}</p>
          <p
            tabIndex={0}
            onMouseUp={(evento) => capturarSeleccion(evento.currentTarget, extracto)}
            onKeyUp={(evento) => capturarSeleccion(evento.currentTarget, extracto)}
            onTouchEnd={(evento) => capturarSeleccion(evento.currentTarget, extracto)}
            style={{ whiteSpace: "pre-wrap", userSelect: "text" }}
          >{extracto.text}</p>
          <small>SHA-256 del extracto: <code>{extracto.text_sha256}</code></small>
        </article>)}
        {extractos.length === 0 && !cargando && <p role="status">La página no contiene texto extraído; no hay un fragmento seleccionable.</p>}
        {cargando && <p role="status"><IndicadorCarga>Cargando página…</IndicadorCarga></p>}
      </div>}

      {borrador && <div className="lector-referencias-edicion">
        <label htmlFor={`bibliografia-edit-${fuente.source_id}`}>Texto seleccionado/corregido</label>
        <textarea id={`bibliografia-edit-${fuente.source_id}`} rows={6} maxLength={20_000} value={borrador.texto} onChange={(evento) => establecerBorrador({ ...borrador, texto: evento.target.value })} />
        <p>Se guardarán el original seleccionado, los hashes, la página física y la corrección. No se marcará como referencia verificada.</p>
        <button type="button" className="boton boton-principal" disabled={guardando || !borrador.texto.trim()} onClick={() => void guardarRevision()}>{guardando ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Guardar revisión humana"}</button>
        <button type="button" className="boton boton-secundario" disabled={guardando} onClick={() => establecerBorrador(null)}>Cancelar</button>
      </div>}

      {error && <p className="mensaje-error" role="alert">{error}</p>}
      {aviso && <p className="mensaje-exito" role="status">{aviso}</p>}
      <div className="lector-referencias-revisiones">
        <h4>Revisiones humanas guardadas ({revisiones.length})</h4>
        {revisiones.map((revision) => {
          const claveIaRev = `rev:${revision.review_id}`
          const asistenciaIaRev = asistenciaIaPorClave[claveIaRev]
          return <article key={revision.review_id} className="fuente-analisis-resultado">
          <p><strong>{revision.decision === "CORRECTED" ? "Texto corregido" : "Texto seleccionado"}</strong> · página física {revision.physical_page}</p>
          {revision.original_text !== revision.reviewed_text && <p><small>Original: {revision.original_text}</small></p>}
          <blockquote>{revision.reviewed_text}</blockquote>
          <small>{revision.verification_level} · hash {revision.input_sha256}</small>
          {puedeRevisar && <div className="recorrido-tarea-acciones">
            <button
              type="button" className="boton boton-secundario"
              disabled={consultandoRevisionId !== null}
              onClick={() => void consultarCrossref(revision)}
            >{consultandoRevisionId === revision.review_id ? <IndicadorCarga>Consultando Crossref / DataCite…</IndicadorCarga> : "Consultar Crossref / DataCite para esta referencia"}</button>
            <button
              type="button" className="boton boton-secundario"
              disabled={cargandoIaClave !== null || cargandoIaLote}
              onClick={() => void asistirConIaPuntual(claveIaRev, revision.reviewed_text, revision.physical_page, revision.reference_id)}
            >{cargandoIaClave === claveIaRev ? "Analizando con IA…" : "Asistir con IA (separar / estructurar)"}</button>
            <button
              type="button" className="boton boton-secundario"
              onClick={() => {
                const sugerencia = extraerSugerenciaDesdeTexto(revision.reviewed_text)
                establecerFichaConfirmada((actual) => ({
                  ...actual,
                  title: sugerencia.title || actual.title,
                  publication_year: sugerencia.publicationYear || actual.publication_year,
                  doi: sugerencia.doi || actual.doi,
                  confirmation_origin: "PDF_EXTRACT",
                }))
                establecerAviso("Texto cargado en el formulario de Ficha Confirmada (Capa 3). Revísalo y confirma abajo.")
              }}
            >Usar texto en Ficha Confirmada (Capa 3)</button>
          </div>}
          {asistenciaIaRev && <div className="fuente-revision-nota" style={{ marginTop: "8px" }}>
            <p><strong>Propuesta IA (requiere verificación humana · {asistenciaIaRev.provider}/{asistenciaIaRev.model})</strong> · {asistenciaIaRev.verification_level}</p>
            {renderListaItemsIA(asistenciaIaRev.items, revision.reference_id ?? undefined)}
          </div>}
          {cotejos.filter((cotejo) => cotejo.review_id === revision.review_id).map((cotejo) => <div key={cotejo.lookup_id} className="fuente-revision-nota">
            <p><strong>{cotejo.provider || "CROSSREF"} · {cotejo.status}</strong> · {cotejo.query_kind === "exact_doi" ? "DOI exacto" : "texto bibliográfico"} · hash de consulta <code>{cotejo.query_sha256}</code></p>
            {cotejo.status === "PENDING" && <p role="status">Consulta puntual en curso.</p>}
            {cotejo.candidates.map((candidato) => {
              const correccion = correcciones[candidato.candidate_id] ?? {
                title: candidato.title,
                authors: candidato.authors.join("; "),
                year: candidato.year === null ? "" : String(candidato.year),
                doi: candidato.doi,
                publication_venue: candidato.publication_venue,
                url: candidato.url,
              }
              return <article key={candidato.candidate_id} className="fuente-analisis-resultado">
                <p><strong>Candidato no verificado</strong> · {candidato.verification_level}</p>
                <p>{candidato.title || "Sin título"} · {candidato.authors.join(", ") || "sin autores"} · {candidato.year ?? "sin año"}</p>
                {candidato.doi && <p>DOI: <a href={`https://doi.org/${encodeURIComponent(candidato.doi)}`} target="_blank" rel="noopener noreferrer">{candidato.doi}</a></p>}
                <p>{candidato.publication_venue || "Sin revista/contenedor"}</p>
                <ul>{candidato.differences.map((diferencia) => <li key={`${candidato.candidate_id}-${diferencia.field}`}>
                  {diferencia.field}: {diferencia.status.replace(/_/g, " ")} · extracción: {JSON.stringify(diferencia.extracted_value)} · {cotejo.provider || "Crossref"}: {JSON.stringify(diferencia.crossref_value)}
                </li>)}</ul>
                {puedeRevisar && <>
                  <button type="button" className="boton boton-secundario" disabled={guardandoDecisionId !== null} onClick={() => void guardarDecision(cotejo, "ACCEPT_CANDIDATE", candidato)}>Elegir este candidato</button>
                  <button
                    type="button"
                    className="boton boton-secundario"
                    onClick={() => establecerFichaConfirmada((actual) => ({
                      ...actual,
                      title: candidato.title || actual.title,
                      authors: candidato.authors.length ? candidato.authors.join("; ") : actual.authors,
                      publication_year: candidato.year !== null ? String(candidato.year) : actual.publication_year,
                      doi: candidato.doi || actual.doi,
                      publication_venue: candidato.publication_venue || actual.publication_venue,
                      landing_page_url: candidato.url || actual.landing_page_url,
                      confirmation_origin: "EXTERNAL_LOOKUP",
                      lookup_id: Number.isFinite(Number(cotejo.lookup_id)) ? Number(cotejo.lookup_id) : null,
                    }))}
                  >Cargar en Ficha Confirmada (Capa 3)</button>
                  <details>
                    <summary>Corregir metadatos manualmente</summary>
                    <label>Título<input value={correccion.title} onChange={(evento) => establecerCorrecciones((actuales) => ({ ...actuales, [candidato.candidate_id]: { ...correccion, title: evento.target.value } }))} /></label>
                    <label>Autores, separados por punto y coma<input value={correccion.authors} onChange={(evento) => establecerCorrecciones((actuales) => ({ ...actuales, [candidato.candidate_id]: { ...correccion, authors: evento.target.value } }))} /></label>
                    <label>Año<input value={correccion.year} onChange={(evento) => establecerCorrecciones((actuales) => ({ ...actuales, [candidato.candidate_id]: { ...correccion, year: evento.target.value } }))} /></label>
                    <label>DOI<input value={correccion.doi} onChange={(evento) => establecerCorrecciones((actuales) => ({ ...actuales, [candidato.candidate_id]: { ...correccion, doi: evento.target.value } }))} /></label>
                    <label>Revista o contenedor<input value={correccion.publication_venue} onChange={(evento) => establecerCorrecciones((actuales) => ({ ...actuales, [candidato.candidate_id]: { ...correccion, publication_venue: evento.target.value } }))} /></label>
                    <label>URL<input value={correccion.url} onChange={(evento) => establecerCorrecciones((actuales) => ({ ...actuales, [candidato.candidate_id]: { ...correccion, url: evento.target.value } }))} /></label>
                    <button type="button" className="boton boton-secundario" disabled={guardandoDecisionId !== null} onClick={() => void guardarDecision(cotejo, "CORRECT_METADATA", candidato)}>Guardar corrección humana</button>
                  </details>
                </>}
              </article>
            })}
            {puedeRevisar && cotejo.status !== "PENDING" && !cotejo.decisions.some((decision) => decision.decision === "REJECT_CANDIDATES") && <button
              type="button" className="boton boton-secundario" disabled={guardandoDecisionId !== null}
              onClick={() => void guardarDecision(cotejo, "REJECT_CANDIDATES")}
            >Rechazar estos candidatos</button>}
            {cotejo.decisions.map((decision) => <p key={decision.decision_id}>
              Decisión humana: {decision.decision} · {decision.verification_level} · {decision.created_at}
            </p>)}
          </div>)}
        </article>
        })}
      </div>

      <div className="lector-referencias-ficha-confirmada" style={{ marginTop: "16px", paddingTop: "12px", borderTop: "1px solid var(--borde-suave, #e7e7e7)" }}>
        <h4>
          Ficha Bibliográfica Confirmada (Capa 3 · Cierre humano){" "}
          {fuente.bibliography_confirmed && <span className="insignia-estado-recurso">Confirmada</span>}
        </h4>
        <p className="fuente-revision-nota">
          Al confirmar esta ficha actualizas los metadatos canónicos de la fuente principal en TesisMCP.
          {fuente.confirmed_bibliography?.confirmed_at && ` Última confirmación: ${fuente.confirmed_bibliography.confirmed_at}`}
        </p>
        {puedeRevisar ? (
          <div style={{ display: "grid", gap: "8px", maxWidth: "680px" }}>
            <label>Título canónico<input value={fichaConfirmada.title} onChange={(e) => establecerFichaConfirmada((a) => ({ ...a, title: e.target.value }))} /></label>
            <label>Autores (separados por punto y coma)<input value={fichaConfirmada.authors} onChange={(e) => establecerFichaConfirmada((a) => ({ ...a, authors: e.target.value }))} /></label>
            <label>Año (4 cifras)<input value={fichaConfirmada.publication_year} onChange={(e) => establecerFichaConfirmada((a) => ({ ...a, publication_year: e.target.value }))} /></label>
            <label>DOI<input value={fichaConfirmada.doi} onChange={(e) => establecerFichaConfirmada((a) => ({ ...a, doi: e.target.value }))} /></label>
            <label>Revista o evento<input value={fichaConfirmada.publication_venue} onChange={(e) => establecerFichaConfirmada((a) => ({ ...a, publication_venue: e.target.value }))} /></label>
            <label>URL de aterrizaje<input value={fichaConfirmada.landing_page_url} onChange={(e) => establecerFichaConfirmada((a) => ({ ...a, landing_page_url: e.target.value }))} /></label>
            <label>Nota de cierre humano<input value={fichaConfirmada.note} onChange={(e) => establecerFichaConfirmada((a) => ({ ...a, note: e.target.value }))} /></label>
            <button
              type="button"
              className="boton boton-principal"
              disabled={guardandoFicha || !fichaConfirmada.title.trim()}
              onClick={() => void confirmarFichaCanonica()}
            >
              {guardandoFicha ? "Confirmando ficha…" : (fuente.bibliography_confirmed ? "Actualizar Ficha Bibliográfica Confirmada" : "Confirmar Ficha Bibliográfica")}
            </button>
          </div>
        ) : (
          <p>{fuente.confirmed_bibliography ? `${fuente.confirmed_bibliography.title} (${fuente.confirmed_bibliography.publication_year ?? "s. f."})` : "Aún no confirmada por el tesista."}</p>
        )}
      </div>
    </section>
  )
}
