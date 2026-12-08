import type { ReactNode } from "react"

/** Copia literal del sistema de iconos de la maqueta de Figma (AplicacionDemo.tsx). */
export type NombreIconoTesis =
  | "libro"
  | "flecha"
  | "comentario"
  | "documento"
  | "descargar"
  | "editar"
  | "inicio"
  | "biblioteca"
  | "personas"
  | "configuracion"
  | "destello"
  | "grafica"
  | "proyectos"
  | "sol"
  | "amanecer"
  | "luna"

const rutasIconosTesis: Record<NombreIconoTesis, ReactNode> = {
  libro: (
    <>
      <path d="M3 5.5A4.5 4.5 0 0 1 7.5 4H11v16H7.5A4.5 4.5 0 0 0 3 21.5zM21 5.5A4.5 4.5 0 0 0 16.5 4H13v16h3.5a4.5 4.5 0 0 1 4.5 1.5z" />
    </>
  ),
  flecha: <path d="m9 18 6-6-6-6" />,
  comentario: <path d="M4 4h16v12H9l-5 4z" />,
  documento: (
    <>
      <path d="M6 2.5h8l4 4V21H6z" />
      <path d="M14 2.5v4h4M9 11h6M9 15h6" />
    </>
  ),
  descargar: (
    <>
      <path d="M12 4v12M7 11l5 5 5-5M4 20h16" />
    </>
  ),
  editar: (
    <>
      <path d="m4 20 4.2-1 10.9-10.9-3.2-3.2L5 15.8zM14.8 6l3.2 3.2" />
    </>
  ),
  inicio: (
    <>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5.5 9.5V21h13V9.5M9 21v-7h6v7" />
    </>
  ),
  biblioteca: (
    <>
      <path d="M4 4h4v16H4zM10 4h4v16h-4zM16.5 5l3.5-1 3.5 15-3.5 1z" />
    </>
  ),
  personas: (
    <>
      <circle cx="9" cy="8" r="3" />
      <path d="M3 20c0-4 2-6 6-6s6 2 6 6M16 4.5a3 3 0 0 1 0 6M17 14c2.7.4 4 2.4 4 5" />
    </>
  ),
  configuracion: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.6 1.6 0 0 1 1.6-1 1.7 1.7 0 0 0 1.6-1Z" />
      <path d="m6 6 12 12M18 6 6 18" />
    </>
  ),
  grafica: (
    <>
      <path d="M4 20h16M7 16v-5M12 16V7M17 16v-8" />
    </>
  ),
  proyectos: (
    <>
      <rect x="3.5" y="3.5" width="7" height="7" rx="1.2" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="1.2" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="1.2" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="1.2" />
    </>
  ),
  destello: (
    <>
      <path d="m12 3 1.4 4.1L17.5 8.5l-4.1 1.4L12 14l-1.4-4.1-4.1-1.4 4.1-1.4zM18.5 15l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z" />
    </>
  ),
  sol: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.65 17.65l1.42 1.42M2 12h2M20 12h2M4.93 19.07l1.42-1.42M17.65 6.35l1.42-1.42" />
    </>
  ),
  amanecer: (
    <>
      <path d="M3 17h18M5 21h14M12 3v2M5.64 6.64l1.42 1.42M18.36 6.64l-1.42 1.42M4 15a8 8 0 0 1 16 0" />
    </>
  ),
  luna: <path d="M20.2 15.6A8.5 8.5 0 0 1 8.4 3.8 8.5 8.5 0 1 0 20.2 15.6Z" />,
}

export function Icono({
  nombre,
  tamano = 18,
}: {
  nombre: NombreIconoTesis
  tamano?: number
}) {
  if (nombre === "libro") {
    return (
      <span
        className="material-symbols-outlined"
        style={{ fontSize: tamano }}
        aria-hidden="true"
      >
        menu_book
      </span>
    )
  }

  return (
    <svg
      className="icono"
      width={tamano}
      height={tamano}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {rutasIconosTesis[nombre]}
    </svg>
  )
}

export function IndicadorCarga({ children }: { children?: ReactNode }) {
  return (
    <span className="indicador-carga-texto">
      <span className="material-symbols-outlined indicador-carga-icono" aria-hidden="true">
        progress_activity
      </span>
      {children !== undefined && <span>{children}</span>}
    </span>
  )
}

export function Boton({
  children,
  variante = "principal",
  icono,
  deshabilitado,
  onClick,
  title,
}: {
  children: ReactNode
  variante?: "principal" | "secundario" | "exito" | "peligro" | "discreto"
  icono?: NombreIconoTesis
  deshabilitado?: boolean
  onClick?: () => void
  title?: string
}) {
  return (
    <button
      className={`boton boton-${variante}`}
      disabled={deshabilitado}
      onClick={onClick}
      title={title}
    >
      {icono && <Icono nombre={icono} tamano={16} />}
      <span>{children}</span>
    </button>
  )
}

const mapaEstados: Record<string, string> = {
  "No iniciado": "neutro",
  Borrador: "neutro",
  "Solo metadatos": "neutro",
  "En progreso": "azul",
  "En curso": "azul",
  "Texto completo disponible": "azul",
  "En revisión": "violeta",
  "Con observaciones": "peligro",
  Aprobado: "exito",
  Pendiente: "advertencia",
  "Pendiente de revisión": "advertencia",
}

export function InsigniaEstado({
  children,
  punto = true,
}: {
  children: string
  punto?: boolean
}) {
  const tono = mapaEstados[children] || "neutro"
  return (
    <span className={`estado estado-${tono}`}>
      {punto && <span className="punto-estado" />}
      {children}
    </span>
  )
}
