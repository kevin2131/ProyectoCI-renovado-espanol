import { useEffect, useState } from "react"
import {
  actualizarPreliminaresProyecto,
  generarResumenAbstractProyecto,
  obtenerPreliminaresProyecto,
  type PreliminaresUTP,
} from "../../api/proyectos"
import { descargarBorradorDOCX, type EstiloExportacion, type PerfilExportacion } from "../../api/exportaciones"
import { IndicadorCarga } from "../../aplicacion/base"

type PestanaPrelim = "caratula" | "resumen" | "dedicatoria"

function contarPalabras(texto: string): number {
  return texto.trim().split(/\s+/).filter(Boolean).length
}

export function ModalPreliminaresUTP({
  idProyecto,
  puedeEditar,
  tokenCsrf,
  alCerrar,
}: {
  idProyecto: string
  puedeEditar: boolean
  tokenCsrf: string
  alCerrar: () => void
}) {
  const [pestana, establecerPestana] = useState<PestanaPrelim>("caratula")
  const [datos, establecerDatos] = useState<PreliminaresUTP | null>(null)
  const [palabrasTexto, establecerPalabrasTexto] = useState("")
  const [keywordsTexto, establecerKeywordsTexto] = useState("")
  const [cargando, establecerCargando] = useState(true)
  const [guardando, establecerGuardando] = useState(false)
  const [generandoIA, establecerGenerandoIA] = useState(false)
  const [exportando, establecerExportando] = useState(false)
  const [estiloDocx, establecerEstiloDocx] = useState<EstiloExportacion>("APA_7")
  const [perfilDocx, establecerPerfilDocx] = useState<PerfilExportacion>("UTP_SISTEMAS")
  const [aviso, establecerAviso] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null)

  useEffect(() => {
    let activo = true
    obtenerPreliminaresProyecto(idProyecto)
      .then((res) => {
        if (!activo) return
        establecerDatos(res)
        establecerPalabrasTexto((res.palabras_clave ?? []).join(", "))
        establecerKeywordsTexto((res.keywords ?? []).join(", "))
        establecerCargando(false)
      })
      .catch((err) => {
        if (!activo) return
        establecerAviso({ tipo: "error", texto: err instanceof Error ? err.message : "No se pudieron cargar los preliminares." })
        establecerCargando(false)
      })
    return () => {
      activo = false
    }
  }, [idProyecto])

  function actualizarCampo<K extends keyof PreliminaresUTP>(campo: K, valor: PreliminaresUTP[K]) {
    establecerDatos((prev) => (prev ? { ...prev, [campo]: valor } : prev))
  }

  async function manejarGuardar() {
    if (!datos || !puedeEditar || guardando) return
    establecerGuardando(true)
    establecerAviso(null)
    try {
      const actualizado = await actualizarPreliminaresProyecto(
        idProyecto,
        {
          ...datos,
          palabras_clave: palabrasTexto.split(",").map((x) => x.trim()).filter(Boolean),
          keywords: keywordsTexto.split(",").map((x) => x.trim()).filter(Boolean),
        },
        tokenCsrf,
      )
      establecerDatos(actualizado)
      establecerPalabrasTexto((actualizado.palabras_clave ?? []).join(", "))
      establecerKeywordsTexto((actualizado.keywords ?? []).join(", "))
      establecerAviso({ tipo: "ok", texto: "Preliminares UTP guardados correctamente." })
    } catch (err) {
      establecerAviso({ tipo: "error", texto: err instanceof Error ? err.message : "No se pudieron guardar los cambios." })
    } finally {
      establecerGuardando(false)
    }
  }

  async function manejarGenerarResumenIA() {
    if (!puedeEditar || generandoIA) return
    establecerGenerandoIA(true)
    establecerAviso(null)
    try {
      const generado = await generarResumenAbstractProyecto(idProyecto, false, tokenCsrf)
      establecerDatos((prev) =>
        prev
          ? {
              ...prev,
              resumen: generado.resumen,
              palabras_clave: generado.palabras_clave,
              abstract: generado.abstract,
              keywords: generado.keywords,
            }
          : prev,
      )
      establecerPalabrasTexto((generado.palabras_clave ?? []).join(", "))
      establecerKeywordsTexto((generado.keywords ?? []).join(", "))
      establecerPestana("resumen")
      establecerAviso({
        tipo: "ok",
        texto: "Resumen y Abstract generados con base en tus capítulos reales. Revísalos y pulsa Guardar.",
      })
    } catch (err) {
      establecerAviso({ tipo: "error", texto: err instanceof Error ? err.message : "No se pudo generar el Resumen con IA." })
    } finally {
      establecerGenerandoIA(false)
    }
  }

  async function manejarExportar() {
    if (exportando) return
    establecerExportando(true)
    establecerAviso(null)
    try {
      const archivo = await descargarBorradorDOCX(idProyecto, estiloDocx, perfilDocx)
      establecerAviso({ tipo: "ok", texto: `Descarga iniciada: ${archivo}` })
    } catch (err) {
      establecerAviso({ tipo: "error", texto: err instanceof Error ? err.message : "No se pudo exportar el DOCX." })
    } finally {
      establecerExportando(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="titulo-modal-preliminares"
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(15, 23, 42, 0.55)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "16px",
        zIndex: 80,
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) alCerrar()
      }}
    >
      <div
        style={{
          width: "min(760px, 100%)",
          maxHeight: "90vh",
          overflowY: "auto",
          borderRadius: "14px",
          background: "var(--ed-surface, #ffffff)",
          border: "1px solid var(--ed-border, #e7e7e7)",
          boxShadow: "0 20px 50px rgba(15, 23, 42, 0.25)",
          padding: "20px",
          display: "grid",
          gap: "14px",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "10px" }}>
          <div>
            <span className="ed-badge accent">Estructura Oficial UTP · Ing. de Sistemas e Informática</span>
            <h2 id="titulo-modal-preliminares" style={{ margin: "6px 0 2px", fontSize: "18px" }}>
              Preliminares y Exportación de Tesis
            </h2>
            <p style={{ margin: 0, fontSize: "12.5px", color: "var(--ed-muted)" }}>
              Configura carátula, dedicatoria, agradecimiento, Resumen y Abstract. Al exportar en formato UTP se incluyen automáticamente Índices Word, Introducción, Capítulos I–III, Referencias y Anexos.
            </p>
          </div>
          <button type="button" className="ed-btn ed-btn-ghost" onClick={alCerrar} aria-label="Cerrar ventana">
            ✕
          </button>
        </div>

        <div style={{ display: "flex", gap: "6px", borderBottom: "1px solid var(--ed-border, #e7e7e7)", paddingBottom: "8px", flexWrap: "wrap" }}>
          {(
            [
              ["caratula", "Carátula UTP"],
              ["resumen", "Resumen y Abstract"],
              ["dedicatoria", "Dedicatoria y Agradecimiento"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              className={`ed-btn ${pestana === id ? "ed-btn-primary" : "ed-btn-ghost"}`}
              onClick={() => establecerPestana(id)}
            >
              {label}
            </button>
          ))}
        </div>

        {aviso && (
          <div className={`aviso ${aviso.tipo === "error" ? "aviso-error" : "aviso-exito"}`} role={aviso.tipo === "error" ? "alert" : "status"}>
            {aviso.texto}
          </div>
        )}

        {cargando || !datos ? (
          <div style={{ padding: "24px", textAlign: "center", color: "var(--ed-muted)" }}><IndicadorCarga>Cargando preliminares…</IndicadorCarga></div>
        ) : pestana === "caratula" ? (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "10px" }}>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Universidad
              <input className="ed-input" value={datos.universidad} disabled={!puedeEditar} onChange={(e) => actualizarCampo("universidad", e.target.value)} />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Facultad
              <input className="ed-input" value={datos.facultad} disabled={!puedeEditar} onChange={(e) => actualizarCampo("facultad", e.target.value)} />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Carrera profesional
              <input className="ed-input" value={datos.carrera} disabled={!puedeEditar} onChange={(e) => actualizarCampo("carrera", e.target.value)} />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Tipo de documento
              <input className="ed-input" value={datos.tipo_documento} disabled={!puedeEditar} onChange={(e) => actualizarCampo("tipo_documento", e.target.value)} placeholder="Tesis / Plan de Tesis" />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px", gridColumn: "1 / -1" }}>
              Grado / Título a optar
              <input className="ed-input" value={datos.grado_optar} disabled={!puedeEditar} onChange={(e) => actualizarCampo("grado_optar", e.target.value)} />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Autor(es)
              <input className="ed-input" value={datos.autor_nombre} disabled={!puedeEditar} onChange={(e) => actualizarCampo("autor_nombre", e.target.value)} />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Asesor
              <input className="ed-input" value={datos.asesor_nombre} disabled={!puedeEditar} onChange={(e) => actualizarCampo("asesor_nombre", e.target.value)} />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Ciudad
              <input className="ed-input" value={datos.ciudad} disabled={!puedeEditar} onChange={(e) => actualizarCampo("ciudad", e.target.value)} />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Año
              <input className="ed-input" value={datos.anio} disabled={!puedeEditar} onChange={(e) => actualizarCampo("anio", e.target.value)} />
            </label>
          </div>
        ) : pestana === "resumen" ? (
          <div style={{ display: "grid", gap: "12px" }}>
            {puedeEditar && (
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                  La IA redacta el Resumen (150–250 palabras) y Abstract usando únicamente tus capítulos y pasos reales guardados.
                </span>
                <button
                  type="button"
                  className="ed-btn ed-btn-primary"
                  disabled={generandoIA}
                  onClick={() => void manejarGenerarResumenIA()}
                >
                  {generandoIA ? <IndicadorCarga>Generando Resumen y Abstract…</IndicadorCarga> : "Generar Resumen y Abstract con IA"}
                </button>
              </div>
            )}
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              <span>Resumen (Español) · <strong>{contarPalabras(datos.resumen)} palabras</strong></span>
              <textarea
                className="ed-input"
                rows={5}
                value={datos.resumen}
                disabled={!puedeEditar}
                onChange={(e) => actualizarCampo("resumen", e.target.value)}
                placeholder="Contexto del problema, objetivo general, diseño metodológico y alcance esperado…"
              />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Palabras clave (separadas por coma)
              <input
                className="ed-input"
                value={palabrasTexto}
                disabled={!puedeEditar}
                onChange={(e) => establecerPalabrasTexto(e.target.value)}
                placeholder="ingeniería de sistemas, arquitectura web, gestión metodológica, tesis"
              />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              <span>Abstract (English) · <strong>{contarPalabras(datos.abstract)} words</strong></span>
              <textarea
                className="ed-input"
                rows={5}
                value={datos.abstract}
                disabled={!puedeEditar}
                onChange={(e) => actualizarCampo("abstract", e.target.value)}
                placeholder="Academic English translation of the thesis abstract…"
              />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Keywords (comma-separated)
              <input
                className="ed-input"
                value={keywordsTexto}
                disabled={!puedeEditar}
                onChange={(e) => establecerKeywordsTexto(e.target.value)}
                placeholder="systems engineering, web architecture, methodological guidance, thesis"
              />
            </label>
          </div>
        ) : (
          <div style={{ display: "grid", gap: "12px" }}>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Dedicatoria (opcional)
              <textarea
                className="ed-input"
                rows={4}
                value={datos.dedicatoria}
                disabled={!puedeEditar}
                onChange={(e) => actualizarCampo("dedicatoria", e.target.value)}
                placeholder="A mi familia y docentes que acompañaron este proceso…"
              />
            </label>
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Agradecimiento (opcional)
              <textarea
                className="ed-input"
                rows={4}
                value={datos.agradecimiento}
                disabled={!puedeEditar}
                onChange={(e) => actualizarCampo("agradecimiento", e.target.value)}
                placeholder="A la Universidad Tecnológica del Perú y a mi asesor por su orientación…"
              />
            </label>
          </div>
        )}

        {/* Pie de exportación y guardado */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "10px",
            flexWrap: "wrap",
            borderTop: "1px solid var(--ed-border, #e7e7e7)",
            paddingTop: "12px",
          }}
        >
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
            <select
              className="ed-input"
              style={{ width: "auto", fontSize: "12.5px" }}
              value={perfilDocx}
              onChange={(e) => establecerPerfilDocx(e.target.value as PerfilExportacion)}
              aria-label="Formato de estructura DOCX"
            >
              <option value="UTP_SISTEMAS">Estructura Oficial UTP (Carátula + Resumen + Cap. I–III + Anexos)</option>
              <option value="TRABAJO">Borrador por capítulos de trabajo (Cap. 1–7)</option>
            </select>
            <select
              className="ed-input"
              style={{ width: "auto", fontSize: "12.5px" }}
              value={estiloDocx}
              onChange={(e) => establecerEstiloDocx(e.target.value as EstiloExportacion)}
              aria-label="Estilo bibliográfico DOCX"
            >
              <option value="APA_7">APA 7ª ed.</option>
              <option value="IEEE">IEEE</option>
            </select>
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            {puedeEditar && (
              <button type="button" className="ed-btn ed-btn-ghost" disabled={guardando} onClick={() => void manejarGuardar()}>
                {guardando ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Guardar preliminares"}
              </button>
            )}
            <button type="button" className="ed-btn ed-btn-primary" disabled={exportando} onClick={() => void manejarExportar()}>
              {exportando ? "Exportando…" : "Descargar DOCX"}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
