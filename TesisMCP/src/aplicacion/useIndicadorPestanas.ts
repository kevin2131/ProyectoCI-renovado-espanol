import { useLayoutEffect, useRef } from "react"

export function useIndicadorPestanas<T extends HTMLElement>(pestanaActiva: string) {
  const contenedorRef = useRef<T | null>(null)

  useLayoutEffect(() => {
    const contenedor = contenedorRef.current
    if (!contenedor) return

    const actualizarPosicion = () => {
      const activa = contenedor.querySelector<HTMLElement>(".activo")
      if (!activa) return
      const rectanguloContenedor = contenedor.getBoundingClientRect()
      const rectanguloPestana = activa.getBoundingClientRect()
      contenedor.style.setProperty(
        "--pestana-indicador-x",
        `${rectanguloPestana.left - rectanguloContenedor.left}px`,
      )
      contenedor.style.setProperty(
        "--pestana-indicador-y",
        `${rectanguloPestana.top - rectanguloContenedor.top}px`,
      )
      contenedor.style.setProperty("--pestana-indicador-ancho", `${rectanguloPestana.width}px`)
      contenedor.style.setProperty("--pestana-indicador-alto", `${rectanguloPestana.height}px`)
    }

    actualizarPosicion()
    contenedor.dataset.indicadorListo = "true"

    const redimension = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(actualizarPosicion)
    redimension?.observe(contenedor)
    contenedor.querySelectorAll("button").forEach((boton) => redimension?.observe(boton))

    const mutaciones = typeof MutationObserver === "undefined" ? null : new MutationObserver(actualizarPosicion)
    mutaciones?.observe(contenedor, {
      attributes: true,
      attributeFilter: ["class"],
      childList: true,
      subtree: true,
    })
    window.addEventListener("resize", actualizarPosicion)

    return () => {
      redimension?.disconnect()
      mutaciones?.disconnect()
      window.removeEventListener("resize", actualizarPosicion)
    }
  }, [pestanaActiva])

  return contenedorRef
}
