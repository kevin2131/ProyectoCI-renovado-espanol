"""Configuración de TesisMCP. PostgreSQL es el único motor soportado."""

import ipaddress
import os
from datetime import timedelta
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import validate_email


BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "development-only-change-me"
    else:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY es obligatorio fuera de desarrollo")

ALLOWED_HOSTS = [host.strip() for host in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if host.strip()]
_vercel_url = os.getenv("VERCEL_URL", "").strip()
if _vercel_url and _vercel_url not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_vercel_url)
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if origin.strip()]


def _host_es_local(host: str) -> bool:
    host_normalizado = host.strip().rstrip(".").lower()
    if not host_normalizado:
        return True
    if host_normalizado in {"localhost", "mailpit"} or host_normalizado.endswith((
        ".localhost", ".local", ".internal", ".home.arpa", ".test", ".invalid", ".example",
    )):
        return True
    try:
        direccion = ipaddress.ip_address(host_normalizado)
    except ValueError:
        return "." not in host_normalizado
    return not direccion.is_global


def _leer_booleano_entorno(nombre: str, predeterminado: bool = False) -> bool:
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return predeterminado
    normalizado = valor.strip().lower()
    if normalizado in {"1", "true", "yes", "on"}:
        return True
    if normalizado in {"0", "false", "no", "off"}:
        return False
    raise ImproperlyConfigured(f"{nombre} debe ser 0/1 o true/false")


_url_aplicacion = os.getenv("TESISMCP_URL_APLICACION", "").strip()
if not _url_aplicacion and DEBUG:
    _url_aplicacion = "http://127.0.0.1:8444"
TESISMCP_URL_APLICACION = _url_aplicacion.rstrip("/")
try:
    _url_parseada = urlparse(TESISMCP_URL_APLICACION)
    _host_aplicacion = _url_parseada.hostname or ""
    _ = _url_parseada.port
except ValueError as exc:
    raise ImproperlyConfigured("TESISMCP_URL_APLICACION no es una URL válida") from exc

if (
    not _host_aplicacion
    or _url_parseada.username
    or _url_parseada.password
    or _url_parseada.query
    or _url_parseada.fragment
):
    raise ImproperlyConfigured(
        "TESISMCP_URL_APLICACION debe incluir un host y no puede contener credenciales, consulta ni fragmento"
    )
if DEBUG:
    if _url_parseada.scheme not in {"http", "https"}:
        raise ImproperlyConfigured("TESISMCP_URL_APLICACION debe usar HTTP o HTTPS en desarrollo")
elif _url_parseada.scheme != "https" or _host_es_local(_host_aplicacion):
    raise ImproperlyConfigured(
        "Fuera de desarrollo, TESISMCP_URL_APLICACION debe ser HTTPS y usar un host público"
    )

# El backend SMTP se fija aquí: ninguna variable de despliegue puede sustituirlo
# por el backend de consola. Las credenciales solo se leen del entorno.
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.getenv("TESISMCP_EMAIL_HOST", "mailpit" if DEBUG else "").strip()
try:
    EMAIL_PORT = int(os.getenv("TESISMCP_EMAIL_PORT", "") or ("1025" if DEBUG else "587"))
    EMAIL_TIMEOUT = int(os.getenv("TESISMCP_EMAIL_TIMEOUT", "10"))
except ValueError as exc:
    raise ImproperlyConfigured("Los valores de puerto y tiempo SMTP deben ser enteros") from exc
if not 1 <= EMAIL_PORT <= 65535 or EMAIL_TIMEOUT < 1:
    raise ImproperlyConfigured("El puerto SMTP y su tiempo de espera deben ser positivos y válidos")
EMAIL_HOST_USER = os.getenv("TESISMCP_EMAIL_USER", "").strip()
EMAIL_HOST_PASSWORD = os.getenv("TESISMCP_EMAIL_PASSWORD", "")
EMAIL_USE_TLS = _leer_booleano_entorno("TESISMCP_EMAIL_USE_TLS")
EMAIL_USE_SSL = _leer_booleano_entorno("TESISMCP_EMAIL_USE_SSL")
DEFAULT_FROM_EMAIL = os.getenv(
    "TESISMCP_EMAIL_FROM",
    "TesisMCP <no-responder@localhost>" if DEBUG else "",
).strip()
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured("SMTP no puede usar TLS y SSL simultáneamente")

if not DEBUG:
    if not EMAIL_HOST or _host_es_local(EMAIL_HOST):
        raise ImproperlyConfigured("Fuera de desarrollo, TESISMCP_EMAIL_HOST debe ser un servidor SMTP no local")
    if not EMAIL_USE_TLS and not EMAIL_USE_SSL:
        raise ImproperlyConfigured("Fuera de desarrollo, SMTP debe proteger el transporte con TLS o SSL")
    if bool(EMAIL_HOST_USER) != bool(EMAIL_HOST_PASSWORD):
        raise ImproperlyConfigured("TESISMCP_EMAIL_USER y TESISMCP_EMAIL_PASSWORD deben configurarse juntos")
    correo_origen = parseaddr(DEFAULT_FROM_EMAIL)[1]
    try:
        validate_email(correo_origen)
    except ValidationError as exc:
        raise ImproperlyConfigured("Fuera de desarrollo, TESISMCP_EMAIL_FROM debe ser un correo válido") from exc
    dominio_origen = correo_origen.rsplit("@", 1)[-1]
    if _host_es_local(dominio_origen):
        raise ImproperlyConfigured("Fuera de desarrollo, TESISMCP_EMAIL_FROM no puede usar un dominio local")

TESISMCP_RECUPERACION_LIMITE_IP = int(os.getenv("TESISMCP_RECUPERACION_LIMITE_IP", "20"))
TESISMCP_RECUPERACION_LIMITE_CORREO = int(os.getenv("TESISMCP_RECUPERACION_LIMITE_CORREO", "5"))
TESISMCP_RECUPERACION_VENTANA_MINUTOS = int(
    os.getenv("TESISMCP_RECUPERACION_VENTANA_MINUTOS", "60")
)
if min(
    TESISMCP_RECUPERACION_LIMITE_IP,
    TESISMCP_RECUPERACION_LIMITE_CORREO,
    TESISMCP_RECUPERACION_VENTANA_MINUTOS,
) < 1:
    raise ImproperlyConfigured("Los límites de recuperación y su ventana deben ser mayores que cero")

INSTALLED_APPS = [
    "axes",
    "unfold",
    "unfold.contrib.reversion",
    "reversion",
    "django_fsm",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "thesis",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    *([] if DEBUG else ["whitenoise.middleware.WhiteNoiseMiddleware"]),
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "thesis.User"
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Axes usa REMOTE_ADDR por defecto. Solo contar proxies configurados por quien
# opera el despliegue; no confiar en X-Forwarded-For enviado directamente.
AXES_FAILURE_LIMIT = int(os.getenv("TESISMCP_INTENTOS_LOGIN_MAXIMOS", "5"))
_minutos_bloqueo_login = max(3, min(5, int(os.getenv("TESISMCP_MINUTOS_BLOQUEO_LOGIN", "3"))))
AXES_COOLOFF_TIME = timedelta(minutes=_minutos_bloqueo_login)
AXES_LOCKOUT_PARAMETERS = ["ip_address", "username"]
AXES_HTTP_RESPONSE_CODE = 429
AXES_RESET_ON_SUCCESS = True
AXES_IPWARE_PROXY_COUNT = int(os.getenv("TESISMCP_PROXIES_CONFIABLES", "0"))

TESISMCP_HORAS_VALIDEZ_INVITACION = 24


_OPCIONES_CONEXION_POSTGRES_URL = frozenset({
    "application_name",
    "channel_binding",
    "connect_timeout",
    "gssencmode",
    "gsslib",
    "hostaddr",
    "keepalives",
    "keepalives_count",
    "keepalives_idle",
    "keepalives_interval",
    "krbsrvname",
    "load_balance_hosts",
    "options",
    "passfile",
    "service",
    "servicefile",
    "sslcert",
    "sslcrl",
    "sslcrldir",
    "sslkey",
    "ssl_max_protocol_version",
    "ssl_min_protocol_version",
    "sslmode",
    "sslpassword",
    "sslrootcert",
    "target_session_attrs",
    "tcp_user_timeout",
})
_MODOS_SSL_POSTGRES = frozenset({"disable", "allow", "prefer", "require", "verify-ca", "verify-full"})


def postgres_database(url: str) -> dict:
    try:
        analizado = urlparse(url)
        puerto = analizado.port
        parametros = parse_qsl(analizado.query, keep_blank_values=True, strict_parsing=True)
    except ValueError as exc:
        raise ImproperlyConfigured("DATABASE_URL contiene un puerto o una consulta inválidos") from exc

    if analizado.scheme not in {"postgres", "postgresql"} or not analizado.path.strip("/"):
        raise ImproperlyConfigured("DATABASE_URL debe ser una URL PostgreSQL con nombre de base")
    if analizado.fragment:
        raise ImproperlyConfigured("DATABASE_URL no debe contener fragmento")

    opciones: dict[str, str] = {}
    conn_max_age = 0
    conn_health_checks = False
    vistos: set[str] = set()
    for clave, valor in parametros:
        nombre = clave.casefold()
        if not nombre or nombre in vistos or not valor:
            raise ImproperlyConfigured("DATABASE_URL contiene parámetros vacíos o repetidos")
        vistos.add(nombre)

        if nombre == "conn_max_age":
            try:
                conn_max_age = int(valor)
            except ValueError as exc:
                raise ImproperlyConfigured("DATABASE_URL conn_max_age debe ser un entero no negativo") from exc
            if conn_max_age < 0:
                raise ImproperlyConfigured("DATABASE_URL conn_max_age debe ser un entero no negativo")
        elif nombre == "conn_health_checks":
            normalizado = valor.casefold()
            if normalizado not in {"1", "0", "true", "false", "yes", "no", "on", "off"}:
                raise ImproperlyConfigured("DATABASE_URL conn_health_checks debe ser booleano")
            conn_health_checks = normalizado in {"1", "true", "yes", "on"}
        elif nombre in _OPCIONES_CONEXION_POSTGRES_URL:
            if nombre == "sslmode" and valor.casefold() not in _MODOS_SSL_POSTGRES:
                raise ImproperlyConfigured("DATABASE_URL sslmode no es un modo TLS PostgreSQL reconocido")
            opciones[nombre] = valor
        else:
            raise ImproperlyConfigured(f"DATABASE_URL contiene un parámetro no reconocido: {clave}")

    configuracion = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(analizado.path.lstrip("/")),
        "USER": unquote(analizado.username or ""),
        "PASSWORD": unquote(analizado.password or ""),
        "HOST": analizado.hostname or "",
        "PORT": puerto or "",
        "CONN_MAX_AGE": conn_max_age,
        "CONN_HEALTH_CHECKS": conn_health_checks,
    }
    if opciones:
        configuracion["OPTIONS"] = opciones
    return configuracion


DATABASES = {"default": postgres_database(os.getenv(
    "DATABASE_URL",
    "postgresql://tesismcp:tesismcp_local@127.0.0.1:5433/tesismcp_espanol",
))}

LANGUAGE_CODE = "es-pe"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
TESISMCP_STORAGE_BACKEND = (
    os.getenv("TESISMCP_STORAGE_BACKEND", "django.core.files.storage.FileSystemStorage").strip()
    or "django.core.files.storage.FileSystemStorage"
)
TESISMCP_S3_BUCKET = os.getenv("TESISMCP_S3_BUCKET", "").strip()
TESISMCP_S3_ENDPOINT_URL = os.getenv("TESISMCP_S3_ENDPOINT_URL", "").strip() or None
TESISMCP_S3_PUBLIC_ENDPOINT_URL = os.getenv("TESISMCP_S3_PUBLIC_ENDPOINT_URL", "").strip() or None
TESISMCP_S3_REGION_NAME = os.getenv("TESISMCP_S3_REGION_NAME", "us-east-1").strip()
TESISMCP_S3_ACCESS_KEY = os.getenv("TESISMCP_S3_ACCESS_KEY", "").strip() or None
TESISMCP_S3_SECRET_KEY = os.getenv("TESISMCP_S3_SECRET_KEY", "").strip() or None
TESISMCP_S3_ADDRESSING_STYLE = os.getenv("TESISMCP_S3_ADDRESSING_STYLE", "path").strip()
TESISMCP_S3_UPLOAD_URL_TTL_SECONDS = int(os.getenv("TESISMCP_S3_UPLOAD_URL_TTL_SECONDS", "600"))
TESISMCP_UPLOAD_SESSION_TTL_SECONDS = int(os.getenv("TESISMCP_UPLOAD_SESSION_TTL_SECONDS", "86400"))

TESISMCP_S3_STORAGE_OPTIONS = {
    "bucket_name": TESISMCP_S3_BUCKET or None,
    "endpoint_url": TESISMCP_S3_ENDPOINT_URL,
    "region_name": TESISMCP_S3_REGION_NAME,
    "access_key": TESISMCP_S3_ACCESS_KEY,
    "secret_key": TESISMCP_S3_SECRET_KEY,
    "default_acl": None,
    "querystring_auth": True,
    "querystring_expire": min(max(TESISMCP_S3_UPLOAD_URL_TTL_SECONDS, 60), 900),
    "custom_domain": None,
    "file_overwrite": False,
    "signature_version": "s3v4",
    "addressing_style": TESISMCP_S3_ADDRESSING_STYLE,
    "object_parameters": {"CacheControl": "private, no-store"},
}
STORAGES = {
    "default": {
        "BACKEND": TESISMCP_STORAGE_BACKEND,
        **({"OPTIONS": TESISMCP_S3_STORAGE_OPTIONS}
           if TESISMCP_STORAGE_BACKEND == "storages.backends.s3.S3Storage" else {}),
    },
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
TESISMCP_MIGRATION_STORAGE_BACKEND = os.getenv("TESISMCP_MIGRATION_STORAGE_BACKEND", "").strip()
if TESISMCP_MIGRATION_STORAGE_BACKEND:
    STORAGES["migration"] = {
        "BACKEND": TESISMCP_MIGRATION_STORAGE_BACKEND,
        **({"OPTIONS": TESISMCP_S3_STORAGE_OPTIONS}
           if TESISMCP_MIGRATION_STORAGE_BACKEND == "storages.backends.s3.S3Storage" else {}),
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
if os.getenv("DJANGO_TRUST_PROXY_SSL", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
MEDIA_ROOT = BASE_DIR.parent / "var" / "media"
TESISMCP_FASTEMBED_MODEL_PATH = os.getenv("TESISMCP_FASTEMBED_MODEL_PATH", "").strip()

# Integración LLM en el servidor (deshabilitado por defecto)
TESISMCP_LLM_PROVIDER = os.getenv("TESISMCP_LLM_PROVIDER", "DISABLED")
TESISMCP_GEMINI_MODEL = os.getenv("TESISMCP_GEMINI_MODEL", "gemini-3.8-flash")
TESISMCP_AI_WORKER_MAX_CONCURRENCY = int(os.getenv("TESISMCP_AI_WORKER_MAX_CONCURRENCY", "4"))
