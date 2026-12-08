import { useEffect, useState } from "react"
import { obtenerCalidadCapitulo, solicitarEvaluacionCalidad } from "../../api/revisiones"
import type { InformeCalidadCapitulo } from "../../api/tipos"

export function InformeCalidad({ idProyecto, numeroCapitulo, revisionId, tokenCsrf, congelado }: {
  idProyecto: string
  numeroCapitulo: number
  revisionId?: string | null
  tokenCsrf?: string
  congelado?: InformeCalidadCapitulo | null
}) {
  const congeladoValido = congelado && Array.isArray(congelado.findings) ? congelado : null
  const [informe, establecerInforme] = useState<InformeCalidadCapitulo | null>(null)
  const [error, establecerError] = useState<string | null>(null)
  const [ocupado, establecerOcupado] = useState(false)

  async function recargar() {
    try {
      establecerInforme(await obtenerCalidadCapitulo(idProyecto, numeroCapitulo))
      establecerError(null)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo consultar la calidad del capítulo.")
    }
  }

  useEffect(() => {
    if (congeladoValido) return
    let vigente = true
    obtenerCalidadCapitulo(idProyecto, numeroCapitulo)
      .then((resultado) => { if (vigente) establecerInforme(resultado) })
      .catch((causa) => { if (vigente) establecerError(causa instanceof Error ? causa.message : "No se pudo consultar la calidad del capítulo.") })
    return () => { vigente = false }
  }, [idProyecto, numeroCapitulo, revisionId, congeladoValido])

  async function solicitarIA() {
    if (!tokenCsrf) return
    establecerOcupado(true)
    try {
      await solicitarEvaluacionCalidad(idProyecto, numeroCapitulo, tokenCsrf)
      await recargar()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo solicitar la evaluación asistiva.")
    } finally {
      establecerOcupado(false)
    }
  }

  const mostrado = congeladoValido ?? informe
  const hallazgos = Array.isArray(mostrado?.findings) ? mostrado.findings : []
  return <section className="aviso" aria-label="Calidad científica del capítulo" style={{ margin: "16px 0", padding: "18px 20px", display: "grid", gap: "10px" }}>
    <strong>Calidad antes de revisión</strong>
    {congeladoValido && <p>Informe congelado con esta instantánea.</p>}
    {!congeladoValido && <p>El informe analiza la versión guardada. Guarda los cambios y actualízalo antes de enviar.</p>}
    {mostrado && <>
      <p>{mostrado.blocking ? "Hay problemas de calidad comprobables que impiden enviar." : "No hay bloqueos de calidad comprobables. El envío también requiere completar las tareas obligatorias."} Evaluación semántica: {mostrado.ai_status === "SUCCEEDED" ? "alertas disponibles" : mostrado.ai_status === "NOT_REQUESTED" ? "no solicitada" : mostrado.ai_status === "FAILED" ? "no disponible" : "en curso"}. La ausencia de alertas no acredita respaldo científico.</p>
      {mostrado.ai_model && <p>Modelo consultado: {mostrado.ai_provider} / {mostrado.ai_model}.</p>}
      {hallazgos.length > 0 && <ul>{hallazgos.map((item, indice) => <li key={`${item.code}-${item.occurrence_id}-${indice}`}>
        <strong>{item.severity === "BLOCK" ? "Bloqueo" : "Advertencia"}:</strong> {item.message}
        {item.physical_page != null && <> · página física {item.physical_page}</>}
        {item.passage && <blockquote>«{item.passage}»</blockquote>}
      </li>)}</ul>}
    </>}
    {error && <p role="alert">{error}</p>}
    {!congeladoValido && <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
      <button className="boton boton-secundario" type="button" onClick={() => void recargar()}>Actualizar informe</button>
      {tokenCsrf && <button className="boton boton-secundario" type="button" disabled={ocupado} onClick={() => void solicitarIA()}>{ocupado ? "Solicitando…" : "Evaluar paráfrasis con IA"}</button>}
    </div>}
  </section>
}
