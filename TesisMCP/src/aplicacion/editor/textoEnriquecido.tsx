import { Fragment } from "react"

/** Limpia marcadores crudos de Markdown (**, *, #) para vistas previas cortas o citas ancladas. */
export function limpiarSintaxisMarkdown(texto: string): string {
  if (!texto) return ""
  return texto
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/\*(.+?)\*/g, "$1")
    .replace(/\*\*/g, "")
}

/** Renderiza texto con **negritas** y *cursivas* reales sin exponer asteriscos crudos. */
export function TextoInlineEnriquecido({ texto }: { texto: string }) {
  const limpio = (texto || "").replace(/^#{1,6}\s+/gm, "")
  const partes = limpio.split(/(\*\*[^*]+?\*\*|\*[^*]+?\*)/g)
  return (
    <>
      {partes.map((parte, idx) => {
        if (parte.startsWith("**") && parte.endsWith("**") && parte.length > 4) {
          return <strong key={idx}>{parte.slice(2, -2)}</strong>
        }
        if (parte.startsWith("*") && parte.endsWith("*") && parte.length > 2) {
          return <em key={idx}>{parte.slice(1, -1)}</em>
        }
        return <Fragment key={idx}>{parte.replace(/\*\*/g, "")}</Fragment>
      })}
    </>
  )
}
