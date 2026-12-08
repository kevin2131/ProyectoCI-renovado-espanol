"""Configuración opcional para aislar la base de pytest en QA local."""

import os
import re

import pytest
from django.conf import settings


@pytest.fixture(scope="session")
def django_db_modify_db_settings(django_db_modify_db_settings_parallel_suffix):
    nombre = os.environ.get("TESISMCP_QA_PYTEST_DB", "")
    if nombre:
        if not re.fullmatch(r"test_tesismcp_qa_[0-9a-f]{32}", nombre):
            raise ValueError("Nombre de base de pytest QA inválido")
        settings.DATABASES["default"].setdefault("TEST", {})["NAME"] = nombre
