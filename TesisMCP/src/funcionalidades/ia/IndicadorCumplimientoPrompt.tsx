import type { InformeCumplimientoPrompt } from "../../api/tipos"
import { TarjetaConcordanciaEvidencia } from "./TarjetaConcordanciaEvidencia"

type PropsIndicadorCumplimientoPrompt = {
  informe?: InformeCumplimientoPrompt | null
  idProyecto?: string
  compacto?: boolean
}

const ESTILOS_ESTADO: Record<
  InformeCumplimientoPrompt["status"],
  { fondo: string; borde: string; texto: string; etiqueta: string }
> = {
  PASS: {
    fondo: "var(--ed-ok-soft)",
    borde: "var(--ed-border)",
    texto: "var(--ed-ok)",
    etiqueta: "Cumplimiento verificado",
  },
  WARN: {
    fondo: "var(--ed-warn-soft)",
    borde: "var(--ed-border)",
    texto: "var(--ed-warn)",
    etiqueta: "Advertencias de calidad",
  },
  BLOCK: {
    fondo: "var(--rojo-suave)",
    borde: "var(--ed-border)",
    texto: "var(--rojo)",
    etiqueta: "Hallazgos críticos",
  },
}

export function IndicadorCumplimientoPrompt({
  informe,
  idProyecto,
  compacto = false,
}: PropsIndicadorCumplimientoPrompt) {
  if (!informe) return null
  const estilo = ESTILOS_ESTADO[informe.status] ?? ESTILOS_ESTADO.WARN

  return (
    <div
      data-testid="prompt-compliance-card"
      style={{
        padding: compacto ? "8px 10px" : "10px 12px",
        borderRadius: "8px",
        background: estilo.fondo,
        border: `1px solid ${estilo.borde}`,
        color: estilo.texto,
        fontSize: compacto ? "11.5px" : "12.5px",
        display: "grid",
        gap: "6px",
        marginBottom: "8px",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "6px" }}>
        <strong>Auditoría automática de respuesta: {estilo.etiqueta} ({informe.status})</strong>
        <span style={{ fontSize: "11px" }}>
          {informe.word_count} palabras · Cobertura del prompt: {informe.prompt_keyword_coverage}%
        </span>
      </div>
      {informe.checks.length > 0 && (
        <ul style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "2px" }}>
          {informe.checks.map((chk) => (
            <li key={chk.code}>
              <strong>[{chk.severity}]</strong> {chk.message}
            </li>
          ))}
        </ul>
      )}
      <TarjetaConcordanciaEvidencia
        concordancia={informe.evidence_concordance}
        idProyecto={idProyecto}
        compacto={compacto}
      />
    </div>
  )
}
