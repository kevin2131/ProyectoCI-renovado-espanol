import type { BloqueCapitulo, DetalleInstantaneaCapituloAPI, DocumentoFuente } from "../../api/tipos"
import type { EstiloExportacion } from "../../api/exportaciones"
import type { CapituloCargado, CitaParaGuardar } from "./tipos"

export type MetadatosFuenteResueltos = {
  source_id: string
  title: string
  authors: string[]
  publication_year: number | null
  doi: string | null
  display_label: string
}

export type ReferenciaRenderizada = {
  sid: string
  numero: number
  ieee: string
  apa: string
}

const SOLO_NUMEROS_COMA_RE = /^\d+(?:\s*,\s*\d+)+$/
const SEGMENTO_CITA_RE = /^(\d+)(?:\s*,\s*((?:pp?\.|págs?\.|sec\.|secc\.|cap\.|fig\.|tabla)\s*[^\];]+))?$/i

export function construirMapaReferenciasCongeladas(
  cargado: CapituloCargado | null | undefined,
): Map<string, Partial<MetadatosFuenteResueltos>> {
  const mapa = new Map<string, Partial<MetadatosFuenteResueltos>>()
  for (const cita of cargado?.documento.citations ?? []) {
    for (const src of cita.sources ?? []) {
      const ref = src.reference
      if (!ref || typeof ref !== "object" || mapa.has(src.source_id)) continue
      const autoresRaw = Array.isArray(ref.authors)
        ? ref.authors.map((a) => String(a ?? "").trim()).filter(Boolean)
        : []
      const anioRaw = typeof ref.publication_year === "number"
        ? ref.publication_year
        : Number.isFinite(Number(ref.publication_year)) && Number(ref.publication_year) > 0
          ? Number(ref.publication_year)
          : null
      mapa.set(src.source_id, {
        source_id: src.source_id,
        title: typeof ref.title === "string" && ref.title.trim() ? ref.title.trim() : undefined,
        authors: autoresRaw.length > 0 ? autoresRaw : undefined,
        publication_year: anioRaw,
        doi: typeof ref.doi === "string" && ref.doi.trim() ? ref.doi.trim() : null,
      })
    }
  }
  return mapa
}

export function resolverMetadatosFuente(
  sourceId: string,
  fuentes: DocumentoFuente[] | null | undefined,
  referenciasCongeladas?: Map<string, Partial<MetadatosFuenteResueltos>>,
): MetadatosFuenteResueltos {
  const fuente = (fuentes ?? []).find((item) => item.source_id === sourceId)
  const congelada = referenciasCongeladas?.get(sourceId)
  const confirmada = fuente?.confirmed_bibliography?.confirmed ? fuente.confirmed_bibliography : null

  const autoresConfirmados = (confirmada?.authors ?? []).map((a) => a.trim()).filter(Boolean)
  const autoresFuente = (fuente?.authors ?? []).map((a) => a.trim()).filter(Boolean)
  const autoresCongelados = (congelada?.authors ?? []).map((a) => a.trim()).filter(Boolean)
  const authors =
    autoresConfirmados.length > 0
      ? autoresConfirmados
      : autoresFuente.length > 0
        ? autoresFuente
        : autoresCongelados

  const title =
    confirmada?.title?.trim() ||
    fuente?.title?.trim() ||
    congelada?.title?.trim() ||
    fuente?.display_label?.trim() ||
    sourceId

  const publication_year =
    confirmada?.publication_year ??
    fuente?.publication_year ??
    congelada?.publication_year ??
    null

  const doi = confirmada?.doi?.trim() || fuente?.doi?.trim() || congelada?.doi?.trim() || null

  return {
    source_id: sourceId,
    title,
    authors,
    publication_year,
    doi,
    display_label: fuente?.display_label?.trim() || title,
  }
}

const PARTICULAS_APELLIDO = new Set([
  "de", "del", "la", "las", "los", "da", "do", "dos", "das", "van", "von",
])
const CONECTORES_ORG = new Set(["of", "for", "and", "the", "in", "on", "to", "para", "por", "el", "en"])

function esInicial(token: string): boolean {
  return token.endsWith(".") || token.length === 1
}

function empiezaMayuscula(token: string): boolean {
  return /^\p{Lu}/u.test(token)
}

export function apellidoAutor(autor: string): string {
  const limpio = autor.trim()
  if (!limpio) return ""
  if (limpio.includes(",")) {
    return limpio.split(",")[0].trim()
  }
  const partes = limpio.split(/\s+/)
  if (partes.length <= 1) return limpio
  if (
    partes.length === 4 &&
    partes.every((p) => !esInicial(p)) &&
    partes.every((p) => {
      const low = p.toLowerCase()
      return !PARTICULAS_APELLIDO.has(low) && !CONECTORES_ORG.has(low) && low !== "y"
    }) &&
    partes.every(empiezaMayuscula)
  ) {
    return `${partes[2]} ${partes[3]}`
  }
  let idx = partes.length - 1
  if (idx >= 2 && partes[idx - 1].toLowerCase() === "y") {
    idx -= 2
  }
  while (idx > 1 && PARTICULAS_APELLIDO.has(partes[idx - 1].toLowerCase())) {
    idx -= 1
  }
  return partes.slice(idx).join(" ") || limpio
}

export function formatearAutoresApaInline(authors: string[], fallbackTitle: string): string {
  const apellidos = authors.map(apellidoAutor).filter(Boolean)
  if (apellidos.length === 0) return fallbackTitle
  if (apellidos.length === 1) return apellidos[0]
  if (apellidos.length === 2) return `${apellidos[0]} & ${apellidos[1]}`
  return `${apellidos[0]} et al.`
}

export function fuentesCatalogoOrdenadas(fuentes: DocumentoFuente[] | null | undefined): DocumentoFuente[] {
  return (fuentes ?? [])
    .filter((f) => f.verification_status === "TEXT_CHECKED")
    .slice(0, 12)
}

export function parsearGrupoCorchetesLista(
  contenido: string,
  numFuentes: number,
): Array<{ index: number; locator: string }> | null {
  const texto = contenido.replace(/\s+/g, " ").trim()
  if (!texto || numFuentes <= 0) return null

  if (SOLO_NUMEROS_COMA_RE.test(texto)) {
    const pares: Array<{ index: number; locator: string }> = []
    for (const token of texto.split(",")) {
      const idx = Number(token.trim())
      if (!Number.isInteger(idx) || idx < 1 || idx > numFuentes) return null
      pares.push({ index: idx, locator: "" })
    }
    return pares
  }

  const pares: Array<{ index: number; locator: string }> = []
  for (const segmento of texto.split(";").map((s) => s.trim()).filter(Boolean)) {
    const coinc = SEGMENTO_CITA_RE.exec(segmento)
    if (!coinc) return null
    const idx = Number(coinc[1])
    if (!Number.isInteger(idx) || idx < 1 || idx > numFuentes) return null
    const locRaw = (coinc[2] ?? "").replace(/\s+/g, " ").replace(/^[ ,;]+|[ ,;]+$/g, "").slice(0, 200)
    pares.push({ index: idx, locator: locRaw })
  }
  return pares.length > 0 ? pares : null
}

export function formatearHtmlItemListaConCitas(args: {
  texto: string
  fuentesCatalogo: DocumentoFuente[]
  fuentes: DocumentoFuente[] | null | undefined
  referenciasCongeladas?: Map<string, Partial<MetadatosFuenteResueltos>>
  estilo: EstiloExportacion
  mapaFuentesIeee: Map<string, number>
  escaparHtml: (t: string) => string
  textoInlineAHtml: (t: string) => string
}): string {
  // Los números escritos en listas no identifican una fuente sin una asociación explícita.
  return args.textoInlineAHtml(args.texto)
}

export function construirReferenciasOrdenadas(args: {
  bloques: BloqueCapitulo[]
  citasPorBloque: Map<string, CitaParaGuardar[]>
  fuentes: DocumentoFuente[] | null | undefined
  referenciasCongeladas?: Map<string, Partial<MetadatosFuenteResueltos>>
  estilo: EstiloExportacion
}): ReferenciaRenderizada[] {
  const { bloques, citasPorBloque, fuentes, referenciasCongeladas, estilo } = args
  const ordenIds: string[] = []
  const vistos = new Set<string>()
  const registrar = (sid: string) => {
    if (!sid || vistos.has(sid)) return
    vistos.add(sid)
    ordenIds.push(sid)
  }

  for (const b of bloques) {
    if (b.type === "paragraph") {
      const citasOrdenadas = [...(citasPorBloque.get(b.id) ?? [])].sort((a, c) => a.position - c.position)
      for (const c of citasOrdenadas) {
        for (const s of c.sources) {
          registrar(s.source_id)
        }
      }
    }
  }

  const entradas = ordenIds.map((sid, idx) => {
    const meta = resolverMetadatosFuente(sid, fuentes, referenciasCongeladas)
    const autoresTexto = meta.authors.length > 0 ? meta.authors.join(", ") : null
    const anio = meta.publication_year ?? "s. f."
    const doi = meta.doi ? ` doi: ${meta.doi}.` : ""
    const ieee = `[${idx + 1}] ${autoresTexto ? `${autoresTexto}, ` : ""}"${meta.title}," ${anio}.${doi}`
    const apa = autoresTexto
      ? `${autoresTexto} (${anio}). ${meta.title}.${doi}`
      : `${meta.title} (${anio}).${doi}`
    const claveOrdenApa = `${autoresTexto ?? meta.title} ${anio} ${meta.title}`.toLocaleLowerCase()
    return { sid, numero: idx + 1, ieee, apa, claveOrdenApa }
  })

  if (estilo === "APA_7") {
    entradas.sort((a, b) => a.claveOrdenApa.localeCompare(b.claveOrdenApa))
  }

  return entradas.map(({ sid, numero, ieee, apa }) => ({ sid, numero, ieee, apa }))
}

export function construirReferenciasDesdeInstantanea(
  detalleInstantanea: DetalleInstantaneaCapituloAPI | null | undefined,
  fuentes: DocumentoFuente[] | null | undefined,
  estilo: EstiloExportacion = "APA_7",
): ReferenciaRenderizada[] {
  const citas = Array.isArray(detalleInstantanea?.citations) ? detalleInstantanea.citations : []
  if (citas.length === 0) return []

  const congeladas = new Map<string, Partial<MetadatosFuenteResueltos>>()
  const ordenIds: string[] = []
  const vistos = new Set<string>()

  const registrarFuente = (sidRaw: unknown, refRaw: unknown) => {
    const sid = typeof sidRaw === "string" ? sidRaw.trim() : ""
    if (!sid) return
    if (refRaw && typeof refRaw === "object" && !congeladas.has(sid)) {
      const ref = refRaw as Record<string, unknown>
      const autoresRaw = Array.isArray(ref.authors)
        ? ref.authors.map((a) => String(a ?? "").trim()).filter(Boolean)
        : []
      const anioRaw = typeof ref.publication_year === "number"
        ? ref.publication_year
        : Number.isFinite(Number(ref.publication_year)) && Number(ref.publication_year) > 0
          ? Number(ref.publication_year)
          : null
      congeladas.set(sid, {
        source_id: sid,
        title: typeof ref.title === "string" && ref.title.trim() ? ref.title.trim() : undefined,
        authors: autoresRaw.length > 0 ? autoresRaw : undefined,
        publication_year: anioRaw,
        doi: typeof ref.doi === "string" && ref.doi.trim() ? ref.doi.trim() : null,
      })
    }
    if (!vistos.has(sid)) {
      vistos.add(sid)
      ordenIds.push(sid)
    }
  }

  for (const cita of citas) {
    const srcs = Array.isArray((cita as Record<string, unknown>).sources)
      ? ((cita as Record<string, unknown>).sources as Array<Record<string, unknown>>)
      : null
    if (srcs) {
      for (const src of srcs) {
        registrarFuente(src.source_id, src.reference)
      }
    } else {
      registrarFuente((cita as Record<string, unknown>).source_id, (cita as Record<string, unknown>).reference)
    }
  }

  const entradas = ordenIds.map((sid, idx) => {
    const meta = resolverMetadatosFuente(sid, fuentes, congeladas)
    const autoresTexto = meta.authors.length > 0 ? meta.authors.join(", ") : null
    const anio = meta.publication_year ?? "s. f."
    const doi = meta.doi ? ` doi: ${meta.doi}.` : ""
    const ieee = `[${idx + 1}] ${autoresTexto ? `${autoresTexto}, ` : ""}"${meta.title}," ${anio}.${doi}`
    const apa = autoresTexto
      ? `${autoresTexto} (${anio}). ${meta.title}.${doi}`
      : `${meta.title} (${anio}).${doi}`
    const claveOrdenApa = `${autoresTexto ?? meta.title} ${anio} ${meta.title}`.toLocaleLowerCase()
    return { sid, numero: idx + 1, ieee, apa, claveOrdenApa }
  })

  if (estilo === "APA_7") {
    entradas.sort((a, b) => a.claveOrdenApa.localeCompare(b.claveOrdenApa))
  }

  return entradas.map(({ sid, numero, ieee, apa }) => ({ sid, numero, ieee, apa }))
}
