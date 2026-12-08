import { type IdSeccionPreview, type ProyectoPreviewDemo } from "./mapaConexiones"

export function VistaResumenTesisPreview({
  proyectoActivo,
  alNavegar,
}: {
  proyectoActivo: ProyectoPreviewDemo
  alNavegar: (sec: IdSeccionPreview) => void
}) {
  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px", flexWrap: "wrap" }}>
        <div>
          <span className="ed-badge accent" style={{ marginBottom: "6px" }}>
            {proyectoActivo.codigo} · Rol activo: {proyectoActivo.rol} · {proyectoActivo.estilo}
          </span>
          <h1 className="editorial-page-title">{proyectoActivo.titulo}</h1>
          <p className="editorial-page-sub">
            Resumen ejecutivo del avance metodológico, fuentes verificadas y estado de revisión humana.
          </p>
        </div>
        <div style={{ display: "flex", gap: "8px" }}>
          <button type="button" className="ed-btn ed-btn-ghost" onClick={() => alNavegar("biblioteca")}>
            Buscar fuentes
          </button>
          <button
            type="button"
            className="ed-btn ed-btn-primary"
            onClick={() => alNavegar(proyectoActivo.rol === "Asesor" ? "supervision" : "editor")}
          >
            {proyectoActivo.rol === "Asesor" ? "Abrir revisión del tesista" : "Continuar redactando"}
          </button>
        </div>
      </div>

      <div className="ed-kpi-grid">
        <div className="ed-kpi-card">
          <span>Avance metodológico</span>
          <strong>{proyectoActivo.avance}</strong>
          <small>Etapas desacopladas P01–P32</small>
        </div>
        <div className="ed-kpi-card">
          <span>Fuentes verificadas</span>
          <strong>2 PDFs</strong>
          <small>100% con huella SHA-256</small>
        </div>
        <div className="ed-kpi-card">
          <span>Observaciones abiertas</span>
          <strong>1 pendiente</strong>
          <small>Capítulo II · Dr. Asesor UTP</small>
        </div>
        <div className="ed-kpi-card">
          <span>Gobernanza IA</span>
          <strong>0 auto-aprob.</strong>
          <small>Decisión siempre humana</small>
        </div>
      </div>

      <div className="linear-group">
        <div className="linear-group-header">
          <span>Estado por capítulo</span>
          <span>Haz clic para abrir</span>
        </div>
        {[
          { num: "Cap. I", titulo: "Planteamiento del Problema", estado: "done", badge: "Aprobado · DOCX listo" },
          { num: "Cap. II", titulo: "Marco Teórico y Antecedentes", estado: "progress", badge: "En borrador · 1 obs." },
          { num: "Cap. III", titulo: "Metodología y Diseño del Prototipo", estado: "todo", badge: "Pendiente" },
        ].map((cap) => (
          <div
            key={cap.num}
            className="linear-row"
            style={{ cursor: "pointer" }}
            onClick={() => alNavegar("editor")}
          >
            <div className="linear-row-left">
              <span className={`linear-dot ${cap.estado}`} />
              <span className="linear-code">{cap.num}</span>
              <span style={{ fontWeight: 500, color: "var(--ed-text)" }}>{cap.titulo}</span>
            </div>
            <span className={`ed-badge ${cap.estado === "done" ? "ok" : cap.estado === "progress" ? "warn" : ""}`}>
              {cap.badge}
            </span>
          </div>
        ))}
      </div>
    </>
  )
}
