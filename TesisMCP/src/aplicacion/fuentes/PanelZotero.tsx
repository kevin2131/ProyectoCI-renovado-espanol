import { Boton, IndicadorCarga } from "../base"
import { ZoteroEstado } from "./ZoteroEstado"
import { useEstadoZotero, type ElementoZotero } from "./useEstadoZotero"

const URL_CONEXION = "/api/v1/integrations/zotero/connect"

/**
 * Panel de integración Zotero: consume useEstadoZotero (estado y acciones reales
 * contra /integrations/zotero y /sources/zotero). El JSX solo compone la
 * tarjeta de conexión, el formulario de búsqueda y el listado importable.
 */
export function PanelZotero({
  idProyecto,
  tokenCsrf,
  puedeImportar,
  alNoAutorizado,
  alPerderAcceso,
  alImportar,
}: {
  idProyecto: string
  tokenCsrf: string
  puedeImportar: boolean
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alImportar: () => void
}) {
  const z = useEstadoZotero({ idProyecto, tokenCsrf, puedeImportar, alNoAutorizado, alPerderAcceso, alImportar })

  return (
    <section className="seccion-tarjeta zotero-panel">
      <div className="seccion-titulo">
        <div>
          <h2>Zotero</h2>
          <p>Conexión con tu biblioteca personal vía OAuth; los registros importados quedan trazados</p>
        </div>
      </div>
      {z.error && <div className="aviso aviso-error" role="alert">{z.error}</div>}
      {z.aviso && <div className="aviso" role="status">{z.aviso}</div>}
      <ZoteroEstado
        estado={z.estado}
        cargandoEstado={z.cargandoEstado}
        desconectando={z.desconectando}
        conectandoClave={z.conectandoClave}
        onConectar={() => window.open(URL_CONEXION, "_blank")}
        onConectarApiKey={(apiKey, userId) => void z.conectarConApiKey(apiKey, userId)}
        onVerificar={() => void z.recargarEstado()}
        onDesconectar={() => void z.desconectar()}
      />
      {z.conectado && (
        <>
          <form className="pasajes-formulario" onSubmit={(evento) => void z.buscar(evento, 0, false)}>
            <input
              type="text"
              maxLength={200}
              placeholder="Buscar en tu biblioteca de Zotero (título, autor, año…)"
              value={z.consulta}
              onChange={(evento) => z.establecerConsulta(evento.target.value)}
            />
            <Boton deshabilitado={z.cargandoElementos}>
              {z.cargandoElementos ? <IndicadorCarga>Consultando…</IndicadorCarga> : "Buscar registros"}
            </Boton>
          </form>
          {z.listado && z.listado.items.length === 0 && (
            <p className="aviso">
              Zotero no devolvió registros bibliográficos para esta consulta
              (excluye adjuntos, notas y anotaciones).
            </p>
          )}
          {z.listado && z.listado.items.length > 0 && (
            <ListaZotero
              listado={z.listado}
              puedeImportar={puedeImportar}
              importando={z.importando}
              cargandoElementos={z.cargandoElementos}
              onImportar={(elemento) => void z.importar(elemento)}
              onCargarMas={(evento) => void z.cargarMas(evento)}
            />
          )}
          {!puedeImportar && (
            <small className="version-sha">
              Como asesor puedes consultar tu propia biblioteca, pero la
              importación a este proyecto es del tesista propietario.
            </small>
          )}
        </>
      )}
    </section>
  )
}

/** Listado de registros de Zotero con importación individual y paginación. */
function ListaZotero({
  listado,
  puedeImportar,
  importando,
  cargandoElementos,
  onImportar,
  onCargarMas,
}: {
  listado: { items: ElementoZotero[]; start: number; limit: number }
  puedeImportar: boolean
  importando: string | null
  cargandoElementos: boolean
  onImportar: (elemento: ElementoZotero) => void
  onCargarMas: (evento: { preventDefault(): void }) => void
}) {
  return (
    <>
      <div className="capitulo-lista">
        {listado.items.map((elemento) => (
          <article className="capitulo-fila" key={elemento.item_key}>
            <span className="capitulo-numero">{elemento.item_type || "registro"}</span>
            <div>
              <strong>{elemento.title}</strong>
              <small>
                {(elemento.authors ?? []).length > 0 ? (elemento.authors ?? []).join(", ") : "Autoría no declarada"} ·{" "}
                {elemento.date || "sin fecha"}
                {elemento.doi ? ` · DOI ${elemento.doi}` : ""}
              </small>
            </div>
            <Boton
              variante="secundario"
              deshabilitado={!puedeImportar || importando !== null}
              title={
                puedeImportar
                  ? "Importar el registro a la biblioteca del proyecto"
                  : "Solo el propietario del proyecto puede importar registros"
              }
              onClick={() => onImportar(elemento)}
            >
              {importando === elemento.item_key ? <IndicadorCarga>Importando…</IndicadorCarga> : "Importar"}
            </Boton>
          </article>
        ))}
      </div>
      {listado.items.length >= listado.limit && (
        <button className="texto-enlace" disabled={cargandoElementos} onClick={onCargarMas}>
          Cargar más registros
        </button>
      )}
    </>
  )
}
