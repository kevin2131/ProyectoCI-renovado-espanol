import { Fragment, useEffect, useMemo, useState, type CSSProperties, type RefObject, type ReactNode } from "react"
import type {
  BloqueCapitulo,
  ArbolContenidoCapitulo,
  DocumentoCapitulo,
  DetalleInstantaneaCapituloAPI,
  DocumentoFuente,
  ResumenProyecto,
  UsuarioSesion,
  RangoEstiloTexto,
} from "../../api/tipos"
import type { EstiloExportacion } from "../../api/exportaciones"
import { TITULOS_CAPITULO } from "./etiquetas"
import {
  construirMapaReferenciasCongeladas,
  construirReferenciasDesdeInstantanea,
  construirReferenciasOrdenadas,
} from "./fuentesCita"
import { LienzoContinuo } from "./LienzoContinuo"
import type { ControlFormatoTexto } from "./formatoTexto"
import { IndicadorCarga } from "../base"
import { PanelComparacion } from "./PanelComparacion"
import { RenderProsaMarkdown } from "../../funcionalidades/ia/VisorPropuestaAcademica"
import type { CapituloCargado, ModoDocumento, CitaParaGuardar } from "./tipos"

function renderTextoConEstilos(texto: string, estilos: RangoEstiloTexto[] = []) {
  const partes = texto.split(/(\*\*\*[^*\n]+\*\*\*|\*\*[^*\n]+\*\*|__[^_\n]+__|\*[^*\n]+\*|`[^`\n]+`|==[^=\n]+==)/g)
  let posicion = 0
  return partes.map((parte, indice) => {
    let visible = parte
    let negrita = false
    let cursiva = false
    let codigo = false
    let resaltado = false
    if (parte.startsWith("***") && parte.endsWith("***")) {
      visible = parte.slice(3, -3)
      negrita = true
      cursiva = true
    } else if ((parte.startsWith("**") && parte.endsWith("**")) || (parte.startsWith("__") && parte.endsWith("__"))) {
      visible = parte.slice(2, -2)
      negrita = true
    } else if (parte.startsWith("*") && parte.endsWith("*")) {
      visible = parte.slice(1, -1)
      cursiva = true
    } else if (parte.startsWith("`") && parte.endsWith("`")) {
      visible = parte.slice(1, -1)
      codigo = true
    } else if (parte.startsWith("==") && parte.endsWith("==")) {
      visible = parte.slice(2, -2)
      resaltado = true
    }

    const caracteresVisibles = Array.from(visible)
    const inicioVisible = posicion
    posicion += caracteresVisibles.length
    const limites = new Set([0, caracteresVisibles.length])
    for (const estilo of estilos) {
      const inicio = Math.max(0, estilo.start - inicioVisible)
      const fin = Math.min(visible.length, estilo.end - inicioVisible)
      if (inicio < fin) {
        limites.add(inicio)
        limites.add(fin)
      }
    }
    const cortes = [...limites].sort((a, b) => a - b)
    const contenido = cortes.slice(0, -1).map((inicio, corte) => {
      const fin = cortes[corte + 1]
      const estilo = estilos.find((rango) =>
        rango.start <= inicioVisible + inicio &&
        rango.end > inicioVisible + inicio,
      )
      const textoRango = caracteresVisibles.slice(inicio, fin).join("")
      const nodo = estilo ? (
        <span
          key={`${indice}-${inicio}`}
          style={{
            ...(estilo.font_family ? { fontFamily: estilo.font_family } : {}),
            ...(estilo.font_size_pt ? { fontSize: `${estilo.font_size_pt}pt` } : {}),
          }}
        >
          {textoRango}
        </span>
      ) : textoRango
      return nodo
    })
    let resultado: ReactNode = contenido
    if (negrita) resultado = <strong>{resultado}</strong>
    if (cursiva) resultado = <em>{resultado}</em>
    if (codigo) resultado = <code>{resultado}</code>
    if (resaltado) resultado = <mark>{resultado}</mark>
    return <Fragment key={indice}>{resultado}</Fragment>
  })
}

function textoVisibleBloque(bloque: BloqueCapitulo): string {
  if ("text" in bloque) return bloque.text
  if ("items" in bloque) return bloque.items.join(" ")
  return bloque.caption
}

function paginarBloques(
  bloques: BloqueCapitulo[],
  palabrasPorPagina: number,
): BloqueCapitulo[][] {
  const paginas: BloqueCapitulo[][] = []
  let pagina: BloqueCapitulo[] = []
  let palabras = 0
  for (const bloque of bloques) {
    const texto = textoVisibleBloque(bloque).trim()
    const cantidad = texto ? texto.split(/\s+/).length : 0
    if (pagina.length > 0 && palabras + cantidad > palabrasPorPagina) {
      paginas.push(pagina)
      pagina = []
      palabras = 0
    }
    pagina.push(bloque)
    palabras += cantidad
  }
  if (pagina.length > 0) paginas.push(pagina)
  return paginas.length > 0 ? paginas : [[]]
}

function RenderBloquesInstantanea({ bloques }: { bloques: BloqueCapitulo[] }) {
  return (
    <>
      {bloques.map((bloque) => {
        if (bloque.type === "heading") {
          const Heading = `h${Math.min(4, Math.max(2, bloque.level))}` as "h2" | "h3" | "h4"
          return <Heading key={bloque.id}>{renderTextoConEstilos(bloque.text, bloque.text_styles)}</Heading>
        }
        if (bloque.type === "paragraph" || bloque.type === "blockquote" || bloque.type === "code_block") {
          const Tag = bloque.type === "blockquote" ? "blockquote" : bloque.type === "code_block" ? "pre" : "p"
          return <Tag key={bloque.id}>{renderTextoConEstilos(bloque.text, bloque.text_styles)}</Tag>
        }
        if (bloque.type === "bullet_list" || bloque.type === "ordered_list") {
          const Tag = bloque.type === "ordered_list" ? "ol" : "ul"
          return (
            <Tag key={bloque.id}>
              {bloque.items.map((elemento, indice) => (
                <li key={`${bloque.id}-${indice}`}>
                  {renderTextoConEstilos(
                    elemento,
                    (bloque.text_styles ?? []).filter((estilo) => estilo.item_index === indice),
                  )}
                </li>
              ))}
            </Tag>
          )
        }
        if (bloque.type === "data_table" || bloque.type === "figure") {
          const label = bloque.type === "data_table" ? "Tabla" : "Figura"
          return <p key={bloque.id}>[{label}: {bloque.caption}]</p>
        }
        return null
      })}
    </>
  )
}

/** Área central del editor: avisos (error/aviso/vigencia), el documento como
 * bloques editables (con citas ancladas que bloquean el texto), el banner de
 * solo lectura según el modo, y la comparación de versiones ante conflicto. */
export function PanelDocumento({
  errorLocal,
  aviso,
  documentoDesactualizado,
  documentoServidor,
  cargado,
  borrador,
  modoSoloLectura,
  modoDocumento,
  rol,
  proyecto,
  usuario,
  paginasEstimadas = 1,
  versionDom = 0,
  refFormatoTexto,
  detalleInstantanea,
  citasPorBloque,
  editable,
  ocupado,
  alEstablecerBloque: _alEstablecerBloque,
  alReemplazarBloques,
  onAgregarParrafo,
  onMoverBloque: _onMoverBloque,
  onQuitarBloque: _onQuitarBloque,
  onInsertarCita,
  onInsertarCitaDirecta,
  onActualizarLocalizadorCita,
  onRetirarCita,
  onConsultarVigente,
  onRecargar,
  estiloExportacion = "APA_7",
  zoom = 100,
  bloqueActivoId: _bloqueActivoId = null,
  alEnfocarBloque,
  alCambiarCursor,
  fuentes = [],
  margenPx = 64,
  alCambiarMargenPx,
  tituloCortoApa,
  alCambiarTituloCortoApa,
  subtituloIeee,
  alCambiarSubtituloIeee,
  hojaBlancaEnOscuro = false,
  alAbrirAsistenteIA,
  alCambiarTotalPaginas,
  onLimpiarPuntoCero,
  limpiandoPuntoCero = false,
  bloqueMejorandoId = null,
  onMejorarParrafoIA,
}: {
  errorLocal: string | null
  aviso: string | null
  documentoDesactualizado: boolean
  documentoServidor: DocumentoCapitulo | null
  cargado: CapituloCargado | null
  borrador: ArbolContenidoCapitulo | null
  modoSoloLectura: boolean
  modoDocumento: ModoDocumento
  rol: ResumenProyecto["role"]
  proyecto?: ResumenProyecto
  usuario?: UsuarioSesion | null
  paginasEstimadas?: number
  versionDom?: number
  refFormatoTexto?: RefObject<ControlFormatoTexto | null>
  detalleInstantanea: DetalleInstantaneaCapituloAPI | null
  citasPorBloque: Map<string, CitaParaGuardar[]>
  editable: boolean
  ocupado: boolean
  alEstablecerBloque: (
    idBloque: string,
    actualizacionLocal: (bloque: BloqueCapitulo) => BloqueCapitulo,
  ) => void
  alReemplazarBloques?: (bloques: BloqueCapitulo[]) => void
  onAgregarParrafo: () => void
  onMoverBloque: (indice: number, desplazamientoCambio: -1 | 1) => void
  onQuitarBloque: (idBloque: string) => void
  onInsertarCita: (idBloque: string, indiceUtf16: number | null) => void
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
  onRetirarCita: (idGrupo: string) => void
  onConsultarVigente: () => void
  onRecargar: () => void
  estiloExportacion?: EstiloExportacion
  zoom?: number
  bloqueActivoId?: string | null
  alEnfocarBloque?: (idBloque: string) => void
  alCambiarCursor?: (idBloque: string, offsetUtf16: number) => void
  fuentes?: DocumentoFuente[] | null
  margenPx?: number
  alCambiarMargenPx?: (px: number) => void
  tituloCortoApa?: string
  alCambiarTituloCortoApa?: (texto: string) => void
  subtituloIeee?: string
  alCambiarSubtituloIeee?: (texto: string) => void
  hojaBlancaEnOscuro?: boolean
  alAbrirAsistenteIA?: () => void
  alCambiarTotalPaginas?: (total: number) => void
  onLimpiarPuntoCero?: () => void
  limpiandoPuntoCero?: boolean
  bloqueMejorandoId?: string | null
  onMejorarParrafoIA?: (
    idBloque: string,
    texto: string,
    modo: "expand" | "polish",
  ) => void
}) {
  const [paginasDomReales, establecerPaginasDomReales] =
    useState<number | null>(null)
  useEffect(() => {
    establecerPaginasDomReales(null)
  }, [cargado?.documento.chapter_no, cargado?.documento.revision_id])
  const totalPaginasMostradas = paginasDomReales ?? paginasEstimadas
  useEffect(() => {
    alCambiarTotalPaginas?.(totalPaginasMostradas)
  }, [totalPaginasMostradas, alCambiarTotalPaginas])

  function dividirMarkdownEnHojas(
    markdown: string,
    palabrasPorHoja: number,
  ): string[] {
    const secciones = markdown
      .split(/\n{2,}/)
      .filter((s) => s.trim().length > 0)
    if (secciones.length === 0) return [markdown]
    const hojas: string[] = []
    let actual: string[] = []
    let palabras = 0
    for (const sec of secciones) {
      const cnt = sec.trim().split(/\s+/).length
      if (actual.length > 0 && palabras + cnt > palabrasPorHoja) {
        hojas.push(actual.join("\n\n"))
        actual = [sec]
        palabras = cnt
      } else {
        actual.push(sec)
        palabras += cnt
      }
    }
    if (actual.length > 0) hojas.push(actual.join("\n\n"))
    return hojas
  }

  const referenciasCongeladas = useMemo(
    () => construirMapaReferenciasCongeladas(cargado),
    [cargado],
  )
  const referenciasRenderizadas =
    modoDocumento !== "borrador" && detalleInstantanea
      ? construirReferenciasDesdeInstantanea(
          detalleInstantanea,
          fuentes,
          estiloExportacion,
        )
      : construirReferenciasOrdenadas({
          bloques: borrador?.blocks ?? [],
          citasPorBloque,
          fuentes,
          referenciasCongeladas,
          estilo: estiloExportacion,
        })
  const tituloProyectoCorto = (proyecto?.title || proyecto?.name || "TESIS")
    .toUpperCase()
    .slice(0, 48)
  const autorPredeterminado =
    usuario?.display_name?.trim() || usuario?.email || "Tesista"
  const tituloCapituloActual = cargado
    ? TITULOS_CAPITULO[cargado.documento.chapter_no] ||
      proyecto?.title ||
      proyecto?.name ||
      ""
    : ""
  const hojasLecturaInstantanea: Array<{
    bloques?: BloqueCapitulo[]
    markdown?: string
  }> =
    modoDocumento !== "borrador" && detalleInstantanea
      ? detalleInstantanea.content_tree?.blocks.length
        ? paginarBloques(
            detalleInstantanea.content_tree.blocks,
            estiloExportacion === "IEEE" ? 480 : 250,
          ).map((bloques) => ({ bloques }))
        : dividirMarkdownEnHojas(
            detalleInstantanea.content_md,
            estiloExportacion === "IEEE" ? 480 : 250,
          ).map((markdown) => ({ markdown }))
      : []
  return (
    <section className="documento-area">
      <div className="word-ruler" aria-label="Regla de márgenes de página">
        <div className="word-ruler-ticks" aria-hidden="true" />
        <label className="word-ruler-margen">
          <span>Margen: {margenPx}px</span>
          <input
            type="range"
            min={36}
            max={96}
            step={4}
            value={margenPx}
            onChange={(e) => alCambiarMargenPx?.(Number(e.target.value))}
            aria-label="Ajustar margen horizontal de página"
          />
        </label>
      </div>
      {errorLocal && (
        <div className="aviso aviso-error" role="alert">
          {errorLocal}
          <span className="editor-recuperacion">
            <button
              className="boton boton-secundario"
              disabled={ocupado}
              onClick={onConsultarVigente}
            >
              Consultar versión vigente
            </button>
            <button
              className="boton boton-secundario"
              disabled={ocupado}
              onClick={onRecargar}
            >
              Recargar y descartar borrador
            </button>
          </span>
        </div>
      )}
      {aviso && (
        <div className="aviso" role="status">
          {aviso}
        </div>
      )}
      {documentoDesactualizado && (
        <div className="aviso">
          El documento se creó con un estado anterior del proyecto. Revisa su
          contenido antes de guardarlo.
        </div>
      )}
      {cargado && modoDocumento !== "borrador" && !detalleInstantanea && (
        <section className="documento-version-vacia" role="status">
          <strong>
            {modoDocumento === "enviado"
              ? "No hay una versión enviada al asesor"
              : "No hay una instantánea para mostrar"}
          </strong>
          <p>
            {modoDocumento === "enviado"
              ? "Cuando envíes este capítulo, la versión enviada aparecerá aquí."
              : "Cuando exista una instantánea de este capítulo, podrás consultarla aquí."}
          </p>
        </section>
      )}
      {cargado?.documento.chapter_no === 1 &&
        cargado.documento.has_legacy_punto_cero && (
          <div
            className="aviso"
            role="region"
            aria-label="Limpieza opcional de Punto 0"
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "10px",
              flexWrap: "wrap",
            }}
          >
            <span>
              {editable
                ? "Esta hoja conserva bloques antiguos de selección de tema (P01–P04). Puedes retirarlos en 1 clic para que el Capítulo 1 inicie limpio desde la Introducción (P05)."
                : "Esta hoja conserva bloques antiguos de Punto 0 (P01–P04) de una versión previa. Al exportar en formato oficial UTP se excluyen automáticamente; si deseas quitarlos también de esta vista, reabre el capítulo en borrador."}
            </span>
            {editable && onLimpiarPuntoCero && (
              <button
                type="button"
                className="ed-btn ed-btn-ghost"
                disabled={limpiandoPuntoCero || ocupado}
                onClick={onLimpiarPuntoCero}
              >
                {limpiandoPuntoCero
                  ? "Limpiando…"
                  : "Limpiar borrador de Punto 0 de esta hoja"}
              </button>
            )}
          </div>
        )}
      {!cargado && !errorLocal && (
        <article
          className="hoja hoja-continua hoja-paginada-separada hoja-estilo-apa"
          aria-busy="true"
          aria-label="Cargando capítulo"
        >
          <div style={{ padding: "0 12px" }}><IndicadorCarga>Cargando capítulo…</IndicadorCarga></div>
          <div style={{ display: "grid", gap: "14px", padding: "28px 12px" }}>
            <div
              style={{
                height: "22px",
                width: "55%",
                borderRadius: "6px",
                background: "var(--ed-border, #e7e7e7)",
                opacity: 0.7,
              }}
            />
            <div
              style={{
                height: "14px",
                width: "95%",
                borderRadius: "6px",
                background: "var(--ed-border, #e7e7e7)",
                opacity: 0.5,
              }}
            />
            <div
              style={{
                height: "14px",
                width: "88%",
                borderRadius: "6px",
                background: "var(--ed-border, #e7e7e7)",
                opacity: 0.5,
              }}
            />
            <div
              style={{
                height: "14px",
                width: "92%",
                borderRadius: "6px",
                background: "var(--ed-border, #e7e7e7)",
                opacity: 0.5,
              }}
            />
            <div
              style={{
                height: "14px",
                width: "68%",
                borderRadius: "6px",
                background: "var(--ed-border, #e7e7e7)",
                opacity: 0.4,
              }}
            />
          </div>
        </article>
      )}
      {cargado &&
        borrador &&
        modoDocumento !== "borrador" &&
        detalleInstantanea && (
          <div className="hojas-separadas-lectura">
            {hojasLecturaInstantanea.map((pagina, idxHoja) => (
              <article
                key={`hoja-lectura-${idxHoja + 1}`}
                className={`hoja hoja-paginada-separada ${
                  estiloExportacion === "IEEE"
                    ? "hoja-estilo-ieee"
                    : "hoja-estilo-apa"
                } ${
                  hojaBlancaEnOscuro ? "hoja-blanca-forzada" : ""
                } solo-lectura`}
                style={
                  {
                    ...(zoom !== 100 ? { zoom: `${zoom}%` } : {}),
                    "--hoja-margen-x": `${margenPx}px`,
                    paddingLeft: "var(--hoja-margen-x)",
                    paddingRight: "var(--hoja-margen-x)",
                  } as CSSProperties
                }
              >
                {idxHoja === 0 && (
                  <div className="franja-solo-lectura">
                    {modoDocumento === "enviado"
                      ? "Versión enviada: solo lectura"
                      : "Instantánea histórica: solo lectura"}
                  </div>
                )}
                <header
                  className={
                    estiloExportacion === "IEEE"
                      ? "hoja-cabecera-ieee"
                      : "hoja-cabecera-apa"
                  }
                >
                  {estiloExportacion === "IEEE" ? (
                    <>
                      <span className="hoja-etiqueta-formato">
                        IEEE TRANS. / FORMATO DOBLE COLUMNA
                      </span>
                      {idxHoja === 0 && (
                        <strong>
                          Capítulo {cargado.documento.chapter_no}
                          {tituloCapituloActual
                            ? `: ${tituloCapituloActual}`
                            : ""}
                        </strong>
                      )}
                      <span>
                        {subtituloIeee ?? autorPredeterminado} · {idxHoja + 1} /{" "}
                        {hojasLecturaInstantanea.length}
                      </span>
                    </>
                  ) : (
                    <>
                      <span>{tituloCortoApa ?? tituloProyectoCorto}</span>
                      <span>
                        {idxHoja + 1} / {hojasLecturaInstantanea.length}
                      </span>
                    </>
                  )}
                </header>
                <div
                  className={
                    estiloExportacion === "IEEE"
                      ? "hoja-cuerpo-ieee"
                      : "hoja-cuerpo-apa"
                  }
                >
                  {pagina.bloques ? (
                    <RenderBloquesInstantanea bloques={pagina.bloques} />
                  ) : (
                    <RenderProsaMarkdown texto={pagina.markdown ?? ""} />
                  )}
                  {idxHoja === hojasLecturaInstantanea.length - 1 &&
                    referenciasRenderizadas.length > 0 && (
                      <footer className="hoja-referencias-pie">
                        <h4>
                          {estiloExportacion === "IEEE"
                            ? "REFERENCIAS"
                            : "Referencias"}
                        </h4>
                        {referenciasRenderizadas.map((ref) => (
                          <p
                            key={ref.sid}
                            className={
                              estiloExportacion === "APA_7"
                                ? "referencia-apa-sangria"
                                : "referencia-ieee-item"
                            }
                          >
                            {estiloExportacion === "IEEE" ? ref.ieee : ref.apa}
                          </p>
                        ))}
                      </footer>
                    )}
                </div>
                <div className="hoja-pie-final" aria-hidden="true">
                  <span>
                    Página {idxHoja + 1} de {hojasLecturaInstantanea.length}
                  </span>
                </div>
              </article>
            ))}
          </div>
        )}
      {cargado && borrador && modoDocumento === "borrador" && (
        <article
          className={`hoja hoja-continua hoja-paginada-separada ${
            estiloExportacion === "IEEE"
              ? "hoja-estilo-ieee"
              : "hoja-estilo-apa"
          } ${hojaBlancaEnOscuro ? "hoja-blanca-forzada" : ""} ${
            modoSoloLectura ? "solo-lectura" : ""
          }`}
          style={
            {
              ...(zoom !== 100 ? { zoom: `${zoom}%` } : {}),
              "--hoja-margen-x": `${margenPx}px`,
              paddingLeft: "var(--hoja-margen-x)",
              paddingRight: "var(--hoja-margen-x)",
            } as CSSProperties
          }
        >
          {modoSoloLectura && (
            <div className="franja-solo-lectura">
              {rol !== "OWNER"
                ? "El asesor puede consultar el documento, pero no editarlo."
                : "Este capítulo está en estado de solo lectura."}
            </div>
          )}
          <header
            className={
              estiloExportacion === "IEEE"
                ? "hoja-cabecera-ieee"
                : "hoja-cabecera-apa"
            }
          >
            {estiloExportacion === "IEEE" ? (
              <>
                <span className="hoja-etiqueta-formato">
                  IEEE TRANS. / FORMATO DOBLE COLUMNA
                </span>
                <strong>
                  Capítulo {cargado.documento.chapter_no}
                  {tituloCapituloActual ? `: ${tituloCapituloActual}` : ""}
                </strong>
                <input
                  aria-label="Autor y afiliación IEEE"
                  className="cabecera-editable ieee"
                  value={subtituloIeee ?? autorPredeterminado}
                  onChange={(e) => alCambiarSubtituloIeee?.(e.target.value)}
                />
              </>
            ) : (
              <>
                <input
                  aria-label="Título corto APA 7"
                  className="cabecera-editable apa"
                  value={tituloCortoApa ?? tituloProyectoCorto}
                  onChange={(e) => alCambiarTituloCortoApa?.(e.target.value)}
                />
                <span>1 / {totalPaginasMostradas}</span>
              </>
            )}
          </header>
          <div
            className={
              estiloExportacion === "IEEE"
                ? "hoja-cuerpo-ieee"
                : "hoja-cuerpo-apa"
            }
          >
            {borrador.blocks.length === 0 ? (
              <div className="hoja-estado-vacio">
                <div className="hoja-estado-vacio-icono" aria-hidden="true">
                  <svg
                    width="26"
                    height="26"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                    <polyline points="14 2 14 8 20 8" />
                    <line x1="16" y1="13" x2="8" y2="13" />
                    <line x1="16" y1="17" x2="8" y2="17" />
                  </svg>
                </div>
                <h3>
                  Capítulo {cargado.documento.chapter_no} listo para redactar
                </h3>
                <p>
                  {editable
                    ? "Redacta tu primer párrafo directamente en la hoja o solicita un borrador inicial al Asistente IA."
                    : "Este capítulo aún no tiene contenido redactado."}
                </p>
                {editable && (
                  <div className="hoja-estado-vacio-acciones">
                    <button
                      className="ed-btn ed-btn-primary"
                      type="button"
                      onClick={onAgregarParrafo}
                    >
                      Empezar a escribir
                    </button>
                    {alAbrirAsistenteIA && (
                      <button
                        className="ed-btn ed-btn-ghost"
                        type="button"
                        onClick={alAbrirAsistenteIA}
                      >
                        ✦ Redactar con IA
                      </button>
                    )}
                  </div>
                )}
              </div>
            ) : (
              <LienzoContinuo
                claveDocumento={`${cargado.documento.chapter_no}:${cargado.documento.revision_id ?? cargado.documento.document_version}`}
                borrador={borrador}
                citasPorBloque={citasPorBloque}
                fuentes={fuentes}
                referenciasCongeladas={referenciasCongeladas}
                estiloExportacion={estiloExportacion}
                editable={editable}
                versionDom={versionDom}
                refFormatoTexto={refFormatoTexto}
                margenPx={margenPx}
                encabezadoPagina={tituloCortoApa ?? tituloProyectoCorto}
                etiquetaSubtituloIeee={subtituloIeee ?? autorPredeterminado}
                alCambiarPaginasReales={establecerPaginasDomReales}
                alCambiarBloques={(nuevos) => alReemplazarBloques?.(nuevos)}
                alCambiarBloqueCursor={alEnfocarBloque}
                alCambiarCursor={alCambiarCursor}
                onInsertarCita={onInsertarCita}
                onInsertarCitaDirecta={onInsertarCitaDirecta}
                onActualizarLocalizadorCita={onActualizarLocalizadorCita}
                onRetirarCita={onRetirarCita}
                bloqueMejorandoId={bloqueMejorandoId}
                onMejorarParrafoIA={onMejorarParrafoIA}
              />
            )}
            {referenciasRenderizadas.length > 0 && (
              <footer className="hoja-referencias-pie">
                <h4>
                  {estiloExportacion === "IEEE" ? "REFERENCIAS" : "Referencias"}
                </h4>
                {referenciasRenderizadas.map((ref) => (
                  <p
                    key={ref.sid}
                    className={
                      estiloExportacion === "APA_7"
                        ? "referencia-apa-sangria"
                        : "referencia-ieee-item"
                    }
                  >
                    {estiloExportacion === "IEEE" ? ref.ieee : ref.apa}
                  </p>
                ))}
              </footer>
            )}
          </div>
          <div className="hoja-pie-final" aria-hidden="true">
            <span>
              Página {totalPaginasMostradas} de {totalPaginasMostradas}
            </span>
          </div>
        </article>
      )}
      {documentoServidor && cargado && (
        <PanelComparacion
          documentoServidor={documentoServidor}
          cargado={cargado}
          borrador={borrador}
        />
      )}
    </section>
  )
}
