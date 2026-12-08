import { useEffect, useId, useState } from "react"

const PREFIJOS_MERMAID = /^(graph\b|flowchart\b|sequenceDiagram\b|classDiagram\b|stateDiagram(?:-v2)?\b|erDiagram\b|mindmap\b|gantt\b|journey\b|pie\b)/i

let mermaidInicializado = false

export function esCodigoMermaid(texto: string): boolean {
  const limpio = (texto || "").trim()
  if (!limpio) return false
  return PREFIJOS_MERMAID.test(limpio)
}

export type TemaMermaid = "neutral" | "default" | "forest" | "base"

export function VisorDiagramaMermaid({
  codigo,
  titulo = "Diagrama Mermaid",
  tema = "neutral",
  editable = false,
  alCambiarCodigo,
  mostrarModoTecnico = false,
  editorCodigoPersistente = false,
}: {
  codigo: string
  titulo?: string
  tema?: TemaMermaid
  editable?: boolean
  alCambiarCodigo?: (nuevoCodigo: string) => void
  mostrarModoTecnico?: boolean
  editorCodigoPersistente?: boolean
}) {
  const idUnico = useId().replace(/:/g, "_")
  const [svg, setSvg] = useState<string | null>(null)
  const [errorRender, setErrorRender] = useState<string | null>(null)
  const [ampliado, setAmpliado] = useState(false)
  const [zoomModal, setZoomModal] = useState(100)
  const [modoTecnico, setModoTecnico] = useState(mostrarModoTecnico)
  const [mostrarCodigo, setMostrarCodigo] = useState(false)
  const [borradorCodigo, setBorradorCodigo] = useState(codigo)
  const [temaLocal, setTemaLocal] = useState<TemaMermaid>(tema)

  useEffect(() => {
    setTemaLocal(tema)
  }, [tema])

  useEffect(() => {
    setBorradorCodigo(codigo)
  }, [codigo])

  useEffect(() => {
    if (!ampliado) return
    const manejarTecla = (e: KeyboardEvent) => {
      if (e.key === "Escape") setAmpliado(false)
    }
    window.addEventListener("keydown", manejarTecla)
    return () => window.removeEventListener("keydown", manejarTecla)
  }, [ampliado])

  useEffect(() => {
    let cancelado = false
    const fuente = (codigo || "").trim()
    if (!fuente) {
      setSvg(null)
      setErrorRender(null)
      return () => {
        cancelado = true
      }
    }
    setErrorRender(null)
    import("mermaid")
      .then(async (mod) => {
        const mermaid = mod.default
        if (!mermaidInicializado) {
          mermaid.initialize({
            startOnLoad: false,
            securityLevel: "strict",
            theme: "neutral",
          })
          mermaidInicializado = true
        }
        const renderId = `tmcp_mmd_${idUnico}`
        const fuenteConTema = !fuente.startsWith("%%{init:")
          ? `%%{init: {'theme': '${temaLocal}'}}%%\n${fuente}`
          : fuente
        const resultado = await mermaid.render(renderId, fuenteConTema)
        if (!cancelado) {
          setSvg(resultado.svg)
        }
      })
      .catch((err) => {
        if (!cancelado) {
          setSvg(null)
          setErrorRender(err instanceof Error ? err.message : "No se pudo renderizar el diagrama Mermaid.")
        }
      })

    return () => {
      cancelado = true
    }
  }, [codigo, idUnico, temaLocal])

  function descargarSvg() {
    if (!svg) return
    const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" })
    const url = URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url
    a.download = "diagrama-mermaid.svg"
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  function descargarPng() {
    if (!svg) return
    const svgEl = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement
    const viewBox = svgEl.getAttribute("viewBox")?.split(/[\s,]+/).map(Number)
    const wAttr = Number.parseFloat(svgEl.getAttribute("width") || "")
    const hAttr = Number.parseFloat(svgEl.getAttribute("height") || "")
    const ancho = viewBox && viewBox.length === 4 && viewBox[2] > 0 ? viewBox[2] : (Number.isFinite(wAttr) && wAttr > 0 ? wAttr : 960)
    const alto = viewBox && viewBox.length === 4 && viewBox[3] > 0 ? viewBox[3] : (Number.isFinite(hAttr) && hAttr > 0 ? hAttr : 540)

    const svgNormalizado = new XMLSerializer().serializeToString(svgEl)
    const img = new Image()
    const svgUrl = URL.createObjectURL(new Blob([svgNormalizado], { type: "image/svg+xml;charset=utf-8" }))
    img.onload = () => {
      const escala = 2
      const canvas = document.createElement("canvas")
      canvas.width = Math.max(1, Math.round(ancho * escala))
      canvas.height = Math.max(1, Math.round(alto * escala))
      const ctx = canvas.getContext("2d")
      if (ctx) {
        ctx.fillStyle = "#ffffff"
        ctx.fillRect(0, 0, canvas.width, canvas.height)
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
        canvas.toBlob((pngBlob) => {
          if (!pngBlob) return
          const pngUrl = URL.createObjectURL(pngBlob)
          const a = document.createElement("a")
          a.href = pngUrl
          a.download = "diagrama-mermaid.png"
          document.body.appendChild(a)
          a.click()
          document.body.removeChild(a)
          URL.revokeObjectURL(pngUrl)
        }, "image/png")
      }
      URL.revokeObjectURL(svgUrl)
    }
    img.onerror = () => {
      URL.revokeObjectURL(svgUrl)
    }
    img.src = svgUrl
  }

  const esFlowchartOrientable = /^\s*(?:%%\{init:[^\n]*\}%%\s*\n)?\s*(?:flowchart|graph)\s+(LR|TD|TB)\b/i.exec(codigo || "")

  function aplicarTemaVisual(nuevoTema: TemaMermaid) {
    setTemaLocal(nuevoTema)
    if (!editable || !alCambiarCodigo) return
    const sinInit = (codigo || "").replace(/^\s*%%\{init:[^\n]*\}%%\s*\n?/, "").trim()
    alCambiarCodigo(`%%{init: {'theme': '${nuevoTema}'}}%%\n${sinInit}`)
  }

  function alternarOrientacionVisual() {
    if (!editable || !alCambiarCodigo || !esFlowchartOrientable) return
    const actual = esFlowchartOrientable[1].toUpperCase()
    const siguiente = actual === "LR" ? "TD" : "LR"
    const actualizado = (codigo || "").replace(
      /^(\s*(?:%%\{init:[^\n]*\}%%\s*\n)?\s*(?:flowchart|graph)\s+)(?:LR|TD|TB)\b/i,
      `$1${siguiente}`,
    )
    alCambiarCodigo(actualizado)
  }

  return (
    <figure className="mermaid-tarjeta" aria-label={titulo}>
      <figcaption className="mermaid-cabecera">
        <span>{titulo}</span>
        <div className="mermaid-acciones">
          {editable && alCambiarCodigo && (
            <>
              <select
                aria-label="Tema del diagrama"
                className="boton-compacto"
                value={temaLocal}
                onChange={(e) => aplicarTemaVisual(e.target.value as TemaMermaid)}
                title="Cambiar estilo visual del diagrama"
              >
                <option value="neutral">Neutral</option>
                <option value="default">Clásico</option>
                <option value="forest">Bosque</option>
                <option value="base">Minimalista</option>
              </select>
              {esFlowchartOrientable && (
                <button
                  type="button"
                  className="boton-compacto"
                  onClick={alternarOrientacionVisual}
                  title="Cambiar orientación horizontal/vertical"
                >
                  {esFlowchartOrientable[1].toUpperCase() === "LR" ? "Vertical ↕" : "Horizontal ↔"}
                </button>
              )}
            </>
          )}
          {svg && (
            <>
              <button type="button" className="boton-compacto" onClick={() => { setZoomModal(100); setAmpliado(true) }}>
                Ampliar
              </button>
              <button type="button" className="boton-compacto" onClick={descargarPng} title="Descargar diagrama en PNG">
                PNG
              </button>
              <button type="button" className="boton-compacto" onClick={descargarSvg} title="Descargar diagrama vectorial SVG">
                SVG
              </button>
            </>
          )}
          <label style={{ display: "inline-flex", alignItems: "center", gap: "4px", fontSize: "10px", color: "var(--atenuado)", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={modoTecnico}
              onChange={(e) => {
                const activo = e.target.checked
                setModoTecnico(activo)
                if (!activo) setMostrarCodigo(false)
              }}
            />
            Modo técnico
          </label>
          {editorCodigoPersistente && editable && alCambiarCodigo ? (
            <button
              type="button"
              className={`boton-compacto ${mostrarCodigo ? "activo" : ""}`}
              disabled={!modoTecnico}
              aria-pressed={mostrarCodigo}
              onClick={() => setMostrarCodigo((v) => !v)}
            >
              {mostrarCodigo ? "Bloquear edición" : "Editar código"}
            </button>
          ) : modoTecnico && (
            <button type="button" className="boton-compacto" onClick={() => setMostrarCodigo((v) => !v)}>
              {mostrarCodigo ? "Ocultar código" : editable && alCambiarCodigo ? "Editar código" : "Ver código"}
            </button>
          )}
          <span className="insignia insignia-informacion">Diagrama</span>
        </div>
      </figcaption>
      {svg ? (
        <div
          className="mermaid-lienzo-svg"
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      ) : (
        <div className="mermaid-fallback">
          {errorRender && <p className="mermaid-aviso-error">No se pudo mostrar el diagrama ({errorRender})</p>}
          {modoTecnico && <pre className="mermaid-codigo-pre">{codigo}</pre>}
        </div>
      )}
      {editorCodigoPersistente ? (
        <div className="mermaid-panel-codigo">
          {editable && alCambiarCodigo ? (
            <>
              <textarea
                aria-label="Código fuente Mermaid"
                className="mermaid-codigo-editor"
                rows={7}
                value={borradorCodigo}
                disabled={!mostrarCodigo}
                onChange={(e) => setBorradorCodigo(e.target.value)}
              />
              <div className="mermaid-codigo-acciones">
                <button
                  type="button"
                  className="boton boton-secundario"
                  disabled={!mostrarCodigo || !borradorCodigo.trim() || borradorCodigo.trim() === codigo.trim()}
                  onClick={() => alCambiarCodigo(borradorCodigo.trim())}
                >
                  Aplicar diagrama
                </button>
              </div>
            </>
          ) : (
            <pre className="mermaid-codigo-pre">{codigo}</pre>
          )}
        </div>
      ) : modoTecnico && mostrarCodigo && (
        <div className="mermaid-panel-codigo">
          {editable && alCambiarCodigo ? (
            <>
              <textarea
                aria-label="Código fuente Mermaid"
                className="mermaid-codigo-editor"
                rows={7}
                value={borradorCodigo}
                onChange={(e) => setBorradorCodigo(e.target.value)}
              />
              <div className="mermaid-codigo-acciones">
                <button
                  type="button"
                  className="boton boton-secundario"
                  disabled={!borradorCodigo.trim() || borradorCodigo.trim() === codigo.trim()}
                  onClick={() => alCambiarCodigo(borradorCodigo.trim())}
                >
                  Aplicar diagrama
                </button>
              </div>
            </>
          ) : (
            <pre className="mermaid-codigo-pre">{codigo}</pre>
          )}
        </div>
      )}
      {ampliado && svg && (
        <div
          className="mermaid-modal-fondo"
          role="dialog"
          aria-modal="true"
          aria-label={titulo}
          onClick={() => setAmpliado(false)}
        >
          <div className="mermaid-modal-contenido" onClick={(e) => e.stopPropagation()}>
            <header className="mermaid-modal-cabecera">
              <strong>{titulo}</strong>
              <div className="mermaid-acciones">
                <button type="button" className="boton-compacto" onClick={() => setZoomModal((z) => Math.max(50, z - 25))}>-</button>
                <span className="mermaid-zoom-texto">{zoomModal}%</span>
                <button type="button" className="boton-compacto" onClick={() => setZoomModal(100)}>100%</button>
                <button type="button" className="boton-compacto" onClick={() => setZoomModal((z) => Math.min(250, z + 25))}>+</button>
                <button type="button" className="boton-compacto" onClick={descargarPng}>PNG</button>
                <button type="button" className="boton-compacto" onClick={descargarSvg}>SVG</button>
                <button type="button" className="boton boton-secundario" onClick={() => setAmpliado(false)}>Cerrar</button>
              </div>
            </header>
            <div className="mermaid-modal-lienzo">
              <div
                className="mermaid-modal-svg"
                style={{ transform: `scale(${zoomModal / 100})` }}
                dangerouslySetInnerHTML={{ __html: svg }}
              />
            </div>
          </div>
        </div>
      )}
    </figure>
  )
}
