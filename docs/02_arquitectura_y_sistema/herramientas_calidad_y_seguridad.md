# Herramientas de calidad y seguridad

> **Ejecución registrada el 08/11/2026:** TypeScript, build y 3 pruebas E2E pasaron en la carpeta madre; la puerta integral pasó 8/8 controles con 260 pruebas. Se usó `TESISMCP_CHROMIUM_EXECUTABLE=/usr/bin/google-chrome` para Playwright porque su Chromium descargable no estaba instalado en esa máquina. La prueba E2E de invitación usa respuestas sintéticas, no un proveedor SMTP real. Ver [registro de integración](../07_desarrollo_prototipo/registro_integracion_main_2026-11-08.md).

Esta configuración añade comprobaciones locales para el backend y el frontend activo. Los informes generados se guardan bajo `var/`, que está excluido de Git.

## Preparación

Instala las dependencias del backend y sus herramientas de desarrollo:

```bash
python -m pip install -r requirements-backend.txt -r requirements-calidad.txt
pnpm --dir TesisMCP install --frozen-lockfile
pnpm --dir TesisMCP exec playwright install chromium
python -m pre_commit install
```

La instalación de navegadores de Playwright descarga Chromium. Si el entorno está aislado, ejecuta ese paso cuando tenga acceso al registro y al CDN de navegadores.

## Ejecución local

```bash
scripts/verificar_calidad.sh
python -m pre_commit run --all-files
```

El script revisa Python con Ruff, ejecuta pytest con cobertura, audita los paquetes instalados con `pip-audit --local`, analiza tipos TypeScript y ejecuta los recorridos E2E en Chromium. La cobertura se informa para ayudar a elegir pruebas pendientes; no se impone un umbral global que el repositorio aún no haya establecido.

Ruff empieza con reglas de errores sintácticos y nombres no definidos. La configuración completa detectó hallazgos preexistentes de reexportaciones, importaciones posteriores a definiciones en módulos de ensamblaje y formato. No los corregí de forma masiva para preservar los cambios actuales. El formato se aplica de manera explícita a los archivos que se estén trabajando con `python -m ruff format ruta/al/archivo.py`.

Playwright simula las respuestas de sesión, inicio de sesión, invitación y cierre de sesión de Django. El E2E comprueba el formulario, el envío de credenciales con CSRF, el rechazo de autenticación y la conservación del enlace de invitación al cerrar otra sesión. No crea usuarios ni llama a proveedores de correo. Las pantallas de alta por invitación y recuperación existen, pero la suite E2E actual no prueba su envío por SMTP real.

## Correo SMTP local

Al iniciar Compose con el perfil `app`, Mailpit captura los correos de desarrollo. La interfaz está en `http://127.0.0.1:8025` y el puerto SMTP local en `127.0.0.1:1025`. Para verificar la conexión Django → SMTP → bandeja Mailpit con un destinatario sintético:

```bash
DJANGO_DEBUG=1 .venv/bin/python backend/manage.py probar_correo_local
```

El comando se niega a ejecutarse fuera de `DEBUG`, solo acepta un servidor SMTP local y destinatarios `.test`, y confirma en la API de Mailpit el asunto, destinatario y contenido generado. No acredita entrega a Gmail, Outlook ni a un servidor externo.

## Secretos y escaneo web

El hook de Gitleaks se ejecuta sobre los cambios preparados para commit y redacta los valores detectados. Para revisar toda la historia Git se debe ejecutar Gitleaks manualmente y revisar cada hallazgo antes de configurar excepciones.

Para ejecutar el escaneo base pasivo de OWASP ZAP, inicia primero la aplicación local y ejecuta:

```bash
scripts/escanear_seguridad_web.sh
```

El destino predeterminado es `http://127.0.0.1:8001`; puede cambiarse con `TESISMCP_ZAP_URL`, pero el script rechaza hosts externos. Se pueden elegir otra imagen con `TESISMCP_ZAP_IMAGEN` y runtime con `CONTAINER_RUNTIME` (por defecto, Podman). Los informes quedan en `var/seguridad/zap/`. El escaneo base recorre páginas y analiza pasivamente las respuestas; no demuestra aislamiento por usuario ni sustituye pruebas autenticadas de permisos.

## Alcance de la auditoría de dependencias

`requirements-backend.txt` declara rangos y no un lockfile Python. `pip-audit --local` revisa las versiones efectivamente instaladas en el entorno donde se ejecuta; no garantiza que coincidan con otro despliegue. Para verificar un despliegue, ejecuta la auditoría dentro de su entorno resuelto.

La puerta principal sigue siendo `python3 scripts/verificar_proyecto.py`. Estas herramientas complementan esa puerta; el escaneo ZAP y las auditorías que consultan avisos externos dependen de servicios adicionales y se ejecutan por separado.
