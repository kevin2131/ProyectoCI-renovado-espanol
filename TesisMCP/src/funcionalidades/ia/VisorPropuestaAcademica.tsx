import type { ReactNode } from "react"
import { VisorDiagramaMermaid, esCodigoMermaid } from "../../aplicacion/editor/VisorDiagramaMermaid"

type PropsVisorPropuestaAcademica = {
  taskId: string
  outputData: Record<string, unknown> | null
  compacto?: boolean
}

function esObjeto(v: unknown): v is Record<string, unknown> {
  return Boolean(v) && typeof v === "object" && !Array.isArray(v)
}

function textoDe(v: unknown): string {
  if (typeof v === "string") return v
  if (typeof v === "number" || typeof v === "boolean") return String(v)
  return ""
}

function listaTextos(v: unknown): string[] {
  return Array.isArray(v) ? v.map((item) => textoDe(item).trim()).filter(Boolean) : []
}

function contarPalabras(texto: string): number {
  const limpio = texto.trim()
  return limpio ? limpio.split(/\s+/).length : 0
}

function contarCitas(texto: string): number {
  const corchetes = texto.match(/\[[0-9,\s-]+\]/g) ?? []
  const apa = texto.match(/\([A-ZÁÉÍÓÚÑ][A-Za-záéíóúñÁÉÍÓÚÑ\s.,&-]+,\s*(?:19|20)\d{2}[^)]*\)/g) ?? []
  return corchetes.length + apa.length
}

function etiquetarClave(clave: string): string {
  return clave.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase())
}

function renderTextoEnLinea(texto: string): ReactNode {
  const partes = texto.split(/(\*\*[^*]+\*\*)/g)
  return partes.map((parte, indice) =>
    parte.startsWith("**") && parte.endsWith("**") && parte.length > 4 ? (
      <strong key={indice}>{parte.slice(2, -2)}</strong>
    ) : (
      parte
    ),
  )
}

export function RenderProsaMarkdown({ texto }: { texto: string }) {
  const bloques = texto
    .replace(/\r\n/g, "\n")
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean)

  return (
    <div className="propuesta-prosa">
      {bloques.map((bloque, idx) => {
        const coincidenciaTitulo = bloque.match(/^(#{1,4})\s+(.+)$/)
        if (coincidenciaTitulo) {
          const nivel = coincidenciaTitulo[1].length
          const titulo = coincidenciaTitulo[2].trim()
          if (nivel === 1) return <h4 key={idx} className="propuesta-subtitulo-h1">{titulo}</h4>
          if (nivel === 2) return <h4 key={idx} className="propuesta-subtitulo-h2">{titulo}</h4>
          return <h5 key={idx} className="propuesta-subtitulo-h3">{titulo}</h5>
        }
        const lineas = bloque.split("\n").map((l) => l.trim()).filter(Boolean)
        if (lineas.length > 0 && lineas.every((l) => /^[-*]\s+/.test(l))) {
          return (
            <ul key={idx} className="propuesta-lista">
              {lineas.map((l, i) => <li key={i}>{renderTextoEnLinea(l.replace(/^[-*]\s+/, ""))}</li>)}
            </ul>
          )
        }
        if (lineas.length > 0 && lineas.every((l) => /^\d+\.\s+/.test(l))) {
          return (
            <ol key={idx} className="propuesta-lista">
              {lineas.map((l, i) => <li key={i}>{renderTextoEnLinea(l.replace(/^\d+\.\s+/, ""))}</li>)}
            </ol>
          )
        }
        return <p key={idx}>{renderTextoEnLinea(bloque)}</p>
      })}
    </div>
  )
}

function TarjetaSeccion({
  titulo,
  insignia,
  children,
}: {
  titulo: string
  insignia?: string
  children: ReactNode
}) {
  return (
    <section className="propuesta-tarjeta">
      <div className="propuesta-tarjeta-cabecera">
        <h5>{titulo}</h5>
        {insignia && <span className="insignia insignia-informacion">{insignia}</span>}
      </div>
      {children}
    </section>
  )
}

function RenderGenerico({ datos }: { datos: Record<string, unknown> }) {
  return (
    <div className="propuesta-secciones">
      {Object.entries(datos).map(([clave, valor]) => {
        if (valor === null || valor === undefined) return null
        const etiqueta = etiquetarClave(clave)
        if (typeof valor === "string" || typeof valor === "number" || typeof valor === "boolean") {
          const texto = String(valor).trim()
          if (!texto) return null
          if (clave === "diagrama_mermaid" || esCodigoMermaid(texto)) {
            const limpio = texto.replace(/^```(?:mermaid)?\s*|\s*```$/gi, "").trim()
            return (
              <TarjetaSeccion key={clave} titulo={etiqueta}>
                <VisorDiagramaMermaid codigo={limpio} titulo={etiqueta} />
              </TarjetaSeccion>
            )
          }
          return (
            <TarjetaSeccion key={clave} titulo={etiqueta}>
              <RenderProsaMarkdown texto={texto} />
            </TarjetaSeccion>
          )
        }
        if (Array.isArray(valor)) {
          if (valor.length === 0) return null
          return (
            <TarjetaSeccion key={clave} titulo={etiqueta} insignia={`${valor.length}`}>
              {valor.every((el) => typeof el === "string" || typeof el === "number") ? (
                <ul className="propuesta-lista">
                  {valor.map((el, i) => <li key={i}>{String(el)}</li>)}
                </ul>
              ) : (
                <div className="propuesta-secciones">
                  {valor.map((el, i) =>
                    esObjeto(el) ? (
                      <div key={i} className="propuesta-subtarjeta">
                        {Object.entries(el).map(([sk, sv]) => {
                          if (sv === null || sv === undefined) return null
                          const txt = Array.isArray(sv)
                            ? sv.map((x) => (esObjeto(x) ? Object.values(x).join(": ") : String(x))).join(" · ")
                            : esObjeto(sv)
                              ? Object.entries(sv).map(([dk, dv]) => `${etiquetarClave(dk)}: ${String(dv)}`).join(" | ")
                              : String(sv)
                          return (
                            <p key={sk} style={{ margin: "3px 0" }}>
                              <strong>{etiquetarClave(sk)}:</strong> {txt}
                            </p>
                          )
                        })}
                      </div>
                    ) : (
                      <p key={i}>{String(el)}</p>
                    ),
                  )}
                </div>
              )}
            </TarjetaSeccion>
          )
        }
        if (esObjeto(valor)) {
          return (
            <TarjetaSeccion key={clave} titulo={etiqueta}>
              <RenderGenerico datos={valor} />
            </TarjetaSeccion>
          )
        }
        return null
      })}
    </div>
  )
}

/**
 * Visor editorial para propuestas de IA (P01–P32 y tareas personalizadas).
 * Presenta párrafos, matrices, citas y evidencia de forma legible sin mostrar JSON crudo.
 */
export function VisorPropuestaAcademica({
  taskId,
  outputData,
  compacto = false,
}: PropsVisorPropuestaAcademica) {
  if (!outputData) {
    return <p className="vacio-indicacion">La propuesta aún no tiene contenido generado.</p>
  }

  return (
    <div className={`propuesta-academica-visor ${compacto ? "compacto" : ""}`}>
      {renderizarPorPaso(taskId, outputData)}
    </div>
  )
}

function renderizarPorPaso(taskId: string, d: Record<string, unknown>): ReactNode {
  if (taskId === "P05" || taskId === "P29") {
    const md = textoDe(d.contenido_markdown)
    const palabras = contarPalabras(md)
    const parrafos = md.replace(/\r\n/g, "\n").split(/\n{2,}/).filter((p) => p.trim()).length
    const citas = contarCitas(md)
    return (
      <div className="propuesta-secciones">
        <div className="propuesta-meta-chips">
          <span className="insignia insignia-informacion">{palabras} palabras</span>
          <span className="insignia insignia-informacion">{parrafos} párrafos</span>
          <span className="insignia insignia-informacion">{citas} referencia(s) en texto</span>
        </div>
        <div className="propuesta-documento-hoja">
          <RenderProsaMarkdown texto={md} />
        </div>
      </div>
    )
  }

  if (taskId === "P01" && Array.isArray(d.temas_propuestos)) {
    const preseleccionado = typeof d.tema_preseleccionado_id === "number" ? d.tema_preseleccionado_id : null
    return (
      <div className="propuesta-secciones">
        {d.temas_propuestos.map((item, idx) => {
          if (!esObjeto(item)) return null
          const idTema = typeof item.id === "number" ? item.id : idx + 1
          const elegido = preseleccionado === idTema
          return (
            <TarjetaSeccion
              key={idTema}
              titulo={`#${idTema} · ${textoDe(item.titulo_tentativo)}`}
              insignia={`${textoDe(item.viabilidad_preliminar)}${elegido ? " · Preseleccionado" : ""}`}
            >
              <div className="propuesta-dos-columnas">
                <div>
                  <strong>Ventajas / Viabilidad</strong>
                  <ul className="propuesta-lista">
                    {listaTextos(item.pros).map((p, i) => <li key={i}>{p}</li>)}
                  </ul>
                </div>
                <div>
                  <strong>Riesgos / Limitaciones</strong>
                  <ul className="propuesta-lista">
                    {listaTextos(item.contras).map((c, i) => <li key={i}>{c}</li>)}
                  </ul>
                </div>
              </div>
            </TarjetaSeccion>
          )
        })}
      </div>
    )
  }

  if (taskId === "P02" && Array.isArray(d.matriz_comparativa)) {
    const ganadorId = d.tema_ganador_id
    return (
      <div className="propuesta-secciones">
        <TarjetaSeccion titulo="Tema ganador recomendado" insignia={`ID #${textoDe(ganadorId)}`}>
          <p style={{ margin: 0, fontWeight: 600 }}>{textoDe(d.tema_ganador_titulo)}</p>
        </TarjetaSeccion>
        <div className="propuesta-tabla-envoltura">
          <table className="datos-tabla propuesta-tabla">
            <thead>
              <tr>
                <th>Tema</th>
                <th>Acceso datos</th>
                <th>Relevancia</th>
                <th>Brecha</th>
                <th>Recursos</th>
                <th>Total</th>
              </tr>
            </thead>
            <tbody>
              {d.matriz_comparativa.map((fila, idx) => {
                if (!esObjeto(fila)) return null
                const p = esObjeto(fila.puntajes) ? fila.puntajes : {}
                return (
                  <tr key={idx}>
                    <td>
                      <strong>{textoDe(fila.titulo)}</strong>
                      <div className="propuesta-nota-tabla">{textoDe(fila.justificacion_eleccion)}</div>
                    </td>
                    <td>{textoDe(p.acceso_a_datos)}</td>
                    <td>{textoDe(p.relevancia_profesional)}</td>
                    <td>{textoDe(p.brecha_conocimiento)}</td>
                    <td>{textoDe(p.recursos_disponibles)}</td>
                    <td><strong>{textoDe(fila.puntaje_total)}/20</strong></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    )
  }

  if (taskId === "P03") {
    return (
      <TarjetaSeccion
        titulo={`ODS ${textoDe(d.ods_principal_numero)}: ${textoDe(d.ods_principal_nombre)}`}
        insignia={`Meta ${textoDe(d.meta_ods_especifica)}`}
      >
        <p style={{ margin: "0 0 8px" }}><strong>Línea institucional:</strong> {textoDe(d.linea_utp_vinculada)}</p>
        <RenderProsaMarkdown texto={textoDe(d.argumento_alineacion)} />
      </TarjetaSeccion>
    )
  }

  if (taskId === "P04") {
    return (
      <TarjetaSeccion
        titulo="Título oficial delimitado"
        insignia={`${textoDe(d.conteo_palabras)}/20 palabras`}
      >
        <p style={{ fontSize: "15px", fontWeight: 700, color: "var(--azul-marino)", margin: "0 0 10px" }}>
          {textoDe(d.titulo_oficial)}
        </p>
        <ul className="propuesta-lista">
          <li><strong>Variables confirmadas:</strong> {listaTextos(d.variables_confirmadas).join(" · ")}</li>
          <li><strong>Unidad de análisis:</strong> {textoDe(d.unidad_analisis_confirmada)}</li>
          <li><strong>Lugar:</strong> {textoDe(d.lugar_confirmado)} · <strong>Periodo:</strong> {textoDe(d.periodo_confirmado)}</li>
        </ul>
      </TarjetaSeccion>
    )
  }

  if (taskId === "P06") {
    return (
      <div className="propuesta-secciones">
        <TarjetaSeccion titulo="Problema Central">
          <RenderProsaMarkdown texto={textoDe(d.problema_central)} />
        </TarjetaSeccion>
        <div className="propuesta-dos-columnas">
          <TarjetaSeccion titulo="Causas Directas" insignia={`${listaTextos(d.causas_directas).length}`}>
            <ul className="propuesta-lista">
              {listaTextos(d.causas_directas).map((c, i) => <li key={i}>{c}</li>)}
            </ul>
          </TarjetaSeccion>
          <TarjetaSeccion titulo="Efectos Directos" insignia={`${listaTextos(d.efectos_directos).length}`}>
            <ul className="propuesta-lista">
              {listaTextos(d.efectos_directos).map((e, i) => <li key={i}>{e}</li>)}
            </ul>
          </TarjetaSeccion>
        </div>
        <TarjetaSeccion titulo="Formulación del Problema">
          <p style={{ fontWeight: 600, margin: "0 0 8px" }}>{textoDe(d.pregunta_general)}</p>
          <ol className="propuesta-lista">
            {listaTextos(d.preguntas_especificas).map((q, i) => <li key={i}>{q}</li>)}
          </ol>
        </TarjetaSeccion>
      </div>
    )
  }

  if (taskId === "P07" && Array.isArray(d.justificaciones)) {
    return (
      <div className="propuesta-secciones">
        {d.justificaciones.map((j, idx) => {
          if (!esObjeto(j)) return null
          const arg = textoDe(j.argumento)
          return (
            <TarjetaSeccion
              key={idx}
              titulo={`Justificación ${etiquetarClave(textoDe(j.dimension).toLowerCase())}`}
              insignia={`${contarPalabras(arg)} palabras`}
            >
              <RenderProsaMarkdown texto={arg} />
            </TarjetaSeccion>
          )
        })}
        {textoDe(d.resumen_ejecutivo) && (
          <TarjetaSeccion titulo="Síntesis Ejecutiva">
            <RenderProsaMarkdown texto={textoDe(d.resumen_ejecutivo)} />
          </TarjetaSeccion>
        )}
      </div>
    )
  }

  if (taskId === "P09") {
    return (
      <div className="propuesta-secciones">
        <TarjetaSeccion titulo="Objetivo General">
          <p style={{ fontWeight: 600, margin: 0 }}>{textoDe(d.objetivo_general)}</p>
        </TarjetaSeccion>
        <TarjetaSeccion titulo="Objetivos Específicos">
          <ol className="propuesta-lista">
            {listaTextos(d.objetivos_especificos).map((o, i) => <li key={i}>{o}</li>)}
          </ol>
        </TarjetaSeccion>
      </div>
    )
  }

  if (taskId === "P16" && Array.isArray(d.estudios)) {
    return (
      <div className="propuesta-secciones">
        {d.estudios.map((est, idx) => {
          if (!esObjeto(est)) return null
          const metEv = esObjeto(est.metodologia_evidencia) ? est.metodologia_evidencia : null
          const mueEv = esObjeto(est.muestra_evidencia) ? est.muestra_evidencia : null
          const halEv = esObjeto(est.hallazgo_evidencia) ? est.hallazgo_evidencia : null
          return (
            <TarjetaSeccion
              key={idx}
              titulo={`${textoDe(est.autores)} (${textoDe(est.anio)})`}
              insignia={textoDe(est.doi) || "Fuente del proyecto"}
            >
              <p style={{ fontWeight: 600, margin: "0 0 6px" }}>{textoDe(est.titulo)}</p>
              <p style={{ margin: "0 0 4px" }}><strong>Metodología:</strong> {textoDe(est.metodologia)}</p>
              <p style={{ margin: "0 0 4px" }}><strong>Muestra / Caso:</strong> {textoDe(est.muestra)}</p>
              <p style={{ margin: "0 0 8px" }}><strong>Hallazgo principal:</strong> {textoDe(est.hallazgo_principal)}</p>
              <div className="propuesta-evidencia-citas">
                {metEv && <small>Extracto #{textoDe(metEv.excerpt_id)} (Metodología): «{textoDe(metEv.cita_textual)}»</small>}
                {mueEv && <small>Extracto #{textoDe(mueEv.excerpt_id)} (Muestra): «{textoDe(mueEv.cita_textual)}»</small>}
                {halEv && <small>Extracto #{textoDe(halEv.excerpt_id)} (Hallazgo): «{textoDe(halEv.cita_textual)}»</small>}
              </div>
            </TarjetaSeccion>
          )
        })}
      </div>
    )
  }

  if (taskId === "P19") {
    const intl = textoDe(d.antecedentes_internacionales)
    const nac = textoDe(d.antecedentes_nacionales)
    const sint = textoDe(d.sintesis_comparativa)
    const total = contarPalabras(`${intl} ${nac} ${sint}`)
    return (
      <div className="propuesta-secciones">
        <div className="propuesta-meta-chips">
          <span className="insignia insignia-informacion">{total} palabras totales</span>
        </div>
        <TarjetaSeccion titulo="Antecedentes Internacionales" insignia={`${contarPalabras(intl)} palabras`}>
          <RenderProsaMarkdown texto={intl} />
        </TarjetaSeccion>
        <TarjetaSeccion titulo="Antecedentes Nacionales" insignia={`${contarPalabras(nac)} palabras`}>
          <RenderProsaMarkdown texto={nac} />
        </TarjetaSeccion>
        <TarjetaSeccion titulo="Síntesis Comparativa" insignia={`${contarPalabras(sint)} palabras`}>
          <RenderProsaMarkdown texto={sint} />
        </TarjetaSeccion>
      </div>
    )
  }

  if (taskId === "P20" && Array.isArray(d.referencias_formateadas)) {
    return (
      <TarjetaSeccion
        titulo={`Referencias normalizadas (${textoDe(d.estilo_citacion) || "IEEE"})`}
        insignia={`${d.referencias_formateadas.length}`}
      >
        <ol className="propuesta-lista">
          {listaTextos(d.referencias_formateadas).map((r, i) => <li key={i}>{r}</li>)}
        </ol>
      </TarjetaSeccion>
    )
  }

  return <RenderGenerico datos={d} />
}
