import React from "react"
import ReactDOM from "react-dom/client"
import { BrowserRouter } from "react-router"
import RutasAplicacion from "./aplicacion/RutasAplicacion"
import "./index.css"
import "./redisenio_editorial/redisenio.css"

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <RutasAplicacion />
    </BrowserRouter>
  </React.StrictMode>,
)
