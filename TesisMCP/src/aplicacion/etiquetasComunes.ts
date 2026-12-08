/** Catálogo compartido de títulos de capítulos y etiquetas en español para la UI. */

export const TITULOS_CAPITULO_CATALOGO: Record<number, string> = {
  1: "Introducción y alcance",
  2: "Problema, justificación y aporte",
  3: "Objetivos, preguntas e hipótesis",
  4: "Revisión de literatura y antecedentes",
  5: "Marco teórico y conceptual",
  6: "Metodología",
  7: "Instrumentos de recolección",
}

export const PASOS_PUNTO_CERO = new Set(["P01", "P02", "P03", "P04"])

const DICCIONARIO_ESTADOS: Record<string, string> = {
  DRAFT: "Borrador",
  READY: "En revisión",
  CHANGES_REQUESTED: "Con observaciones",
  APPROVED: "Aprobado",
  PUBLISHED: "Publicado",
  ARCHIVED: "Archivado",
  ACTIVE: "Activo",
  QUEUED: "En cola",
  RUNNING: "En proceso",
  SUCCEEDED: "Completado",
  FAILED: "Fallido",
  CANCELLED: "Cancelado",
  PENDING_ACCEPTANCE: "Pendiente de decisión",
  ACCEPTED: "Aceptado",
  REJECTED: "Rechazado",
  TEXT_CHECKED: "Texto verificado",
  METADATA_ONLY: "Solo metadatos",
  UNVERIFIED_METADATA: "Metadatos por verificar",
  UNVERIFIED: "Sin verificar",
  VERIFIED: "Verificado",
  POPPLER: "PDF nativo (Poppler)",
  GROBID: "PDF académico (GROBID)",
  OCR: "OCR procesado",
  INDEPENDENT: "Independiente",
  DEPENDENT: "Dependiente",
  OTHER: "Constructo",
  BASE_CATALOG: "Plantilla maestra UTP",
  USER_EDITED: "Personalizada por tesista",
  AI_SUGGESTED: "Sugerida por IA",
}

export function traducirEtiquetaEstado(valor?: string | null): string {
  if (!valor) return "—"
  const clave = String(valor).trim().toUpperCase()
  return DICCIONARIO_ESTADOS[clave] ?? valor
}

export function limpiarSaludoNombre(displayName: string): string {
  const limpio = (displayName || "").trim()
  if (!limpio) return "tesista"
  const partes = limpio.split(/\s+/)
  // Si empieza con abreviatura académica (Dr., Dra., Mg., Ing.), incluir el nombre siguiente
  if (partes.length >= 2 && /^(dr|dra|ing|mg|lic|prof)\.?$/i.test(partes[0])) {
    return `${partes[0].replace(/\.$/, ".")} ${partes[1].replace(/\.+$/, "")}`
  }
  return partes[0].replace(/\.+$/, "")
}
