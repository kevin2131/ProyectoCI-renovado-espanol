import { useCallback, useEffect, useMemo, useState } from "react"
import { ErrorAPI } from "../api/cliente"
import {
  obtenerTrabajoDocumento,
  indexarPasajesFuente,
  listarExtractosFuente,
  listarSegmentosFuente,
  listarFuentes,
  cargarFuente,
} from "../api/fuentes"
import type {
  TrabajoDocumento,
  ResumenProyecto,
  DocumentoFuente,
  ExtractoFuente,
  SegmentoFuente,
} from "../api/tipos"
import { Boton, Icono, IndicadorCarga, InsigniaEstado } from "./base"
import { etiquetaVerificacion } from "./VistaEditor"
import { PanelImportar } from "./fuentes/PanelImportar"
import { PanelPasajes } from "./fuentes/PanelPasajes"
import { PanelZotero } from "./fuentes/PanelZotero"

function etiquetaProcedencia(f: DocumentoFuente): string {
  if (f.kind === "UPLOAD") return f.original_filename ? `Carga local · ${f.original_filename}` : "Carga local"
  if (f.record_provider) return `Registro externo · ${f.record_provider}`
  return "Registro externo"
}

export function VistaFuentes({
  proyecto,
  tokenCsrf,
  alNoAutorizado,
  alPerderAcceso,
}: {
  proyecto: ResumenProyecto
  tokenCsrf: string
  alNoAutorizado: () => void
  alPerderAcceso: () => void
}) {
  const [fuentes, establecerFuentes] = useState<DocumentoFuente[] | null>(null)
  const [cargando, establecerCargando] = useState(true)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [filtro, establecerFiltro] = useState("")
  const [seleccionada, establecerSeleccionada] = useState<DocumentoFuente | null>(null)
  const [extractos, establecerExtractos] = useState<ExtractoFuente[] | null>(null)
  const [segmentos, establecerSegmentos] = useState<SegmentoFuente[] | null>(null)
  const [cargandoExtractos, establecerCargandoExtractos] = useState(false)
  const [trabajoActivo, establecerTrabajoActivo] = useState<TrabajoDocumento | null>(null)
  const [archivoCarga, establecerArchivoCarga] = useState<File | null>(null)
  const [etiquetaCarga, establecerEtiquetaCarga] = useState("")
  const [subiendo, establecerSubiendo] = useState(false)
  const [indexando, establecerIndexando] = useState(false)
  const [trabajoIndexacion, establecerTrabajoIndexacion] = useState<TrabajoDocumento | null>(null)
  const esPropietario = proyecto.role === "OWNER"
  const trabajoIndexacionPermitido = Boolean(
    seleccionada
    && seleccionada.extraction_state !== "NO_TEXT"
    && (seleccionada.excerpt_count > 0 || seleccionada.segment_count > 0)
    && (
      seleccionada.verification_status === "TEXT_CHECKED"
      || seleccionada.verification_status === "OCR_REQUIRED"
    ),
  )

  const recargar = useCallback(async () => {
    establecerCargando(true)
    establecerError(null)
    try {
      const lista = await listarFuentes(proyecto.project_id)
      establecerFuentes(lista)
      establecerSeleccionada((anteriorLocal) => (anteriorLocal ? (lista.find((f) => f.source_id === anteriorLocal.source_id) ?? null) : null))
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
      establecerFuentes(null)
      establecerError(causa instanceof Error ? causa.message : "No se pudo cargar la biblioteca del proyecto.")
    } finally {
      establecerCargando(false)
    }
  }, [proyecto.project_id, alNoAutorizado, alPerderAcceso])

  useEffect(() => {
    void recargar()
  }, [recargar])

  // Sondeo honesto del trabajo de extracción (igual que la biblioteca de respaldo).
  useEffect(() => {
    if (!trabajoActivo || trabajoActivo.status === "SUCCEEDED" || trabajoActivo.status === "FAILED") return
    const temporizador = setInterval(async () => {
      try {
        const actualizado = await obtenerTrabajoDocumento(proyecto.project_id, trabajoActivo.job_id)
        establecerTrabajoActivo(actualizado)
        if (actualizado.status === "SUCCEEDED") {
          establecerAviso("Extracción del documento completada con éxito.")
          void recargar()
        } else if (actualizado.status === "FAILED") {
          establecerError(`Fallo en el trabajo de extracción: ${actualizado.error_message || actualizado.error_code || "Error desconocido"}`)
          void recargar()
        }
      } catch {
        /* error transitorio de sondeo */
      }
    }, 2500)
    return () => clearInterval(temporizador)
  }, [trabajoActivo, proyecto.project_id, recargar])

  // Sondeo del trabajo de indexación de pasajes (kind INDEX).
  useEffect(() => {
    if (!trabajoIndexacion || trabajoIndexacion.status === "SUCCEEDED" || trabajoIndexacion.status === "FAILED") return
    const temporizador = setInterval(async () => {
      try {
        const actualizado = await obtenerTrabajoDocumento(proyecto.project_id, trabajoIndexacion.job_id)
        establecerTrabajoIndexacion(actualizado)
        if (actualizado.status === "SUCCEEDED") {
          establecerAviso("Indexación de pasajes completada: los pasajes ya son consultables.")
          void recargar()
        } else if (actualizado.status === "FAILED") {
          establecerError(`Fallo en la indexación: ${actualizado.error_message || actualizado.error_code || "Error desconocido"}`)
          void recargar()
        }
      } catch {
        /* error transitorio de sondeo */
      }
    }, 2500)
    return () => clearInterval(temporizador)
  }, [trabajoIndexacion, proyecto.project_id, recargar])

  const visibles = useMemo(() => {
    const lista = fuentes ?? []
    const t = filtro.trim().toLowerCase()
    if (!t) return lista
    return lista.filter((f) => {
      const campos = [
        f.title,
        f.display_label,
        f.authors?.join(" "),
        f.publication_year !== null ? String(f.publication_year) : "",
        f.doi,
        f.publication_venue,
        f.record_provider,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
      return campos.includes(t)
    })
  }, [fuentes, filtro])

  const resumen = useMemo(() => {
    const conteo = new Map<DocumentoFuente["verification_status"], number>()
    for (const f of fuentes ?? []) {
      conteo.set(f.verification_status, (conteo.get(f.verification_status) ?? 0) + 1)
    }
    return Array.from(conteo.entries())
  }, [fuentes])

  async function abrir(f: DocumentoFuente) {
    establecerSeleccionada(f)
    establecerExtractos(null)
    establecerSegmentos(null)
    establecerCargandoExtractos(true)
    try {
      const [respuestaExtractos, respuestaSegmentos] = await Promise.all([
        listarExtractosFuente(proyecto.project_id, f.source_id, 1, 50).catch(() => ({ source: f, excerpts: [] })),
        listarSegmentosFuente(proyecto.project_id, f.source_id, 0, 50).catch(() => ({ source: f, segments: [] })),
      ])
      establecerExtractos(respuestaExtractos.excerpts)
      establecerSegmentos(respuestaSegmentos.segments)
    } finally {
      establecerCargandoExtractos(false)
    }
  }

  async function indexarPasajes() {
    const f = seleccionada
    if (!f || indexando || !esPropietario) return
    establecerIndexando(true)
    establecerError(null)
    establecerAviso(null)
    try {
      const trabajo = await indexarPasajesFuente(proyecto.project_id, f.source_id, tokenCsrf)
      establecerTrabajoIndexacion(trabajo)
      establecerAviso("Indexación de pasajes en cola (trabajo del backend).")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo encolar la indexación.")
      }
    } finally {
      establecerIndexando(false)
    }
  }

  async function subir(evento: React.FormEvent) {
    evento.preventDefault()
    if (!archivoCarga) return
    const etiquetaLocal = etiquetaCarga.trim() || archivoCarga.name
    establecerSubiendo(true)
    establecerError(null)
    establecerAviso(null)
    try {
      const respuestaAuxiliar = await cargarFuente(proyecto.project_id, etiquetaLocal, archivoCarga, tokenCsrf)
      establecerAviso(`Archivo subido correctamente (${etiquetaVerificacion(respuestaAuxiliar.verification_status)}).`)
      establecerArchivoCarga(null)
      establecerEtiquetaCarga("")
      if (respuestaAuxiliar.job) establecerTrabajoActivo(respuestaAuxiliar.job)
      void recargar()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al subir el documento.")
    } finally {
      establecerSubiendo(false)
    }
  }

  if (cargando && fuentes === null) {
    return (
      <main className="pagina">
        <div className="estado-pantalla" role="status"><IndicadorCarga>Cargando la biblioteca del proyecto…</IndicadorCarga></div>
      </main>
    )
  }

  return (
    <main className="pagina biblioteca-pagina">
      {resumen.length > 0 ? (
        <div className="biblioteca-resumen">
          <span className="sobretitulo azul">RESUMEN DE LA BIBLIOTECA</span>
          <span>
            {visibles.length === (fuentes ?? []).length
              ? `${(fuentes ?? []).length} fuente${(fuentes ?? []).length === 1 ? "" : "s"}`
              : `${visibles.length} de ${(fuentes ?? []).length} fuentes`}{" "}
            en el proyecto.{" "}
            {resumen
              .map(([estado, n]) => `${etiquetaVerificacion(estado)}: ${n}`)
              .join(" · ")}
          </span>
        </div>
      ) : (
        <div className="biblioteca-resumen">
          <span className="sobretitulo azul">RESUMEN DE LA BIBLIOTECA</span>
          <span>El proyecto aún no tiene fuentes cargadas.</span>
        </div>
      )}

      <div className="pagina-titulo">
        <div>
          <h1>Biblioteca científica</h1>
          <p>Busca, verifica y organiza las fuentes de tu investigación.</p>
        </div>
      </div>

      {errorLocal && <div className="aviso aviso-error" role="alert">{errorLocal}</div>}
      {aviso && <div className="aviso" role="status">{aviso}</div>}

      <PanelZotero
        idProyecto={proyecto.project_id}
        tokenCsrf={tokenCsrf}
        puedeImportar={esPropietario}
        alNoAutorizado={alNoAutorizado}
        alPerderAcceso={alPerderAcceso}
        alImportar={recargar}
      />

      <PanelImportar
        idProyecto={proyecto.project_id}
        tokenCsrf={tokenCsrf}
        puedeImportar={esPropietario}
        alNoAutorizado={alNoAutorizado}
        alImportar={recargar}
      />

      <form className="busqueda-caja" onSubmit={(evento) => evento.preventDefault()}>
        <Icono nombre="biblioteca" tamano={16} />
        <input
          placeholder="Filtrar por título, autor, DOI, publicación o procedencia"
          value={filtro}
          onChange={(evento) => establecerFiltro(evento.target.value)}
        />
        {filtro && (
          <button className="texto-enlace" onClick={() => establecerFiltro("")}>Limpiar filtro</button>
        )}
      </form>

      <form className="carga-caja" onSubmit={subir}>
        <label>
          Etiqueta (opcional)
          <input
            value={etiquetaCarga}
            onChange={(evento) => establecerEtiquetaCarga(evento.target.value)}
            placeholder="Etiqueta visible de la fuente"
          />
        </label>
        <label>
          Documento (PDF)
          <input
            type="file"
            accept=".pdf"
            onChange={(evento) => establecerArchivoCarga(evento.target.files?.[0] ?? null)}
          />
        </label>
        <Boton icono="descargar" deshabilitado={subiendo || !archivoCarga}>
          {subiendo ? <IndicadorCarga>Subiendo…</IndicadorCarga> : "Subir PDF"}
        </Boton>
        {trabajoActivo && trabajoActivo.status !== "SUCCEEDED" && trabajoActivo.status !== "FAILED" && (
          <span className="version-sha" role="status">
            Procesamiento: {trabajoActivo.status} (intentos {trabajoActivo.attempts})
          </span>
        )}
      </form>

      <div className="biblioteca-diseno">
        <section className="resultados-panel">
          <div className="resultados-encabezado">
            <div>
              <h2>Fuentes del proyecto</h2>
              <p>Estados de verificación y localizadores reales del backend</p>
            </div>
          </div>
          {visibles.length === 0 ? (
            <p className="aviso">
              {fuentes && fuentes.length > 0
                ? "Ninguna fuente coincide con el filtro."
                : "Sube un PDF o importa un registro externo para empezar."}
            </p>
          ) : (
            <div className="fuente-tabla">
              <div className="tabla-encabezado">
                <span>Título y autoría</span>
                <span>Año</span>
                <span>Procedencia</span>
                <span>Verificación</span>
              </div>
              {visibles.map((f) => (
                <button
                  className={`tabla-fila ${seleccionada?.source_id === f.source_id ? "seleccionado" : ""}`}
                  key={f.source_id}
                  onClick={() => void abrir(f)}
                >
                  <div>
                    <b>{f.title || f.display_label}</b>
                    <small>
                      {f.authors && f.authors.length > 0
                        ? f.authors.join(", ")
                        : "Autoría no verificada contra portada"}
                    </small>
                  </div>
                  <span>{f.publication_year ?? "—"}</span>
                  <div>
                    <b>{f.kind === "UPLOAD" ? "Carga local" : f.record_provider || "Registro externo"}</b>
                    <small>{f.metadata_origin}</small>
                  </div>
                  <InsigniaEstado>{etiquetaVerificacion(f.verification_status)}</InsigniaEstado>
                </button>
              ))}
            </div>
          )}
        </section>
        <aside className="vista-previa-panel">
          <div className="vista-previa-encabezado">
            <div>
              <span className="pdf-icono">PDF</span>
              <div>
                <b>Vista previa</b>
                <small>
                  {seleccionada
                    ? seleccionada.title || seleccionada.display_label
                    : "Selecciona una fuente de la lista"}
                </small>
              </div>
            </div>
          </div>
          {seleccionada ? (
            <div className="fuente-detalle">
              {!seleccionada.cover_metadata_verified && <p className="aviso" role="status">Metadatos de portada aún no cotejados. {seleccionada.cover_metadata_missing?.length ? `Campos pendientes: ${seleccionada.cover_metadata_missing.join(", ")}.` : ""}</p>}
              {seleccionada.ocr_quality === "NOT_MEASURED" && seleccionada.text_extraction_method === "OCR" && <p className="aviso">Confianza OCR no medida; coteja el texto con la página física.</p>}
              {Boolean(seleccionada.ocr_low_confidence_pages?.length) && <p className="aviso">OCR con confianza baja en páginas físicas {seleccionada.ocr_low_confidence_pages?.join(", ")}; coteja el original.</p>}
              <dl>
                {seleccionada.doi && <div><dt>DOI</dt><dd><code>{seleccionada.doi}</code></dd></div>}
                {seleccionada.publication_venue && <div><dt>Publicación</dt><dd>{seleccionada.publication_venue}</dd></div>}
                {seleccionada.publication_year !== null && <div><dt>Año</dt><dd>{seleccionada.publication_year}</dd></div>}
                <div>
                  <dt>Título verificado contra portada</dt>
                  <dd>{seleccionada.title_verified_against_cover ? "Sí" : "No"}</dd>
                </div>
                {seleccionada.physical_page_count !== null && (
                  <div><dt>Páginas físicas</dt><dd>{seleccionada.physical_page_count}</dd></div>
                )}
                <div><dt>Extractos indexados</dt><dd>{seleccionada.excerpt_count}</dd></div>
                <div><dt>Segmentos</dt><dd>{seleccionada.segment_count}</dd></div>
                {seleccionada.record_url && (
                  <div>
                    <dt>Registro</dt>
                    <dd>
                      <a href={seleccionada.landing_page_url || seleccionada.record_url} target="_blank" rel="noreferrer">
                        Abrir página de la fuente
                      </a>
                    </dd>
                  </div>
                )}
              </dl>

              <div className="fragmento">
                <span className="sobretitulo">INDEXACIÓN Y EXTRACCIÓN</span>
                {esPropietario ? (
                  <Boton
                    variante="secundario"
                    deshabilitado={indexando || !trabajoIndexacionPermitido}
                    title={
                      trabajoIndexacionPermitido
                        ? "Encola la indexación de pasajes de esta fuente (trabajo del backend)"
                        : "La indexación requiere texto extraído (TEXT_CHECKED o páginas disponibles en OCR_REQUIRED)"
                    }
                    onClick={() => void indexarPasajes()}
                  >
                    {indexando
                      ? "Encolando…"
                      : (seleccionada.verification_status === "OCR_REQUIRED" ? "Indexar texto disponible (parcial)" : "Indexar pasajes")}
                  </Boton>
                ) : (
                  <small className="version-sha">
                    La indexación y las acciones de procesamiento son del tesista propietario.
                  </small>
                )}
                {trabajoIndexacion && trabajoIndexacion.status !== "SUCCEEDED" && trabajoIndexacion.status !== "FAILED" && (
                  <small className="version-sha" role="status">
                    Indexación: {trabajoIndexacion.status} (intentos {trabajoIndexacion.attempts})
                  </small>
                )}
              </div>

              <div className="fragmento">
                <span className="sobretitulo">EXTRACTOS CON LOCALIZADOR FÍSICO</span>
                {cargandoExtractos ? (
                  <p className="aviso" role="status"><IndicadorCarga>Cargando extractos…</IndicadorCarga></p>
                ) : extractos === null || extractos.length === 0 ? (
                  <p className="aviso">
                    {seleccionada.verification_status === "OCR_REQUIRED"
                      ? "Este documento requiere OCR: el backend no extrajo texto digital todavía."
                      : seleccionada.verification_status === "PENDING_EXTRACTION"
                        ? "La extracción de texto está pendiente en el backend."
                        : seleccionada.verification_status === "METADATA_CHECKED"
                          ? "Solo hay metadatos verificados: no hay texto completo cargado."
                          : "Sin extractos registrados todavía."}
                  </p>
                ) : (
                  extractos.map((evento) => (
                    <blockquote key={evento.excerpt_id}>
                      <span className="version-sha">Página física {evento.physical_page}</span>
                      <p>«{evento.text}»</p>
                      <span className="version-sha">SHA {evento.text_sha256.slice(0, 12)}…</span>
                    </blockquote>
                  ))
                )}
                {segmentos && segmentos.length > 0 && (
                  <details>
                    <summary className="version-sha">
                      Ver {segmentos.length} segmentos estructurados del documento
                    </summary>
                    {segmentos.map((s) => (
                      <div key={s.segment_id}>
                        <b className="version-sha">#{s.sequence_no} · {s.heading || s.kind}</b>
                        <p>«{s.text}»</p>
                      </div>
                    ))}
                  </details>
                )}
              </div>
            </div>
          ) : (
            <div className="fragmento">
              <p>
                La ubicación y el pasaje aparecen aquí únicamente de fuentes
                reales del proyecto.
              </p>
            </div>
          )}
        </aside>
      </div>

      <PanelPasajes
        idProyecto={proyecto.project_id}
        tokenCsrf={tokenCsrf}
        alNoAutorizado={alNoAutorizado}
        puedeVincular={proyecto.role === "OWNER"}
        puedeRevisar={proyecto.role === "ADVISOR"}
        fuentes={fuentes ?? undefined}
      />
    </main>
  )
}
