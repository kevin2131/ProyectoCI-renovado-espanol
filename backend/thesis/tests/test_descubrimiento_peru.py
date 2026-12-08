from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model

from thesis.integraciones.alicia import buscar_tesis_alicia
from thesis.servicios.descubrimiento_peru import _clasificar_localidad, busqueda_peru_antecedents
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.geografia import resolver_ambito_geografico
from thesis.servicios.proyectos import crear_proyecto


def test_geography_resolution_dynamic():
    # Caso 1: Región directa
    scope_piura = resolver_ambito_geografico("Piura, Perú")
    assert scope_piura.region == "Piura"
    assert "UDEP" in scope_piura.local_institutions
    assert "sullana" in scope_piura.match_keywords

    # Caso 2: Provincia/Distrito perteneciente a la región
    scope_sullana = resolver_ambito_geografico("Provincia de Sullana")
    assert scope_sullana.region == "Piura"

    # Caso 3: Otra región peruana
    scope_aqp = resolver_ambito_geografico("Arequipa")
    assert scope_aqp.region == "Arequipa"
    assert "UNSA" in scope_aqp.local_institutions

# Caso 4: lugar no indexado previamente (búsqueda alternativa dinámica sin fallos).
    scope_custom = resolver_ambito_geografico("Chachapoyas")
    assert scope_custom.region == "Chachapoyas"
    assert "chachapoyas" in scope_custom.match_keywords

    # Caso 5: Lugar vacío
    scope_empty = resolver_ambito_geografico(None)
    assert scope_empty.region == "Perú"
    assert scope_empty.match_keywords == []


def test_locality_requires_complete_geographic_terms():
    lima = resolver_ambito_geografico("Lima")
    piura_record = {"title": "Gestión académica en Piura", "institution": "Universidad Nacional de Piura"}
    assert _clasificar_localidad(piura_record, lima)[0] is False
    assert _clasificar_localidad({"title": "Estudio realizado en Perú", "institution": "Universidad de Piura"},
                             resolver_ambito_geografico(None))[0] is False


def test_alicia_normalization_is_metadata_only():
    mock_payload = {
        "status": "OK",
        "resultCount": 1,
        "records": [{
            "id": "alicia-101",
            "title": "Sistema web para la gestión de proyectos de tesis en Piura",
            "authors": {"primary": {"García, Juan": {"role": ["author"]}}, "secondary": []},
            "publicationDates": ["2024"],
            "thesisDegreeGrantor": ["Universidad Nacional de Piura"],
            "urls": [{"url": "https://hdl.handle.net/11042/1234", "desc": "Repositorio"}],
            "dcDescriptionAbstract": ["Resumen de la tesis en la ciudad de Piura."],
        }],
    }
    response_mock = MagicMock()
    response_mock.__enter__.return_value = response_mock
    with patch("thesis.integraciones.alicia.urlopen", return_value=response_mock), \
         patch("thesis.integraciones.alicia.json.load", return_value=mock_payload):
        resultados = buscar_tesis_alicia("sistema web tesis")

    assert len(resultados) == 1
    doc = resultados[0]
    assert doc["title"] == "Sistema web para la gestión de proyectos de tesis en Piura"
    assert doc["authors"] == ["García, Juan"]
    assert doc["publication_year"] == 2024
    assert doc["handle_url"] == "https://hdl.handle.net/11042/1234"
    assert doc["verification_level"] == "METADATA_ONLY"
    assert doc["full_text_inspected"] is False


def test_alicia_does_not_invent_institution_or_merge_advisors_with_authors():
    from thesis.integraciones.alicia import _normalizar_registro_alicia

    resultado = _normalizar_registro_alicia({
        "id": "registro-1",
        "title": "Tesis de ejemplo",
        "authors": {"primary": {"Autora Real": {}}, "secondary": {"Asesor": {}}},
        "dcDateIssued": ["2024-05-10"],
    })
    assert resultado["authors"] == ["Autora Real"]
    assert resultado["publication_year"] == 2024
    assert resultado["institution"] is None


@pytest.mark.django_db
def test_search_peru_antecedents_classification_and_filters():
    users = get_user_model().objects
    owner = users.create_user(email="tesista-peru@example.org", password="pass")
    other = users.create_user(email="intruso@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Tesis Piura")

    # Configurar el lugar del perfil como Piura
    perfil = proyecto.profile
    perfil.place = "Piura, Perú"
    perfil.save(update_fields=["place"])

    fake_alicia_records = [
        {
            "source_origin": "ALICIA_CONCYTEC",
            "record_id": "1",
            "title": "Repositorio de lecciones de ingeniería",
            "authors": ["Cáceres, D."],
            "publication_year": 2025,
            "institution": "Universidad de Piura",
            "handle_url": "https://hdl.handle.net/11042/7457",
            "abstract": "Estudio desarrollado en el Campus Piura.",
            "verification_level": "METADATA_ONLY",
            "full_text_inspected": False,
        },
        {
            "source_origin": "ALICIA_CONCYTEC",
            "record_id": "2",
            "title": "Control de inventario en planta pesquera de Paita",
            "authors": ["López, M."],
            "publication_year": 2024,
            "institution": "Universidad Tecnológica del Perú",
            "handle_url": "https://repositorio.utp.edu.pe/handle/20.500.12867/999",
            "abstract": "Aplicado a una empresa de la provincia de Paita.",
            "verification_level": "METADATA_ONLY",
            "full_text_inspected": False,
        },
        {
            "source_origin": "ALICIA_CONCYTEC",
            "record_id": "3",
            "title": "Arquitectura de microservicios bancarios en Lima",
            "authors": ["Rojas, E."],
            "publication_year": 2023,
            "institution": "Pontificia Universidad Católica del Perú",
            "handle_url": "https://tesis.pucp.edu.pe/repositorio/handle/20.500.12404/555",
            "abstract": "Caso de estudio en San Isidro, Lima.",
            "verification_level": "METADATA_ONLY",
            "full_text_inspected": False,
        },
    ]

    with patch("thesis.servicios.descubrimiento_peru.buscar_tesis_alicia", return_value=fake_alicia_records), \
         patch("thesis.servicios.descubrimiento_peru.buscar_articulos_con_afiliacion_peru", return_value=[]):

        # 1. Búsqueda con scope_filter="todos": debe incluir ambos y priorizar locales
        data_all = busqueda_peru_antecedents(owner, proyecto.id, "ingeniería de sistemas", scope_filter="todos")
        res_all = data_all["resultados"]
        assert len(res_all) == 3
        assert res_all[0]["es_local"] is True
        assert "LOCAL_POR_INSTITUCION" in res_all[0]["justificacion_local"]
        assert res_all[1]["es_local"] is True
        assert "LOCAL_POR_OBJETO_ESTUDIO" in res_all[1]["justificacion_local"]
        assert res_all[2]["es_local"] is False
        assert "NACIONAL" in res_all[2]["justificacion_local"]

        # 2. Búsqueda con scope_filter="locales": solo los 2 de Piura
        data_loc = busqueda_peru_antecedents(owner, proyecto.id, "ingeniería de sistemas", scope_filter="locales")
        res_loc = data_loc["resultados"]
        assert len(res_loc) == 2
        assert all(item["es_local"] is True for item in res_loc)

        # 3. Búsqueda con scope_filter="nacionales": solo el de Lima (no local)
        data_nac = busqueda_peru_antecedents(owner, proyecto.id, "ingeniería de sistemas", scope_filter="nacionales")
        res_nac = data_nac["resultados"]
        assert len(res_nac) == 1
        assert res_nac[0]["es_local"] is False

    # 4. Control de acceso: intruso rechazado con NOT_FOUND
    with pytest.raises(ErrorDominio) as denied:
        busqueda_peru_antecedents(other, proyecto.id, "ingeniería de sistemas")
    assert denied.value.code == "NOT_FOUND"


@pytest.mark.django_db
def test_search_reports_provider_outages():
    owner = get_user_model().objects.create_user(email="busqueda@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Búsqueda Piura")
    proyecto.profile.place = "Piura"
    proyecto.profile.save(update_fields=["place"])
    unavailable = ErrorDominio("SEARCH_UNAVAILABLE", "Proveedor caído")
    with patch("thesis.servicios.descubrimiento_peru.buscar_tesis_alicia", side_effect=unavailable), \
         patch("thesis.servicios.descubrimiento_peru.buscar_articulos_con_afiliacion_peru", side_effect=unavailable):
        with pytest.raises(ErrorDominio) as exc:
            busqueda_peru_antecedents(owner, proyecto.id, "tesis")
    assert exc.value.code == "SEARCH_UNAVAILABLE"


def test_openalex_articles_do_not_claim_peer_review():
    from thesis.integraciones.articulos_peruanos import buscar_articulos_con_afiliacion_peru

    carga_util = {"results": [
        {"id": "W1", "title": "Artículo", "type": "article", "authorships": []},
        {"id": "W2", "title": "Libro", "type": "book", "authorships": []},
    ]}
    response_mock = MagicMock()
    response_mock.__enter__.return_value = response_mock
    with patch("thesis.integraciones.articulos_peruanos.urlopen", return_value=response_mock), \
         patch("thesis.integraciones.articulos_peruanos.json.load", return_value=carga_util):
        resultado = buscar_articulos_con_afiliacion_peru("tesis")
    assert len(resultado) == 1
    assert resultado[0]["source_origin"] == "ARTICULO_CON_FILIACION_PERUANA"
    assert resultado[0]["peer_review_verified"] is False
