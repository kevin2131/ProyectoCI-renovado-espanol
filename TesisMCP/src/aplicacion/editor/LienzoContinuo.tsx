import { useEffect, useRef, useState, type RefObject } from "react"
import { createPortal } from "react-dom"
import type {
  BloqueCapitulo,
  ArbolContenidoCapitulo,
  DocumentoFuente,
  RangoEstiloTexto,
} from "../../api/tipos"
import type { EstiloExportacion } from "../../api/exportaciones"
import type { CitaParaGuardar } from "./tipos"
import { VisorDiagramaMermaid, esCodigoMermaid } from "./VisorDiagramaMermaid"
import { bloqueEsIgual, bloquesSonIguales } from "./useEstadoEditor"
import type { ControlFormatoTexto, PropiedadFormatoTexto } from "./formatoTexto"
import {
  formatearAutoresApaInline,
  formatearHtmlItemListaConCitas,
  fuentesCatalogoOrdenadas,
  resolverMetadatosFuente,
  type MetadatosFuenteResueltos,
} from "./fuentesCita"

function escaparHtml(texto: string): string {
  return texto
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
}

function textoInlineAHtml(texto: string): string {
  return escaparHtml(texto)
    .replace(/\*\*\*([^*]+)\*\*\*/g, "<strong><em>$1</em></strong>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/__([^_]+)__/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/==([^=\n]+)==/g, "<mark>$1</mark>")
}

function desplazamientoUtf16(texto: string, indiceCodigoPunto: number): number {
  let unidades = 0
  let indice = 0
  for (const caracter of texto) {
    if (indice >= indiceCodigoPunto) break
    unidades += caracter.length
    indice += 1
  }
  return unidades
}

function dentroDeCita(nodo: Node): boolean {
  let actual: HTMLElement | null =
    nodo instanceof HTMLElement ? nodo : nodo.parentElement
  while (actual) {
    if (actual.hasAttribute("data-cita-group")) return true
    actual = actual.parentElement
  }
  return false
}

function aplicarRangosEstilo(nodo: HTMLElement, rangos: RangoEstiloTexto[]) {
  const recolector = document.createTreeWalker(nodo, NodeFilter.SHOW_TEXT)
  const posiciones: Array<{ nodo: Text; inicio: number; fin: number }> = []
  let posicion = 0
  let actual: Node | null
  while ((actual = recolector.nextNode())) {
    if (!(actual instanceof Text) || dentroDeCita(actual)) continue
    const texto = actual.data.replace(/\u200B/g, "")
    if (!texto) continue
    const longitud = Array.from(texto).length
    posiciones.push({ nodo: actual, inicio: posicion, fin: posicion + longitud })
    posicion += longitud
  }
  for (const rango of [...rangos].sort((a, b) => b.start - a.start)) {
    for (const texto of [...posiciones].reverse()) {
      const inicio = Math.max(rango.start, texto.inicio)
      const fin = Math.min(rango.end, texto.fin)
      if (inicio >= fin || !texto.nodo.parentNode) continue
      const contenidoTexto = texto.nodo.data.replace(/\u200B/g, "")
      const offsetInicio = desplazamientoUtf16(contenidoTexto, inicio - texto.inicio)
      const offsetFin = desplazamientoUtf16(contenidoTexto, fin - texto.inicio)
      const seleccionado = offsetInicio > 0
        ? texto.nodo.splitText(offsetInicio)
        : texto.nodo
      if (offsetFin - offsetInicio < seleccionado.length) {
        seleccionado.splitText(offsetFin - offsetInicio)
      }
      const envoltura = document.createElement("span")
      if (rango.font_family) envoltura.style.fontFamily = rango.font_family
      if (rango.font_size_pt) envoltura.style.fontSize = `${rango.font_size_pt}pt`
      seleccionado.parentNode?.replaceChild(envoltura, seleccionado)
      envoltura.appendChild(seleccionado)
    }
  }
}

function htmlConEstilos(html: string, estilos: RangoEstiloTexto[] = []): string {
  const envoltura = document.createElement("div")
  envoltura.innerHTML = html
  aplicarRangosEstilo(
    envoltura,
    estilos.filter((estilo) => estilo.item_index === undefined),
  )
  return envoltura.innerHTML
}

function extraerEstilosTexto(nodo: HTMLElement, itemIndex?: number): RangoEstiloTexto[] {
  const estilos: RangoEstiloTexto[] = []
  let posicion = 0
  function recorrer(actual: Node, heredado: { font_family?: string; font_size_pt?: number }) {
    if (actual instanceof HTMLElement && actual.hasAttribute("data-cita-group")) return
    if (actual.nodeType === Node.TEXT_NODE) {
      const texto = (actual.textContent ?? "").replace(/\u200B/g, "").replace(/\u00a0/g, " ")
      const inicio = posicion
      posicion += Array.from(texto).length
      if (!texto || (!heredado.font_family && !heredado.font_size_pt)) return
      const anterior = estilos[estilos.length - 1]
      if (
        anterior &&
        anterior.end === inicio &&
        anterior.font_family === heredado.font_family &&
        anterior.font_size_pt === heredado.font_size_pt
      ) {
        anterior.end = posicion
        return
      }
      estilos.push({
        start: inicio,
        end: posicion,
        ...(heredado.font_family ? { font_family: heredado.font_family } : {}),
        ...(heredado.font_size_pt ? { font_size_pt: heredado.font_size_pt } : {}),
        ...(itemIndex === undefined ? {} : { item_index: itemIndex }),
      })
      return
    }
    const siguiente = { ...heredado }
    if (actual instanceof HTMLElement) {
      if (actual.style.fontFamily) siguiente.font_family = actual.style.fontFamily.replace(/^["']|["']$/g, "")
      const tamano = Number.parseFloat(actual.style.fontSize)
      if (Number.isFinite(tamano)) siguiente.font_size_pt = tamano
    }
    for (const hijo of Array.from(actual.childNodes)) recorrer(hijo, siguiente)
  }
  recorrer(nodo, {})
  return estilos
}

function formatearEtiquetaCita(
  cita: CitaParaGuardar,
  fuentes: DocumentoFuente[] | null | undefined,
  estilo: EstiloExportacion,
  mapaFuentesIeee: Map<string, number>,
  referenciasCongeladas?: Map<string, Partial<MetadatosFuenteResueltos>>,
): {
  texto: string
  tooltip: string
} {
  const locators = cita.sources
    .map((s) => (s.locator || "").trim())
    .filter(Boolean)
  const tooltip =
    locators.length > 0
      ? `${locators.join("; ")} · Clic para inspeccionar o editar`
      : "Clic para inspeccionar o editar cita"
  if (estilo === "IEEE") {
    const nums = cita.sources.map((s) => {
      let num = mapaFuentesIeee.get(s.source_id)
      if (!num) {
        num = mapaFuentesIeee.size + 1
        mapaFuentesIeee.set(s.source_id, num)
      }
      return `[${num}]`
    })
    return { texto: nums.join(", "), tooltip }
  }
  const etiquetas = cita.sources.map((s) => {
    const meta = resolverMetadatosFuente(
      s.source_id,
      fuentes,
      referenciasCongeladas,
    )
    const autores = formatearAutoresApaInline(meta.authors, meta.title)
    const anio = meta.publication_year ?? "s. f."
    const loc = (s.locator || "").trim()
    return loc ? `${autores}, ${anio}, ${loc}` : `${autores}, ${anio}`
  })
  return { texto: `(${etiquetas.join("; ")})`, tooltip }
}

function bloqueAHtml(
  bloque: BloqueCapitulo,
  citas: CitaParaGuardar[],
  fuentes: DocumentoFuente[] | null | undefined,
  fuentesCatalogo: DocumentoFuente[],
  estilo: EstiloExportacion,
  mapaFuentesIeee: Map<string, number>,
  referenciasCongeladas?: Map<string, Partial<MetadatosFuenteResueltos>>,
): string {
  const idAttr = `data-block-id="${escaparHtml(bloque.id)}"`
  if (bloque.type === "data_table" || bloque.type === "figure") {
    const label = bloque.type === "data_table" ? "Tabla" : "Figura"
    return `<div ${idAttr} contenteditable="false" class="hoja-artefacto"><b>${label}: ${escaparHtml(bloque.caption)}</b></div>`
  }
  if (bloque.type === "code_block" && esCodigoMermaid(bloque.text)) {
    return `<div ${idAttr} data-mermaid-block="true" contenteditable="false" class="hoja-mermaid-ancla"></div>`
  }
  if (bloque.type === "heading") {
    const tag = `h${Math.min(3, Math.max(1, bloque.level))}`
    return htmlConEstilos(
      `<${tag} ${idAttr}>${textoInlineAHtml(bloque.text || "")}</${tag}>`,
      bloque.text_styles,
    )
  }
  if (bloque.type === "bullet_list" || bloque.type === "ordered_list") {
    const tag = bloque.type === "ordered_list" ? "ol" : "ul"
    const items = bloque.items
      .map((it) => {
        const itemHtml = formatearHtmlItemListaConCitas({
          texto: it,
          fuentesCatalogo,
          fuentes,
          referenciasCongeladas,
          estilo,
          mapaFuentesIeee,
          escaparHtml,
          textoInlineAHtml,
        })
        return `<li>${itemHtml}</li>`
      })
      .join("")
    const lista = document.createElement("div")
    lista.innerHTML = `<${tag} ${idAttr}>${items || "<li></li>"}</${tag}>`
    Array.from(lista.querySelectorAll("li")).forEach((item, indice) => {
      aplicarRangosEstilo(
        item,
        (bloque.text_styles ?? [])
          .filter((estilo) => estilo.item_index === indice)
          .map(({ item_index: _itemIndex, ...estilo }) => estilo),
      )
    })
    return lista.innerHTML
  }
  const tag =
    bloque.type === "blockquote"
      ? "blockquote"
      : bloque.type === "code_block"
        ? "pre"
        : "p"
  const textoBase = "text" in bloque ? bloque.text : ""
  if (citas.length === 0) {
    return htmlConEstilos(
      `<${tag} ${idAttr}>${textoInlineAHtml(textoBase) || "<br>"}</${tag}>`,
      "text_styles" in bloque ? bloque.text_styles : undefined,
    )
  }
  const ordenadas = [...citas].sort((a, b) => a.position - b.position)
  let html = ""
  let cursor = 0
  for (const c of ordenadas) {
    let pos = Math.max(cursor, Math.min(c.position, textoBase.length))
    // Evitar partir una palabra a la mitad si el offset cae en medio de caracteres alfanuméricos
    while (
      pos < textoBase.length &&
      /[A-Za-zÁÉÍÓÚáéíóúÑñ0-9]/.test(textoBase[pos]) &&
      pos > 0 &&
      /[A-Za-zÁÉÍÓÚáéíóúÑñ0-9]/.test(textoBase[pos - 1])
    ) {
      pos += 1
    }
    if (pos > cursor) html += textoInlineAHtml(textoBase.slice(cursor, pos))
    const clase = estilo === "IEEE" ? "cita-inline-ieee" : "cita-inline-apa"
    const { texto: etq, tooltip } = formatearEtiquetaCita(
      c,
      fuentes,
      estilo,
      mapaFuentesIeee,
      referenciasCongeladas,
    )
    html += `<span contenteditable="false" data-cita-group="${escaparHtml(c.group_id)}" title="${escaparHtml(tooltip)}" class="${clase}"> ${escaparHtml(etq)}</span>`
    cursor = pos
  }
  if (cursor < textoBase.length)
    html += textoInlineAHtml(textoBase.slice(cursor))
  return htmlConEstilos(
    `<${tag} ${idAttr}>${html || "<br>"}</${tag}>`,
    "text_styles" in bloque ? bloque.text_styles : undefined,
  )
}

/** Convierte un nodo DOM a Markdown simple (**negrita**, *cursiva*, `código`), omitiendo chips de cita. */
function nodoAMarkdown(nodo: Node): string {
  if (nodo.nodeType === Node.TEXT_NODE) {
    return (nodo.textContent ?? "").replace(/\u200B/g, "").replace(/\u00a0/g, " ")
  }
  if (!(nodo instanceof HTMLElement)) return ""
  if (nodo.hasAttribute("data-lista-cita-raw"))
    return nodo.getAttribute("data-lista-cita-raw") ?? ""
  if (nodo.hasAttribute("data-cita-group")) return ""
  if (nodo.tagName === "BR") return ""
  const interno = Array.from(nodo.childNodes).map(nodoAMarkdown).join("")
  if (!interno) return ""
  const tag = nodo.tagName.toLowerCase()
  if (tag === "strong" || tag === "b") return `**${interno}**`
  if (tag === "em" || tag === "i") return `*${interno}*`
  if (tag === "code") return `\`${interno}\``
  if (tag === "mark") return `==${interno}==`
  return interno
}

function domABloques(
  contenedor: HTMLElement,
  bloquesPrevios: BloqueCapitulo[],
): BloqueCapitulo[] {
  const resultado: BloqueCapitulo[] = []
  const usados = new Set<string>()
  const obtenerId = (el: HTMLElement): string => {
    const raw = el.getAttribute("data-block-id")
    if (raw && !usados.has(raw)) {
      usados.add(raw)
      return raw
    }
    const nuevo = crypto.randomUUID()
    usados.add(nuevo)
    el.setAttribute("data-block-id", nuevo)
    return nuevo
  }

  for (const child of Array.from(contenedor.children)) {
    if (!(child instanceof HTMLElement)) continue
    const tag = child.tagName.toLowerCase()
    const id = obtenerId(child)
    const previo = bloquesPrevios.find((b) => b.id === id)
    if (previo && (previo.type === "data_table" || previo.type === "figure")) {
      resultado.push(previo)
      continue
    }
    if (
      previo &&
      previo.type === "code_block" &&
      child.hasAttribute("data-mermaid-block")
    ) {
      resultado.push(previo)
      continue
    }
    let nuevo: BloqueCapitulo
    if (
      tag === "h1" ||
      tag === "h2" ||
      tag === "h3" ||
      tag === "h4" ||
      tag === "h5" ||
      tag === "h6"
    ) {
      const text_styles = extraerEstilosTexto(child)
      nuevo = {
        id,
        type: "heading",
        level: Number(tag.slice(1)),
        text: nodoAMarkdown(child).trimEnd(),
        ...(text_styles.length > 0 ? { text_styles } : {}),
      }
    } else if (tag === "ul" || tag === "ol") {
      const elementos = Array.from(child.querySelectorAll("li"))
      const items = elementos.map((li) => nodoAMarkdown(li).trim())
      const text_styles = elementos.flatMap((li, item_index) =>
        extraerEstilosTexto(li, item_index),
      )
      nuevo = {
        id,
        type: tag === "ol" ? "ordered_list" : "bullet_list",
        items: items.length > 0 ? items : [""],
        ...(text_styles.length > 0 ? { text_styles } : {}),
      }
    } else if (tag === "blockquote") {
      const text_styles = extraerEstilosTexto(child)
      nuevo = {
        id,
        type: "blockquote",
        text: nodoAMarkdown(child).trimEnd(),
        ...(text_styles.length > 0 ? { text_styles } : {}),
      }
    } else if (tag === "pre") {
      const text_styles = extraerEstilosTexto(child)
      nuevo = {
        id,
        type: "code_block",
        text: nodoAMarkdown(child).trimEnd(),
        ...(text_styles.length > 0 ? { text_styles } : {}),
      }
    } else {
      const textoPlano = nodoAMarkdown(child).trimEnd()
      const text_styles = extraerEstilosTexto(child)
      const coincEncabezado = textoPlano.match(/^(#{1,6})\s+(.+)$/)
      const coincNumMulti =
        textoPlano.length <= 120 && !/[.;?!]$/.test(textoPlano)
          ? textoPlano.match(/^(\d+(?:\.\d+)+)\.?\s+[A-ZÁÉÍÓÚÑ0-9].+$/)
          : null
      const coincNumSimple =
        textoPlano.length <= 120 && !/[.;?!]$/.test(textoPlano)
          ? textoPlano.match(
              /^(\d+)\.\s+(Contexto|Diagn[oó]stico|Propuesta|Prop[oó]sito|Planteamiento|Formulaci[oó]n|Justificaci[oó]n|Objetivos|Hip[oó]tesis|Antecedentes|Bases|Marco|Dise[nñ]o|Metodolog[ií]a|T[eé]cnicas|Validez|[EÉ]tica|Alcance|Cap[ií]tulo)\b/i,
            )
          : null
      if (coincEncabezado && coincEncabezado[2].trim()) {
        nuevo = {
          id,
          type: "heading",
          level: Math.min(3, coincEncabezado[1].length),
          text: coincEncabezado[2].trim(),
          ...(text_styles.length > 0 ? { text_styles } : {}),
        }
      } else if (coincNumMulti) {
        const profundidad = (coincNumMulti[1].match(/\./g) || []).length
        nuevo = {
          id,
          type: "heading",
          level: profundidad === 1 ? 2 : 3,
          text: textoPlano.trim(),
          ...(text_styles.length > 0 ? { text_styles } : {}),
        }
      } else if (coincNumSimple) {
        nuevo = {
          id,
          type: "heading",
          level: 2,
          text: textoPlano.trim(),
          ...(text_styles.length > 0 ? { text_styles } : {}),
        }
      } else {
        nuevo = {
          id,
          type: "paragraph",
          text: textoPlano,
          ...(text_styles.length > 0 ? { text_styles } : {}),
        }
      }
    }
    resultado.push(previo && bloqueEsIgual(previo, nuevo) ? previo : nuevo)
  }
  return resultado.length > 0
    ? resultado
    : [{ id: crypto.randomUUID(), type: "paragraph", text: "" }]
}

/** Calcula el desplazamiento UTF-16 dentro de un bloque ignorando los chips [data-cita-group]. */
function obtenerCursorEnBloque(bloqueEl: HTMLElement, range: Range): number {
  let offset = 0
  let encontrado = false
  function recorrer(nodo: Node) {
    if (encontrado) return
    if (nodo instanceof HTMLElement && nodo.hasAttribute("data-cita-group"))
      return
    if (nodo === range.startContainer) {
      if (nodo.nodeType === Node.TEXT_NODE) {
      offset += (nodo.textContent ?? "").slice(0, range.startOffset).replace(/\u200B/g, "").length
      } else {
        const hijos = Array.from(nodo.childNodes)
        for (let i = 0; i < Math.min(range.startOffset, hijos.length); i += 1) {
          recorrer(hijos[i])
          if (encontrado) return
        }
      }
      encontrado = true
      return
    }
    if (nodo.nodeType === Node.TEXT_NODE) {
      offset += (nodo.textContent ?? "").replace(/\u200B/g, "").length
      return
    }
    for (const hijo of Array.from(nodo.childNodes)) {
      recorrer(hijo)
      if (encontrado) return
    }
  }
  recorrer(bloqueEl)
  return offset
}

const ALTO_CONTENIDO_UTIL_APA_PX = 700
const ALTO_CONTENIDO_UTIL_IEEE_PX = 700
const ALTO_PIE_HOJA_PX = 48
const ALTO_BRECHA_MESA_PX = 36
const ALTO_CABECERA_HOJA_PX = 76
const ALTO_BANDA_SALTO_PX =
  ALTO_PIE_HOJA_PX + ALTO_BRECHA_MESA_PX + ALTO_CABECERA_HOJA_PX

/**
 * Lienzo continuo tipo Google Docs / Word (`contentEditable` único sobre el documento)
 * con saltos visuales que separan cada hoja física:
 * - Persiste **negrita**, *cursiva* y `código` en Markdown dentro de `blocks[]`
 * - Calcula offsets UTF-16 reales para `+ Cita [N]` y atajo `@`
 * - Barra flotante de selección (`B`, `I`, `Citar`) y retiro directo al hacer clic en una cita
 */
export function LienzoContinuo({
  claveDocumento,
  borrador,
  citasPorBloque,
  fuentes,
  referenciasCongeladas,
  estiloExportacion,
  editable,
  versionDom = 0,
  refFormatoTexto,
  margenPx = 64,
  encabezadoPagina = "",
  etiquetaSubtituloIeee = "",
  alCambiarPaginasReales,
  alCambiarBloques,
  alCambiarBloqueCursor,
  alCambiarCursor,
  onInsertarCita,
  onInsertarCitaDirecta,
  onActualizarLocalizadorCita,
  onRetirarCita,
  bloqueMejorandoId = null,
  onMejorarParrafoIA,
}: {
  claveDocumento: string
  borrador: ArbolContenidoCapitulo
  citasPorBloque: Map<string, CitaParaGuardar[]>
  fuentes: DocumentoFuente[] | null | undefined
  referenciasCongeladas?: Map<string, Partial<MetadatosFuenteResueltos>>
  estiloExportacion: EstiloExportacion
  editable: boolean
  versionDom?: number
  refFormatoTexto?: RefObject<ControlFormatoTexto | null>
  margenPx?: number
  encabezadoPagina?: string
  etiquetaSubtituloIeee?: string
  alCambiarPaginasReales?: (paginas: number) => void
  alCambiarBloques: (bloques: BloqueCapitulo[]) => void
  alCambiarBloqueCursor?: (idBloque: string) => void
  alCambiarCursor?: (idBloque: string, offsetUtf16: number) => void
  onInsertarCita?: (idBloque: string, indiceUtf16: number | null) => void
  onInsertarCitaDirecta?: (
    idBloque: string,
    indiceUtf16: number | null,
    idFuente: string,
  ) => void
  onActualizarLocalizadorCita?: (
    idGrupo: string,
    idFuente: string,
    locator: string,
  ) => void
  onRetirarCita?: (idGrupo: string) => void
  bloqueMejorandoId?: string | null
  onMejorarParrafoIA?: (
    idBloque: string,
    texto: string,
    modo: "expand" | "polish",
  ) => void
}) {
  const refLienzo = useRef<HTMLDivElement | null>(null)
  const refUltimaSeleccion = useRef<Range | null>(null)
  const bloquesRef = useRef<BloqueCapitulo[]>(borrador.blocks)
  bloquesRef.current = borrador.blocks
  const refUltimoHtml = useRef<string>("")
  const refHuboEdicion = useRef(false)
  const refAlCambiarPaginas = useRef(alCambiarPaginasReales)
  refAlCambiarPaginas.current = alCambiarPaginasReales
  const refDepsExternas = useRef<{
    claveDocumento: string
    estiloExportacion: EstiloExportacion
    citasPorBloque: Map<string, CitaParaGuardar[]>
    fuentes: DocumentoFuente[] | null | undefined
    referenciasCongeladas?: Map<string, Partial<MetadatosFuenteResueltos>>
    versionDom: number
  } | null>(null)

  const [anclasMermaid, establecerAnclasMermaid] = useState<Array<{
    id: string
    el: HTMLElement
    seq: number
  }>>([])
  const [cortesPagina, establecerCortesPagina] = useState<number[]>([])
  const [totalPaginasDom, establecerTotalPaginasDom] = useState<number>(1)

  const [popoverCita, establecerPopoverCita] = useState<{
    top: number
    left: number
    groupId: string
    entries: Array<{
      sourceId: string
      title: string
      authors: string[]
      year: number | null
      locator: string
    }>
  } | null>(null)

  const [locatorsEditados, establecerLocatorsEditados] =
    useState<Record<string, string>>({})

  const [barraFlotante, establecerBarraFlotante] = useState<{
    top: number
    left: number
    idBloque: string
    offset: number
  } | null>(null)

  const [barraParrafo, establecerBarraParrafo] = useState<{
    top: number
    left: number
    idBloque: string
    offset: number
    texto: string
  } | null>(null)

  const [menuArroba, establecerMenuArroba] = useState<{
    top: number
    left: number
    idBloque: string
    offset: number
    filtro: string
  } | null>(null)

  useEffect(() => {
    const el = refLienzo.current
    if (!el) return
    const prev = refDepsExternas.current
    const cambioExterno =
      !prev ||
      prev.claveDocumento !== claveDocumento ||
      prev.estiloExportacion !== estiloExportacion ||
      prev.citasPorBloque !== citasPorBloque ||
      prev.fuentes !== fuentes ||
      prev.referenciasCongeladas !== referenciasCongeladas ||
      prev.versionDom !== versionDom

    refDepsExternas.current = {
      claveDocumento,
      estiloExportacion,
      citasPorBloque,
      fuentes,
      referenciasCongeladas,
      versionDom,
    }

    const mapaFuentesIeee = new Map<string, number>()
    const fuentesCatalogo = fuentesCatalogoOrdenadas(fuentes)
    const html = borrador.blocks
      .map((b) =>
        bloqueAHtml(
          b,
          citasPorBloque.get(b.id) ?? [],
          fuentes,
          fuentesCatalogo,
          estiloExportacion,
          mapaFuentesIeee,
          referenciasCongeladas,
        ),
      )
      .join("")

    const tieneFoco =
      document.activeElement === el || el.contains(document.activeElement)
    const htmlCambio = refUltimoHtml.current !== html
    if (cambioExterno || !prev || prev.versionDom !== versionDom) {
      refHuboEdicion.current = false
    }
    if (
      htmlCambio &&
      (cambioExterno || !tieneFoco || prev?.versionDom !== versionDom)
    ) {
      el.innerHTML =
        html || `<p data-block-id="${crypto.randomUUID()}"><br></p>`
      refUltimoHtml.current = html
    } else if (htmlCambio && tieneFoco) {
      refUltimoHtml.current = html
    }

    const nodos = Array.from(
      el.querySelectorAll<HTMLElement>("[data-mermaid-block='true']"),
    ).map((nodo, seq) => ({
      id: nodo.getAttribute("data-block-id") || "",
      el: nodo,
      seq,
    }))
    establecerAnclasMermaid((actual) => {
      if (
        actual.length === nodos.length &&
        actual.every(
          (item, i) => item.id === nodos[i].id && item.el === nodos[i].el,
        )
      ) {
        return actual
      }
      return nodos
    })
    recalcularPaginacionDom()
  }, [
    claveDocumento,
    estiloExportacion,
    borrador.blocks,
    citasPorBloque,
    fuentes,
    referenciasCongeladas,
    versionDom,
    margenPx,
  ])

  function recalcularPaginacionDom() {
    const el = refLienzo.current
    if (!el) return
    const altoUtil =
      estiloExportacion === "IEEE"
        ? ALTO_CONTENIDO_UTIL_IEEE_PX
        : ALTO_CONTENIDO_UTIL_APA_PX
    const pasoPagina = altoUtil + ALTO_BANDA_SALTO_PX
    el.style.minHeight = ""
    const hijos = Array.from(el.children).filter(
      (c): c is HTMLElement => c instanceof HTMLElement,
    )
    for (const hijo of hijos) {
      if (hijo.style.paddingTop) hijo.style.paddingTop = ""
      if (hijo.style.marginTop) hijo.style.marginTop = ""
      if (hijo.hasAttribute("data-salto-pagina"))
        hijo.removeAttribute("data-salto-pagina")
    }

    let paginaIdx = 0
    if (estiloExportacion !== "IEEE") {
      hijos.forEach((hijo, idx) => {
        const inicioPag = paginaIdx * pasoPagina
        const finPag = inicioPag + altoUtil
        const top = hijo.offsetTop
        const alto = hijo.offsetHeight
        const esEncabezado = /^H[1-3]$/.test(hijo.tagName)
        const sig = idx < hijos.length - 1 ? hijos[idx + 1] : null
        const altoEfectivo =
          esEncabezado && sig
            ? alto + Math.min(sig.offsetHeight || 96, 120)
            : alto
        if (top > inicioPag + 24 && top + altoEfectivo > finPag) {
          paginaIdx += 1
          const nuevoInicio = paginaIdx * pasoPagina
          const empuje = Math.max(0, nuevoInicio - top)
          hijo.style.paddingTop = `${empuje}px`
          hijo.setAttribute("data-salto-pagina", String(paginaIdx + 1))
        }
        const nuevoBottom = hijo.offsetTop + hijo.offsetHeight
        while (
          nuevoBottom > paginaIdx * pasoPagina + altoUtil + 8 &&
          idx < hijos.length - 1
        ) {
          paginaIdx += 1
        }
      })
    } else {
      const altoNatural = Math.max(el.offsetHeight, el.scrollHeight)
      paginaIdx = Math.max(
        0,
        Math.ceil(Math.max(1, altoNatural - 8) / pasoPagina) - 1,
      )
    }

    const total = Math.max(1, paginaIdx + 1)
    const nuevosCortes: number[] = []
    for (let p = 0; p < total - 1; p += 1) {
      nuevosCortes.push(p * pasoPagina + altoUtil)
    }
    el.style.minHeight =
      estiloExportacion === "IEEE"
        ? `${Math.max(620, Math.min((total - 1) * pasoPagina + altoUtil, Math.max(el.offsetHeight, el.scrollHeight)))}px`
        : `${(total - 1) * pasoPagina + altoUtil}px`
    establecerCortesPagina((actual) =>
      actual.length === nuevosCortes.length &&
      actual.every((v, i) => v === nuevosCortes[i])
        ? actual
        : nuevosCortes,
    )
    establecerTotalPaginasDom((actual) => (actual === total ? actual : total))
    refAlCambiarPaginas.current?.(total)
  }

  useEffect(() => {
    const el = refLienzo.current
    if (!el || typeof ResizeObserver === "undefined") return
    let rafId = 0
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(rafId)
      rafId = requestAnimationFrame(() => recalcularPaginacionDom())
    })
    observer.observe(el)
    return () => {
      cancelAnimationFrame(rafId)
      observer.disconnect()
    }
  }, [claveDocumento, estiloExportacion, margenPx])

  useEffect(() => {
    establecerPopoverCita(null)
    establecerBarraParrafo(null)
  }, [claveDocumento])

  function sincronizarDesdeDom() {
    const el = refLienzo.current
    if (!el) return
    recalcularPaginacionDom()
    const nuevos = domABloques(el, bloquesRef.current)
    if (bloquesSonIguales(nuevos, bloquesRef.current)) return
    alCambiarBloques(nuevos)
  }

  function aplicarFormatoTexto(propiedad: PropiedadFormatoTexto, valor: string | number) {
    const lienzo = refLienzo.current
    const seleccion = window.getSelection()
    const rangoVigente =
      seleccion && seleccion.rangeCount > 0 && lienzo?.contains(seleccion.anchorNode)
        ? seleccion.getRangeAt(0)
        : refUltimaSeleccion.current
    if (
      !editable ||
      !lienzo ||
      !rangoVigente ||
      !lienzo.contains(rangoVigente.startContainer) ||
      !lienzo.contains(rangoVigente.endContainer)
    ) {
      return
    }

    const ponerEstilo = (envoltura: HTMLSpanElement) => {
      if (propiedad === "font_family" && typeof valor === "string") {
        envoltura.style.fontFamily = valor
      } else if (propiedad === "font_size_pt" && typeof valor === "number") {
        envoltura.style.fontSize = `${valor}pt`
      }
    }

    if (rangoVigente.collapsed) {
      if (dentroDeCita(rangoVigente.startContainer)) return
      const rangoInsertado = rangoVigente.cloneRange()
      const marcador = document.createElement("span")
      marcador.setAttribute("data-font-cursor", "true")
      ponerEstilo(marcador)
      const textoMarcador = document.createTextNode("\u200B")
      marcador.appendChild(textoMarcador)
      rangoInsertado.insertNode(marcador)
      const caret = document.createRange()
      caret.setStart(textoMarcador, 1)
      caret.collapse(true)
      seleccion?.removeAllRanges()
      seleccion?.addRange(caret)
      refUltimaSeleccion.current = caret.cloneRange()
      return
    }

    const nodosTexto: Text[] = []
    const recorrido = document.createTreeWalker(lienzo, NodeFilter.SHOW_TEXT)
    let nodo: Node | null
    while ((nodo = recorrido.nextNode())) {
      if (
        nodo instanceof Text &&
        !dentroDeCita(nodo) &&
        rangoVigente.intersectsNode(nodo)
      ) {
        nodosTexto.push(nodo)
      }
    }
    for (const texto of nodosTexto.reverse()) {
      const inicio = rangoVigente.startContainer === texto ? rangoVigente.startOffset : 0
      const fin = rangoVigente.endContainer === texto ? rangoVigente.endOffset : texto.length
      if (fin <= inicio || !texto.parentNode) continue
      const seleccionado = inicio > 0 ? texto.splitText(inicio) : texto
      if (fin - inicio < seleccionado.length) seleccionado.splitText(fin - inicio)
      const envoltura = document.createElement("span")
      ponerEstilo(envoltura)
      seleccionado.parentNode?.replaceChild(envoltura, seleccionado)
      envoltura.appendChild(seleccionado)
    }
    refHuboEdicion.current = true
    sincronizarDesdeDom()
    actualizarEstadoCursorYPopovers()
  }

  useEffect(() => {
    if (!refFormatoTexto) return
    refFormatoTexto.current = { aplicar: aplicarFormatoTexto }
    return () => {
      refFormatoTexto.current = null
    }
  }, [refFormatoTexto, editable])

  function alternarFormatoSeleccionado(etiqueta: "code" | "mark") {
    const seleccion = window.getSelection()
    if (!seleccion || seleccion.rangeCount === 0 || seleccion.isCollapsed)
      return

    const rango = seleccion.getRangeAt(0)
    const nodo = rango.commonAncestorContainer
    const padre = nodo instanceof HTMLElement ? nodo : nodo.parentElement
    const formatoExistente = padre?.closest(etiqueta)

    refHuboEdicion.current = true
    if (formatoExistente?.parentNode) {
      const fragmento = document.createDocumentFragment()
      while (formatoExistente.firstChild) {
        fragmento.appendChild(formatoExistente.firstChild)
      }
      formatoExistente.parentNode.replaceChild(fragmento, formatoExistente)
    } else {
      const envoltura = document.createElement(etiqueta)
      envoltura.appendChild(rango.extractContents())
      rango.insertNode(envoltura)
    }

    seleccion.removeAllRanges()
    sincronizarDesdeDom()
    establecerBarraFlotante(null)
  }

  function actualizarEstadoCursorYPopovers() {
    const el = refLienzo.current
    const sel = window.getSelection()
    if (!el || !sel || sel.rangeCount === 0) {
      establecerBarraFlotante(null)
      establecerBarraParrafo(null)
      establecerMenuArroba(null)
      return
    }
    const range = sel.getRangeAt(0)
    if (!el.contains(range.startContainer)) {
      establecerBarraFlotante(null)
      establecerBarraParrafo(null)
      establecerMenuArroba(null)
      return
    }
    refUltimaSeleccion.current = range.cloneRange()
    let bloqueEl: HTMLElement | null = null
    let nodo: Node | null = range.startContainer
    while (nodo && nodo !== el) {
      if (nodo instanceof HTMLElement && nodo.hasAttribute("data-block-id")) {
        bloqueEl = nodo
        break
      }
      nodo = nodo.parentNode
    }
    if (!bloqueEl) return
    const idBloque = bloqueEl.getAttribute("data-block-id") || ""
    const offset = obtenerCursorEnBloque(bloqueEl, range)
    alCambiarBloqueCursor?.(idBloque)
    alCambiarCursor?.(idBloque, offset)

    const rect = range.getBoundingClientRect()
    if (
      !sel.isCollapsed &&
      sel.toString().trim().length > 0 &&
      rect.width > 0
    ) {
      const anchoBarraFlotante = 190
      const limiteIzquierdo = Math.max(
        12,
        window.innerWidth - anchoBarraFlotante - 12,
      )
      establecerBarraFlotante({
        top: Math.max(8, rect.top - 44),
        left: Math.min(
          limiteIzquierdo,
          Math.max(12, rect.left + rect.width / 2 - anchoBarraFlotante / 2),
        ),
        idBloque,
        offset,
      })
      establecerBarraParrafo(null)
    } else {
      establecerBarraFlotante(null)
      const bloqueActual = bloquesRef.current.find((b) => b.id === idBloque)
      const textoParrafo =
        bloqueActual && bloqueActual.type === "paragraph"
          ? bloqueActual.text.trim()
          : ""
      if (
        editable &&
        onMejorarParrafoIA &&
        bloqueEl.tagName.toLowerCase() === "p" &&
        textoParrafo.length >= 12
      ) {
        const bRect = bloqueEl.getBoundingClientRect()
        const padTop =
          parseFloat(window.getComputedStyle(bloqueEl).paddingTop) || 0
        const inicioTextoTop = bRect.top + padTop
        establecerBarraParrafo({
          top: Math.max(
            124,
            Math.min(window.innerHeight - 56, inicioTextoTop - 38),
          ),
          left: Math.min(
            window.innerWidth - 340,
            Math.max(12, bRect.right - 310),
          ),
          idBloque,
          offset,
          texto: textoParrafo,
        })
      } else {
        establecerBarraParrafo(null)
      }
    }

    if (sel.isCollapsed && range.startContainer.nodeType === Node.TEXT_NODE) {
      const textoAntes = (range.startContainer.textContent ?? "").slice(
        0,
        range.startOffset,
      )
      const match = textoAntes.match(/@([a-zA-Z0-9áéíóúñÁÉÍÓÚÑ._-]{0,24})$/)
      if (match && (fuentes ?? []).length > 0) {
        establecerMenuArroba({
          top: rect.bottom + 6,
          left: Math.max(12, rect.left),
          idBloque,
          offset: Math.max(0, offset - match[0].length),
          filtro: match[1].toLowerCase(),
        })
        return
      }
    }
    establecerMenuArroba(null)
  }

  function manejarPegadoLimpio(evento: React.ClipboardEvent<HTMLDivElement>) {
    evento.preventDefault()
    const textoPlano = evento.clipboardData.getData("text/plain")
    if (textoPlano) {
      refHuboEdicion.current = true
      document.execCommand("insertText", false, textoPlano)
      sincronizarDesdeDom()
    }
  }

  function manejarClicLienzo(evento: React.MouseEvent<HTMLDivElement>) {
    const target = evento.target
    if (target instanceof HTMLElement) {
      const chipCita = target.closest<HTMLElement>("[data-cita-group]")
      if (chipCita) {
        const groupId = chipCita.getAttribute("data-cita-group")
        if (groupId) {
          let citaEncontrada: CitaParaGuardar | undefined
          for (const lista of citasPorBloque.values()) {
            citaEncontrada = lista.find((c) => c.group_id === groupId)
            if (citaEncontrada) break
          }
          if (citaEncontrada) {
            const rect = chipCita.getBoundingClientRect()
            const entries = citaEncontrada.sources.map((s) => {
              const meta = resolverMetadatosFuente(
                s.source_id,
                fuentes,
                referenciasCongeladas,
              )
              return {
                sourceId: s.source_id,
                title: meta.title,
                authors: meta.authors,
                year: meta.publication_year,
                locator: s.locator || "",
              }
            })
            const mapLoc: Record<string, string> = {}
            for (const ent of entries) {
              mapLoc[ent.sourceId] = ent.locator
            }
            establecerLocatorsEditados(mapLoc)
            establecerPopoverCita({
              top: Math.min(
                window.innerHeight - 240,
                Math.max(16, rect.bottom + 8),
              ),
              left: Math.min(window.innerWidth - 360, Math.max(16, rect.left)),
              groupId,
              entries,
            })
            return
          }
        }
      } else {
        establecerPopoverCita(null)
      }
    }
    actualizarEstadoCursorYPopovers()
  }

  function insertarFuenteDesdeArroba(idFuente: string) {
    if (!menuArroba) return
    const sel = window.getSelection()
    if (sel && sel.rangeCount > 0) {
      const range = sel.getRangeAt(0)
      if (range.startContainer.nodeType === Node.TEXT_NODE) {
        const texto = range.startContainer.textContent ?? ""
        const antes = texto.slice(0, range.startOffset)
        const match = antes.match(/@([a-zA-Z0-9áéíóúñÁÉÍÓÚÑ._-]{0,24})$/)
        if (match) {
          const inicio = range.startOffset - match[0].length
          refHuboEdicion.current = true
          range.startContainer.textContent =
            texto.slice(0, inicio) + texto.slice(range.startOffset)
          sincronizarDesdeDom()
        }
      }
    }
    onInsertarCitaDirecta?.(menuArroba.idBloque, menuArroba.offset, idFuente)
    establecerMenuArroba(null)
  }

  const fuentesFiltradas = menuArroba
    ? (fuentes ?? [])
        .filter((f) => {
          if (!menuArroba.filtro) return true
          const texto =
            `${f.title ?? ""} ${f.display_label} ${(f.authors ?? []).join(" ")}`.toLowerCase()
          return texto.includes(menuArroba.filtro)
        })
        .slice(0, 5)
    : []

  return (
    <>
      <div className="lienzo-paginado-envoltura">
        <div
          ref={refLienzo}
          className={`lienzo-gdocs ${
            estiloExportacion === "IEEE" ? "lienzo-ieee" : "lienzo-apa"
          }`}
          contentEditable={editable}
          suppressContentEditableWarning
          role="textbox"
          aria-multiline="true"
          aria-label="Documento continuo del capítulo"
          spellCheck
          onInput={() => {
            refHuboEdicion.current = true
            sincronizarDesdeDom()
            actualizarEstadoCursorYPopovers()
          }}
          onBlur={() => {
            if (refHuboEdicion.current) {
              refHuboEdicion.current = false
              sincronizarDesdeDom()
            }
            window.setTimeout(() => {
              establecerBarraFlotante(null)
              establecerMenuArroba(null)
            }, 180)
          }}
          onPaste={manejarPegadoLimpio}
          onKeyUp={actualizarEstadoCursorYPopovers}
          onMouseUp={actualizarEstadoCursorYPopovers}
          onClick={manejarClicLienzo}
        />
        {cortesPagina.map((topPx, idx) => {
          const numHojaAnterior = idx + 1
          const numHojaSiguiente = idx + 2
          return (
            <div
              key={`corte-${numHojaAnterior}`}
              className="hoja-separador-banda"
              aria-hidden="true"
              style={{
                top: `${topPx}px`,
                height: `${ALTO_BANDA_SALTO_PX}px`,
              }}
            >
              <div
                className="hoja-separador-pie"
                style={{ height: `${ALTO_PIE_HOJA_PX}px` }}
              >
                <span>
                  Página {numHojaAnterior} de {totalPaginasDom}
                </span>
              </div>
              <div
                className="hoja-separador-brecha"
                style={{ height: `${ALTO_BRECHA_MESA_PX}px` }}
              />
              <div
                className="hoja-separador-cabecera"
                style={{ height: `${ALTO_CABECERA_HOJA_PX}px` }}
              >
                {estiloExportacion === "IEEE" ? (
                  <div className="hoja-cabecera-fantasma-ieee">
                    <span>IEEE TRANS. / FORMATO DOBLE COLUMNA</span>
                    <span>
                      {etiquetaSubtituloIeee
                        ? `${etiquetaSubtituloIeee} · `
                        : ""}
                      {numHojaSiguiente} / {totalPaginasDom}
                    </span>
                  </div>
                ) : (
                  <div className="hoja-cabecera-fantasma-apa">
                    <span>{encabezadoPagina}</span>
                    <span>
                      {numHojaSiguiente} / {totalPaginasDom}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {anclasMermaid.map((ancla) => {
        const bloque = borrador.blocks.find((b) => b.id === ancla.id)
        if (
          !bloque ||
          bloque.type !== "code_block" ||
          !esCodigoMermaid(bloque.text)
        )
          return null
        return createPortal(
          <VisorDiagramaMermaid
            codigo={bloque.text}
            titulo={
              ancla.seq === 0
                ? "Diagrama relacional renderizado"
                : `Diagrama relacional #${ancla.seq + 1}`
            }
            editable={editable}
            alCambiarCodigo={(nuevoCodigo) => {
              const actualizados = bloquesRef.current.map((b) =>
                b.id === ancla.id && b.type === "code_block"
                  ? { ...b, text: nuevoCodigo }
                  : b,
              )
              alCambiarBloques(actualizados)
            }}
          />,
          ancla.el,
          ancla.id,
        )
      })}

      {popoverCita && (
        <div
          className="cita-popover"
          role="dialog"
          aria-label="Detalle de cita"
          style={{ top: `${popoverCita.top}px`, left: `${popoverCita.left}px` }}
        >
          <div className="cita-popover-cabecera">
            <strong>Fuente citada</strong>
            <button
              type="button"
              className="texto-enlace"
              onClick={() => establecerPopoverCita(null)}
            >
              Cerrar
            </button>
          </div>
          {popoverCita.entries.map((entry) => (
            <div key={entry.sourceId} className="cita-popover-fuente">
              <b>{entry.title}</b>
              <small>
                {entry.authors.length > 0
                  ? entry.authors.join(", ")
                  : "Autores por confirmar"}{" "}
                · {entry.year ?? "s. f."}
              </small>
              {editable && onActualizarLocalizadorCita ? (
                <div className="cita-popover-locator">
                  <input
                    type="text"
                    placeholder="p. ej. p. 11 o pp. 12-14"
                    value={locatorsEditados[entry.sourceId] ?? ""}
                    onChange={(e) =>
                      establecerLocatorsEditados((prev) => ({
                        ...prev,
                        [entry.sourceId]: e.target.value,
                      }))
                    }
                  />
                  <button
                    type="button"
                    className="boton-compacto"
                    onClick={() => {
                      onActualizarLocalizadorCita(
                        popoverCita.groupId,
                        entry.sourceId,
                        locatorsEditados[entry.sourceId] ?? "",
                      )
                      establecerPopoverCita(null)
                    }}
                  >
                    Guardar página
                  </button>
                </div>
              ) : (
                entry.locator && (
                  <small className="cita-popover-loc-readonly">
                    Localizador: {entry.locator}
                  </small>
                )
              )}
            </div>
          ))}
          {editable && onRetirarCita && (
            <div className="cita-popover-acciones">
              <button
                type="button"
                className="boton boton-secundario"
                onClick={() => {
                  onRetirarCita(popoverCita.groupId)
                  establecerPopoverCita(null)
                }}
              >
                Retirar cita
              </button>
            </div>
          )}
        </div>
      )}

      {editable && barraFlotante && (
        <div
          className="barra-flotante-seleccion barra-flotante-seleccion-formatos"
          role="toolbar"
          aria-label="Formato del texto seleccionado"
          aria-orientation="horizontal"
          style={{
            top: `${barraFlotante.top}px`,
            left: `${barraFlotante.left}px`,
          }}
          onMouseDown={(e) => e.preventDefault()}
        >
          <button
            type="button"
            onClick={() => {
              refHuboEdicion.current = true
              document.execCommand("bold")
              sincronizarDesdeDom()
            }}
            title="Negrita (Ctrl+B)"
            aria-label="Negrita"
          >
            <strong>B</strong>
          </button>
          <button
            type="button"
            onClick={() => {
              refHuboEdicion.current = true
              document.execCommand("italic")
              sincronizarDesdeDom()
            }}
            title="Cursiva (Ctrl+I)"
            aria-label="Cursiva"
          >
            <em>I</em>
          </button>
          <button
            type="button"
            onClick={() => alternarFormatoSeleccionado("code")}
            title="Código en línea"
            aria-label="Código en línea"
          >
            <code>&lt;/&gt;</code>
          </button>
          <button
            type="button"
            onClick={() => alternarFormatoSeleccionado("mark")}
            title="Resaltar texto (==texto==)"
            aria-label="Resaltar texto"
          >
            <span className="barra-flotante-resaltar-icono" aria-hidden="true">
              A
            </span>
          </button>
          <button
            type="button"
            onClick={() => {
              onInsertarCita?.(barraFlotante.idBloque, barraFlotante.offset)
              establecerBarraFlotante(null)
            }}
            title="Insertar cita en esta posición"
            aria-label="Insertar cita"
          >
            <span aria-hidden="true">“</span>
          </button>
        </div>
      )}

      {editable && !barraFlotante && barraParrafo && onMejorarParrafoIA && (
        <div
          className="barra-flotante-seleccion"
          role="toolbar"
          aria-label="Acciones rápidas de párrafo"
          style={{
            top: `${barraParrafo.top}px`,
            left: `${barraParrafo.left}px`,
          }}
          onMouseDown={(e) => e.preventDefault()}
        >
          <button
            type="button"
            disabled={bloqueMejorandoId === barraParrafo.idBloque}
            onClick={() =>
              onMejorarParrafoIA(
                barraParrafo.idBloque,
                barraParrafo.texto,
                "expand",
              )
            }
            title="Expandir este párrafo a 160–220 palabras con IA sin inventar fuentes"
          >
            {bloqueMejorandoId === barraParrafo.idBloque
              ? <IndicadorCarga>Procesando IA…</IndicadorCarga>
              : "✦ Expandir IA"}
          </button>
          <button
            type="button"
            disabled={bloqueMejorandoId === barraParrafo.idBloque}
            onClick={() =>
              onMejorarParrafoIA(
                barraParrafo.idBloque,
                barraParrafo.texto,
                "polish",
              )
            }
            title="Pulir estilo académico APA 7 y cohesión del párrafo"
          >
            Pulir
          </button>
          <button
            type="button"
            onClick={() => {
              onInsertarCita?.(barraParrafo.idBloque, barraParrafo.offset)
              establecerBarraParrafo(null)
            }}
            title="Insertar cita verificada en la posición del cursor"
          >
            + Cita
          </button>
        </div>
      )}

      {editable && menuArroba && fuentesFiltradas.length > 0 && (
        <div
          className="menu-arroba-citas"
          style={{ top: `${menuArroba.top}px`, left: `${menuArroba.left}px` }}
          onMouseDown={(e) => e.preventDefault()}
        >
          <small>Citar fuente (@)</small>
          {fuentesFiltradas.map((f) => (
            <button
              key={f.source_id}
              type="button"
              onClick={() => insertarFuenteDesdeArroba(f.source_id)}
            >
              <strong>{f.display_label}</strong>
              <span>{f.title || f.display_label}</span>
            </button>
          ))}
        </div>
      )}
    </>
  )
}
import { IndicadorCarga } from "../base"
