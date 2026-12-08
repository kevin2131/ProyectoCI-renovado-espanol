import { useEffect, useState } from "react"
import {
  agregarEvidenciaCita, decidirEvidenciaCita, decidirReemplazoCita,
  obtenerDocumentoCapitulo, previsualizarReemplazoCita, proponerReemplazoCita,
} from "../../api/capitulos"
import { listarExtractosFuente, listarFuentes } from "../../api/fuentes"
import { IndicadorCarga } from "../../aplicacion/base"
import type {
  DocumentoCapitulo, RevisionEvidenciaCita, PropuestaReemplazoCita,
  VistaCitasIEEE, DocumentoFuente, ExtractoFuente,
} from "../../api/tipos"

type RangoNumerico = { start: number; end: number }
type DecisionEvidencia = "SUPPORTS" | "CONTRADICTS" | "UNRELATED" | "INSUFFICIENT"

type PropiedadesPanelRevisionCitas = {
  idProyecto: string
  numeroCapitulo: number
  idAparicion: string
  vistaIeee: VistaCitasIEEE
  revisiones: RevisionEvidenciaCita[]
  puedeEscribir: boolean
  puedeRevisar: boolean
  tokenCsrf?: string
  alCambiarEvidencia: () => Promise<void>
  alCambiarCita: () => Promise<void>
}

const mensajeLocal = (causa: unknown) => causa instanceof Error ? causa.message : "No se pudo completar la operación."
const desplazamientoCodigo = (valor: string, desplazamientoUtf16: number) => Array.from(valor.slice(0, desplazamientoUtf16)).length

export default function PanelRevisionCitas({
  idProyecto, numeroCapitulo, idAparicion, vistaIeee, revisiones, puedeEscribir, puedeRevisar,
  tokenCsrf, alCambiarEvidencia, alCambiarCita,
}: PropiedadesPanelRevisionCitas) {
  const [documentoLocal, establecerDocumento] = useState<DocumentoCapitulo | null>(null)
  const [fuentes, establecerFuentes] = useState<DocumentoFuente[]>([])
  const [extractosLocales, establecerExtractos] = useState<ExtractoFuente[]>([])
  const [textoPagina, establecerTextoPagina] = useState("")
  const [idExtracto, establecerIdExtracto] = useState(0)
  const [rangoAfirmacion, establecerRangoAfirmacion] = useState<RangoNumerico | null>(null)
  const [rangoExtracto, establecerRangoExtracto] = useState<RangoNumerico | null>(null)
  const [decisionLocal, establecerDecision] = useState<DecisionEvidencia>("SUPPORTS")
  const [notaLocal, establecerNota] = useState("")
  const [idFuenteReemplazo, establecerIdFuenteReemplazo] = useState("")
  const [justificacion, establecerJustificacion] = useState("")
  const [idPropuesta, establecerIdPropuesta] = useState("")
  const [propuestaLocal, establecerPropuesta] = useState<PropuestaReemplazoCita | null>(null)
  const [motivoLocal, establecerMotivo] = useState("")
  const [ocupado, establecerOcupado] = useState(false)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)

  const marcaLocal = vistaIeee.marks.find((elemento) => elemento.occurrence_ids.includes(idAparicion))
  const indiceFuente = marcaLocal?.occurrence_ids.indexOf(idAparicion) ?? -1
  const idFuente = indiceFuente >= 0 ? marcaLocal?.source_ids[indiceFuente] : undefined
  const fuente = fuentes.find((elemento) => elemento.source_id === idFuente)
  const bloque = documentoLocal?.content_tree.blocks.find((elemento) => elemento.id === marcaLocal?.block_id)
  const parrafo = bloque?.type === "paragraph" ? bloque.text : ""
  const revisionActual = !!documentoLocal?.revision_id && documentoLocal.revision_id === vistaIeee.document_revision_id
  const extractoSeleccionado = extractosLocales.find((elemento) => elemento.excerpt_id === idExtracto)
  const ultimaRevision = revisiones[revisiones.length - 1]
  const afirmacionSeleccionada = rangoAfirmacion ? Array.from(parrafo).slice(rangoAfirmacion.start, rangoAfirmacion.end).join("") : ""
  const pasajeSeleccionado = extractoSeleccionado && rangoExtracto
    ? Array.from(extractoSeleccionado.text).slice(rangoExtracto.start, rangoExtracto.end).join("") : ""
  const afirmacionValida = !!marcaLocal && !!rangoAfirmacion && rangoAfirmacion.start <= marcaLocal.position && marcaLocal.position <= rangoAfirmacion.end
    && afirmacionSeleccionada.trim().length >= 10 && afirmacionSeleccionada.trim().length <= 1000
  const pasajeValido = !!extractoSeleccionado && !!rangoExtracto && pasajeSeleccionado.trim().length > 0

  useEffect(() => {
    let activo = true
    establecerDocumento(null); establecerFuentes([]); establecerExtractos([]); establecerRangoAfirmacion(null); establecerRangoExtracto(null)
    establecerIdExtracto(0); establecerPropuesta(null); establecerIdPropuesta(""); establecerError(null); establecerAviso(null)
    Promise.all([obtenerDocumentoCapitulo(idProyecto, numeroCapitulo), listarFuentes(idProyecto)])
      .then(([chapter, availableSources]) => {
        if (!activo) return
        establecerDocumento(chapter); establecerFuentes(availableSources)
      })
      .catch((causa) => { if (activo) establecerError(mensajeLocal(causa)) })
    return () => { activo = false }
  }, [idProyecto, numeroCapitulo, idAparicion, vistaIeee.document_revision_id])

  useEffect(() => {
    if (!idFuente || fuente?.verification_status !== "TEXT_CHECKED") return
    let activo = true
    establecerExtractos([]); establecerIdExtracto(0); establecerRangoExtracto(null)
    const numeroPagina = textoPagina.trim() ? Number(textoPagina) : undefined
    if (numeroPagina !== undefined && (!Number.isInteger(numeroPagina) || numeroPagina < 1)) return
    listarExtractosFuente(idProyecto, idFuente, numeroPagina, 50)
      .then((resultado) => { if (activo) establecerExtractos(resultado.excerpts) })
      .catch((causa) => { if (activo) establecerError(mensajeLocal(causa)) })
    return () => { activo = false }
  }, [idProyecto, idFuente, fuente?.verification_status, textoPagina])

  async function crearEvidencia() {
    if (!puedeEscribir || !revisionActual || !afirmacionValida || !pasajeValido || !extractoSeleccionado || !rangoAfirmacion || !rangoExtracto) return
    establecerOcupado(true); establecerError(null); establecerAviso(null)
    try {
      await agregarEvidenciaCita(idProyecto, numeroCapitulo, idAparicion, {
        excerpt_id: extractoSeleccionado.excerpt_id,
        claim_start: rangoAfirmacion.start, claim_end: rangoAfirmacion.end,
        excerpt_start: rangoExtracto.start, excerpt_end: rangoExtracto.end,
        idempotency_key: crypto.randomUUID(),
      }, tokenCsrf)
      await alCambiarEvidencia()
      establecerAviso("Pasaje candidato registrado. Falta la evaluación del asesor.")
    } catch (causa) { establecerError(mensajeLocal(causa)) }
    finally { establecerOcupado(false) }
  }

  async function revisarEvidencia() {
    if (!puedeRevisar || !ultimaRevision || !revisionActual) return
    establecerOcupado(true); establecerError(null); establecerAviso(null)
    try {
      await decidirEvidenciaCita(idProyecto, numeroCapitulo, ultimaRevision.review_id, {
        status: decisionLocal, expected_version: ultimaRevision.review_version,
        idempotency_key: crypto.randomUUID(), note: notaLocal,
      }, tokenCsrf)
      await alCambiarEvidencia()
      establecerAviso("Evaluación del asesor registrada como nueva versión.")
    } catch (causa) { establecerError(mensajeLocal(causa)) }
    finally { establecerOcupado(false) }
  }

  async function abrirPropuesta(identificador: string) {
    establecerOcupado(true); establecerError(null); establecerAviso(null)
    try {
      const cargado = await previsualizarReemplazoCita(idProyecto, numeroCapitulo, identificador)
      if (cargado.occurrence_id !== idAparicion) throw new Error("La propuesta pertenece a otra cita.")
      establecerPropuesta(cargado); establecerIdPropuesta(cargado.proposal_id)
    } catch (causa) { establecerError(mensajeLocal(causa)) }
    finally { establecerOcupado(false) }
  }

  async function crearPropuesta() {
    if (!revisionActual || !idFuenteReemplazo || idFuenteReemplazo === idFuente || justificacion.trim().length < 10) return
    establecerOcupado(true); establecerError(null); establecerAviso(null)
    try {
      const creado = await proponerReemplazoCita(idProyecto, numeroCapitulo, idAparicion, {
        replacement_source_id: idFuenteReemplazo,
        rationale: justificacion.trim(), idempotency_key: crypto.randomUUID(),
      }, tokenCsrf)
      const cargado = await previsualizarReemplazoCita(idProyecto, numeroCapitulo, creado.proposal_id)
      establecerPropuesta(cargado); establecerIdPropuesta(creado.proposal_id)
      establecerAviso("Propuesta creada. Compara ambas referencias antes de decidir.")
    } catch (causa) { establecerError(mensajeLocal(causa)) }
    finally { establecerOcupado(false) }
  }

  async function decidirPropuesta(accion: "ACCEPTED" | "REJECTED") {
    if (!puedeEscribir || !propuestaLocal || propuestaLocal.decision || !revisionActual) return
    if (accion === "ACCEPTED" && !window.confirm("¿Sustituir la fuente de esta cita y guardar una nueva revisión del documento?")) return
    establecerOcupado(true); establecerError(null); establecerAviso(null)
    try {
      const actualizado = await decidirReemplazoCita(idProyecto, numeroCapitulo, propuestaLocal.proposal_id, {
        action: accion, expected_document_version: propuestaLocal.expected_document_version,
        idempotency_key: crypto.randomUUID(), reason: motivoLocal.trim(),
      }, tokenCsrf)
      establecerPropuesta(actualizado)
      establecerAviso(accion === "ACCEPTED" ? "Sustitución aceptada y nueva revisión guardada." : "Sustitución rechazada.")
      if (accion === "ACCEPTED") await alCambiarCita()
    } catch (causa) { establecerError(mensajeLocal(causa)) }
    finally { establecerOcupado(false) }
  }

  return <div className="cita-revision-panel">
    <h5>Revisión de la cita seleccionada</h5>
    <p>Fuente citada: {fuente?.display_label ?? idFuente ?? <IndicadorCarga>Cargando…</IndicadorCarga>}. Posición {marcaLocal?.position ?? "—"} en el párrafo.</p>
    {errorLocal && <p className="capitulo-alerta" role="alert">{errorLocal}</p>}
    {aviso && <p className="capitulo-aviso" role="status">{aviso}</p>}
    {!revisionActual && documentoLocal && <p className="capitulo-alerta">El documento cambió desde esta vista IEEE. Actualízala antes de registrar evidencia o propuestas.</p>}
    <div className="evidencia-auditoria-panel">
      <h5>Historial de evidencia ({revisiones.length})</h5>
      {revisiones.length === 0 && <p>No hay pasajes candidatos para esta cita.</p>}
      {revisiones.map((elemento) => <div key={elemento.review_id} className="evidencia-tarjeta">
        <b>v{elemento.review_version} · {elemento.status} · página física {elemento.physical_page}</b>
        <p>Afirmación: {elemento.claim_text}</p><p>Pasaje: {elemento.matched_text}</p>
        {elemento.review_note && <p>Nota del asesor: {elemento.review_note}</p>}
        <small>Evaluación semántica automática: {elemento.automated_semantic_assessment}</small>
      </div>)}
      {puedeRevisar && ultimaRevision && revisionActual && <div className="cita-revision-formulario">
        <h6>Evaluación del asesor</h6>
        <select value={decisionLocal} onChange={(evento) => establecerDecision(evento.target.value as DecisionEvidencia)}>
          <option value="SUPPORTS">Respalda</option><option value="CONTRADICTS">Contradice</option>
          <option value="UNRELATED">No relacionada</option><option value="INSUFFICIENT">Insuficiente</option>
        </select>
        <textarea value={notaLocal} maxLength={2000} onChange={(evento) => establecerNota(evento.target.value)} placeholder="Motivo de la evaluación" />
        <button className="boton-auxiliar-principal boton-auxiliar-pequeno" disabled={ocupado} onClick={() => void revisarEvidencia()}>Registrar evaluación</button>
      </div>}
    </div>
    {puedeEscribir && revisionActual && fuente?.verification_status === "TEXT_CHECKED" && parrafo && <div className="cita-revision-formulario">
      <h5>Vincular un pasaje candidato</h5>
      <p>Selecciona con el cursor la afirmación que incluye el ancla de la cita (10 a 1000 caracteres).</p>
      <textarea readOnly value={parrafo} onSelect={(evento) => {
        const entrada = evento.currentTarget
        establecerRangoAfirmacion({ start: desplazamientoCodigo(parrafo, entrada.selectionStart), end: desplazamientoCodigo(parrafo, entrada.selectionEnd) })
      }} />
      {rangoAfirmacion && <small>Afirmación: {afirmacionSeleccionada || "selección vacía"} {afirmacionValida ? "✓" : "· debe incluir el ancla y cumplir la longitud"}</small>}
      <label>Página física (vacía: primeros pasajes)
        <input inputMode="numeric" value={textoPagina} onChange={(evento) => establecerTextoPagina(evento.target.value)} />
      </label>
      <select value={idExtracto} onChange={(evento) => { establecerIdExtracto(Number(evento.target.value)); establecerRangoExtracto(null) }}>
        <option value={0}>Selecciona un pasaje de la fuente citada</option>
        {extractosLocales.map((elemento) => <option key={elemento.excerpt_id} value={elemento.excerpt_id}>Página {elemento.physical_page} · pasaje {elemento.excerpt_id}</option>)}
      </select>
      {extractoSeleccionado && <>
        <p>Selecciona en el pasaje el fragmento que respalda la afirmación.</p>
        <textarea readOnly value={extractoSeleccionado.text} onSelect={(evento) => {
          const entrada = evento.currentTarget
          establecerRangoExtracto({ start: desplazamientoCodigo(extractoSeleccionado.text, entrada.selectionStart), end: desplazamientoCodigo(extractoSeleccionado.text, entrada.selectionEnd) })
        }} />
        {rangoExtracto && <small>Fragmento: {pasajeSeleccionado || "selección vacía"}</small>}
      </>}
      <button className="boton-auxiliar-principal boton-auxiliar-pequeno" disabled={ocupado || !afirmacionValida || !pasajeValido} onClick={() => void crearEvidencia()}>Registrar pasaje candidato</button>
    </div>}
    {puedeEscribir && fuente && fuente.verification_status !== "TEXT_CHECKED" && <p>La fuente citada no tiene texto extraído apto para vincular pasajes.</p>}
    {revisionActual && <div className="cita-revision-formulario">
      <h5>Proponer reemplazo de fuente</h5>
      <select value={idFuenteReemplazo} onChange={(evento) => establecerIdFuenteReemplazo(evento.target.value)}>
        <option value="">Selecciona otra fuente del proyecto</option>
        {fuentes.filter((elemento) => elemento.source_id !== idFuente).map((elemento) =>
          <option key={elemento.source_id} value={elemento.source_id}>{elemento.display_label}</option>)}
      </select>
      <textarea value={justificacion} maxLength={2000} onChange={(evento) => establecerJustificacion(evento.target.value)} placeholder="Justificación de la propuesta (10 a 2000 caracteres)" />
      <button className="boton-auxiliar-secundario boton-auxiliar-pequeno" disabled={ocupado || !idFuenteReemplazo || justificacion.trim().length < 10} onClick={() => void crearPropuesta()}>Crear propuesta revisable</button>
      <label>Recuperar propuesta por ID
        <input value={idPropuesta} onChange={(evento) => establecerIdPropuesta(evento.target.value)} placeholder="UUID de la propuesta" />
      </label>
      <button className="boton-auxiliar-secundario boton-auxiliar-pequeno" disabled={ocupado || !idPropuesta.trim()} onClick={() => void abrirPropuesta(idPropuesta.trim())}>Abrir propuesta</button>
      {propuestaLocal && <div className="cita-propuesta-vista-previa">
        <b>Propuesta {propuestaLocal.proposal_id}</b><p>{propuestaLocal.rationale}</p>
        <div className="cita-propuesta-columnas">
          <div><h6>Referencia anterior</h6><pre>{JSON.stringify(propuestaLocal.previous_reference, null, 2)}</pre></div>
          <div><h6>Referencia propuesta</h6><pre>{JSON.stringify(propuestaLocal.replacement_reference, null, 2)}</pre></div>
        </div>
        <small>Versión de documento prevista: {propuestaLocal.expected_document_version}. Estado: {propuestaLocal.decision?.status ?? "Sin decidir"}.</small>
        {puedeEscribir && !propuestaLocal.decision && <div className="cita-propuesta-acciones">
          <input value={motivoLocal} maxLength={2000} onChange={(evento) => establecerMotivo(evento.target.value)} placeholder="Motivo de la decisión (opcional)" />
          <button className="boton-auxiliar-exito boton-auxiliar-pequeno" disabled={ocupado || propuestaLocal.document_revision_id !== vistaIeee.document_revision_id} onClick={() => void decidirPropuesta("ACCEPTED")}>Aceptar reemplazo</button>
          <button className="boton-auxiliar-peligro boton-auxiliar-pequeno" disabled={ocupado || propuestaLocal.document_revision_id !== vistaIeee.document_revision_id} onClick={() => void decidirPropuesta("REJECTED")}>Rechazar</button>
        </div>}
      </div>}
    </div>}
  </div>
}
