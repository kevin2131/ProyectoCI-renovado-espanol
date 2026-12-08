import { useNavigate } from "react-router"
import type { DiagnosticoConcordanciaEvidencia } from "../../api/tipos"

type PropsTarjetaConcordancia = {
  concordancia?: DiagnosticoConcordanciaEvidencia | null
  idProyecto?: string
  compacto?: boolean
}

export function TarjetaConcordanciaEvidencia({
  concordancia,
  idProyecto,
  compacto = false,
}: PropsTarjetaConcordancia) {
  const navegar = useNavigate()
  if (!concordancia) return null

  const tieneCitasInvalidas = concordancia.invalid_citation_indices.length > 0
  const tieneBrechas = concordancia.evidence_gaps.length > 0
  const borde = "var(--ed-border)"
  const fondo = tieneCitasInvalidas ? "var(--rojo-suave)" : tieneBrechas ? "var(--ed-warn-soft)" : "var(--ed-ok-soft)"
  const textoColor = tieneCitasInvalidas ? "var(--rojo)" : tieneBrechas ? "var(--ed-warn)" : "var(--ed-ok)"

  return (
    <div
      data-testid="concordancia-evidencia-card"
      style={{
        padding: compacto ? "7px 9px" : "9px 12px",
        borderRadius: "8px",
        background: fondo,
        border: `1px solid ${borde}`,
        color: textoColor,
        fontSize: compacto ? "11.5px" : "12.5px",
        display: "grid",
        gap: "6px",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "6px" }}>
        <strong>Concordancia con fuentes y variables</strong>
        <span style={{ fontSize: "11px" }}>
          {concordancia.cited_source_indices.length} cita(s) [N] válidas · {concordancia.verified_sources_total} fuente(s) en Biblioteca
        </span>
      </div>

      {concordancia.variables_total > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "4px", alignItems: "center" }}>
          <span style={{ fontSize: "11px", fontWeight: 600 }}>Variables:</span>
          {concordancia.variables_covered.map((v) => (
            <span
              key={`cov-${v}`}
              style={{
                background: "var(--ed-ok-soft)",
                color: "var(--ed-ok)",
                border: "1px solid var(--ed-border)",
                borderRadius: "999px",
                padding: "1px 7px",
                fontSize: "11px",
              }}
            >
              ✓ {v}
            </span>
          ))}
          {concordancia.variables_missing.map((v) => (
            <span
              key={`mis-${v}`}
              style={{
                background: "var(--ed-warn-soft)",
                color: "var(--ed-warn)",
                border: "1px solid var(--ed-border)",
                borderRadius: "999px",
                padding: "1px 7px",
                fontSize: "11px",
              }}
            >
              ! {v}
            </span>
          ))}
        </div>
      )}

      {tieneBrechas && (
        <ul style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "2px" }}>
          {concordancia.evidence_gaps.map((gap, i) => (
            <li key={i}>{gap}</li>
          ))}
        </ul>
      )}

      {concordancia.needs_more_sources && idProyecto && (
        <div>
          <button
            type="button"
            className="boton boton-secundario"
            style={{ fontSize: "11.5px", padding: "3px 9px" }}
            onClick={() => navegar(`/proyectos/${encodeURIComponent(idProyecto)}/biblioteca`)}
          >
            Buscar más fuentes en Biblioteca
          </button>
        </div>
      )}
    </div>
  )
}
