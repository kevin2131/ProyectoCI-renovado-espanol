import type { SegmentoFuente } from "../../api/tipos"

type CeldaEstructuraDocling = {
  text?: string
  row?: number
  column?: number
  row_span?: number
  column_span?: number
  column_header?: boolean
  row_header?: boolean
}

type CeldaRenderizada = {
  text: string
  rowSpan: number
  colSpan: number
  isRowHeader: boolean
}

export type BloqueEvidencia =
  | { id: string; tipo: "titulo"; texto: string }
  | { id: string; tipo: "leyenda"; texto: string }
  | { id: string; tipo: "portada"; texto: string }
  | { id: string; tipo: "lista"; items: Array<{ etiqueta?: string; texto: string }> }
  | { id: string; tipo: "parrafo"; texto: string }
  | { id: string; tipo: "tabla_segmento"; segmento: SegmentoFuente; ocultarPieDuplicado: boolean }
  | { id: string; tipo: "tabla_markdown"; columnas: string[]; filas: string[][] }

function limpiarEspaciosCelda(valor: unknown): string {
  if (typeof valor !== "string") return valor == null ? "" : String(valor)
  return valor.replace(/\r\n/g, "\n").replace(/<br\s*\/?>/gi, "\n").trim()
}

function esCabeceraSintetica(columnas: string[]): boolean {
  return columnas.length > 0 && columnas.every((c) => !c.trim() || /^Columna\s+\d+$/i.test(c.trim()))
}

function esFilaCabeceraPlausible(celdas: string[]): boolean {
  const noVacias = celdas.map((c) => c.trim()).filter(Boolean)
  if (noVacias.length < 2) return false
  const promedio = noVacias.reduce((acc, c) => acc + c.length, 0) / noVacias.length
  return (
    promedio <= 38
    && noVacias.every((c) => c.length <= 55 && !/[.!?]$/.test(c))
  )
}

function esSeparadorTablaMarkdown(linea: string): boolean {
  const limpia = linea.trim()
  if (!limpia.includes("|")) return false
  const celdas = limpia.replace(/^\|/, "").replace(/\|$/, "").split("|")
  return celdas.length >= 2 && celdas.every((c) => /^\s*:?-{3,}:?\s*$/.test(c))
}

function dividirFilaMarkdown(linea: string): string[] {
  const limpia = linea.trim().replace(/^\|/, "").replace(/\|$/, "")
  const partes: string[] = []
  let actual = ""
  for (let i = 0; i < limpia.length; i += 1) {
    if (limpia[i] === "\\" && limpia[i + 1] === "|") {
      actual += "|"
      i += 1
    } else if (limpia[i] === "|") {
      partes.push(limpiarEspaciosCelda(actual))
      actual = ""
    } else {
      actual += limpia[i]
    }
  }
  partes.push(limpiarEspaciosCelda(actual))
  return partes
}

function parsearTablaMarkdown(lineas: string[]): { columnas: string[]; filas: string[][] } | null {
  if (lineas.length < 2) return null
  const filasCrudas = lineas.filter((l) => !esSeparadorTablaMarkdown(l)).map(dividirFilaMarkdown)
  if (filasCrudas.length < 2) return null
  const maxCols = Math.max(...filasCrudas.map((f) => f.length), 0)
  if (maxCols < 2) return null
  const normalizadas = filasCrudas.map((f) => [...f, ...Array(Math.max(0, maxCols - f.length)).fill("")])
  return {
    columnas: normalizadas[0],
    filas: normalizadas.slice(1),
  }
}

function construirFilasDesdeCellStructure(
  celdasRaw: CeldaEstructuraDocling[],
  headersDetected: boolean,
): {
  headerRows: CeldaRenderizada[][]
  bodyRows: CeldaRenderizada[][]
  cabeceraInferida: boolean
  tieneCeldasCombinadas: boolean
  sinCabeceraExplicita: boolean
} | null {
  const validas = celdasRaw.filter(
    (c) => typeof c.row === "number" && typeof c.column === "number" && c.row >= 0 && c.column >= 0,
  )
  if (!validas.length) return null

  const porFila = new Map<number, CeldaEstructuraDocling[]>()
  for (const celda of validas) {
    const r = celda.row as number
    const lista = porFila.get(r) || []
    lista.push(celda)
    porFila.set(r, lista)
  }

  const indicesFila = Array.from(porFila.keys()).sort((a, b) => a - b)
  const ocupado = new Set<string>()
  const filasMatriz: Array<{ rowIndex: number; hasColumnHeader: boolean; cells: CeldaRenderizada[] }> = []
  let tieneCeldasCombinadas = false

  for (const r of indicesFila) {
    const ordenadas = [...(porFila.get(r) || [])].sort((a, b) => (a.column as number) - (b.column as number))
    const cells: CeldaRenderizada[] = []
    let tieneHeader = false
    for (const c of ordenadas) {
      const col = c.column as number
      if (ocupado.has(`${r}:${col}`)) continue
      const rowSpan = Math.max(1, Number(c.row_span) || 1)
      const colSpan = Math.max(1, Number(c.column_span) || 1)
      if (rowSpan > 1 || colSpan > 1) tieneCeldasCombinadas = true
      for (let dr = 0; dr < rowSpan; dr += 1) {
        for (let dc = 0; dc < colSpan; dc += 1) {
          ocupado.add(`${r + dr}:${col + dc}`)
        }
      }
      if (c.column_header === true) tieneHeader = true
      cells.push({
        text: limpiarEspaciosCelda(c.text),
        rowSpan,
        colSpan,
        isRowHeader: c.row_header === true,
      })
    }
    if (cells.length > 0) {
      filasMatriz.push({ rowIndex: r, hasColumnHeader: tieneHeader, cells })
    }
  }

  if (!filasMatriz.length) return null

  if (headersDetected || filasMatriz.some((f) => f.hasColumnHeader)) {
    const headerRows = filasMatriz.filter((f) => f.hasColumnHeader).map((f) => f.cells)
    const bodyRows = filasMatriz.filter((f) => !f.hasColumnHeader).map((f) => f.cells)
    return {
      headerRows: headerRows.length ? headerRows : [filasMatriz[0].cells],
      bodyRows: headerRows.length ? bodyRows : filasMatriz.slice(1).map((f) => f.cells),
      cabeceraInferida: false,
      tieneCeldasCombinadas,
      sinCabeceraExplicita: false,
    }
  }

  if (filasMatriz.length >= 2 && esFilaCabeceraPlausible(filasMatriz[0].cells.map((c) => c.text))) {
    return {
      headerRows: [filasMatriz[0].cells],
      bodyRows: filasMatriz.slice(1).map((f) => f.cells),
      cabeceraInferida: true,
      tieneCeldasCombinadas,
      sinCabeceraExplicita: false,
    }
  }

  return {
    headerRows: [],
    bodyRows: filasMatriz.map((f) => f.cells),
    cabeceraInferida: false,
    tieneCeldasCombinadas,
    sinCabeceraExplicita: true,
  }
}

function construirFilasPlanas(
  columnas: string[],
  filas: string[][],
  headersDetected: boolean,
): {
  headerRows: CeldaRenderizada[][]
  bodyRows: CeldaRenderizada[][]
  cabeceraInferida: boolean
  sinCabeceraExplicita: boolean
} {
  // Podar al vuelo columnas 100% vacías (incluso en segmentos antiguos guardados en BD).
  const indicesActivos = columnas
    .map((_, idx) => idx)
    .filter((idx) => {
      const colTxt = (columnas[idx] || "").trim()
      const tieneHeaderReal = Boolean(colTxt) && !/^Columna\s+\d+$/i.test(colTxt)
      return tieneHeaderReal || filas.some((f) => Boolean((f[idx] || "").trim()))
    })
  const colsFiltradas = indicesActivos.length >= 2 ? indicesActivos.map((i) => columnas[i] || "") : columnas
  const filasFiltradas = indicesActivos.length >= 2
    ? filas.map((f) => indicesActivos.map((i) => f[i] || ""))
    : filas

  const sintetica = esCabeceraSintetica(colsFiltradas)
  if (!sintetica && (headersDetected || esFilaCabeceraPlausible(colsFiltradas))) {
    return {
      headerRows: [colsFiltradas.map((c) => ({ text: limpiarEspaciosCelda(c), rowSpan: 1, colSpan: 1, isRowHeader: false }))],
      bodyRows: filasFiltradas.map((fila) => fila.map((c) => ({ text: limpiarEspaciosCelda(c), rowSpan: 1, colSpan: 1, isRowHeader: false }))),
      cabeceraInferida: !headersDetected,
      sinCabeceraExplicita: false,
    }
  }
  if (sintetica && filasFiltradas.length >= 2 && esFilaCabeceraPlausible(filasFiltradas[0])) {
    return {
      headerRows: [filasFiltradas[0].map((c) => ({ text: limpiarEspaciosCelda(c), rowSpan: 1, colSpan: 1, isRowHeader: false }))],
      bodyRows: filasFiltradas.slice(1).map((fila) => fila.map((c) => ({ text: limpiarEspaciosCelda(c), rowSpan: 1, colSpan: 1, isRowHeader: false }))),
      cabeceraInferida: true,
      sinCabeceraExplicita: false,
    }
  }
  const todas = sintetica ? filasFiltradas : [colsFiltradas, ...filasFiltradas]
  return {
    headerRows: [],
    bodyRows: todas.map((fila) => fila.map((c) => ({ text: limpiarEspaciosCelda(c), rowSpan: 1, colSpan: 1, isRowHeader: false }))),
    cabeceraInferida: false,
    sinCabeceraExplicita: true,
  }
}

export function TablaEstructuradaHtml({
  segmento,
  markdownTabla,
  ocultarPieDuplicado = false,
}: {
  segmento?: SegmentoFuente
  markdownTabla?: { columnas: string[]; filas: string[][] }
  ocultarPieDuplicado?: boolean
}) {
  const metadatos = segmento?.metadata && typeof segmento.metadata === "object" ? segmento.metadata : null
  const loc = segmento?.locator || {}
  const paginaFisica = typeof loc.physical_page === "number" ? loc.physical_page : null
  const indiceTabla = typeof (loc.table ?? loc.table_index) === "number" ? (loc.table ?? loc.table_index) : null
  const pieRaw = metadatos && typeof metadatos.caption === "string" ? metadatos.caption.trim() : ""
  const pie = ocultarPieDuplicado ? "" : pieRaw
  const headersDetected = metadatos?.column_headers_detected === true
  const needsReview = metadatos?.requires_visual_review === true
  const celdasRaw = Array.isArray(metadatos?.cell_structure) ? (metadatos.cell_structure as CeldaEstructuraDocling[]) : []

  let grid = construirFilasDesdeCellStructure(celdasRaw, headersDetected)
  if (!grid) {
    const columnas = metadatos && Array.isArray(metadatos.columns)
      ? metadatos.columns.map((v) => (typeof v === "string" ? v : ""))
      : markdownTabla?.columnas ?? []
    const filas = metadatos && Array.isArray(metadatos.rows)
      ? metadatos.rows.filter(Array.isArray).map((fila) => fila.map((v) => (typeof v === "string" ? v : "")))
      : markdownTabla?.filas ?? []
    if (!columnas.length && !filas.length) return null
    const plana = construirFilasPlanas(columnas, filas, headersDetected)
    grid = { ...plana, tieneCeldasCombinadas: false }
  }

  return (
    <div className="evidencia-tabla-bloque">
      {(pie || paginaFisica !== null || indiceTabla !== null || segmento) && (
        <div className="evidencia-tabla-cabecera">
          {pie ? <strong className="evidencia-tabla-titulo">{pie}</strong> : (
            <span className="evidencia-tabla-etiqueta">
              Tabla{indiceTabla !== null ? ` ${indiceTabla}` : ""}{paginaFisica !== null ? ` · Pág. ${paginaFisica}` : ""}
            </span>
          )}
          {segmento && (
            <span className="evidencia-tabla-motor">{segmento.extraction_method} {segmento.extraction_version}</span>
          )}
        </div>
      )}

      {grid.cabeceraInferida && (
        <p className="evidencia-nota-cabecera">
          Cabecera inferida desde la primera fila; coteja con el PDF original.
        </p>
      )}
      {grid.sinCabeceraExplicita && (
        <p className="evidencia-nota-cabecera">
          Tabla sin fila de cabecera explícita en el PDF; coteja con el documento original.
        </p>
      )}

      <div
        className="fuente-tabla-desplazamiento"
        role="region"
        aria-label={`Tabla estructurada${paginaFisica ? ` de página ${paginaFisica}` : ""}`}
        tabIndex={0}
      >
        <table className="fuente-datos-tabla evidencia-datos-tabla">
          {grid.headerRows.length > 0 && (
            <thead>
              {grid.headerRows.map((fila, idxFila) => (
                <tr key={`h-${idxFila}`}>
                  {fila.map((celda, idxCol) => (
                    <th key={`h-${idxFila}-${idxCol}`} scope="col" rowSpan={celda.rowSpan} colSpan={celda.colSpan}>
                      {celda.text}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
          )}
          <tbody>
            {grid.bodyRows.map((fila, idxFila) => (
              <tr key={`b-${idxFila}`}>
                {fila.map((celda, idxCol) =>
                  celda.isRowHeader ? (
                    <th key={`b-${idxFila}-${idxCol}`} scope="row" rowSpan={celda.rowSpan} colSpan={celda.colSpan}>
                      {celda.text}
                    </th>
                  ) : (
                    <td key={`b-${idxFila}-${idxCol}`} rowSpan={celda.rowSpan} colSpan={celda.colSpan}>
                      {celda.text}
                    </td>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {segmento && (
        <div className="evidencia-tabla-pie">
          {needsReview && <span>Extracción automática · cotejar celdas con el PDF</span>}
          <details className="fuente-original-detalles">
            <summary>Ver texto original de la tabla</summary>
            <pre>{segmento.text}</pre>
          </details>
        </div>
      )}
    </div>
  )
}

function esLineaTablaMarkdown(linea: string): boolean {
  const t = linea.trim()
  return t.startsWith("|") && t.endsWith("|") && t.length >= 3
}

function esTituloSeccion(linea: string): boolean {
  if (linea.length > 125 || /[,;]$/.test(linea)) return false
  return (
    /^\d+(?:\.\d+)*\.?\s+\S/.test(linea)
    || /^(?:CAP[ÍI]TULO|SECCI[ÓO]N|ANEXO)\s+\S/i.test(linea)
    || /^(?:RESUMEN|ABSTRACT|INTRODUCCI[ÓO]N|CONCLUSIONES|RECOMENDACIONES|BIBLIOGRAF[ÍI]A|REFERENCIAS(?:\s+BIBLIOGR[ÁA]FICAS)?|DEDICATORIA|AGRADECIMIENTOS?)$/i.test(linea)
  )
}

function esLeyendaTablaOFigura(linea: string): boolean {
  return /^(?:Tabla|Cuadro|Figura|Gr[áa]fico|Fuente)\s*(?:\d+[.:]?|:)/i.test(linea)
}

function interpretarItemLista(linea: string): { etiqueta?: string; texto: string } | null {
  const vinetas = linea.match(/^(?:[-•*–—]\s+|\d{1,3}[.)]\s+)(.+)$/)
  if (vinetas) {
    return { texto: vinetas[1].trim() }
  }
  const prop = linea.match(/^([A-Za-zÁÉÍÓÚáéíóúÑñ0-9][^.:;]{1,42}):\s+(.+)$/)
  if (prop && linea.length <= 140) {
    return { etiqueta: prop[1].trim(), texto: prop[2].trim() }
  }
  return null
}

function esBloquePortada(lineas: string[]): boolean {
  if (lineas.length < 3) return false
  if (lineas.some((l) => esLineaTablaMarkdown(l) || /^(?:[-•*–—]\s+|\d{1,3}[.)]\s+)/.test(l))) {
    return false
  }
  const promedio = lineas.reduce((acc, l) => acc + l.length, 0) / lineas.length
  const finPuntuacion = lineas.filter((l) => /[.!?]$/.test(l)).length / lineas.length
  return promedio < 58 && finPuntuacion < 0.35
}

export function construirPlanBloquesEvidencia(
  textoCrudo: string,
  segmentosTabla: SegmentoFuente[],
): { bloques: BloqueEvidencia[]; idsSegmentosIncrustados: Set<number> } {
  const normalizado = textoCrudo
    .replace(/\r\n/g, "\n")
    .replace(/([A-Za-zÁÉÍÓÚáéíóúÑñ])-\n([a-záéíóúñ])/g, "$1$2")

  const tablasDisponibles = segmentosTabla.filter((s) => s.kind === "TABLE")
  let indiceTablaSiguiente = 0
  const idsSegmentosIncrustados = new Set<number>()
  const bloques: BloqueEvidencia[] = []

  const agregarItemLista = (item: { etiqueta?: string; texto: string }, idSeed: string) => {
    const ultimo = bloques[bloques.length - 1]
    if (ultimo && ultimo.tipo === "lista") {
      ultimo.items.push(item)
    } else {
      bloques.push({ id: idSeed, tipo: "lista", items: [item] })
    }
  }

  const segmentosCrudos = normalizado.split(/\n{2,}/)
  segmentosCrudos.forEach((chunk, chunkIdx) => {
    const lineasOriginales = chunk.split("\n").map((l) => l.trim()).filter(Boolean)
    if (!lineasOriginales.length) return

    const subGrupos: Array<{ esTabla: boolean; lineas: string[] }> = []
    for (const linea of lineasOriginales) {
      const esTabla = esLineaTablaMarkdown(linea)
      const ultimo = subGrupos[subGrupos.length - 1]
      if (!ultimo || ultimo.esTabla !== esTabla) {
        subGrupos.push({ esTabla, lineas: [linea] })
      } else {
        ultimo.lineas.push(linea)
      }
    }

    subGrupos.forEach((grupo, subIdx) => {
      const idBase = `b-${chunkIdx}-${subIdx}`
      if (grupo.esTabla && grupo.lineas.length >= 2) {
        const seg = tablasDisponibles[indiceTablaSiguiente]
        if (seg) {
          indiceTablaSiguiente += 1
          idsSegmentosIncrustados.add(seg.segment_id)
          const caption = typeof seg.metadata?.caption === "string" ? seg.metadata.caption.trim() : ""
          const ocultarPieDuplicado = Boolean(caption && normalizado.includes(caption))
          bloques.push({ id: idBase, tipo: "tabla_segmento", segmento: seg, ocultarPieDuplicado })
          return
        }
        const md = parsearTablaMarkdown(grupo.lineas)
        if (md) {
          bloques.push({ id: idBase, tipo: "tabla_markdown", columnas: md.columnas, filas: md.filas })
          return
        }
      }

      const lineas = grupo.lineas
      if (lineas.length === 1) {
        const unica = lineas[0]
        if (esLeyendaTablaOFigura(unica)) {
          bloques.push({ id: idBase, tipo: "leyenda", texto: unica })
          return
        }
        if (esTituloSeccion(unica)) {
          bloques.push({ id: idBase, tipo: "titulo", texto: unica })
          return
        }
        const itemLista = interpretarItemLista(unica)
        if (itemLista) {
          agregarItemLista(itemLista, idBase)
          return
        }
        bloques.push({ id: idBase, tipo: "parrafo", texto: unica })
        return
      }

      if (esBloquePortada(lineas)) {
        bloques.push({ id: idBase, tipo: "portada", texto: lineas.join("\n") })
        return
      }

      const todosItemsLista = lineas.map(interpretarItemLista)
      if (todosItemsLista.every((item) => item !== null)) {
        todosItemsLista.forEach((item, idx) => {
          if (item) agregarItemLista(item, `${idBase}-l-${idx}`)
        })
        return
      }

      const parrafos: string[] = []
      let acumulado = ""
      for (const linea of lineas) {
        if (!acumulado) {
          acumulado = linea
        } else if (/[.!?:]$/.test(acumulado) && acumulado.length <= 54) {
          parrafos.push(acumulado)
          acumulado = linea
        } else {
          acumulado = `${acumulado} ${linea}`
        }
      }
      if (acumulado) parrafos.push(acumulado)
      bloques.push({ id: idBase, tipo: "parrafo", texto: parrafos.join("\n") })
    })
  })

  return { bloques, idsSegmentosIncrustados }
}

export function VisorEvidenciaEstructurada({
  texto,
  segmentosTabla,
}: {
  texto: string
  segmentosTabla: SegmentoFuente[]
}) {
  const { bloques } = construirPlanBloquesEvidencia(texto, segmentosTabla)

  return (
    <div className="evidencia-html-cuerpo">
      {bloques.map((bloque) => {
        switch (bloque.tipo) {
          case "titulo":
            return <h4 key={bloque.id} className="evidencia-titulo">{bloque.texto}</h4>
          case "leyenda":
            return <p key={bloque.id} className="evidencia-leyenda">{bloque.texto}</p>
          case "portada":
            return <p key={bloque.id} className="evidencia-portada">{bloque.texto}</p>
          case "lista":
            return (
              <ul key={bloque.id} className="evidencia-lista-compacta">
                {bloque.items.map((item, idx) => (
                  <li key={`${bloque.id}-${idx}`}>
                    {item.etiqueta ? <><b>{item.etiqueta}:</b> {item.texto}</> : item.texto}
                  </li>
                ))}
              </ul>
            )
          case "tabla_segmento":
            return (
              <TablaEstructuradaHtml
                key={bloque.id}
                segmento={bloque.segmento}
                ocultarPieDuplicado={bloque.ocultarPieDuplicado}
              />
            )
          case "tabla_markdown":
            return (
              <TablaEstructuradaHtml
                key={bloque.id}
                markdownTabla={{ columnas: bloque.columnas, filas: bloque.filas }}
              />
            )
          case "parrafo":
            return <p key={bloque.id} className="evidencia-parrafo">{bloque.texto}</p>
        }
      })}
    </div>
  )
}
