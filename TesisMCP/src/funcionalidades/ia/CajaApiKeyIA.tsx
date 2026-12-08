import { useEffect, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import {
  eliminarApiKeyIA,
  guardarApiKeyIA,
  listarModelosApiKeyIA,
  obtenerEstadoApiKeyIA,
  type EstadoApiKeyIA,
  type ProveedorLLMDisponible,
} from "../../api/autenticacion"

const PROVEEDORES_POR_DEFECTO: ProveedorLLMDisponible[] = [
  {
    id: "GEMINI",
    label: "Google Gemini",
    default_model: "gemini-2.5-flash",
    models: ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash", "gemini-3.8-flash"],
    requires_base_url: false,
  },
  {
    id: "OPENAI",
    label: "OpenAI (ChatGPT)",
    default_model: "gpt-4o-mini",
    models: ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"],
    requires_base_url: false,
  },
  {
    id: "ANTHROPIC",
    label: "Anthropic (Claude)",
    default_model: "claude-3-5-haiku-latest",
    models: ["claude-3-5-haiku-latest", "claude-3-5-sonnet-latest", "claude-sonnet-4-0"],
    requires_base_url: false,
  },
  {
    id: "OPENROUTER",
    label: "OpenRouter",
    default_model: "nvidia/nemotron-3-ultra-550b-a55b:free",
    models: [
      "nvidia/nemotron-3-ultra-550b-a55b:free",
      "openrouter/free",
      "nvidia/nemotron-3.5-lightning:free",
      "inclusionai/ling-3.2-flash:free",
      "openai/gpt-4o-mini",
      "anthropic/claude-3.5-sonnet",
      "google/gemini-2.5-flash",
    ],
    requires_base_url: false,
  },
  {
    id: "GROQ",
    label: "Groq",
    default_model: "llama-3.3-70b-versatile",
    models: ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
    requires_base_url: false,
  },
  {
    id: "OPENAI_COMPATIBLE",
    label: "Otra API compatible con OpenAI",
    default_model: "gpt-4o-mini",
    models: ["gpt-4o-mini", "deepseek-chat", "llama3.1"],
    requires_base_url: true,
  },
]

export function CajaApiKeyIA({
  tokenCsrf = "",
  compacto = false,
}: {
  tokenCsrf?: string
  compacto?: boolean
}) {
  const [estado, establecerEstado] = useState<EstadoApiKeyIA | null>(null)
  const [proveedor, establecerProveedor] = useState("GEMINI")
  const [apiKey, establecerApiKey] = useState("")
  const [modelo, establecerModelo] = useState("gemini-2.5-flash")
  const [baseUrl, establecerBaseUrl] = useState("")
  const [guardando, establecerGuardando] = useState(false)
  const [consultandoModelos, establecerConsultandoModelos] = useState(false)
  const [modelosEnVivo, establecerModelosEnVivo] = useState<string[] | null>(null)
  const [modoModeloManual, establecerModoModeloManual] = useState(false)
  const [error, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)

  useEffect(() => {
    let activo = true
    obtenerEstadoApiKeyIA()
      .then((res) => {
        if (!activo) return
        establecerEstado(res)
        if (res.provider) establecerProveedor(res.provider)
        if (res.model) establecerModelo(res.model)
        if (res.base_url) establecerBaseUrl(res.base_url)
        if (res.configured && res.provider) {
          listarModelosApiKeyIA({ provider: res.provider }, tokenCsrf)
            .then((lista) => {
              if (activo && Array.isArray(lista.models) && lista.models.length > 0) {
                establecerModelosEnVivo(lista.models)
              }
            })
            .catch(() => {})
        }
      })
      .catch(() => {})
    return () => {
      activo = false
    }
  }, [])

  const proveedores = estado?.available_providers?.length ? estado.available_providers : PROVEEDORES_POR_DEFECTO
  const infoProveedor = proveedores.find((p) => p.id === proveedor) ?? proveedores[0]
  const puedeUsarClaveGuardada = Boolean(estado?.configured && proveedor === estado.provider)
  const puedeConsultarModelos = Boolean(apiKey.trim().length >= 12 || puedeUsarClaveGuardada)

  const cambiarProveedor = (nuevoId: string) => {
    establecerProveedor(nuevoId)
    establecerModelosEnVivo(null)
    establecerModoModeloManual(false)
    const info = proveedores.find((p) => p.id === nuevoId)
    if (info) {
      establecerModelo(info.default_model)
      if (!info.requires_base_url) establecerBaseUrl("")
    }
  }

  const consultarModelosReales = async () => {
    if (!puedeConsultarModelos || consultandoModelos) return
    establecerConsultandoModelos(true)
    establecerError(null)
    try {
      const res = await listarModelosApiKeyIA(
        {
          provider: proveedor,
          ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
          ...(infoProveedor.requires_base_url && baseUrl.trim() ? { base_url: baseUrl.trim() } : {}),
        },
        tokenCsrf,
      )
      establecerModelosEnVivo(res.models)
      establecerModoModeloManual(false)
      if (res.models.length > 0 && !res.models.includes(modelo)) {
        establecerModelo(res.models[0])
      }
      establecerAviso(`${res.models.length} modelos reales disponibles en ${proveedor}.`)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudieron consultar los modelos.")
    } finally {
      establecerConsultandoModelos(false)
    }
  }

  const manejarGuardar = async (e: React.FormEvent) => {
    e.preventDefault()
    if ((!apiKey.trim() && !puedeUsarClaveGuardada) || guardando) return
    establecerGuardando(true)
    establecerError(null)
    establecerAviso(null)
    try {
      const res = await guardarApiKeyIA(
        {
          provider: proveedor,
          model: modelo.trim() || infoProveedor.default_model,
          ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
          ...(infoProveedor.requires_base_url ? { base_url: baseUrl.trim() } : {}),
        },
        tokenCsrf,
      )
      establecerEstado(res)
      establecerApiKey("")
      establecerAviso(`Configuración guardada (${res.provider} · ${res.model}).`)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo guardar la API key.")
    } finally {
      establecerGuardando(false)
    }
  }

  const manejarEliminar = async () => {
    if (guardando) return
    establecerGuardando(true)
    establecerError(null)
    establecerAviso(null)
    try {
      const res = await eliminarApiKeyIA(tokenCsrf)
      establecerEstado(res)
      establecerAviso("API key personal eliminada.")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo quitar la API key.")
    } finally {
      establecerGuardando(false)
    }
  }

  const modelosBase = modelosEnVivo && modelosEnVivo.length > 0 ? modelosEnVivo : (infoProveedor?.models ?? [])
  const modelosDisponibles = Array.from(new Set(modelo && !modelosBase.includes(modelo) ? [modelo, ...modelosBase] : modelosBase))
  const placeholderClave =
    puedeUsarClaveGuardada
      ? "Dejar vacío para conservar la API key actual"
      : proveedor === "GEMINI"
        ? "Pega tu GEMINI_API_KEY (AIza…)"
        : proveedor === "OPENAI"
          ? "Pega tu OPENAI_API_KEY (sk-…)"
          : proveedor === "ANTHROPIC"
            ? "Pega tu ANTHROPIC_API_KEY (sk-ant-…)"
            : "Pega tu API key del proveedor"

  const contenido = (
    <form onSubmit={(e) => void manejarGuardar(e)} style={{ display: "grid", gap: "8px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
        <span style={{ fontSize: "11.5px", color: "var(--ed-muted, var(--atenuado))" }}>
          {estado?.configured
            ? <>Activa: <strong>{estado.provider}</strong> · <strong>{estado.key_hint}</strong> ({estado.model})</>
            : "Sin API key personal guardada (cifrada en servidor; compatible con Gemini, OpenAI, Claude, OpenRouter, Groq o URL propia)."}
        </span>
      </div>

      {error && <div className="aviso aviso-error" role="alert" style={{ margin: 0 }}>{error}</div>}
      {aviso && <div className="aviso" role="status" style={{ margin: 0 }}>{aviso}</div>}

      <div style={{ display: "grid", gridTemplateColumns: compacto ? "1fr" : "1fr 1fr", gap: "8px" }}>
        <select
          value={proveedor}
          onChange={(e) => cambiarProveedor(e.target.value)}
          disabled={guardando}
          aria-label="Proveedor de IA"
        >
          {proveedores.map((p) => (
            <option key={p.id} value={p.id}>{p.label}</option>
          ))}
        </select>

        <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
          {modoModeloManual ? (
            <input
              type="text"
              value={modelo}
              onChange={(e) => establecerModelo(e.target.value)}
              placeholder="Escribe el ID del modelo"
              disabled={guardando}
              aria-label="Modelo de IA"
              style={{ width: "100%", boxSizing: "border-box" }}
            />
          ) : (
            <select
              value={modelo}
              onChange={(e) => {
                if (e.target.value === "__custom__") {
                  establecerModoModeloManual(true)
                  establecerModelo("")
                } else {
                  establecerModelo(e.target.value)
                }
              }}
              disabled={guardando}
              aria-label="Modelo de IA"
              style={{ flex: 1, minWidth: 0 }}
            >
              {modelosDisponibles.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
              <option value="__custom__">Otro modelo (escribir)…</option>
            </select>
          )}
          <button
            type="button"
            className="boton boton-secundario"
            style={{ fontSize: "11px", padding: "4px 8px", whiteSpace: "nowrap" }}
            disabled={!puedeConsultarModelos || consultandoModelos || guardando}
            onClick={() => void consultarModelosReales()}
            title="Consultar modelos reales disponibles con esta API key"
          >
            {consultandoModelos ? <IndicadorCarga>Consultando…</IndicadorCarga> : "↻ Modelos"}
          </button>
        </div>
      </div>

      {infoProveedor.requires_base_url && (
        <input
          type="url"
          value={baseUrl}
          onChange={(e) => establecerBaseUrl(e.target.value)}
          placeholder="URL base (ej. https://api.deepseek.com/v1)"
          disabled={guardando}
          aria-label="URL base compatible con OpenAI"
          style={{ width: "100%", boxSizing: "border-box" }}
        />
      )}

      <input
        type="password"
        value={apiKey}
        onChange={(e) => establecerApiKey(e.target.value)}
        placeholder={placeholderClave}
        autoComplete="off"
        disabled={guardando}
        style={{ width: "100%", boxSizing: "border-box" }}
      />

      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
        <button className="boton boton-secundario" type="submit" disabled={guardando || (!apiKey.trim() && !puedeUsarClaveGuardada)}>
          {guardando ? <IndicadorCarga>Guardando…</IndicadorCarga> : puedeUsarClaveGuardada && !apiKey.trim() ? "Guardar modelo" : estado?.configured ? "Actualizar API key" : "Guardar API key"}
        </button>
        {estado?.configured && (
          <button className="boton boton-secundario" type="button" onClick={() => void manejarEliminar()} disabled={guardando}>
            Quitar clave
          </button>
        )}
      </div>
    </form>
  )

  if (compacto) {
    return (
      <details style={{ border: "1px solid var(--ed-border, var(--linea))", borderRadius: "8px", padding: "6px 9px", background: "var(--ed-surface, #fafafa)", fontSize: "11.5px" }}>
        <summary style={{ cursor: "pointer", fontWeight: 600, color: "var(--ed-text, var(--azul-marino))" }}>
          ⚙ Tu API Key de IA ({estado?.configured ? `Activa: ${estado.provider} · ${estado.key_hint}` : "Sin configurar"})
        </summary>
        <div style={{ marginTop: "8px" }}>{contenido}</div>
      </details>
    )
  }

  return (
    <div style={{ border: "1px solid var(--ed-border, var(--linea))", borderRadius: "8px", padding: "12px", marginBottom: "14px", background: "var(--ed-surface, #fafafa)" }}>
      <strong style={{ fontSize: "13px", display: "block", marginBottom: "6px", color: "var(--ed-text, var(--azul-marino))" }}>
        Tu API Key personal de IA (Gemini, OpenAI, Claude, OpenRouter, Groq o compatible)
      </strong>
      {contenido}
    </div>
  )
}
