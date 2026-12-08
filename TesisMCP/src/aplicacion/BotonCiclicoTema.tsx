import { Icono } from "./base"
import type { TemaEditorial } from "./useTemaEditorial"

const temas: Record<TemaEditorial, { etiqueta: string; icono: "sol" | "luna"; siguiente: TemaEditorial }> = {
  claro: { etiqueta: "Claro", icono: "sol", siguiente: "oscuro" },
  oscuro: { etiqueta: "Oscuro", icono: "luna", siguiente: "claro" },
}

export function BotonCiclicoTema({
  tema,
  alCambiarTema,
  className = "tema-editorial-boton activo",
  soloIcono = false,
}: {
  tema: TemaEditorial
  alCambiarTema: (tema: TemaEditorial) => void
  className?: string
  soloIcono?: boolean
}) {
  const actual = temas[tema]
  const siguiente = temas[actual.siguiente]

  return (
    <button
      type="button"
      className={`${className}${soloIcono ? " tema-editorial-boton-solo-icono" : ""}`}
      aria-label={`Tema actual: ${actual.etiqueta}. Cambiar a ${siguiente.etiqueta}`}
      title={`Tema actual: ${actual.etiqueta}. Pulsa para cambiar a ${siguiente.etiqueta}`}
      onClick={() => alCambiarTema(actual.siguiente)}
    >
      <Icono nombre={actual.icono} tamano={14} />
      {!soloIcono && <span>{actual.etiqueta}</span>}
    </button>
  )
}
