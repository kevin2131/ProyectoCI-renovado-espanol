# Guía Técnica de Arquitectura Cloud, Integraciones y Despliegue (TesisMCP)

> **Última actualización verificada:** 2026-11-16 (actualizado tras verificación E2E en Producción y puente MCP remoto por HTTPS)  
> **Propósito:** Servir como mapa técnico exacto para cualquier agente de IA o integrante del equipo que entre al repositorio y necesite entender la arquitectura real desplegada, sus contratos HTTP, variables de entorno, pruebas y comandos de despliegue sin asumir ni adivinar nada.

---

## 1. Topología Cloud Real (Frontend y Backend Separados)

El sistema en Producción está **desacoplado en dos despliegues independientes** unidos por un proxy *same-origin*:

| Capa | Tecnología | Ubicación en Repo | Entorno / URL Producción |
| :--- | :--- | :--- | :--- |
| **Frontend + Proxy `/api/*`** | React 19 + TypeScript + Vite + Cloudflare Pages Functions | `TesisMCP/` | Cloudflare Pages: `https://tesismcp-g1-sintetico.pages.dev` |
| **Backend API REST** | Python 3.12 + Django 5 + Django Ninja (`/api/v1/`) | `backend/` | Vercel: `https://tesismcp-g1-api-sintetica.vercel.app` |
| **Base de Datos** | PostgreSQL 16 + `pgvector` | `backend/thesis/models/` | Neon PostgreSQL (en nube) / `tesismcp_espanol` puerto `5433` (local) |
| **Repositorio Git** | GitHub (`origin`) | `/` | `https://github.com/Jupiloy/ProyectoCI-renovado-espanol.git` |

### Cómo funciona el proxy *same-origin* (`TesisMCP/functions/api/[[path]].js`)
* `TesisMCP/public/_routes.json` enruta **solo** `/api/*` hacia Cloudflare Pages Functions.
* El proxy reenvía esas peticiones al origen configurado en `TESISMCP_API_ORIGIN` (Vercel), descartando `Host` y cabeceras `X-Forwarded-*` / `CF-*` entrantes, conservando cookies `Set-Cookie` sin `Domain` y forzando `Cache-Control: private, no-store, max-age=0`.
* **Regla de redirecciones:** por seguridad, bloquea redirecciones externas con `502` (`"La API devolvió una redirección no permitida."`). **Única excepción permitida:** cuando `pathname === "/api/v1/integrations/zotero/connect"` y el destino es exactamente `https://www.zotero.org/oauth/authorize`.
* **Pruebas de contrato del proxy:** `cd TesisMCP && npm run pruebas:proxy` (`9/9` pruebas en `TesisMCP/tests/pages-proxy.test.mjs`).

---

## 2. Integración de IA Multiproveedor por Usuario (y Separación de BYOA/MCP)

TesisMCP tiene **dos vías distintas** para usar modelos de lenguaje:

### Vía A: API Key Personal en la Web (Operativa en Producción)
* **Frontend:** `TesisMCP/src/funcionalidades/ia/CajaApiKeyIA.tsx` (visible en el **Asistente de IA** y dentro del modal **Mi cuenta y perfil**). Llama a `GET/PUT/DELETE /api/v1/auth/llm-key/` (`TesisMCP/src/api/autenticacion.ts`).
* **Endpoint:** `backend/config/vistas_cuentas.py` → `gestionar_credencial_llm`. Usa `_leer_carga_json(request, {"api_key"}, campos_opcionales={"provider", "model", "base_url"})`.
* **Servicio y cifrado:** `backend/thesis/servicios/credenciales_llm.py` cifra la credencial con **Fernet** (clave derivada de `settings.SECRET_KEY`) en `CredencialLLMUsuario` (`backend/thesis/models/credencial_llm.py`).
  * Cuando `base_url` está presente (`OPENAI_COMPATIBLE`), se cifra el JSON `{"api_key": ..., "base_url": ...}`; si no, se cifra la clave directamente (retrocompatible con claves Gemini previas).
  * Al frontend **nunca** se le devuelve la clave descifrada, solo `key_hint` (ej. `AIza••••1234`), `provider`, `model`, `base_url` y `available_providers`.
* **Proveedores admitidos (`PROVEEDORES_LLM`):**
  1. `GEMINI` — adaptador `AdaptadorProveedorGemini` (`backend/thesis/integraciones/llm/gemini.py`, SDK `google-genai`).
  2. `OPENAI` — adaptador `AdaptadorProveedorOpenAICompatible` (`https://api.openai.com/v1/chat/completions`).
  3. `ANTHROPIC` — adaptador `AdaptadorProveedorAnthropic` (`https://api.anthropic.com/v1/messages`).
  4. `OPENROUTER` — `AdaptadorProveedorOpenAICompatible` (`https://openrouter.ai/api/v1/chat/completions`).
  5. `GROQ` — `AdaptadorProveedorOpenAICompatible` (`https://api.groq.com/openai/v1/chat/completions`).
  6. `OPENAI_COMPATIBLE` — cualquier API compatible con OpenAI (`/chat/completions`) indicando `base_url` (`https://...` obligatorio, salvo `http://localhost` o `http://127.0.0.1`).
* **Prioridad de resolución (`backend/thesis/servicios/trabajos_ia.py` + `backend/thesis/integraciones/llm/fabrica.py`):**
  1. Si el usuario tiene credencial personal guardada (`obtener_config_llm_usuario`), se usa esa credencial y modelo.
  2. Si no tiene, usa la configuración del servidor (`TESISMCP_LLM_PROVIDER`, por defecto `DISABLED`, o `GEMINI` con `GEMINI_API_KEY`).

### Vía B: BYOA & Servidor MCP Remoto por HTTPS (Sin `DATABASE_URL` local)
* Permite conectar un agente local del usuario (Antigravity CLI, Codex CLI, OpenCode CLI) mediante `POST /api/v1/integrations/agents` (token Bearer) y `mcp_server/` (`34` herramientas, `35` prompts).
* **Puente HTTP MCP (`POST /api/v1/integrations/agents/mcp/call`):** implementado en `backend/thesis/servicios/mcp_remoto.py` + `mcp_server/puente_http.py` + `mcp_server/herramientas_proyecto.py` (`_ProxyAppHTTP`).
  * Cuando `TESISMCP_API_BASE_URL` apunta a `https://...` y no hay `DATABASE_URL` local, `run_byoa_connector` activa `TESISMCP_MCP_HTTP=1` automáticamente para que cualquier compañero pueda usar BYOA contra Producción sin credenciales de Neon.
  * Admite las 16 herramientas de consulta de proyecto más escritura controlada (`registrar_idea`, `guardar_paso`, `enviar_capitulo`, `observar_fragmento`, `decidir_capitulo`, `resolver_observacion`), siempre bajo control de permisos, alcance al proyecto del token y bloqueo optimista (`expected_version`).
* **UI BYOA interactiva (`TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx`):** guía de 3 pasos, selector Bash/PowerShell, copiado en 1 clic, monitor de latido en vivo (`last_seen_at`) y botón directo `Usar en Generación →`. La caja redundante `CajaApiKeyIA` se retiró de la pestaña `Generación y Propuestas` (permanece como acordeón compacto en el Editor lateral y en `ModalMiCuenta`).

### Verificación E2E en Producción (16/11/2026)
* `/editor`: Capítulo 1 renderizado, todas las pestañas operativas y `Exportar DOCX` (`APA_7`) respondió `HTTP 200 OK` descargando `capitulo-1-aprobado-apa-7.docx`.
* `/fuentes`: `Ver extractos / pasajes` (`TEXT_CHECKED`, `POPPLER`, 34 páginas físicas) y `Abrir PDF original` cargaron el visor de 34 páginas sin errores.
* `/asesor`: paneles de revisión, vínculos de evidencia y personas de apoyo cargaron con `0` errores HTTP y `0` errores de consola.

---

## 3. Gestión de Cuenta y Menú de Usuario

* **Backend:** `GET / PATCH /api/v1/auth/profile/` en `backend/config/vistas_cuentas.py` (`gestionar_perfil_usuario`), registrado en `backend/config/urls.py`.
  * `GET` devuelve `{"user": {"id", "email", "display_name"}}`.
  * `PATCH` acepta `display_name` (1–150 caracteres) y/o `current_password` + `new_password` (validado con `validate_password` y mantiene la sesión viva con `update_session_auth_hash`).
* **Frontend:**
  * `TesisMCP/src/aplicacion/EspacioTrabajo.tsx` reemplaza el cierre de sesión inmediato por un menú desplegable (`Mi cuenta y perfil` / `Cerrar sesión`) y abre `ModalMiCuenta` (`TesisMCP/src/funcionalidades/acceso/ModalMiCuenta.tsx`).
  * `ModalMiCuenta` integra: edición de nombre, cambio de contraseña, acordeón `<CajaApiKeyIA compacto />` y acceso directo a Zotero (`/proyectos/:projectId/fuentes?tab=zotero`).

---

## 4. Integraciones Bibliográficas y Descubrimiento

### 4.1 Zotero OAuth 1.0a (`backend/thesis/servicios/zotero.py`)
* **Variables de entorno en Vercel (obligatorias en nube):**
  * `ZOTERO_OAUTH_CLIENT_KEY`
  * `ZOTERO_OAUTH_CLIENT_SECRET`
  * `ZOTERO_OAUTH_CALLBACK_URL` (`https://tesismcp-g1-sintetico.pages.dev/api/v1/integrations/zotero/callback` en Producción)
  * `ZOTERO_CREDENTIAL_ENCRYPTION_KEY` (clave Fernet de 32 bytes base64)
* **Flujo real:**
  1. `PantallaBiblioteca.tsx` enlaza a `/api/v1/integrations/zotero/connect?next=/proyectos/<id>/fuentes?tab=zotero&zotero=connected`.
  2. `iniciar_zotero_oauth` guarda `oauth_token_secret` y `next_path` (validado como ruta relativa segura) en la sesión Django y redirige a `https://www.zotero.org/oauth/authorize`.
  3. `completar_zotero_oauth` intercambia el verifier, cifra la clave en `ZoteroConnection` y devuelve `HttpResponseRedirect(next_path)`.
  4. `listar_elementos_zotero` consulta `GET /users/{id}/items` con `itemType=-attachment` (Zotero API v3 rechaza múltiples `itemType` o valores separados por espacios con HTTP 400) y filtra `attachment`, `note` y `annotation` en Python.

### 4.2 ALICIA Perú, Semantic Scholar y Scopus/WoS
* **ALICIA / Perú (`GET /api/v1/projects/{id}/discovery/peru`):** `busqueda_peru_antecedents` (`backend/thesis/servicios/descubrimiento_peru.py`) devuelve `{ total_encontrados, resultados: [...] }`.
* **Semantic Scholar (`GET /api/v1/projects/{id}/discovery/semantic-scholar`):** `busqueda_semantic_scholar` (`backend/thesis/servicios/descubrimiento.py`) devuelve `{ query, results: [...] }`. Sin `SEMANTIC_SCHOLAR_API_KEY`, la API pública puede devolver HTTP `429` desde IPs de Vercel (capturado como `SEARCH_UNAVAILABLE` en `backend/thesis/integraciones/semantic_scholar.py`).
* **Normalización en Frontend (`TesisMCP/src/api/fuentes.ts`):** `normalizarCandidatoDescubrimiento` unifica `resultados`/`results`, `record_id`/`provider_record_id`, `landing_page_url`/`record_url`, `institution`/`publication_venue` y `pdf_url_candidate`/`pdf_url` en `CandidatoDescubrimiento[]` para evitar fallos de renderizado en `PantallaBiblioteca.tsx`.
* **Importar a fuentes (`POST /sources/select-discovery`):** `select_discovery_candidato` (`backend/thesis/servicios/fuentes_descubrimiento.py`) guarda **solo metadatos** (`DocumentoFuente(kind=EXTERNAL, verification_status=UNVERIFIED_METADATA)`). No descarga el PDF automáticamente; para extraer pasajes y citar páginas, el usuario debe descargar el PDF desde el enlace oficial y subirlo/adjuntarlo en **Fuentes del proyecto**.
* **Scopus y Web of Science:** TesisMCP no automatiza sesiones institucionales; ofrece enlaces a los portales oficiales y un importador de exportaciones `.ris`, `.bib`, `.bibtex` o `.csv` (hasta 5 MiB) en la pestaña **Descubrimiento y Scopus/WoS**.

---

## 5. Invitaciones dentro de la App vs. Colaboradores

* **Asesor en un proyecto:** en **Mi tesis** (`/proyectos/:id/tesis`), se asigna por correo de una cuenta activa; luego entra por `/proyectos/:id/asesor`.
* **Apoyo / Experto externo:** en **Panel asesor → Apoyos** (`/proyectos/:id/asesor`), se crea una invitación con token temporal (`/apoyos/invitaciones/:invitationId#token=...`).

---

## 6. Comandos de Verificación y Despliegue

### Verificación local antes de publicar
```bash
# 1. Backend: chequeo de Django, migraciones y pruebas unitarias LLM (sin DB)
DJANGO_DEBUG=1 .venv/bin/python backend/manage.py check
DJANGO_DEBUG=1 .venv/bin/python backend/manage.py makemigrations --check --dry-run
DJANGO_DEBUG=1 .venv/bin/pytest backend/thesis/tests/test_llm_multiprov.py -q

# 2. Frontend + Proxy Cloudflare Pages
cd TesisMCP
npm run analizar          # tsc --noEmit -p tsconfig.json
npm run build             # vite build -> dist/
npm run pruebas:proxy     # node tests/pages-proxy.test.mjs (9/9)
```

### Despliegue a Producción
```bash
# Backend -> Vercel Production (desde la raíz del worktree/repo limpio)
npx vercel --prod --yes

# Frontend + Functions -> Cloudflare Pages Production (desde TesisMCP/)
cd TesisMCP
npx wrangler pages deploy dist --project-name=tesismcp-g1-sintetico --branch=main --commit-dirty=true

# Workers Azure Container Apps -> acrtesismcppreview01.azurecr.io/tesismcp-worker:latest
az acr login --name acrtesismcppreview01
docker build --platform linux/amd64 -f Dockerfile \
  --build-arg TESISMCP_INCLUIR_MODELO_EN_IMAGEN=1 \
  --build-arg INSTALL_PDF_LAYOUT_ENGINE=0 \
  -t acrtesismcppreview01.azurecr.io/tesismcp-worker:latest .
docker push acrtesismcppreview01.azurecr.io/tesismcp-worker:latest
```

> **Último despliegue integral (Sprint 8 · 2026-11-20):** publicado desde `main` (`14f68e1`) en Azure ACR (`sha256:22a1957a5ec16973cb11d7303576841df2d2ee59ba8c805305782c760005933e`), Vercel (`7i1snWTFLH7auktdGhHoKJZjNfh4` / `tesismcp-g1-api-sintetica.vercel.app`) y Cloudflare Pages (`c891cd75.tesismcp-g1-sintetico.pages.dev` / `tesismcp-g1-sintetico.pages.dev`). Adicionalmente, ambos Container Apps Jobs (`job-tesismcp-ai-worker` y `job-tesismcp-doc-worker`) quedaron configurados con `TESISMCP_FASTEMBED_MODEL_PATH=/opt/tesismcp/models/fastembed/pinned` (usando `--set-env-vars`), verificando la ejecución real en vivo `job-tesismcp-doc-worker-lfjpc7n` (`Succeeded`, `114` pasajes indexados en Neon). Ver detalles de verificación y plan de continuidad en [auditoria_prueba_en_vivo_local_2026-11-19.md](../07_desarrollo_prototipo/auditoria_prueba_en_vivo_local_2026-11-19.md) y [handoff_continuidad_sprints_1_a_8_2026-11-20.md](../07_desarrollo_prototipo/handoff_continuidad_sprints_1_a_8_2026-11-20.md).

> **Nota de higiene Git:** Si trabajas desde un *worktree* limpio (como `.codex-worktrees/antigravity-handoff-20261114`), verifica con `git status --short` antes de hacer `git push origin HEAD:main` para no mezclar archivos experimentales locales de la carpeta madre.
