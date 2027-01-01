"""El idioma desconocido se conserva y no se confunde con otro idioma."""

import pytest
from sqlalchemy import column, create_engine, literal, select


@pytest.mark.parametrize(("valor", "esperado"), [
    ("es", True), (" ES ", True), (None, True), (" ", True),
    ("en", False), ("xyz", False),
])
def test_idioma_local_coincide_o_no_consta(valor, esperado):
    from zascarr.services.idiomas import condicion_idioma

    with create_engine("sqlite://").connect() as conexion:
        assert conexion.scalar(select(condicion_idioma(literal(valor), "es"))) == esperado


@pytest.mark.parametrize(("valor", "esperado"), [
    ("es", True), (" ES ", True), (None, True), ("", True), ("en", False),
])
def test_idioma_descubrir_coincide_o_no_consta(valor, esperado):
    from zascarr.services.idiomas import coincide_idioma

    assert coincide_idioma(valor, "es") is esperado


def test_idioma_se_aplica_al_buscar_series():
    from zascarr.services.idiomas import condicion_idioma

    sentencia = str(select(column("idioma")).where(condicion_idioma(column("idioma"), "es")))
    assert "lower" in sentencia and "IS NULL" in sentencia


@pytest.mark.asyncio
async def test_gcd_no_descarta_por_pais_al_elegir_idioma(monkeypatch):
    from zascarr.services.discovery import DiscoveryService
    from zascarr.services.gcd import GCDResult

    class Cliente:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def search_series(self, query, limit, **kwargs):
            return [GCDResult(1, "Sin idioma", country="fr"),
                    GCDResult(2, "Francés", language="fr", country="fr")]

    monkeypatch.setattr("zascarr.services.discovery.GCDClient", Cliente)
    servicio = DiscoveryService(None)
    assert await servicio._search_gcd("serie", 10) == []
    resultados = await servicio._search_gcd("serie", 10, idioma="es")
    assert [resultado.idioma for resultado in resultados] == [None, "fr"]


def test_busqueda_guardada_conserva_idioma():
    from zascarr.web.library import _filtros_de_consulta, consulta_guardable

    for codigo in ("es", "ca"):
        consulta = f"idioma={codigo}"
        assert consulta_guardable(consulta) == consulta
        assert _filtros_de_consulta(consulta).language == codigo
