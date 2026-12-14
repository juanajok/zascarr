# ruff: noqa: E501
"""BL-IA08a, MA: el ejecutor compara fichas actuales y enriquecidas sobre la captura, sin red ni proveedor real."""
from __future__ import annotations

from decimal import Decimal

import pytest

from tests.test_eb_ia07 import _fotos, _nada
from tests.test_g0b_subordenes import _cargar
from tests.test_investigar_pendiente import _contexto, _Proveedor
from zascarr.models import MetadataSource
from zascarr.services.discovery import DiscoveryResult


@pytest.fixture(scope="module")
def ma():
    _cargar("medir_ambiguedad_cola")
    _cargar("g0b")
    _cargar("eb_ia07")
    return _cargar("ma_ia08")


def _r(ident, titulo="Spirou", **kw):
    return DiscoveryResult(source=MetadataSource("comic_vine"), external_id=str(ident), title=titulo,
                           start_year=1990, description=None, cover_url=None, site_url=None, **kw)


def test_las_ramas_alternan_el_orden_por_caso(ma):
    assert ma.orden_ramas(0) == ("antiguas", "enriquecidas") and ma.orden_ramas(1) == ("enriquecidas", "antiguas")


@pytest.mark.asyncio
async def test_la_rama_antigua_no_ve_los_campos_nuevos_y_la_enriquecida_si(ma):
    tabla = {("comic_vine", "q"): [_r(1, numeros_declarados=12, anio_fin=1999, editorial="Dupuis")]}
    sin = []
    _, antiguas = await ma.buscador("antiguas", tabla, sin)("comic_vine", "q")
    _, nuevas = await ma.buscador("enriquecidas", tabla, sin)("comic_vine", "q")
    assert (antiguas[0].numeros_declarados, antiguas[0].anio_fin, antiguas[0].editorial) == (None, None, "Dupuis")
    assert (nuevas[0].numeros_declarados, nuevas[0].anio_fin, nuevas[0].editorial) == (12, 1999, "Dupuis")
    assert sin == []


@pytest.mark.asyncio
async def test_una_consulta_fuera_de_la_captura_no_sale_y_queda_registrada(ma):
    registro = []
    estado, fichas = await ma.buscador("antiguas", {}, registro)("gcd", "otra cosa")
    assert estado == "consultada_sin_coincidencia" and fichas == [] and registro == [["gcd", "otra cosa"]]
    await ma.buscador("antiguas", {}, registro)("gcd", "otra cosa")
    assert registro == [["gcd", "otra cosa"]]                     # sin duplicados


@pytest.mark.asyncio
async def test_correr_ma_ejecuta_las_dos_ramas_con_las_mismas_respuestas_y_cuenta_no_capturadas(ma):
    tabla = {("comic_vine", "Spirou"): [_r(1, numeros_declarados=12), _r(2, numeros_declarados=7)]}
    proveedor = _Proveedor()

    def crear():
        return _contexto(fuentes=("comic_vine",), llamar=proveedor)

    r = await ma.correr_ma(_fotos("Spirou"), tabla, tope_eur=Decimal("100"), crear_contexto=crear, recargar_ajustes=_nada)
    assert not r["incompleto"] and r["ramas"] == ["antiguas", "enriquecidas"]
    por = r["ejecuciones"]["c1"]
    assert set(por) == {"antiguas", "enriquecidas"}
    assert set(por["antiguas"]["fichas_vistas"]) == set(por["enriquecidas"]["fichas_vistas"])
    assert por["antiguas"]["huella_primera"] != por["enriquecidas"]["huella_primera"] or por["antiguas"]["llamadas"] == 0


@pytest.mark.asyncio
async def test_el_tope_corta_la_ejecucion_antes_de_gastar(ma):
    tabla = {("comic_vine", "Spirou"): [_r(1), _r(2)]}
    proveedor = _Proveedor()

    def crear():
        return _contexto(fuentes=("comic_vine",), llamar=proveedor)

    r = await ma.correr_ma(_fotos("Spirou", "Spirou"), tabla, tope_eur=Decimal("0.0001"), crear_contexto=crear,
                           recargar_ajustes=_nada)
    assert r["incompleto"] and r["parada"] == "tope_ejecucion" and proveedor.cuerpos == []


def test_comparabilidad_exige_ver_la_esperada_en_las_dos_ramas_y_las_mismas_consultas(ma):
    def x(vistas, consultas=(), llamadas=1, **kw):
        return {"estado": "ok", "motivo": None, "llamadas": llamadas, "fichas_vistas": {v: {} for v in vistas},
                "consultas_modelo": list(consultas), **kw}
    ok = {"antiguas": x(["a:1"]), "enriquecidas": x(["a:1"])}
    assert ma.comparabilidad(ok, {"a:1"}) == "misma_investigacion"
    assert ma.comparabilidad({"antiguas": x(["a:1"]), "enriquecidas": x(["a:2"])}, {"a:1"}) == "no_comparable"
    assert ma.comparabilidad({"antiguas": x(["a:1"], ["q1"]), "enriquecidas": x(["a:1"], ["q2"])}, {"a:1"}) == "investigaciones_distintas"
    assert ma.comparabilidad({"antiguas": x([], llamadas=0), "enriquecidas": x([], llamadas=0)}, set()) == "sin_modelo"
    assert ma.comparabilidad({"antiguas": x(["a:1"], estado="parcial"), "enriquecidas": x(["a:1"])}, {"a:1"}) == "no_comparable"
