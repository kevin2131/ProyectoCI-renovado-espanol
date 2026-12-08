const CLAVE_FUENTES_RECIENTES = "tesismcp-editor-fuentes-recientes-v1"
const MAX_FUENTES_RECIENTES = 8

type FuenteLocal = { family: string }
type VentanaConFuentesLocales = Window & {
  queryLocalFonts?: () => Promise<FuenteLocal[]>
}

export async function consultarFamiliasLocales(): Promise<string[]> {
  const consultar = (window as VentanaConFuentesLocales).queryLocalFonts
  if (!consultar) {
    throw new Error("Este navegador no permite consultar las fuentes instaladas.")
  }
  const fuentes = await consultar()
  return [...new Set(fuentes.map((fuente) => fuente.family.trim()).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" }))
}

export function leerFuentesRecientes(): string[] {
  const valor = window.localStorage.getItem(CLAVE_FUENTES_RECIENTES)
  if (!valor) return []
  const datos: unknown = JSON.parse(valor)
  if (!Array.isArray(datos) || datos.some((fuente) => typeof fuente !== "string")) {
    throw new Error("La lista de fuentes recientes tiene un formato no válido.")
  }
  return [...new Set(datos.map((fuente) => fuente.trim()).filter(Boolean))]
    .slice(0, MAX_FUENTES_RECIENTES)
}

export function guardarFuenteReciente(familia: string): string[] {
  const recientes = [
    familia,
    ...leerFuentesRecientes().filter((fuente) => fuente !== familia),
  ].slice(0, MAX_FUENTES_RECIENTES)
  window.localStorage.setItem(CLAVE_FUENTES_RECIENTES, JSON.stringify(recientes))
  return recientes
}
