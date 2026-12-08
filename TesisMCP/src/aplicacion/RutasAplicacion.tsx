import { Component, Suspense, type ReactNode } from "react"
import { useLocation, useNavigate, useRoutes } from "react-router"
import Aplicacion from "../Aplicacion"
import { IndicadorCarga } from "./base"
import { rutasPantalla } from "./rutas"

class LimiteErrorRuta extends Component<
  { claveRuta: string; alVolverInicio: () => void; children: ReactNode },
  { error: Error | null }
> {
  state: { error: Error | null } = { error: null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidUpdate(prevProps: { claveRuta: string }) {
    if (prevProps.claveRuta !== this.props.claveRuta && this.state.error) {
      this.setState({ error: null })
    }
  }

  render() {
    if (this.state.error) {
      return (
        <main className="pagina recuperacion-pantalla" role="main">
          <section className="recuperacion-tarjeta" aria-labelledby="error-limite-titulo">
            <div className="recuperacion-cabecera">
              <span className="recuperacion-insignia">RECUPERACIÓN DE INTERFAZ</span>
              <span className="recuperacion-ruta">{this.props.claveRuta || "/"}</span>
            </div>
            <h1 id="error-limite-titulo">No se pudo mostrar esta vista</h1>
            <p className="recuperacion-descripcion">
              Ocurrió un inconveniente inesperado al renderizar esta sección. Tu sesión y los datos guardados en el proyecto siguen intactos.
            </p>
            <details className="recuperacion-detalles">
              <summary>Ver detalle técnico</summary>
              <code role="alert">{this.state.error.message || "Error inesperado en la vista."}</code>
            </details>
            <div className="recuperacion-acciones">
              <button className="boton boton-principal" type="button" onClick={() => this.setState({ error: null })}>
                Reintentar vista
              </button>
              <button className="boton boton-secundario" type="button" onClick={() => window.location.reload()}>
                Recargar página
              </button>
              <button className="texto-enlace" type="button" onClick={this.props.alVolverInicio}>
                Volver a proyectos
              </button>
            </div>
          </section>
        </main>
      )
    }
    return this.props.children
  }
}

export default function RutasAplicacion() {
  const location = useLocation()
  const navigate = useNavigate()
  const claveRuta = `${location.pathname}${location.search}`

  return useRoutes(rutasPantalla.map((ruta) => ({
    ...ruta,
    element: (
      <LimiteErrorRuta claveRuta={claveRuta} alVolverInicio={() => navigate("/proyectos")}>
        <Suspense fallback={<main className="acceso-cargando" role="status"><IndicadorCarga>Cargando pantalla…</IndicadorCarga></main>}>
          <Aplicacion />
        </Suspense>
      </LimiteErrorRuta>
    ),
  })))
}
