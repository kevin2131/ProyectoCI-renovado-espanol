import type { ArbolContenidoCapitulo } from "../../api/tipos"
import type { EstiloExportacion } from "../../api/exportaciones"
import { Icono, IndicadorCarga } from "../base"
import { etiquetaPorEstado } from "./etiquetas"
import type { CapituloCargado, ModoDocumento, GuardadoPendiente } from "./tipos"

export type TipoEstiloBloque = "paragraph" | "heading_1" | "heading_2" | "heading_3" | "blockquote" | "code_block" | "bullet_list" | "ordered_list"

/** Barra de título y toolbar del editor: selector de modo del documento,
 * formato continuo estilo Google Docs, estilo académico (APA 7 / IEEE 2 col.),
 * conteo de palabras, zoom y plegado de paneles. */
export function BarraSuperior({
  numeroCapitulo,
  cargado,
  modoDocumento,
  onAbrirModo,
  estadoGuardadoTexto,
  panelIzquierdoAbierto,
  onAlternarIzquierdo,
  panelDerechoAbierto,
  onAlternarDerecho,
  puedeEditar,
  ocupado,
  borrador,
  guardando,
  pendiente,
  necesitaGuardado,
  onAgregarBloque,
  onGuardar,
  estiloExportacion,
  alCambiarEstiloExportacion,
  zoom: _zoom,
  alCambiarZoom: _alCambiarZoom,
  alExportarDocx,
  puedeExportar,
  alAbrirAsistente,
  tipoBloqueActivo = "paragraph",
  alCambiarTipoBloqueActivo,
  alAplicarFormatoInline,
  familiaFuente,
  familiasFuente,
  fuentesRecientes,
  tamanoFuente,
  cargandoFuentes,
  alCambiarFamiliaFuente,
  alCambiarTamanoFuente,
  alCargarFuentesLocales,
  alAplicarComando,
  alInsertarCitaActiva,
  alAbrirSelectorArtefactos,
  alAlternarBuscar,
  alSintetizarProsa,
  sintetizandoProsa = false,
  alEnviarRevision,
  enviandoRevision = false,
  puedeEnviarRevision = false,
  cantidadPalabras: _cantidadPalabras = 0,
  paginasEstimadas: _paginasEstimadas = 1,
}: {
  numeroCapitulo: number | null
  cargado: CapituloCargado | null
  modoDocumento: ModoDocumento
  onAbrirModo: (modo: ModoDocumento) => void
  estadoGuardadoTexto: string
  panelIzquierdoAbierto: boolean
  onAlternarIzquierdo: () => void
  panelDerechoAbierto: boolean
  onAlternarDerecho: () => void
  puedeEditar: boolean
  ocupado: boolean
  borrador: ArbolContenidoCapitulo | null
  guardando: boolean
  pendiente: GuardadoPendiente | null
  necesitaGuardado: boolean
  onAgregarBloque: (
    tipoLocalParametro: "heading" | "paragraph" | "blockquote" | "code_block" | "bullet_list" | "ordered_list",
  ) => void
  onGuardar: () => void
  estiloExportacion: EstiloExportacion
  alCambiarEstiloExportacion: (estilo: EstiloExportacion) => void
  zoom: number
  alCambiarZoom: (zoom: number) => void
  alExportarDocx: () => void
  puedeExportar: boolean
  alAbrirAsistente?: () => void
  tipoBloqueActivo?: TipoEstiloBloque
  alCambiarTipoBloqueActivo?: (tipo: TipoEstiloBloque) => void
  alAplicarFormatoInline?: (marcador: "**" | "*" | "`" | "==") => void
  familiaFuente?: string
  familiasFuente?: string[]
  fuentesRecientes?: string[]
  tamanoFuente?: number
  cargandoFuentes?: boolean
  alCambiarFamiliaFuente?: (familia: string) => void
  alCambiarTamanoFuente?: (tamano: number) => void
  alCargarFuentesLocales?: () => void
  alAplicarComando?: (comando: "undo" | "redo") => void
  alInsertarCitaActiva?: () => void
  alAbrirSelectorArtefactos?: (tipo: "data_table" | "figure") => void
  alAlternarBuscar?: () => void
  alSintetizarProsa?: () => void
  sintetizandoProsa?: boolean
  alEnviarRevision?: () => void
  enviandoRevision?: boolean
  puedeEnviarRevision?: boolean
  cantidadPalabras?: number
  paginasEstimadas?: number
}) {
  return (
    <>
      <div className="editor-barra-titulo">
        <div>
          <b>
            {numeroCapitulo !== null ? `Capítulo ${numeroCapitulo}` : "Editor"}
          </b>
          {cargado && (
            <span>
              Versión {cargado.documento.document_version} ·{" "}
              {etiquetaPorEstado[cargado.estado.status] ??
                cargado.estado.status}
            </span>
          )}
          <div className="documento-modos">
            <button
              className={modoDocumento === "borrador" ? "activo" : ""}
              onClick={() => onAbrirModo("borrador")}
            >
              Borrador editable
            </button>
            <button
              className={modoDocumento === "enviado" ? "activo" : ""}
              onClick={() => onAbrirModo("enviado")}
            >
              Enviada al asesor
            </button>
            <button
              className={modoDocumento === "instantanea" ? "activo" : ""}
              onClick={() => onAbrirModo("instantanea")}
            >
              Instantánea
            </button>
          </div>
        </div>
        <div className="documento-estado">
          <span className="guardar-punto" />
          {estadoGuardadoTexto}
        </div>
      </div>
      <div className="editor-barra-herramientas">
        <div
          className="editor-toolbar-group editor-toolbar-group-navigation"
          role="group"
          aria-label="Paneles de navegación"
        >
          <button
            className="barra-herramientas-etiqueta"
            onClick={onAlternarIzquierdo}
            aria-label="Plegar panel izquierdo"
            title={
              panelIzquierdoAbierto
                ? "Ocultar navegación"
                : "Mostrar navegación"
            }
          >
            <Icono nombre="biblioteca" tamano={16} />
          </button>
          <button
            className="barra-herramientas-etiqueta"
            onClick={onAlternarDerecho}
            aria-label="Plegar panel derecho"
            title={
              panelDerechoAbierto ? "Ocultar asistencia" : "Mostrar asistencia"
            }
          >
            <Icono nombre="destello" tamano={16} />
          </button>
          <span className="editor-toolbar-caption" aria-hidden="true">
            Paneles
          </span>
        </div>
        {puedeEditar && (
          <>
            {alAplicarComando && (
              <div
                className="editor-toolbar-group editor-toolbar-group-history"
                role="group"
                aria-label="Historial"
              >
                <button
                  type="button"
                  className="boton-formato-inline"
                  disabled={ocupado}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => alAplicarComando("undo")}
                  title="Deshacer (Ctrl+Z)"
                  aria-label="Deshacer"
                >
                  ↶
                </button>
                <button
                  type="button"
                  className="boton-formato-inline"
                  disabled={ocupado}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => alAplicarComando("redo")}
                  title="Rehacer (Ctrl+Y)"
                  aria-label="Rehacer"
                >
                  ↷
                </button>
                <span className="editor-toolbar-caption" aria-hidden="true">
                  Historial
                </span>
              </div>
            )}
            {(alAplicarFormatoInline || alAplicarComando) && (
              <div
                className="editor-toolbar-group editor-toolbar-group-text"
                role="group"
                aria-label="Formato del texto"
              >
                {alAplicarFormatoInline && (
                  <>
                    <button
                      type="button"
                      className="boton-formato-inline"
                      disabled={ocupado}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => alAplicarFormatoInline("**")}
                      title="Negrita (**texto**)"
                      aria-label="Negrita"
                    >
                      <strong>B</strong>
                    </button>
                    <button
                      type="button"
                      className="boton-formato-inline"
                      disabled={ocupado}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => alAplicarFormatoInline("*")}
                      title="Cursiva (*texto*)"
                      aria-label="Cursiva"
                    >
                      <em>I</em>
                    </button>
                    <button
                      type="button"
                      className="boton-formato-inline"
                      disabled={ocupado}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => alAplicarFormatoInline("`")}
                      title="Código en línea"
                      aria-label="Código en línea"
                    >
                      <code>&lt;/&gt;</code>
                    </button>
                    <button
                      type="button"
                      className="boton-formato-inline boton-formato-resaltar"
                      disabled={ocupado}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => alAplicarFormatoInline("==")}
                      title="Resaltar texto seleccionado (==texto==)"
                      aria-label="Resaltar texto"
                    >
                      A
                    </button>
                  </>
                )}
                <span className="editor-toolbar-caption" aria-hidden="true">
                  Fuente
                </span>
              </div>
            )}
            {(alCambiarFamiliaFuente || alCambiarTamanoFuente) && (
              <div
                className="editor-toolbar-group editor-toolbar-group-fonts"
                role="group"
                aria-label="Familia y tamaño de fuente"
              >
                {alCambiarFamiliaFuente && (
                  <>
                    <select
                      className="editor-selector-familia-fuente"
                      aria-label="Familia de fuente"
                      title="Aplicar fuente al texto seleccionado o al texto que escribas desde el cursor"
                      value={familiaFuente ?? "Arial"}
                      disabled={ocupado}
                      onChange={(evento) =>
                        alCambiarFamiliaFuente(evento.target.value)
                      }
                    >
                      <option value={familiaFuente ?? "Arial"} style={{ fontFamily: familiaFuente }}>
                        {familiaFuente ?? "Arial"}
                      </option>
                      {(fuentesRecientes ?? []).length > 0 && (
                        <optgroup label="Recientes">
                          {(fuentesRecientes ?? [])
                            .filter((fuente) => fuente !== familiaFuente)
                            .map((fuente) => (
                            <option key={`reciente-${fuente}`} value={fuente} style={{ fontFamily: fuente }}>
                              {fuente}
                            </option>
                          ))}
                        </optgroup>
                      )}
                      {(familiasFuente ?? []).length > 0 && (
                        <optgroup label="Fuentes del equipo">
                          {(familiasFuente ?? [])
                            .filter((fuente) =>
                              fuente !== familiaFuente &&
                              !(fuentesRecientes ?? []).includes(fuente),
                            )
                            .map((fuente) => (
                              <option key={fuente} value={fuente} style={{ fontFamily: fuente }}>
                                {fuente}
                              </option>
                            ))}
                        </optgroup>
                      )}
                    </select>
                    {alCargarFuentesLocales && (
                      <button
                        type="button"
                        className="editor-cargar-fuentes"
                        aria-label="Cargar fuentes instaladas en este equipo"
                        title="Consultar las fuentes instaladas; el navegador puede solicitar permiso"
                        disabled={ocupado || cargandoFuentes}
                        onMouseDown={(evento) => evento.preventDefault()}
                        onClick={alCargarFuentesLocales}
                      >
                        {cargandoFuentes ? "…" : "↻"}
                      </button>
                    )}
                  </>
                )}
                {alCambiarTamanoFuente && (
                  <select
                    className="editor-selector-tamano-fuente"
                    aria-label="Tamaño de fuente en puntos"
                    title="Aplicar tamaño al texto seleccionado o al texto que escribas desde el cursor"
                    value={String(tamanoFuente ?? 12)}
                    disabled={ocupado}
                    onChange={(evento) =>
                      alCambiarTamanoFuente(Number(evento.target.value))
                    }
                  >
                    {[8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 36, 48, 72].map((tamano) => (
                      <option key={tamano} value={tamano}>{tamano}</option>
                    ))}
                  </select>
                )}
                <span className="editor-toolbar-caption" aria-hidden="true">
                  Tipografía
                </span>
              </div>
            )}
            <div
              className="editor-toolbar-group editor-toolbar-group-paragraph"
              role="group"
              aria-label="Párrafo"
            >
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                disabled={
                  ocupado ||
                  !borrador ||
                  (!alCambiarTipoBloqueActivo && borrador.blocks.length >= 1000)
                }
                onClick={() =>
                  alCambiarTipoBloqueActivo
                    ? alCambiarTipoBloqueActivo(
                        tipoBloqueActivo === "bullet_list"
                          ? "paragraph"
                          : "bullet_list",
                      )
                    : onAgregarBloque("bullet_list")
                }
                title="Aplicar o quitar viñetas al bloque activo"
                aria-label="Lista con viñetas"
              >
                <span
                  className="editor-toolbar-command-icon"
                  aria-hidden="true"
                >
                  •
                </span>
              </button>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                disabled={
                  ocupado ||
                  !borrador ||
                  (!alCambiarTipoBloqueActivo && borrador.blocks.length >= 1000)
                }
                onClick={() =>
                  alCambiarTipoBloqueActivo
                    ? alCambiarTipoBloqueActivo(
                        tipoBloqueActivo === "ordered_list"
                          ? "paragraph"
                          : "ordered_list",
                      )
                    : onAgregarBloque("ordered_list")
                }
                title="Aplicar o quitar numeración al bloque activo"
                aria-label="Lista numerada"
              >
                <span
                  className="editor-toolbar-command-icon"
                  aria-hidden="true"
                >
                  1.
                </span>
              </button>
              <span className="editor-toolbar-caption" aria-hidden="true">
                Párrafo
              </span>
            </div>
            {alCambiarTipoBloqueActivo && (
              <div
                className="editor-toolbar-group editor-toolbar-group-styles"
                role="group"
                aria-label="Estilos"
              >
                <select
                  aria-label="Estilo de bloque"
                  className="editor-selector-estilo-bloque"
                  disabled={ocupado}
                  value={tipoBloqueActivo}
                  onChange={(e) =>
                    alCambiarTipoBloqueActivo(
                      e.target.value as TipoEstiloBloque,
                    )
                  }
                >
                  <option value="paragraph">Texto normal</option>
                  <option value="heading_1">Título 1</option>
                  <option value="heading_2">Título 2</option>
                  <option value="heading_3">Título 3</option>
                  <option value="blockquote">Cita textual</option>
                  <option value="code_block">Bloque código</option>
                  <option value="bullet_list">Lista con viñetas</option>
                  <option value="ordered_list">Lista numerada</option>
                </select>
                <span className="editor-toolbar-caption" aria-hidden="true">
                  Estilos
                </span>
              </div>
            )}
            <div
              className="editor-toolbar-group editor-toolbar-group-insert"
              role="group"
              aria-label="Insertar contenido"
            >
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                disabled={
                  ocupado || !borrador || borrador.blocks.length >= 1000
                }
                onClick={() => onAgregarBloque("paragraph")}
                title="Insertar un párrafo después del bloque activo"
                aria-label="Insertar párrafo"
              >
                <span
                  className="editor-toolbar-command-icon"
                  aria-hidden="true"
                >
                  ¶
                </span>
              </button>
              {alInsertarCitaActiva &&
                (() => {
                  const hayParrafo = Boolean(
                    borrador?.blocks.some((b) => b.type === "paragraph"),
                  )
                  return (
                    <button
                      type="button"
                      onMouseDown={(e) => e.preventDefault()}
                      disabled={ocupado || !hayParrafo}
                      onClick={alInsertarCitaActiva}
                      aria-label="Insertar cita"
                      title={
                        hayParrafo
                          ? "Anclar cita en el párrafo activo"
                          : "Agrega o abre un párrafo antes de insertar una cita"
                      }
                    >
                      <span
                        className="editor-toolbar-command-icon"
                        aria-hidden="true"
                      >
                        “
                      </span>
                    </button>
                  )
                })()}
              {alAbrirSelectorArtefactos && (
                <>
                  <button
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    disabled={ocupado}
                    onClick={() => alAbrirSelectorArtefactos("data_table")}
                    title="Insertar tabla de Datos y figuras"
                    aria-label="Insertar tabla"
                  >
                    <span
                      className="editor-toolbar-command-icon"
                      aria-hidden="true"
                    >
                      ▦
                    </span>
                  </button>
                  <button
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    disabled={ocupado}
                    onClick={() => alAbrirSelectorArtefactos("figure")}
                    title="Insertar figura de Datos y figuras"
                    aria-label="Insertar figura"
                  >
                    <span
                      className="editor-toolbar-command-icon"
                      aria-hidden="true"
                    >
                      ▧
                    </span>
                  </button>
                </>
              )}
              <span className="editor-toolbar-caption" aria-hidden="true">
                Insertar
              </span>
            </div>
            {alAlternarBuscar && (
              <div
                className="editor-toolbar-group editor-toolbar-group-edit"
                role="group"
                aria-label="Edición"
              >
                <button
                  type="button"
                  disabled={ocupado}
                  onClick={alAlternarBuscar}
                  title="Buscar y reemplazar en el capítulo"
                  aria-label="Buscar y reemplazar"
                >
                  <span
                    className="editor-toolbar-command-icon"
                    aria-hidden="true"
                  >
                    ⌕
                  </span>
                </button>
                <span className="editor-toolbar-caption" aria-hidden="true">
                  Edición
                </span>
              </div>
            )}
          </>
        )}
        <div
          className="editor-toolbar-group editor-toolbar-group-document"
          role="group"
          aria-label="Documento"
        >
          <label className="editor-formato-eleccion" title="Formato académico">
            <select
              aria-label="Formato académico"
              value={estiloExportacion}
              onChange={(evento) =>
                alCambiarEstiloExportacion(
                  evento.target.value as EstiloExportacion,
                )
              }
            >
              <option value="APA_7">APA 7 · 1 col.</option>
              <option value="IEEE">IEEE · 2 col.</option>
            </select>
          </label>
          <button
            type="button"
            onClick={() => window.print()}
            title="Imprimir o guardar como PDF desde el navegador"
            aria-label="Imprimir o guardar como PDF"
          >
            {guardando ? <IndicadorCarga /> : <Icono nombre="documento" tamano={16} />}
          </button>
          <button
            type="button"
            disabled={!puedeExportar || ocupado}
            onClick={alExportarDocx}
            aria-label="Exportar documento DOCX"
            title={
              puedeExportar
                ? "Exporta la revisión guardada con el estilo elegido"
                : "Guarda los cambios locales antes de exportar"
            }
          >
            <Icono nombre="descargar" tamano={16} />
          </button>
          <span className="editor-toolbar-caption" aria-hidden="true">
            Documento
          </span>
        </div>
        {(alAbrirAsistente || (puedeEditar && alSintetizarProsa)) && (
          <div
            className="editor-toolbar-group editor-toolbar-group-assist"
            role="group"
            aria-label="Asistencia de redacción"
          >
            {alAbrirAsistente && (
              <button
                className="boton boton-secundario"
                type="button"
                onClick={alAbrirAsistente}
                aria-label="Abrir borrador IA"
                title="Abrir generador asistido con revisión humana obligatoria"
              >
                <Icono nombre="destello" tamano={15} />
              </button>
            )}
            {puedeEditar && alSintetizarProsa && (
              <button
                className="boton boton-secundario"
                type="button"
                disabled={
                  ocupado || sintetizandoProsa || !borrador?.blocks.length
                }
                onClick={alSintetizarProsa}
                aria-label={
                  sintetizandoProsa ? "Sintetizando prosa" : "Sintetizar prosa"
                }
                title="Consolida este capítulo en prosa académica continua (160–220 palabras/párrafo) sin códigos internos"
              >
                <Icono nombre="editar" tamano={15} />
              </button>
            )}
            <span className="editor-toolbar-caption" aria-hidden="true">
              Asistencia
            </span>
          </div>
        )}
        <div
          className="editor-toolbar-group editor-toolbar-group-save"
          role="group"
          aria-label="Guardar y enviar"
        >
          <button
            className="boton boton-principal"
            disabled={ocupado || !puedeEditar || !necesitaGuardado}
            onClick={onGuardar}
            aria-label={
              guardando
                ? "Guardando versión"
                : pendiente
                  ? "Reintentar guardado"
                  : "Guardar versión"
            }
            title={
              guardando
                ? "Guardando versión"
                : pendiente
                  ? "Reintentar guardado"
                  : "Guardar versión"
            }
          >
            <Icono nombre="documento" tamano={16} />
          </button>
          {alEnviarRevision && puedeEnviarRevision && (
            <button
              type="button"
              className="boton boton-secundario"
              disabled={ocupado || enviandoRevision || necesitaGuardado}
              onClick={alEnviarRevision}
              aria-label={
                enviandoRevision ? "Enviando a revisión" : "Enviar a revisión"
              }
              title={
                necesitaGuardado
                  ? "Guarda los cambios antes de enviar a revisión"
                  : "Enviar este capítulo al asesor para revisión"
              }
            >
              {enviandoRevision ? <IndicadorCarga /> : <Icono nombre="comentario" tamano={16} />}
            </button>
          )}
          <span className="editor-toolbar-caption" aria-hidden="true">
            Revisión
          </span>
        </div>
      </div>
    </>
  )
}
