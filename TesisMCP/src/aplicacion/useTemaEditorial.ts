import { useEffect, useState } from "react"

export type TemaEditorial = "claro" | "oscuro"

const CLAVE_TEMA = "tesismcp:tema-editorial"
const EVENTO_TEMA = "tesismcp:tema-cambiado"

function leerTemaInicial(): TemaEditorial {
  try {
    const guardado = localStorage.getItem(CLAVE_TEMA)
    if (guardado === "claro" || guardado === "oscuro") {
      return guardado
    }
  } catch {
    // ignorar si localStorage no está disponible
  }
  return "claro"
}

export function aplicarTemaDocumento(tema: TemaEditorial) {
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-tema", tema)
  }
}

export function useTemaEditorial() {
  const [tema, establecerTemaEstado] = useState<TemaEditorial>(leerTemaInicial)

  useEffect(() => {
    aplicarTemaDocumento(tema)
  }, [tema])

  useEffect(() => {
    function manejarCambioExterno(evento: Event) {
      const detalle = (evento as CustomEvent<TemaEditorial>).detail
      if (detalle === "claro" || detalle === "oscuro") {
        establecerTemaEstado(detalle)
      }
    }
    window.addEventListener(EVENTO_TEMA, manejarCambioExterno)
    return () => window.removeEventListener(EVENTO_TEMA, manejarCambioExterno)
  }, [])

  function establecerTema(nuevo: TemaEditorial) {
    establecerTemaEstado(nuevo)
    aplicarTemaDocumento(nuevo)
    try {
      localStorage.setItem(CLAVE_TEMA, nuevo)
    } catch {
      // ignorar
    }
    window.dispatchEvent(new CustomEvent<TemaEditorial>(EVENTO_TEMA, { detail: nuevo }))
  }

  return { tema, establecerTema }
}
