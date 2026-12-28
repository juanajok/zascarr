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
