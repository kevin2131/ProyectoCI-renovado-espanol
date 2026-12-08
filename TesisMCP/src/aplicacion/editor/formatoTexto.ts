export type PropiedadFormatoTexto = "font_family" | "font_size_pt"

export type ControlFormatoTexto = {
  aplicar: (propiedad: PropiedadFormatoTexto, valor: string | number) => void
}
