import { useState } from "react"
import type { EstadoConexionZotero } from "../../api/tipos"
import { Boton, IndicadorCarga } from "../base"

/** Tarjeta de estado de la conexión Zotero: cuenta conectada (con fecha y
 * alcances reales) o sin conexión, con las acciones Conectar (redirect OAuth
 * del backend) y respaldo opcional por API Key personal. */
export function ZoteroEstado({
  estado,
  cargandoEstado,
  desconectando,
  conectandoClave = false,
  onConectar,
  onConectarApiKey,
  onVerificar,
  onDesconectar,
}: {
  estado: EstadoConexionZotero | null
  cargandoEstado: boolean
  desconectando: boolean
  conectandoClave?: boolean
  onConectar: () => void
  onConectarApiKey?: (apiKey: string, userId?: string) => void
  onVerificar: () => void
  onDesconectar: () => void
}) {
  const [apiKeyInput, establecerApiKeyInput] = useState("")
  const [userIdInput, establecerUserIdInput] = useState("")
  const conectado = estado?.connected === true
  const oauthDisponible = estado?.oauth_configured !== false
  if (cargandoEstado && estado === null) {
    return (
      <div className="biblioteca-resumen">
        <span className="sobretitulo azul">ZOTERO</span>
        <span role="status"><IndicadorCarga>Consultando el estado de la conexión Zotero…</IndicadorCarga></span>
      </div>
    )
  }
  if (conectado && estado) {
    return (
      <div className="biblioteca-resumen">
        <span className="sobretitulo azul">CUENTA CONECTADA</span>
        <span>
          Usuario Zotero {estado.zotero_user_id} · conectada{" "}
          {estado.connected_at ? new Date(estado.connected_at).toLocaleString() : "—"} ·{" "}
          {(estado.granted_scopes ?? []).length > 0 ? (estado.granted_scopes ?? []).join(", ") : "sin alcances declarados"}
        </span>
        <Boton variante="secundario" deshabilitado={desconectando} onClick={onDesconectar}>
          {desconectando ? <IndicadorCarga>Cerrando…</IndicadorCarga> : "Desconectar Zotero"}
        </Boton>
      </div>
    )
  }
  return (
    <div className="biblioteca-resumen" style={{ display: "grid", gap: "10px" }}>
      <span className="sobretitulo azul">SIN CONEXIÓN</span>
      <span>
        {oauthDisponible
          ? "Conecta tu cuenta Zotero con 1 clic (OAuth) o usa una API Key personal."
          : "OAuth no está configurado en este servidor; conecta directamente con tu API Key personal de Zotero."}
      </span>
      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
        {oauthDisponible && <Boton onClick={onConectar}>Conectar Zotero (OAuth)</Boton>}
        <Boton variante="secundario" deshabilitado={cargandoEstado} onClick={onVerificar}>
          Verificar estado
        </Boton>
      </div>
      {onConectarApiKey && (
        <details open={!oauthDisponible} style={{ marginTop: "4px" }}>
          <summary style={{ cursor: "pointer", fontSize: "12.5px", fontWeight: 600 }}>
            Conectar con API Key personal de Zotero
          </summary>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (!apiKeyInput.trim()) return
              onConectarApiKey(apiKeyInput.trim(), userIdInput.trim() || undefined)
            }}
            style={{ display: "grid", gap: "8px", marginTop: "8px", maxWidth: "460px" }}
          >
            <small style={{ color: "var(--atenuado)" }}>
              Genera una clave de lectura en{" "}
              <a href="https://www.zotero.org/settings/keys/new" target="_blank" rel="noreferrer">
                zotero.org/settings/keys/new
              </a>{" "}
              (el User ID se detecta automáticamente).
            </small>
            <input
              type="password"
              placeholder="API Key personal de Zotero"
              value={apiKeyInput}
              onChange={(e) => establecerApiKeyInput(e.target.value)}
              required
            />
            <input
              type="text"
              placeholder="User ID de Zotero (opcional)"
              value={userIdInput}
              onChange={(e) => establecerUserIdInput(e.target.value)}
            />
            <Boton deshabilitado={conectandoClave || !apiKeyInput.trim()}>
              {conectandoClave ? "Verificando clave…" : "Conectar con API Key"}
            </Boton>
          </form>
        </details>
      )}
    </div>
  )
}
