> **Copia española independiente:** se tradujeron los nombres principales de integración frontend/backend y se conservaron claves JSON y rutas. La copia usa una base y puertos propios; consulta [convenciones de esta copia](docs/02_arquitectura_y_sistema/copia_espanol_y_convenciones.md).

# TesisMCP

> **Para el equipo:** el repositorio contiene el código principal y la documentación. Cada integrante debe crear su propia base local y configurar su entorno. `var/` (documentos de usuario, respaldos, modelos y registros) y las credenciales no se distribuyen por Git. Lee [Ubicación y aislamiento de esta copia](./GUIA_AGENTE.md#ubicación-y-aislamiento-de-esta-copia-renovada) antes de ejecutar servicios o utilizar datos existentes.

> **Estado del código al 08/11/2026:** la carpeta madre en `main` incorpora cuentas por invitación, recuperación y rutas de pantalla con React Router. El corte verificado contiene 61 modelos y migraciones hasta `0051`; la puerta pasó 8/8 controles y 260 pruebas sobre PostgreSQL desechable, y Playwright pasó 3/3 recorridos sintéticos. La base activa no se migró en esta integración y GitHub aún requiere publicación. Véanse el [registro de integración](docs/07_desarrollo_prototipo/registro_integracion_main_2026-11-08.md), la [guía para agentes](GUIA_AGENTE.md) y el [estado del producto](docs/07_desarrollo_prototipo/estado_version_producto.md). El corte del 04/11 (59 modelos, 49 migraciones, 234 pruebas) y B8 permanecen como historial.

> **Sistema Web con Arquitectura Desacoplada y Protocolo MCP para la Asistencia Metodológica y Supervisión de Tesis Universitarias**  
> *Caso Piloto: Universidad Tecnológica del Perú (UTP) - Sede Piura, 2026*  
> *Curso: Curso Integrador I: Sistemas - Software*

---

## 📌 Descripción General

**TesisMCP** es una plataforma académica diseñada para resolver el problema de la fragmentación metodológica, las alucinaciones bibliográficas generadas por modelos de lenguaje y la sobrecarga docente en la revisión de tesis de titulación universitaria.

A través de **Model Context Protocol (MCP)**, desacopla la propuesta del modelo de lenguaje de la persistencia: el backend valida contratos y reglas metodológicas concretas sobre **PostgreSQL 16** con **`pgvector`**. Estas reglas reducen errores estructurales, pero no certifican verdad científica ni sustituyen al asesor.

---

## 🏗️ Arquitectura del Sistema

```mermaid
flowchart TD
    subgraph Clientes["Capas de Cliente"]
        WebUI["💻 Panel web del asesor<br>(Django Unfold)"]
        AIClient["🤖 Cliente LLM Asistido<br>(Claude Desktop / Cursor IDE)"]
    end

    subgraph Protocolo["Capa de Comunicación"]
        MCP["🔌 Servidor MCP (stdio)<br>mcp_server/"]
        REST["🌐 API REST OpenAPI<br>/api/v1/ (Django Ninja)"]
    end

    subgraph Backend["Núcleo Transaccional (Zero-LLM)"]
        Bridge["django_bridge.py<br>(Autenticación por Token SHA-256)"]
        Services["thesis.servicios<br>(Strategy + Handler Registry P01-P32)"]
        Worker["run_document_worker<br>(DocumentJob)"]
        AIWorker["run_ai_worker<br>(jobs IA + síntesis de lote, concurrencia acotada)"]
    end

    subgraph Persistencia["Almacenamiento Blindado"]
        DB[("📦 PostgreSQL 16 + pgvector<br>(B8 completo verificado; 7/7)")]
        Media["📁 Almacenamiento Local Seguro<br>(PDFs, OCRmyPDF, GROBID TEI XML)"]
    end

    AIClient <-->|JSON-RPC stdio| MCP
    MCP --> Bridge
    Bridge --> Services
    WebUI --> Services
    AIClient <-->|HTTP JSON| REST
    REST --> Services
    Services --> DB
    Services --> Worker
    Services --> AIWorker
    Worker --> Media
    Worker --> DB
```

---

## 📂 Estructura del Repositorio (Senior Monorepo)

```text
ProyectoCI-renovado-espanol/
├── backend/                        # Núcleo Django + Django Ninja REST
│   ├── config/                     # Configuración settings.py, api.py, urls.py
│   ├── thesis/
│   │   ├── models/                 # Dominios: acceso, proyectos, investigación, capítulos, fuentes, citas e integraciones
│   │   ├── migrations/             # Migraciones hasta 0051 en el código
│   │   ├── admin.py                # Panel de asesor con Django Unfold
│   │   ├── servicios/              # Pasos, contratos, fuentes, documentos, revisión e IA
│   │   │   ├── pasos.py            # Orquestación de los pasos metodológicos
│   │   │   ├── contratos_pasos.py  # Contratos de los pasos
│   │   │   └── materializadores_pasos/ # Materialización por dominio
│   │   ├── integraciones/          # Adaptadores externos y procesamiento documental
│   │   ├── api/                    # Endpoints REST Django Ninja (/api/v1/)
│   │   └── tests/                  # Pruebas automatizadas en pytest
│   └── manage.py                   # CLI de Django
├── mcp_server/                     # Servidor MCP stdio (34 herramientas y 35 prompts expuestos)
│   └── test_ambito_local.py        # Demostración local MCP con datos simulados
├── core/grounding/                 # Capa de auditoría física anti-alucinaciones (9/9 PDFs verificados)
├── scripts/                        # Scripts de utilería (construir_informe_ieee.py)
├── docs/                           # Documentación técnica, metodológica y académica
│   ├── 01_vision_y_alcance/        # Ficha técnica del proyecto
│   ├── 02_arquitectura_y_sistema/  # Arquitectura, modelo físico y diagramas_editables/
│   ├── 03_metodologia_y_prompts/   # Pasos P01-P32, contratos y referencias_prompts/
│   ├── 04_modulo_investigacion_y_busqueda/ # Estrategia y matriz de antecedentes
│   ├── 05_modulo_colaborativo_asesor/      # Sistema de comentarios y revisión
│   ├── 06_informe_final_curso/     # Informe académico y versión IEEE histórica
│   └── 07_desarrollo_prototipo/    # Bitácora, pruebas, plan de 5 integrantes
├── compose.yaml                    # Base, web y workers; GROBID es un perfil opcional
├── pytest.ini                      # Configuración de pruebas Pytest
├── requirements-backend.txt        # Dependencias Python
├── GUIA_AGENTE.md                  # Guía maestra para desarrolladores y agentes IA
└── AGENTS.md / GEMINI.md           # Regla de oro: Verificación en profundidad (Grounded Truth)
```

---

## ⚡ Guía de Inicio Rápido

### 1. Requisitos previos

- Git y Docker con el complemento Compose, o Podman con un proveedor Compose compatible.
- Para ejecución en el anfitrión: Python 3.12+, Poppler (`pdfinfo` y `pdftotext`) y las dependencias de `requirements-backend.txt`. La imagen Docker instala las herramientas de PDF y OCR que declara el Dockerfile.
- Para el frontend de referencia: Node.js 22 y pnpm 10, según `TesisMCP_Frontend/.mise.toml`.

El repositorio **no incluye** `.venv`, `node_modules`, datos de usuarios, respaldos ni claves; cada integrante los configura en su máquina. `TesisMCP/` contiene la integración parcial de sesión, proyectos y edición de capítulos; su recorrido autenticado con Django aún requiere comprobación en navegador. `TesisMCP_Frontend/` conserva la referencia anterior y no es el frontend activo de esta integración.

### 2. Arrancar backend local con Docker Compose

Desde la raíz del clon. Crea la configuración local ignorada por Git con `cp .env.example .env`; esos valores usan la base separada `tesismcp_espanol`. No apuntes `DATABASE_URL` a la base de la versión madre. En una prueba aislada se construyó la imagen del servicio `web`, se aplicaron las migraciones y `/health/` y `/api/v1/auth/session/` respondieron HTTP 200. **Esa prueba no arrancó `worker`, `ai_worker`, GROBID ni el frontend.** Cada integrante debe tener Docker Engine y el complemento Compose instalados y comprobar que los puertos estén disponibles. La copia usa `5433` para PostgreSQL, `8001` para Django, `8444` para Vite y `8071` para GROBID en el anfitrión; si alguno está ocupado, ajusta el puerto publicado antes de continuar.

```bash
# Crear la base local y aplicar las migraciones existentes.
docker compose up -d db
docker compose --profile app run --rm web python backend/manage.py migrate

# Con DJANGO_DEBUG=1, el servicio web prepara automáticamente la cuenta demo local.

# Opcional: crear una cuenta administradora local mediante el asistente interactivo.
docker compose --profile app run --rm web python backend/manage.py createsuperuser

# Iniciar API y worker documental; Ctrl+C en logs no detiene servicios en segundo plano.
docker compose --profile app up -d web worker
docker compose logs -f web worker
```

`ai_worker` es opcional para la generación asíncrona con proveedor configurado en el servidor: `docker compose --profile app up -d ai_worker`. GROBID es opcional y tiene su propio perfil: `docker compose --profile grobid up -d grobid`. Estas dos rutas y el worker documental no formaron parte de la prueba aislada anterior; su funcionamiento completo requiere una comprobación específica. El frontend activo se inicia por separado más abajo.

**Cuenta local compartida para el equipo:** correo `tesista.prueba@example.test`, contraseña `7QRREIFPpp44IXRbalGqf1g8`. Al arrancar el servicio `web` con `DJANGO_DEBUG=1`, Compose crea la cuenta si no existe (`TESISMCP_CREAR_USUARIO_DEMO=1` por defecto). Cada integrante la tendrá en **su propia base local** después de ejecutar las migraciones. No es una cuenta de producción ni se crea con `DJANGO_DEBUG=0`. Si ya existía con otra contraseña, el arranque no la cambia; para aplicar la contraseña compartida ejecuta `docker compose --profile app run --rm web python backend/manage.py preparar_usuario_demo --restablecer-contrasena`. El login real se hace desde `http://127.0.0.1:8444/`; el modo demostración usa datos separados del backend.

La API queda en `http://127.0.0.1:8001/api/v1/docs`; `http://127.0.0.1:8001/health/` revisa la conexión a la base. Las contraseñas de `compose.yaml` son de desarrollo local, no de despliegue. Para detener los servicios: `docker compose --profile app stop`; no ejecutar `down -v` si se desea conservar la base y archivos. Cada máquina tiene sus propios volúmenes; clonar el repositorio **no clona** tesis, usuarios ni los respaldos del autor.

Podman requiere un proveedor de Compose instalado para usar `podman compose`. También se comprobó `db` + `web` con Podman 5.7 y `podman-compose` 1.5.0 en una base aislada: migraciones aplicadas y HTTP 200 en `/health/` y `/api/v1/auth/session/`. En esta máquina el proveedor se configuró en `~/.config/containers/containers.conf`; esa configuración pertenece al usuario y no viaja con el repositorio. Cada integrante que elija Podman debe instalar su propio proveedor Compose compatible. El script `./scripts/verificar_podman.sh` usa Podman por defecto, pero admite `CONTAINER_RUNTIME=docker`; espera un contenedor PostgreSQL activo, configurable mediante `TESISMCP_DB_CONTAINER`. La ejecución integral con Docker por esa vía aún no se ha comprobado. Leer el script y la [guía de operación](./docs/02_arquitectura_y_sistema/paquete_b10_operacion_local_y_despliegue.md) antes de usarlo en otro entorno.

Para abrir el frontend activo de la integración, en otra terminal, con Django ya disponible en `127.0.0.1:8001`:

```bash
cd TesisMCP
pnpm install --frozen-lockfile
pnpm dev
```

Vite usa el puerto `8444` y reenvía `/api` al backend mediante `TESISMCP_API_TARGET` (valor local por defecto). El `DATABASE_URL` por defecto de esta copia usa `127.0.0.1:5433/tesismcp_espanol`; comprueba cualquier `.env` local antes de ejecutar migraciones. Para explorar el frontend de referencia anterior, en otra terminal:

```bash
cd TesisMCP_Frontend
pnpm install --frozen-lockfile
pnpm run dev
```

### 2.1 Ejecución Python en el anfitrión

Si se prefiere ejecutar Django fuera de contenedores, crear el entorno en la raíz, instalar dependencias y arrancar una base PostgreSQL 16 con pgvector. Copiar `.env.example` a `.env` y confirmar que `DATABASE_URL` apunta a la base local separada `tesismcp_espanol` antes de migrar; no reutilizar sin querer la base de la versión madre.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-backend.txt
export DJANGO_DEBUG=1
# Establecer DATABASE_URL para la base de desarrollo propia antes de migrar.
.venv/bin/python backend/manage.py migrate
.venv/bin/python backend/manage.py preparar_usuario_demo
.venv/bin/python backend/manage.py runserver 127.0.0.1:8001
```

Los documentos privados y backups se mantienen fuera de Git. Si se requiere compartir una copia de datos reales, acordar por separado autorización, medio seguro, credenciales y restauración DB+media compatibles; no subir `var/`. Los PDF de `docs/` están incluidos en la propuesta para que cada integrante pueda ejecutar la auditoría Grounded y las pruebas que los necesitan. Antes de publicar el repositorio, revisar los permisos de redistribución de los PDF, textos derivados y demás materiales. Si alguno no puede compartirse públicamente, habrá que acordar un medio autorizado para obtenerlo y conservar los nombres/rutas que exige `core/grounding/auditoria_cli.py` y los tests.

### 3. Demostración MCP Local
Ejecuta la simulación E2E del servidor sobre transporte `stdio` validando el paso de antecedentes con el PDF real `INT1_ARIA_Multi_LLM_Framework_2025.pdf`:
Los datos de la tesis y el coeficiente piloto del caso de ejemplo son simulados; la demo no constituye una evaluación empírica del producto.
```bash
DJANGO_DEBUG=1 .venv/bin/python mcp_server/test_ambito_local.py
```

### 4. Ejecutar la Auditoría Grounded de Fuentes Primarias
Verifica físicamente los PDF registrados por el auditor, sus títulos, páginas y expresiones textuales declaradas:
```bash
.venv/bin/python -m core.grounding.auditoria_cli
```

### 5. Artefacto histórico del informe IEEE
El siguiente generador conserva una versión anterior del informe en IEEE. P20 legado continúa exigiendo APA 7; la nueva vista de citas del editor canónico B4 es una ruta estructurada IEEE preliminar separada y no cambia ese contrato:
```bash
.venv/bin/python scripts/construir_informe_ieee.py
```

---

## 📚 Enlaces Clave a la Documentación
* **[Guía Maestra para Agentes y Desarrolladores](./GUIA_AGENTE.md)**
* **[Guía Técnica de Arquitectura Cloud, IA Multiproveedor, Zotero y Despliegue (16/11/2026)](./docs/02_arquitectura_y_sistema/guia_arquitectura_cloud_y_despliegue_2026-11-16.md)**
* **[Especificación de búsqueda manual, lectura de documentos, revisión de citas y apoyos invitados](./docs/02_arquitectura_y_sistema/especificacion_busqueda_y_revision_de_evidencia.md)**
* **[Especificación integral del backend](./docs/02_arquitectura_y_sistema/especificacion_integral_backend.md)**
* **[Plan canónico de entregas del backend](./docs/02_arquitectura_y_sistema/plan_entregas_backend.md)**
* **[Guía de Arquitectura Explicada con Manzanitas](./docs/02_arquitectura_y_sistema/guia_arquitectura_con_manzanitas.md)**
* **[Modelo de Datos Físico](./docs/02_arquitectura_y_sistema/modelo_datos_fisico.md)**
* **[Contratos Pydantic y Validadores P01 a P32](./docs/03_metodologia_y_prompts/contratos_pydantic_y_validadores_mvp.md)**
* **[Bitácora de Desarrollo del Prototipo y Evidencias](./docs/07_desarrollo_prototipo/bitacora_desarrollo_y_evidencias.md)**
* **[Informe Académico del Curso Integrador](./docs/06_informe_final_curso/informe_academico_curso_integrador.md)**
