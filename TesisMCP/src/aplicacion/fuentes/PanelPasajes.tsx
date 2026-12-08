import { useEffect, useRef, useState } from "react"
import { ErrorAPI } from "../../api/cliente"
import {
  buscarPasajesSemanticos,
  crearVinculoEvidenciaDesdePasaje,
  listarVinculosEvidencia,
  revisarVinculoEvidencia,
  urlPdfOriginal,
} from "../../api/fuentes"
import type { DocumentoFuente, ElementoPasaje, VinculoEvidencia } from "../../api/tipos"
import { Boton, IndicadorCarga } from "../base"

const advertenciaBusqueda =
  "Los resultados son candidatos de recuperación semántica por similitud vectorial: no equivalen a una respuesta sintetizada ni constituyen verificación de la afirmación."

function etiquetaEstadoVinculo(estado: VinculoEvidencia["status"]): string {
  if (estado === "CONFIRMED") return "Confirmado: respalda"
  if (estado === "REJECTED") return "Rechazado: no respalda"
  return "Candidato pendiente"
}

function descripcionLocalizadorSegmento(pasaje: ElementoPasaje): string {
  const loc = pasaje.locator || {}
  const partes: string[] = []
  if (loc.section_title) partes.push(String(loc.section_title))
  const sheet = loc.sheet ?? loc.sheet_name
  if (sheet) partes.push(`Hoja ${String(sheet)}`)
  const row = loc.row ?? loc.row_index
  if (row !== undefined && row !== null) partes.push(`Fila ${String(row)}`)
  const slide = loc.slide ?? loc.slide_number
  if (slide !== undefined && slide !== null) partes.push(`Diapositiva ${String(slide)}`)
  const paragraph = loc.paragraph ?? loc.paragraph_index
  if (paragraph !== undefined && paragraph !== null) partes.push(`Párrafo ${String(paragraph)}`)
  const table = loc.table ?? loc.table_index
  if (table !== undefined && table !== null) partes.push(`Tabla ${String(table)}`)
  if (partes.length > 0) return partes.join(" · ")
  return pasaje.locator_kind || "Segmento"
}

/** Búsqueda de pasajes, vínculo explícito del tesista y revisión del asesor. */
export function PanelPasajes({
  idProyecto,
  tokenCsrf,
  alNoAutorizado,
  puedeVincular,
  puedeRevisar,
  sourceIds,
  fuentes,
}: {
  idProyecto: string
  tokenCsrf: string
  alNoAutorizado: () => void
  puedeVincular: boolean
  puedeRevisar: boolean
  sourceIds?: string[]
  fuentes?: DocumentoFuente[]
}) {
  const [consulta, establecerConsulta] = useState("")
  const [limite, establecerLimite] = useState(5)
  const [buscando, establecerBuscando] = useState(false)
  const [pasajes, establecerPasajes] = useState<ElementoPasaje[] | null>(null)
  const [estadoBusqueda, establecerEstadoBusqueda] = useState<string | null>(null)
  const [vinculos, establecerVinculos] = useState<VinculoEvidencia[]>([])
  const [cargandoVinculos, establecerCargandoVinculos] = useState(true)
  const [vinculandoId, establecerVinculandoId] = useState<number | null>(null)
  const [revisandoId, establecerRevisandoId] = useState<number | null>(null)
  const [notasRevision, establecerNotasRevision] = useState<Record<number, string>>({})
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [avisoLocal, establecerAviso] = useState<string | null>(null)
  const clavesPendientes = useRef(new Map<number, { claim: string; key: string }>())

  useEffect(() => {
    let vigente = true
    establecerCargandoVinculos(true)
    void listarVinculosEvidencia(idProyecto)
      .then((resultado) => {
        if (vigente) establecerVinculos(resultado)
      })
      .catch((causa) => {
        if (!vigente) return
        if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
        else establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar los vínculos de evidencia.")
      })
      .finally(() => {
        if (vigente) establecerCargandoVinculos(false)
      })
    return () => { vigente = false }
  }, [idProyecto, alNoAutorizado])

  async function buscarPasajes(evento: React.FormEvent) {
    evento.preventDefault()
    const q = consulta.trim()
    if (!q) return
    establecerBuscando(true)
    establecerError(null)
    establecerAviso(null)
    try {
      const respuestaAuxiliar = await buscarPasajesSemanticos(idProyecto, q, limite, sourceIds, tokenCsrf)
      establecerPasajes(respuestaAuxiliar.results)
      establecerEstadoBusqueda(respuestaAuxiliar.search_status)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudo completar la búsqueda de pasajes.")
    } finally {
      establecerBuscando(false)
    }
  }

  async function vincularPasaje(pasaje: ElementoPasaje) {
    const claim = consulta.trim()
    if (!pasaje.excerpt_id || !pasaje.physical_page || !claim) return
    const previo = clavesPendientes.current.get(pasaje.passage_id)
    const key = previo?.claim === claim ? previo.key : crypto.randomUUID()
    clavesPendientes.current.set(pasaje.passage_id, { claim, key })
    establecerVinculandoId(pasaje.passage_id)
    establecerError(null)
    establecerAviso(null)
    try {
      const vinculo = await crearVinculoEvidenciaDesdePasaje(
        idProyecto, pasaje.passage_id, claim, key, tokenCsrf,
      )
      clavesPendientes.current.delete(pasaje.passage_id)
      establecerVinculos((actuales) => [
        vinculo,
        ...actuales.filter((actual) => actual.evidence_link_id !== vinculo.evidence_link_id),
      ])
      establecerAviso("Vínculo candidato guardado con fuente, página y hashes. Requiere revisión humana del asesor.")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudo guardar el vínculo de evidencia.")
    } finally {
      establecerVinculandoId(null)
    }
  }

  async function revisarVinculo(vinculo: VinculoEvidencia, decision: "CONFIRMED" | "REJECTED") {
    establecerRevisandoId(vinculo.evidence_link_id)
    establecerError(null)
    try {
      const notaActual = notasRevision[vinculo.evidence_link_id] ?? ""
      const actualizado = await revisarVinculoEvidencia(
        idProyecto, vinculo.evidence_link_id, decision, notaActual, tokenCsrf,
      )
      establecerVinculos((actuales) => actuales.map((actual) =>
        actual.evidence_link_id === actualizado.evidence_link_id ? actualizado : actual,
      ))
      establecerNotasRevision((actuales) => {
        const copia = { ...actuales }
        delete copia[vinculo.evidence_link_id]
        return copia
      })
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudo guardar la revisión humana.")
    } finally {
      establecerRevisandoId(null)
    }
  }

  return (
    <section className="seccion-tarjeta pasajes-panel">
      <div className="seccion-titulo">
        <div>
          <h2>Búsqueda y evidencia</h2>
          <p>Escribe una afirmación del tesista y localiza pasajes candidatos en las fuentes del proyecto</p>
        </div>
      </div>
      <div className="aviso">
        <strong>Advertencia:</strong> {advertenciaBusqueda} Vincular un pasaje crea un candidato; solo el asesor registra una revisión humana.
      </div>
      {errorLocal && <div className="aviso aviso-error" role="alert">{errorLocal}</div>}
      {avisoLocal && <div className="aviso" role="status">{avisoLocal}</div>}
      <form className="pasajes-formulario" onSubmit={buscarPasajes} style={{ display: "grid", gap: "8px", width: "100%", minWidth: 0, boxSizing: "border-box" }}>
        <input
          type="text"
          maxLength={500}
          aria-label="Afirmación escrita por el tesista"
          placeholder="Escribe la afirmación que quieres contrastar (hasta 500 caracteres)…"
          value={consulta}
          onChange={(evento) => establecerConsulta(evento.target.value)}
          style={{ width: "100%", maxWidth: "100%", minWidth: 0, boxSizing: "border-box" }}
        />
        <select value={limite} onChange={(evento) => establecerLimite(Number(evento.target.value))} aria-label="Número de candidatos" style={{ width: "100%", maxWidth: "100%", minWidth: 0, boxSizing: "border-box" }}>
          <option value={3}>3 candidatos</option>
          <option value={5}>5 candidatos</option>
          <option value={10}>10 candidatos</option>
          <option value={15}>15 candidatos</option>
        </select>
        <Boton deshabilitado={buscando || !consulta.trim()}>
          {buscando ? <IndicadorCarga>Buscando…</IndicadorCarga> : "Buscar pasajes"}
        </Boton>
      </form>
      {estadoBusqueda && estadoBusqueda !== "OK" && pasajes?.length === 0 && (
        <p className="aviso">
          Estado de la búsqueda: {estadoBusqueda}. No hay pasajes indexados
          para esta consulta; sube documentos con texto extraído para
          habilitar la búsqueda semántica.
        </p>
      )}
      {pasajes && pasajes.length > 0 && (
        <div className="capitulo-lista">
          {pasajes.map((p) => {
            const yaVinculado = vinculos.some((v) =>
              v.passage_id === p.passage_id && v.claim_text === consulta.trim(),
            )
            const fisico = !!p.excerpt_id && !!p.physical_page
            const fuente = fuentes?.find((f) => f.source_id === p.source_id)
            const procesamientoPendiente = !!fuente && fuente.verification_status !== "TEXT_CHECKED"
            const estadoDesconocido = !fuente
            return (
              <article className="capitulo-fila" key={p.passage_id}>
                <div>
                  <strong>
                    {p.source_title} ·{" "}
                    {p.physical_page
                      ? `Página física #${p.physical_page}${
                        p.locator?.table !== undefined || p.locator?.table_index !== undefined || p.locator?.section_title
                          ? ` · ${descripcionLocalizadorSegmento(p)}`
                          : ""
                      }`
                      : descripcionLocalizadorSegmento(p)}
                  </strong>
                  <div className="chips-forenses">
                    {p.physical_page && <span className="chip-forense">#{`p.${p.physical_page}`}</span>}
                    <span className="chip-forense">SHA-256 {(p.text_sha256 ?? "").slice(0, 12)}…</span>
                    <span className="chip-forense estado-candidato">Candidato semántico (no verificado)</span>
                  </div>
                  <blockquote className="anclado-cita">«{p.text}»</blockquote>
                  <small>
                    distancia coseno {typeof p.cosine_distance === "number" ? p.cosine_distance.toFixed(4) : "—"} · recuperación vectorial
                  </small>
                  {fisico && (
                    <p><a href={`${urlPdfOriginal(idProyecto, p.source_id)}#page=${p.physical_page}`} target="_blank" rel="noreferrer">Abrir PDF original en página #{p.physical_page}</a></p>
                  )}
                  {puedeVincular && fisico && (
                    <>
                    {procesamientoPendiente && <p>Esta fuente aún requiere procesamiento. Completa el OCR o la extracción y vuelve a indexar sus pasajes antes de vincular.</p>}
                    {estadoDesconocido && <p>No se pudo comprobar el estado de la fuente. Actualiza la biblioteca antes de vincular.</p>}
                    <Boton
                      variante="secundario"
                      deshabilitado={estadoDesconocido || procesamientoPendiente || yaVinculado || vinculandoId === p.passage_id}
                      onClick={() => void vincularPasaje(p)}
                    >
                      {yaVinculado ? "Vínculo ya registrado" : vinculandoId === p.passage_id ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Vincular a la afirmación"}
                    </Boton>
                    </>
                  )}
                  {!fisico && (
                    <small className="version-sha">Este localizador no es una página física PDF; el vínculo C4 aún no se admite para este formato.</small>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}

      <div className="seccion-titulo">
        <div>
          <h3>Vínculos de evidencia</h3>
          <p>Un candidato enlaza texto localizado; no demuestra por sí solo que la fuente respalde la afirmación.</p>
        </div>
      </div>
      {cargandoVinculos ? <p className="aviso" role="status"><IndicadorCarga>Cargando vínculos…</IndicadorCarga></p> : vinculos.length === 0 ? (
        <p className="aviso">Aún no hay vínculos de evidencia en este proyecto.</p>
      ) : (
        <div className="capitulo-lista">
          {vinculos.map((v) => (
            <article className="capitulo-fila" key={v.evidence_link_id}>
              <div>
                <strong>
                  {v.source_title} · página física #{v.physical_page} ·{" "}
                  <span className={`recorrido-insignia-capitulo estado-${v.status.toLowerCase()}`}>{etiquetaEstadoVinculo(v.status)}</span>{" "}
                  <span className="recorrido-insignia-opcional">{v.creation_channel === "MCP" ? "Canal MCP" : "Canal WEB"}</span>
                </strong>
                <div className="chips-forenses">
                  <span className="chip-forense">#p.{v.physical_page}</span>
                  <span className="chip-forense">Extracto SHA-256 {(v.excerpt_sha256 ?? "").slice(0, 10)}…</span>
                </div>
                <p>Afirmación: «{v.claim_text}»</p>
                <blockquote className="anclado-cita">«{v.matched_text}»</blockquote>
                <small>
                  SHA original {v.source_sha256?.slice(0, 12) ?? "no disponible"}… · SHA extracción {v.extraction_sha256?.slice(0, 12) ?? "no disponible"}… · SHA extracto {v.excerpt_sha256.slice(0, 12)}… · SHA pasaje {v.passage_sha256?.slice(0, 12) ?? "no disponible"}…
                </small>
                {v.creation_channel === "MCP" && (
                  <small>Intervención registrada mediante MCP{v.agent_connection_id ? ` · conexión BYOA ${v.agent_connection_id.slice(0, 8)}` : " · sin conexión BYOA asociada"}.</small>
                )}
                <p><a href={`${urlPdfOriginal(idProyecto, v.source_id)}#page=${v.physical_page}`} target="_blank" rel="noreferrer">Abrir PDF original en página {v.physical_page}</a></p>
                {v.review_note && <small>Nota del asesor: {v.review_note}</small>}
                {puedeRevisar && v.status === "CANDIDATE" && (
                  <div className="artefacto-selector">
                    <label>
                      Nota de revisión
                      <input
                        value={notasRevision[v.evidence_link_id] ?? ""}
                        maxLength={2000}
                        onChange={(evento) => establecerNotasRevision((actuales) => ({
                          ...actuales,
                          [v.evidence_link_id]: evento.target.value,
                        }))}
                      />
                    </label>
                    <div className="recorrido-tarea-acciones">
                      <Boton variante="secundario" deshabilitado={revisandoId === v.evidence_link_id} onClick={() => void revisarVinculo(v, "CONFIRMED")}>
                        {revisandoId === v.evidence_link_id ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Asesor: respalda"}
                      </Boton>
                      <Boton variante="secundario" deshabilitado={revisandoId === v.evidence_link_id} onClick={() => void revisarVinculo(v, "REJECTED")}>
                        Asesor: no respalda
                      </Boton>
                    </div>
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
