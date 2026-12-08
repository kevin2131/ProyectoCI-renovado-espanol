"""Credencial LLM cifrada por usuario (opcional, independiente de BYOA/MCP)."""

from django.conf import settings
from django.db import models


class CredencialLLMUsuario(models.Model):
    """Almacena la clave API cifrada de un proveedor LLM configurada por el usuario."""

    class Provider(models.TextChoices):
        GEMINI = "GEMINI", "Google Gemini"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="credencial_llm",
    )
    provider = models.CharField(max_length=24, choices=Provider.choices, default=Provider.GEMINI)
    model = models.CharField(max_length=80, default="gemini-2.5-flash")
    encrypted_api_key = models.TextField()
    key_hint = models.CharField(max_length=20)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_llm_credential"
