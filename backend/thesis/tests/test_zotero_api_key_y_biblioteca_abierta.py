from types import SimpleNamespace
from unittest.mock import patch
import pytest
from django.contrib.auth import get_user_model

from thesis.integraciones.arxiv import _parsear_atom_arxiv
from thesis.integraciones.doaj import _normalizar_doaj
from thesis.integraciones.europe_pmc import _normalizar_europe_pmc
from thesis.integraciones.open_library import _normalizar_doc_open_library
from thesis.integraciones.openaire import _normalizar_openaire
from thesis.models import DocumentoFuente, ZoteroConnection
from thesis.servicios.descubrimiento_unificado import buscar_fuentes_unificadas
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.fuentes_descubrimiento import select_discovery_candidato
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.zotero import conectar_zotero_api_key, obtener_zotero_conexion_estado


def test_zotero_api_key_connection_and_auto_user_id(db, settings):
    settings.DEBUG = True
    User = get_user_model()
    user = User.objects.create_user(email="zotero-key@example.org", password="pass-123", display_name="Tesista Zotero")

    assert obtener_zotero_conexion_estado(user)["connected"] is False

    fake_resp = SimpleNamespace(
        status_code=200,
        json=lambda: {"userID": 987654, "username": "tesista_z", "access": {"user": {"library": True}}},
    )
    with patch("thesis.servicios.zotero.requests.get", return_value=fake_resp):
        estado = conectar_zotero_api_key(user, api_key="secret_zotero_key_12345")

    assert estado["connected"] is True
    assert estado["zotero_user_id"] == "987654"
    conn = ZoteroConnection.objects.get(user=user)
    assert conn.zotero_user_id == "987654"
    assert "secret_zotero_key_12345" not in conn.api_key_ciphertext

    with pytest.raises(ErrorDominio) as exc:
        with patch("thesis.servicios.zotero.requests.get", return_value=fake_resp):
            conectar_zotero_api_key(user, api_key="secret_zotero_key_12345", zotero_user_id="111111")
    assert exc.value.code == "VALIDATION_ERROR"


def test_open_provider_normalizers():
    ol = _normalizar_doc_open_library({
        "key": "/works/OL123W",
        "title": "Metodología de la Investigación",
        "author_name": ["Hernández Sampieri"],
        "first_publish_year": 2014,
        "publisher": ["McGraw-Hill"],
        "isbn": ["9781456223960"],
        "ia": ["metodologia2014"],
        "ebook_access": "public",
    })
    assert ol is not None
    assert ol["provider"] == "OPEN_LIBRARY"
    assert ol["open_access_pdf_available"] is True
    assert "archive.org/download/metodologia2014" in ol["pdf_url"]

    arxiv_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2401.00001v1</id>
        <title>LLM Verification in Academic Writing</title>
        <summary>Grounded verification study.</summary>
        <published>2024-01-01T00:00:00Z</published>
        <author><name>Jane Doe</name></author>
      </entry>
    </feed>"""
    ax = _parsear_atom_arxiv(arxiv_xml)
    assert len(ax) == 1
    assert ax[0]["provider"] == "ARXIV"
    assert ax[0]["pdf_url"] == "https://arxiv.org/pdf/2401.00001v1.pdf"

    doaj = _normalizar_doaj({
        "id": "doaj-1",
        "bibjson": {
            "title": "Acceso Abierto en Latinoamérica",
            "year": "2023",
            "author": [{"name": "Ana Pérez"}],
            "identifier": [{"type": "doi", "id": "10.1234/doaj.1"}],
            "link": [{"url": "https://revistas.example.org/art.pdf", "content_type": "pdf"}],
            "journal": {"title": "Revista Andina"},
        },
    })
    assert doaj is not None
    assert doaj["provider"] == "DOAJ"
    assert doaj["doi"] == "10.1234/doaj.1"

    epmc = _normalizar_europe_pmc({
        "id": "PMC99999",
        "source": "PMC",
        "pmcid": "PMC99999",
        "isOpenAccess": "Y",
        "title": "Clinical NLP Review",
        "authorString": "Smith J, Doe A",
        "pubYear": "2025",
        "doi": "10.1000/epmc.1",
        "journalTitle": "Health Informatics",
    })
    assert epmc is not None
    assert epmc["provider"] == "EUROPE_PMC"
    assert epmc["open_access_pdf_available"] is True

    oaire = _normalizar_openaire({
        "header": {"dri:objIdentifier": "od_______123::abc"},
        "metadata": {
            "oaf:entity": {
                "oaf:result": {
                    "title": {"$": "Open Science Graph"},
                    "creator": [{"$": "Carlos Ruiz"}],
                    "dateofacceptance": {"$": "2022-05-10"},
                    "pid": {"@classid": "doi", "$": "10.5281/zenodo.1"},
                    "publisher": {"$": "Zenodo"},
                }
            }
        },
    })
    assert oaire is not None
    assert oaire["provider"] == "OPENAIRE"
    assert oaire["publication_year"] == 2022


def test_unified_discovery_deduplicates_filters_and_persists_new_providers(db):
    User = get_user_model()
    user = User.objects.create_user(email="uni-owner@example.org", password="pass-123", display_name="Tesista Uni")
    proyecto = crear_proyecto(user, "Proyecto Biblioteca Abierta")

    def fake_exec(provider, query, limit):
        if provider == "OPEN_LIBRARY":
            return [{
                "provider": "OPEN_LIBRARY",
                "provider_record_id": "works_OL123W",
                "title": "Metodología de la Investigación",
                "authors": ["Hernández Sampieri"],
                "publication_year": 2018,
                "doi": None,
                "abstract": "Libro base",
                "publication_venue": "McGraw-Hill",
                "record_url": "https://openlibrary.org/works/OL123W",
                "landing_page_url": "https://openlibrary.org/works/OL123W",
                "pdf_url": "https://archive.org/download/m/m.pdf",
                "open_access_pdf_available": True,
            }]
        if provider == "ARXIV":
            return [
                {
                    "provider": "ARXIV",
                    "provider_record_id": "2401.00001v1",
                    "title": "Metodología de la Investigación",
                    "authors": ["Otro Autor"],
                    "publication_year": 2018,
                    "doi": None,
                    "abstract": "Duplicado por título",
                    "publication_venue": "arXiv",
                    "record_url": "https://arxiv.org/abs/2401.00001v1",
                    "landing_page_url": "https://arxiv.org/abs/2401.00001v1",
                    "pdf_url": "https://arxiv.org/pdf/2401.00001v1.pdf",
                    "open_access_pdf_available": True,
                },
                {
                    "provider": "ARXIV",
                    "provider_record_id": "2010.00002v1",
                    "title": "Old Preprint",
                    "authors": ["Old Author"],
                    "publication_year": 2015,
                    "doi": None,
                    "abstract": "",
                    "publication_venue": "arXiv",
                    "record_url": "https://arxiv.org/abs/2010.00002v1",
                    "landing_page_url": "https://arxiv.org/abs/2010.00002v1",
                    "pdf_url": "",
                    "open_access_pdf_available": False,
                },
            ]
        raise ErrorDominio("REGISTRY_UNAVAILABLE", "Simulación caída parcial")

    with patch("thesis.servicios.descubrimiento_unificado._ejecutar_proveedor", side_effect=fake_exec):
        res = buscar_fuentes_unificadas(
            user,
            proyecto.id,
            query="metodología",
            providers=["OPEN_LIBRARY", "ARXIV", "DOAJ"],
            year_from=2017,
            only_open_pdf=True,
        )

    assert res["total"] == 1
    assert res["items"][0]["provider"] in {"OPEN_LIBRARY", "ARXIV"}
    statuses = {s["provider"]: s for s in res["provider_statuses"]}
    assert statuses["DOAJ"]["ok"] is False

    creado = select_discovery_candidato(user, proyecto.id, res["items"][0])
    assert creado["created"] is True
    assert DocumentoFuente.objects.filter(project=proyecto, record_provider=res["items"][0]["provider"]).count() == 1
