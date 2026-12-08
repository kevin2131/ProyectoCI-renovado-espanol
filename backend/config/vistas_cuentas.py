"""Invitación controlada y recuperación de cuentas mediante la API web."""

import hashlib
import hmac
import json
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model, login, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import DatabaseError, IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods
from ipware import get_client_ip

from thesis.models import CorreoOutbox, InvitacionCuenta, LimiteSolicitudRecuperacion
from thesis.servicios.correo_outbox import cancelar_correo_invitacion, cifrar_token_invitacion


_REGISTRADOR = logging.getLogger(__name__)
_MAXIMO_CUERPO = 16 * 1024
_RESPUESTA_RESTABLECIMIENTO = {
    "detail": "Si existe una cuenta activa con ese correo, enviaremos instrucciones para recuperar el acceso.",
}


def _leer_carga_json(request, campos, campos_opcionales=None):
    if len(request.body) > _MAXIMO_CUERPO:
        return None, JsonResponse({"detail": "La solicitud es demasiado grande."}, status=413)
    try:
        carga = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, JsonResponse({"detail": "Se requiere JSON válido."}, status=400)
    requeridos = set(campos)
    permitidos = requeridos | set(campos_opcionales or ())
    if not isinstance(carga, dict) or not requeridos.issubset(carga) or (set(carga) - permitidos):
        return None, JsonResponse({"detail": "La solicitud no contiene los campos requeridos."}, status=400)
    return carga, None


def _responder_sin_cache(respuesta):
    respuesta["Cache-Control"] = "no-store"
    respuesta["Pragma"] = "no-cache"
    return respuesta


def _hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _ip_cliente_para_limite(request):
    cantidad_proxies = settings.AXES_IPWARE_PROXY_COUNT
    if cantidad_proxies > 0:
        orden_cabeceras = getattr(
            settings,
            "AXES_IPWARE_META_PRECEDENCE_ORDER",
            ("HTTP_X_FORWARDED_FOR", "REMOTE_ADDR"),
        )
    else:
        # Sin proxies declarados, ignorar X-Forwarded-For para impedir suplantación.
        orden_cabeceras = ("REMOTE_ADDR",)
    direccion, _ = get_client_ip(
        request,
        proxy_count=cantidad_proxies,
        request_header_order=orden_cabeceras,
    )
    return str(direccion or request.META.get("REMOTE_ADDR") or "sin-ip")


def _hash_clave_limite(tipo, valor):
    material = f"{tipo}\0{valor}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), material, hashlib.sha256).hexdigest()


@transaction.atomic
def _registrar_solicitud_recuperacion(request, correo_normalizado, *, crear_outbox=False):
    """Cuenta por IP y correo con filas bloqueadas, compartidas por Gunicorn."""
    ahora = timezone.now()
    duracion_ventana = timedelta(minutes=settings.TESISMCP_RECUPERACION_VENTANA_MINUTOS)
    clave_ip = _hash_clave_limite("ip", _ip_cliente_para_limite(request))
    clave_correo = _hash_clave_limite("correo", correo_normalizado)

    def _registrar(clave_hash, maximo):
        LimiteSolicitudRecuperacion.objects.get_or_create(
            clave_hash=clave_hash,
            defaults={"ventana_inicio": ahora, "solicitudes": 0},
        )
        registro = LimiteSolicitudRecuperacion.objects.select_for_update().get(pk=clave_hash)
        if ahora - registro.ventana_inicio >= duracion_ventana:
            registro.ventana_inicio = ahora
            registro.solicitudes = 0
        registro.solicitudes = min(registro.solicitudes + 1, maximo + 1)
        registro.save(update_fields=["ventana_inicio", "solicitudes"])
        return registro.solicitudes <= maximo, registro.ventana_inicio

    # Todas las solicitudes toman primero la clave IP, por lo que no forman
    # ciclos de bloqueo. Si ya se excedió ese límite, no creamos claves únicas
    # de correos arbitrarios que permitirían inflar la tabla con datos basura.
    permitido_ip, _ = _registrar(clave_ip, settings.TESISMCP_RECUPERACION_LIMITE_IP)
    if not permitido_ip:
        return False
    permitido_correo, ventana_correo = _registrar(
        clave_correo,
        settings.TESISMCP_RECUPERACION_LIMITE_CORREO,
    )
    if permitido_correo and crear_outbox:
        # El mismo evento de correo se crea dentro de la transacción del límite
        # compartido: si uno no se confirma, tampoco se confirma el otro.
        CorreoOutbox.objects.create(
            destinatario=correo_normalizado,
            disponible_en=ahora,
        )
    return permitido_correo


def _token_invitacion_valido(token):
    if not isinstance(token, str) or not token or len(token) > 128:
        return None
    invitacion = InvitacionCuenta.objects.filter(
        hash_token=_hash_token(token),
        estado=InvitacionCuenta.Estado.PENDIENTE,
    ).first()
    if not invitacion:
        return None
    if invitacion.expira_en <= timezone.now():
        with transaction.atomic():
            bloqueada = InvitacionCuenta.objects.select_for_update().filter(
                pk=invitacion.pk,
                estado=InvitacionCuenta.Estado.PENDIENTE,
                expira_en__lte=timezone.now(),
            ).first()
            if bloqueada:
                bloqueada.estado = InvitacionCuenta.Estado.EXPIRADA
                bloqueada.save(update_fields=["estado"])
                cancelar_correo_invitacion(bloqueada.pk, "INVITATION_EXPIRED")
        return None
    return invitacion


@never_cache
@require_POST
def crear_invitacion_cuenta(request):
    """Crea una invitación desde una sesión administrativa; nunca crea roles."""
    if not request.user.is_authenticated or not request.user.is_staff:
        return _responder_sin_cache(JsonResponse({"detail": "Se requiere una sesión administrativa."}, status=403))
    if not settings.TESISMCP_URL_APLICACION:
        return _responder_sin_cache(JsonResponse({"detail": "Falta configurar la URL pública de la aplicación."}, status=503))

    carga, error = _leer_carga_json(request, {"correo"})
    if error:
        return _responder_sin_cache(error)
    correo = carga["correo"]
    if not isinstance(correo, str):
        return _responder_sin_cache(JsonResponse({"detail": "Se requiere un correo válido."}, status=400))
    correo = correo.strip().lower()
    try:
        validate_email(correo)
    except ValidationError:
        return _responder_sin_cache(JsonResponse({"detail": "Se requiere un correo válido."}, status=400))

    usuario_modelo = get_user_model()
    try:
        if usuario_modelo.objects.filter(email__iexact=correo).exists():
            return _responder_sin_cache(JsonResponse({"detail": "Ya existe una cuenta con ese correo."}, status=409))
    except DatabaseError:
        _REGISTRADOR.warning("No se pudo comprobar si la cuenta existe antes de crear la invitación.")
        return _responder_sin_cache(JsonResponse({
            "detail": "No se pudo confirmar la aceptación de la invitación. Revisa su estado antes de reintentar.",
        }, status=503))

    token = secrets.token_urlsafe(32)
    ahora = timezone.now()
    try:
        with transaction.atomic():
            invitaciones_pendientes = InvitacionCuenta.objects.select_for_update().filter(
                correo__iexact=correo,
                estado=InvitacionCuenta.Estado.PENDIENTE,
            ).order_by("pk")
            for anterior in invitaciones_pendientes:
                anterior.estado = InvitacionCuenta.Estado.REVOCADA
                anterior.revocada_en = ahora
                anterior.save(update_fields=["estado", "revocada_en"])
                cancelar_correo_invitacion(anterior.pk, "INVITATION_REPLACED")
            invitacion = InvitacionCuenta.objects.create(
                correo=correo,
                hash_token=_hash_token(token),
                invitada_por=request.user,
                expira_en=ahora + timedelta(hours=settings.TESISMCP_HORAS_VALIDEZ_INVITACION),
            )
            CorreoOutbox.objects.create(
                destinatario=correo,
                tipo=CorreoOutbox.Tipo.INVITACION,
                invitacion=invitacion,
                token_cifrado=cifrar_token_invitacion(token),
                disponible_en=ahora,
            )
    except IntegrityError:
        return _responder_sin_cache(JsonResponse({"detail": "Ya existe una invitación para ese correo."}, status=409))
    except DatabaseError:
        _REGISTRADOR.warning("No se pudo guardar de forma durable la invitación y su correo en el outbox.")
        return _responder_sin_cache(JsonResponse({
            "detail": "No se pudo confirmar la persistencia de invitación y correo. Revisa el estado antes de reintentar.",
        }, status=503))

    return _responder_sin_cache(JsonResponse({
        "invitacion_id": str(invitacion.pk),
        "correo": correo,
        "expira_en": invitacion.expira_en.isoformat(),
        "estado_entrega": CorreoOutbox.Estado.PENDIENTE,
        "detail": "La invitación y el correo quedaron guardados; la entrega está pendiente.",
    }, status=201))


@never_cache
@require_POST
def revocar_invitacion_cuenta(request, invitacion_id):
    """Revoca una invitación administrativa y cancela su correo aún no aceptado."""
    if not request.user.is_authenticated or not request.user.is_staff:
        return _responder_sin_cache(JsonResponse({"detail": "Se requiere una sesión administrativa."}, status=403))
    ahora = timezone.now()
    try:
        with transaction.atomic():
            invitacion = InvitacionCuenta.objects.select_for_update().filter(pk=invitacion_id).first()
            if invitacion is None:
                return _responder_sin_cache(JsonResponse({"detail": "No se encontró la invitación."}, status=404))
            if invitacion.estado == InvitacionCuenta.Estado.ACEPTADA:
                return _responder_sin_cache(JsonResponse({"detail": "Una invitación aceptada no se puede revocar."}, status=409))
            if invitacion.estado == InvitacionCuenta.Estado.PENDIENTE:
                if invitacion.expira_en <= ahora:
                    invitacion.estado = InvitacionCuenta.Estado.EXPIRADA
                    codigo_error = "INVITATION_EXPIRED"
                else:
                    invitacion.estado = InvitacionCuenta.Estado.REVOCADA
                    invitacion.revocada_en = ahora
                    codigo_error = "INVITATION_REVOKED"
                invitacion.save(update_fields=["estado", "revocada_en"])
                cancelar_correo_invitacion(invitacion.pk, codigo_error)
            elif invitacion.estado in (InvitacionCuenta.Estado.REVOCADA, InvitacionCuenta.Estado.EXPIRADA):
                cancelar_correo_invitacion(
                    invitacion.pk,
                    "INVITATION_EXPIRED" if invitacion.estado == InvitacionCuenta.Estado.EXPIRADA else "INVITATION_REVOKED",
                )
            estado_entrega = (
                CorreoOutbox.objects.filter(invitacion_id=invitacion.pk)
                .values_list("estado", flat=True)
                .first()
            )
    except DatabaseError:
        _REGISTRADOR.warning("No se pudo confirmar la revocación de la invitación.")
        return _responder_sin_cache(JsonResponse({
            "detail": "No se pudo confirmar la revocación; revisa el estado antes de reintentar.",
        }, status=503))
    return _responder_sin_cache(JsonResponse({
        "invitacion_id": str(invitacion.pk),
        "estado": invitacion.estado,
        "estado_entrega": estado_entrega,
    }))


@never_cache
@require_POST
def verificar_invitacion_cuenta(request):
    carga, error = _leer_carga_json(request, {"token"})
    if error:
        return _responder_sin_cache(error)
    token = carga["token"]
    invitacion = _token_invitacion_valido(token)
    if not invitacion:
        return _responder_sin_cache(JsonResponse({"valida": False}))
    return _responder_sin_cache(JsonResponse({"valida": True, "correo": invitacion.correo}))


@never_cache
@require_POST
def aceptar_invitacion_cuenta(request):
    if request.user.is_authenticated:
        return _responder_sin_cache(JsonResponse({
            "detail": "Cierra la sesión actual antes de aceptar la invitación.",
        }, status=409))
    carga, error = _leer_carga_json(request, {"token", "nombre_visible", "contrasena"})
    if error:
        return _responder_sin_cache(error)
    token, nombre, contrasena = carga["token"], carga["nombre_visible"], carga["contrasena"]
    if not isinstance(nombre, str) or not nombre.strip() or len(nombre.strip()) > 150:
        return _responder_sin_cache(JsonResponse({"detail": "El nombre debe tener entre 1 y 150 caracteres."}, status=400))
    if not isinstance(contrasena, str) or not contrasena:
        return _responder_sin_cache(JsonResponse({"detail": "Se requiere una contraseña."}, status=400))

    invitacion = _token_invitacion_valido(token)
    if not invitacion:
        return _responder_sin_cache(JsonResponse({"detail": "La invitación no es válida o ya venció."}, status=400))
    usuario_nuevo = get_user_model()(email=invitacion.correo, display_name=nombre.strip())
    try:
        validate_password(contrasena, user=usuario_nuevo)
    except ValidationError as exc:
        return _responder_sin_cache(JsonResponse({"detail": " ".join(exc.messages)}, status=400))

    ahora = timezone.now()
    try:
        with transaction.atomic():
            invitacion_bloqueada = InvitacionCuenta.objects.select_for_update().filter(
                pk=invitacion.pk,
                estado=InvitacionCuenta.Estado.PENDIENTE,
                expira_en__gt=ahora,
            ).first()
            if not invitacion_bloqueada:
                return _responder_sin_cache(JsonResponse({
                    "detail": "La invitación no es válida o ya venció.",
                }, status=400))
            usuario_modelo = get_user_model()
            if usuario_modelo.objects.filter(email__iexact=invitacion_bloqueada.correo).exists():
                return _responder_sin_cache(JsonResponse({"detail": "La invitación no es válida o ya venció."}, status=400))
            usuario_modelo.objects.create_user(
                email=invitacion_bloqueada.correo,
                password=contrasena,
                display_name=nombre.strip(),
                correo_verificado_en=ahora,
                is_active=True,
                is_staff=False,
                is_superuser=False,
            )
            invitacion_bloqueada.estado = InvitacionCuenta.Estado.ACEPTADA
            invitacion_bloqueada.aceptada_en = ahora
            invitacion_bloqueada.save(update_fields=["estado", "aceptada_en"])
            cancelar_correo_invitacion(invitacion_bloqueada.pk, "INVITATION_ACCEPTED")
    except IntegrityError:
        return _responder_sin_cache(JsonResponse({"detail": "No se pudo crear la cuenta."}, status=409))

    return _responder_sin_cache(JsonResponse({"creada": True}, status=201))


@never_cache
@require_POST
def solicitar_restauracion_contrasena(request):
    carga, error = _leer_carga_json(request, {"correo"})
    if error:
        return _responder_sin_cache(error)
    correo = carga["correo"]
    correo_normalizado = correo.strip().lower() if isinstance(correo, str) else ""
    correo_valido = False
    if isinstance(correo, str):
        try:
            validate_email(correo_normalizado)
            correo_valido = True
        except ValidationError:
            pass
    try:
        permitido = _registrar_solicitud_recuperacion(
            request,
            correo_normalizado,
            crear_outbox=correo_valido,
        )
    except DatabaseError:
        # Fallo cerrado: no consultar la cuenta ni enviar correo si no se puede
        # comprobar el límite compartido entre procesos.
        _REGISTRADOR.warning("No se pudo comprobar el límite de solicitudes de recuperación.")
        permitido = False
    if not permitido:
        return _responder_sin_cache(JsonResponse(_RESPUESTA_RESTABLECIMIENTO))

    return _responder_sin_cache(JsonResponse(_RESPUESTA_RESTABLECIMIENTO))


@never_cache
@require_POST
def confirmar_restauracion_contrasena(request):
    carga, error = _leer_carga_json(request, {"uid", "token", "contrasena"})
    if error:
        return _responder_sin_cache(error)
    uid, token, contrasena = carga["uid"], carga["token"], carga["contrasena"]
    if not all(isinstance(valor, str) and valor for valor in (uid, token, contrasena)):
        return _responder_sin_cache(JsonResponse({"detail": "El enlace no es válido o ya venció."}, status=400))
    try:
        id_usuario = force_str(urlsafe_base64_decode(uid))
        usuario = get_user_model().objects.get(pk=id_usuario, is_active=True)
    except (ValueError, TypeError, OverflowError, ValidationError, get_user_model().DoesNotExist):
        return _responder_sin_cache(JsonResponse({"detail": "El enlace no es válido o ya venció."}, status=400))
    if not default_token_generator.check_token(usuario, token):
        return _responder_sin_cache(JsonResponse({"detail": "El enlace no es válido o ya venció."}, status=400))
    try:
        validate_password(contrasena, user=usuario)
    except ValidationError as exc:
        return _responder_sin_cache(JsonResponse({"detail": " ".join(exc.messages)}, status=400))

    usuario.set_password(contrasena)
    campos_actualizados = ["password"]
    if usuario.correo_verificado_en is None:
        usuario.correo_verificado_en = timezone.now()
        campos_actualizados.append("correo_verificado_en")
    usuario.save(update_fields=campos_actualizados)
    return _responder_sin_cache(JsonResponse({"actualizada": True}))


@never_cache
@require_POST
def registrar_cuenta(request):
    """Registro abierto con límite por IP e inicio de sesión inmediato; coexiste con invitaciones."""
    if request.user.is_authenticated:
        return _responder_sin_cache(JsonResponse({
            "detail": "Cierra la sesión actual antes de crear una cuenta nueva.",
        }, status=409))
    carga, error = _leer_carga_json(request, {"display_name", "email", "password"})
    if error:
        return _responder_sin_cache(error)

    nombre = carga["display_name"]
    correo_crudo = carga["email"]
    contrasena = carga["password"]
    if not isinstance(nombre, str) or not nombre.strip() or len(nombre.strip()) > 150:
        return _responder_sin_cache(JsonResponse({"detail": "El nombre debe tener entre 1 y 150 caracteres."}, status=400))
    if not isinstance(correo_crudo, str) or not correo_crudo.strip() or len(correo_crudo.strip()) > 254:
        return _responder_sin_cache(JsonResponse({"detail": "Ingresa un correo electrónico válido."}, status=400))
    correo_normalizado = correo_crudo.strip().lower()
    try:
        validate_email(correo_normalizado)
    except ValidationError:
        return _responder_sin_cache(JsonResponse({"detail": "El formato del correo electrónico no es válido."}, status=400))
    if not isinstance(contrasena, str) or not contrasena:
        return _responder_sin_cache(JsonResponse({"detail": "Se requiere una contraseña."}, status=400))

    usuario_modelo = get_user_model()
    usuario_temp = usuario_modelo(email=correo_normalizado, display_name=nombre.strip())
    try:
        validate_password(contrasena, user=usuario_temp)
    except ValidationError as exc:
        return _responder_sin_cache(JsonResponse({"detail": " ".join(exc.messages)}, status=400))

    ahora = timezone.now()
    duracion_ventana = timedelta(minutes=settings.TESISMCP_RECUPERACION_VENTANA_MINUTOS)
    clave_ip = _hash_clave_limite("reg_ip", _ip_cliente_para_limite(request))
    try:
        with transaction.atomic():
            LimiteSolicitudRecuperacion.objects.get_or_create(
                clave_hash=clave_ip,
                defaults={"ventana_inicio": ahora, "solicitudes": 0},
            )
            registro = LimiteSolicitudRecuperacion.objects.select_for_update().get(pk=clave_ip)
            if ahora - registro.ventana_inicio >= duracion_ventana:
                registro.ventana_inicio = ahora
                registro.solicitudes = 0
            if registro.solicitudes >= settings.TESISMCP_RECUPERACION_LIMITE_IP:
                return _responder_sin_cache(JsonResponse({
                    "detail": "Demasiados registros recientes desde esta IP. Intenta más tarde.",
                }, status=429))
            registro.solicitudes += 1
            registro.save(update_fields=["solicitudes", "ventana_inicio"])

            if usuario_modelo.objects.filter(email__iexact=correo_normalizado).exists():
                return _responder_sin_cache(JsonResponse({
                    "detail": "Ya existe una cuenta registrada con ese correo.",
                }, status=409))

            usuario = usuario_modelo.objects.create_user(
                email=correo_normalizado,
                password=contrasena,
                display_name=nombre.strip(),
                correo_verificado_en=ahora,
                is_active=True,
                is_staff=False,
                is_superuser=False,
            )
    except IntegrityError:
        return _responder_sin_cache(JsonResponse({
            "detail": "Ya existe una cuenta registrada con ese correo.",
        }, status=409))

    login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
    return _responder_sin_cache(JsonResponse({
        "authenticated": True,
        "user": {
            "id": str(usuario.pk),
            "email": usuario.email,
            "display_name": usuario.display_name,
        },
        "csrf_token": get_token(request),
    }, status=201))


@never_cache
@require_http_methods(["GET", "PUT", "DELETE"])
def gestionar_credencial_llm(request):
    """Permite a cada usuario ver estado, guardar o quitar su API key personal (cifrada)."""
    if not request.user.is_authenticated:
        return _responder_sin_cache(JsonResponse({"detail": "Debes iniciar sesión."}, status=401))

    from thesis.servicios.credenciales_llm import (
        eliminar_credencial_llm,
        guardar_credencial_llm,
        obtener_estado_credencial_llm,
    )
    from thesis.servicios.errores import ErrorDominio

    if request.method == "GET":
        return _responder_sin_cache(JsonResponse(obtener_estado_credencial_llm(request.user), status=200))
    if request.method == "DELETE":
        return _responder_sin_cache(JsonResponse(eliminar_credencial_llm(request.user), status=200))

    carga, error = _leer_carga_json(request, set(), campos_opcionales={"api_key", "provider", "model", "base_url"})
    if error:
        return _responder_sin_cache(error)
    try:
        datos = guardar_credencial_llm(
            request.user,
            provider=str(carga.get("provider") or "GEMINI"),
            model=str(carga.get("model") or ""),
            api_key=str(carga.get("api_key") or ""),
            base_url=str(carga.get("base_url") or ""),
        )
    except ErrorDominio as exc:
        return _responder_sin_cache(JsonResponse({"detail": exc.message}, status=400))
    return _responder_sin_cache(JsonResponse(datos, status=200))


@never_cache
@require_http_methods(["POST"])
def listar_modelos_credencial_llm(request):
    """Consulta los modelos reales habilitados en el proveedor para la API key indicada o guardada."""
    if not request.user.is_authenticated:
        return _responder_sin_cache(JsonResponse({"detail": "Debes iniciar sesión."}, status=401))

    from thesis.servicios.credenciales_llm import listar_modelos_reales_llm
    from thesis.servicios.errores import ErrorDominio

    carga, error = _leer_carga_json(request, set(), campos_opcionales={"provider", "api_key", "base_url"})
    if error:
        return _responder_sin_cache(error)
    try:
        datos = listar_modelos_reales_llm(
            request.user,
            provider=str(carga.get("provider") or "GEMINI"),
            api_key=str(carga.get("api_key") or ""),
            base_url=str(carga.get("base_url") or ""),
        )
    except ErrorDominio as exc:
        return _responder_sin_cache(JsonResponse({"detail": exc.message}, status=400))
    return _responder_sin_cache(JsonResponse(datos, status=200))


@never_cache
@require_http_methods(["GET", "PATCH"])
def gestionar_perfil_usuario(request):
    """Permite consultar y actualizar el nombre visible o contraseña del usuario autenticado."""
    if not request.user.is_authenticated:
        return _responder_sin_cache(JsonResponse({"detail": "Debes iniciar sesión."}, status=401))

    from config.vistas_autenticacion import _datos_usuario

    usuario = request.user
    if request.method == "GET":
        return _responder_sin_cache(JsonResponse({"user": _datos_usuario(usuario)}, status=200))

    if len(request.body) > _MAXIMO_CUERPO:
        return _responder_sin_cache(JsonResponse({"detail": "La solicitud es demasiado grande."}, status=413))
    try:
        carga = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _responder_sin_cache(JsonResponse({"detail": "Se requiere JSON válido."}, status=400))
    if not isinstance(carga, dict):
        return _responder_sin_cache(JsonResponse({"detail": "Se requiere un objeto JSON."}, status=400))
    permitidos = {"display_name", "current_password", "new_password"}
    if not carga or set(carga) - permitidos:
        return _responder_sin_cache(JsonResponse({"detail": "Campos no permitidos en el perfil."}, status=400))

    campos_actualizar = []
    if "display_name" in carga:
        nombre = carga["display_name"]
        if not isinstance(nombre, str) or not nombre.strip():
            return _responder_sin_cache(JsonResponse({"detail": "El nombre visible no puede estar vacío."}, status=400))
        nombre_limpio = nombre.strip()
        if len(nombre_limpio) > 150:
            return _responder_sin_cache(JsonResponse({"detail": "El nombre visible no debe superar 150 caracteres."}, status=400))
        usuario.display_name = nombre_limpio
        campos_actualizar.append("display_name")

    password_actualizada = False
    if "new_password" in carga:
        nueva = carga.get("new_password")
        actual = carga.get("current_password")
        if not isinstance(actual, str) or not isinstance(nueva, str) or not actual or not nueva:
            return _responder_sin_cache(
                JsonResponse({"detail": "Debes ingresar tu contraseña actual y la nueva contraseña."}, status=400)
            )
        if not usuario.check_password(actual):
            return _responder_sin_cache(JsonResponse({"detail": "La contraseña actual es incorrecta."}, status=400))
        try:
            validate_password(nueva, usuario)
        except ValidationError as exc:
            return _responder_sin_cache(JsonResponse({"detail": " ".join(exc.messages)}, status=400))
        usuario.set_password(nueva)
        campos_actualizar.append("password")
        password_actualizada = True

    if campos_actualizar:
        usuario.save(update_fields=campos_actualizar)
        if password_actualizada:
            update_session_auth_hash(request, usuario)

    return _responder_sin_cache(
        JsonResponse({"user": _datos_usuario(usuario), "password_updated": password_actualizada}, status=200)
    )
