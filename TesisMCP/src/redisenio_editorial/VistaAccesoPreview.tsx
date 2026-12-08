import { useState } from "react"
import { Icono } from "../aplicacion/base"

export function VistaAccesoPreview({ alEntrar }: { alEntrar: () => void }) {
  const [modo, establecerModo] = useState<"login" | "registro">("login")

  return (
    <div className="ed-auth-shell">
      <div className="ed-auth-brand">
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          <div className="marca-marca">
            <Icono nombre="libro" tamano={21} />
          </div>
          <div>
            <strong style={{ display: "block", fontSize: "17px" }}>TesisMCP</strong>
            <span style={{ fontSize: "12px" }}>Espacio académico trazable</span>
          </div>
        </div>

        <div style={{ display: "grid", gap: "12px", maxWidth: "420px" }}>
          <h1 style={{ margin: 0, fontSize: "28px", lineHeight: 1.25, letterSpacing: "-0.02em" }}>
            Redacta, verifica fuentes primarias y coordina con tu asesor en un solo lugar.
          </h1>
          <p style={{ margin: 0, fontSize: "14px", lineHeight: 1.6 }}>
            Una misma cuenta te permite redactar tu propia tesis y supervisar proyectos de otros estudiantes con citas verificadas por huella SHA-256.
          </p>
        </div>

        <span style={{ fontSize: "12px" }}>
          0 auto-aprobaciones de IA · Evidencia literal comprobable · APA 7 &amp; IEEE
        </span>
      </div>

      <div className="ed-auth-panel">
        <div className="ed-auth-card">
          <div>
            <h2 style={{ margin: "0 0 4px", fontSize: "22px" }}>
              {modo === "login" ? "Iniciar sesión" : "Crear cuenta académica"}
            </h2>
            <p className="editorial-page-sub" style={{ margin: 0 }}>
              {modo === "login"
                ? "Ingresa con tu correo institucional para continuar."
                : "Registra tu cuenta; podrás crear tus tesis o aceptar invitaciones como asesor."}
            </p>
          </div>

          <div className="ed-segmented" style={{ width: "100%" }}>
            <button
              type="button"
              className={modo === "login" ? "activo" : ""}
              style={{ flex: 1 }}
              onClick={() => establecerModo("login")}
            >
              Ingresar
            </button>
            <button
              type="button"
              className={modo === "registro" ? "activo" : ""}
              style={{ flex: 1 }}
              onClick={() => establecerModo("registro")}
            >
              Registrarse
            </button>
          </div>

          {modo === "registro" && (
            <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
              Nombre completo
              <input type="text" className="ed-input" placeholder="Ej. Carlos Audit" />
            </label>
          )}

          <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
            Correo institucional
            <input type="email" className="ed-input" defaultValue="tesista.audit2026@utp.edu.pe" />
          </label>

          <label style={{ display: "grid", gap: "4px", fontSize: "12.5px" }}>
            Contraseña
            <input type="password" className="ed-input" defaultValue="AuditTesis2026!" />
          </label>

          <button type="button" className="ed-btn ed-btn-primary" style={{ height: "38px" }} onClick={alEntrar}>
            {modo === "login" ? "Entrar al espacio de trabajo" : "Crear cuenta y entrar"}
          </button>

          <button type="button" className="ed-btn ed-btn-ghost" onClick={alEntrar}>
            ← Volver al preview del espacio de trabajo
          </button>
        </div>
      </div>
    </div>
  )
}
