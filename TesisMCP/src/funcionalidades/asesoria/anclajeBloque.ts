import type { DetalleInstantaneaCapituloAPI } from "../../api/tipos"

export type AnclajeBloqueEstable = {
  block_id: string
  segment_index: number
  start_cp: number
  end_cp: number
}

type PosicionBloque = { block_id: string; segment_index: number; offset: number } | null
type ProyeccionDocumento = { markdown: string; positions: PosicionBloque[] }
export type BloqueAnclable = Record<string, unknown> & { type: string; id: string }

function agregarSinAnclaje(salida: ProyeccionDocumento, valor: string) {
  salida.markdown += valor
  salida.positions.push(...Array.from(valor, () => null))
}

function agregarTexto(salida: ProyeccionDocumento, valor: string, idBloque: string, indiceSegmento: number, inicio = 0) {
  salida.markdown += valor
  salida.positions.push(...Array.from(valor, (_, desplazamiento) => ({ block_id: idBloque, segment_index: indiceSegmento, offset: inicio + desplazamiento })))
}

function esBloque(valor: unknown): valor is BloqueAnclable {
  return typeof valor === "object" && valor !== null && !Array.isArray(valor)
    && typeof (valor as Record<string, unknown>).id === "string"
    && typeof (valor as Record<string, unknown>).type === "string"
}

function proyectarBloque(bloque: BloqueAnclable): ProyeccionDocumento | null {
  const salida: ProyeccionDocumento = { markdown: "", positions: [] }
  const identificador = bloque.id
  const tipoLocalParametro = bloque.type
  if (["heading", "paragraph"].includes(tipoLocalParametro) && typeof bloque.text === "string") {
    if (tipoLocalParametro === "heading") agregarSinAnclaje(salida, `${"#".repeat(Number(bloque.level))} `)
    agregarTexto(salida, bloque.text, identificador, 0)
    return salida
  }
  if (tipoLocalParametro === "blockquote" && typeof bloque.text === "string") {
    const separador = /\r\n|\n|\r|\v|\f|\x1c|\x1d|\x1e|\x85|\u2028|\u2029/g
    const lineas = bloque.text.split(separador)
    const separadores = bloque.text.match(separador) ?? []
    if (separadores.length && lineas[lineas.length - 1] === "") lineas.pop()
    let desplazamiento = 0
    lineas.forEach((linea, indice) => {
      if (indice) agregarSinAnclaje(salida, "\n")
      agregarSinAnclaje(salida, "> ")
      agregarTexto(salida, linea, identificador, 0, desplazamiento)
      desplazamiento += Array.from(linea).length + Array.from(separadores[indice] ?? "").length
    })
    return salida
  }
  if (tipoLocalParametro === "code_block" && typeof bloque.text === "string") {
    agregarSinAnclaje(salida, "```\n")
    agregarTexto(salida, bloque.text, identificador, 0)
    agregarSinAnclaje(salida, "\n```")
    return salida
  }
  if ((tipoLocalParametro === "bullet_list" || tipoLocalParametro === "ordered_list") && Array.isArray(bloque.items)
      && bloque.items.every((elemento) => typeof elemento === "string")) {
    bloque.items.forEach((elemento, indice) => {
      if (indice) agregarSinAnclaje(salida, "\n")
      agregarSinAnclaje(salida, tipoLocalParametro === "bullet_list" ? "- " : `${indice + 1}. `)
      agregarTexto(salida, elemento, identificador, indice)
    })
    return salida
  }
  if ((tipoLocalParametro === "data_table" || tipoLocalParametro === "figure") && typeof bloque.caption === "string") {
    agregarSinAnclaje(salida, tipoLocalParametro === "data_table" ? "[Tabla: " : "[Figura: ")
    agregarTexto(salida, bloque.caption, identificador, 0)
    agregarSinAnclaje(salida, "]")
    return salida
  }
  return null
}

function proyeccionInstantanea(detalle: DetalleInstantaneaCapituloAPI): ProyeccionDocumento | null {
  const arbol = detalle.content_tree
  if (!arbol || !Array.isArray(arbol.blocks) || !arbol.blocks.every(esBloque)) return null
  const resultado: ProyeccionDocumento = { markdown: "", positions: [] }
  for (const [indiceLocal, bloque] of arbol.blocks.entries()) {
    const proyectado = proyectarBloque(bloque)
    if (!proyectado) return null
    if (indiceLocal) agregarSinAnclaje(resultado, "\n\n")
    resultado.markdown += proyectado.markdown
    resultado.positions.push(...proyectado.positions)
  }
  return resultado.markdown === detalle.content_md
    && resultado.positions.length === Array.from(detalle.content_md).length ? resultado : null
}

/** Asocia una selección del navegador en la proyección Markdown congelada con un bloque estable del árbol. */
export function asociarSeleccionABloque(
  detalle: DetalleInstantaneaCapituloAPI,
  inicioUtf16Local: number,
  finUtf16Local: number,
  textoSeleccionado: string,
): AnclajeBloqueEstable | null {
  const proyeccion = proyeccionInstantanea(detalle)
  if (!proyeccion || inicioUtf16Local < 0 || finUtf16Local <= inicioUtf16Local) return null
  const inicioLocal = Array.from(detalle.content_md.slice(0, inicioUtf16Local)).length
  const finLocal = Array.from(detalle.content_md.slice(0, finUtf16Local)).length
  const posiciones = proyeccion.positions.slice(inicioLocal, finLocal)
  if (posiciones.length !== Array.from(textoSeleccionado).length || posiciones.length === 0 || posiciones.some((elemento) => elemento === null)) return null
  const primero = posiciones[0] as NonNullable<PosicionBloque>
  if (posiciones.some((elemento, indice) => !elemento || elemento.block_id !== primero.block_id
    || elemento.segment_index !== primero.segment_index || elemento.offset !== primero.offset + indice)) return null
  return {
    block_id: primero.block_id,
    segment_index: primero.segment_index,
    start_cp: primero.offset,
    end_cp: primero.offset + posiciones.length,
  }
}

/** Valida que `content_tree.blocks` proyecte 1:1 a `content_md` y devuelve los bloques tipados. */
export function extraerBloquesInstantanea(
  detalle: DetalleInstantaneaCapituloAPI | null | undefined,
): BloqueAnclable[] | null {
  if (!detalle) return null
  const proyeccion = proyeccionInstantanea(detalle)
  if (!proyeccion) return null
  const arbol = detalle.content_tree
  if (!arbol || !Array.isArray(arbol.blocks)) return null
  return arbol.blocks as BloqueAnclable[]
}

/** Mapea un rango de codepoints dentro de un bloque/segmento del visor hacia `start_cp`/`end_cp` de `content_md`. */
export function mapearAnclajeBloqueAMarkdown(
  detalle: DetalleInstantaneaCapituloAPI,
  blockId: string,
  segmentIndex: number,
  startCpBloque: number,
  endCpBloque: number,
  textoSeleccionado: string,
): { start_cp: number; end_cp: number; block: AnclajeBloqueEstable } | null {
  if (startCpBloque < 0 || endCpBloque <= startCpBloque || !textoSeleccionado) return null
  const proyeccion = proyeccionInstantanea(detalle)
  if (!proyeccion) return null
  const longitudCp = endCpBloque - startCpBloque
  const mdStart = proyeccion.positions.findIndex(
    (p) => p !== null && p.block_id === blockId && p.segment_index === segmentIndex && p.offset === startCpBloque,
  )
  if (mdStart < 0) return null
  const mdEnd = mdStart + longitudCp
  const tramo = proyeccion.positions.slice(mdStart, mdEnd)
  if (tramo.length !== longitudCp) return null
  for (let i = 0; i < tramo.length; i += 1) {
    const pos = tramo[i]
    if (!pos || pos.block_id !== blockId || pos.segment_index !== segmentIndex || pos.offset !== startCpBloque + i) {
      return null
    }
  }
  const textoMd = Array.from(detalle.content_md).slice(mdStart, mdEnd).join("")
  if (textoMd !== textoSeleccionado) return null
  return {
    start_cp: mdStart,
    end_cp: mdEnd,
    block: {
      block_id: blockId,
      segment_index: segmentIndex,
      start_cp: startCpBloque,
      end_cp: endCpBloque,
    },
  }
}
