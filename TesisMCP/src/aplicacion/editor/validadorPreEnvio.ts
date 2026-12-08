import type { BloqueCapitulo, ComentarioRevision } from "../../api/tipos"

const MARCADORES_PENDIENTES = [
  "[COMPLETAR",
  "TÍTULO POR DEFINIR",
  "NUEVO TEXTO",
  "TBD",
]

export type ResultadoValidacionPreEnvio = {
  advertencias: string[]
  palabras: number
  observacionesAbiertas: number
  marcadoresEncontrados: string[]
}

function textoDeBloque(bloque: BloqueCapitulo): string {
  if ("text" in bloque && typeof bloque.text === "string") return bloque.text
  if ("items" in bloque && Array.isArray(bloque.items)) return bloque.items.join(" ")
  if ("caption" in bloque && typeof bloque.caption === "string") return bloque.caption
  return ""
}

export function validarCapituloPreEnvio(
  bloques: BloqueCapitulo[],
  comentarios: ComentarioRevision[],
): ResultadoValidacionPreEnvio {
  const textoCompleto = bloques.map(textoDeBloque).join("\n").trim()
  const palabras = textoCompleto ? textoCompleto.split(/\s+/).length : 0
  const textoUpper = textoCompleto.toUpperCase()

  const marcadoresEncontrados = MARCADORES_PENDIENTES.filter((m) => textoUpper.includes(m))
  const observacionesAbiertas = comentarios.filter((c) => c.status === "OPEN").length

  const advertencias: string[] = []
  if (palabras < 20) {
    advertencias.push(`El capítulo tiene muy poco texto (${palabras} palabras).`)
  }
  if (marcadoresEncontrados.length > 0) {
    advertencias.push(
      `Se detectaron marcadores sin editar: ${marcadoresEncontrados.join(", ")}.`,
    )
  }
  if (observacionesAbiertas > 0) {
    advertencias.push(
      `Aún hay ${observacionesAbiertas} observación(es) abierta(s) del asesor sin marcar como atendida(s).`,
    )
  }

  return {
    advertencias,
    palabras,
    observacionesAbiertas,
    marcadoresEncontrados,
  }
}
