export const etiquetaPorEstado: Record<string, string> = {
  DRAFT: "Borrador",
  READY: "En revisión",
  CHANGES_REQUESTED: "Con observaciones",
  APPROVED: "Aprobado",
}

export function etiquetaEstadoCapitulo(estado: string): string {
  return etiquetaPorEstado[estado] ?? estado
}
