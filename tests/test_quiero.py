# ruff: noqa: E501
"""«Lo quiero» (BL-QUIERO1): pantallas y contrato que no necesitan base de datos.

Contrato: `docs/design/especificacion-BL-QUIERO1.md`. Lo que necesita Postgres está en `test_quiero_pg.py`. Ninguna
prueba sale a la red.
"""
from __future__ import annotations

import re
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import ComicTradition, MetadataSource
from zascarr.services.discovery import (
    Busqueda,
    DiscoveryResult,
    DiscoveryService,
    ProcedenciaTradicion,
)
from zascarr.services.tokens_revision import (
    CLAVE_SIN_GRUPO,
    AltaFirmada,
    CandidataFirmada,
    crear_token,
    crear_token_alta,
    crear_token_candidata,
    verificar_token_alta,
    verificar_token_candidata,
)

SECRETO = "clave-de-prueba-para-firmar"


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(get_settings(), "secret_key", SECRETO)

    async def _get_db():
        sesion = MagicMock()
        resultado = MagicMock()
        resultado.scalar_one_or_none = MagicMock(return_value=None)          # sin aviso legal aceptado
        sesion.execute = AsyncMock(return_value=resultado)
        yield sesion

    app.dependency_overrides[get_db] = _get_db
    yield TestClient(app, base_url="http://localhost", headers={"Origin": "http://localhost"})
    app.dependency_overrides.pop(get_db, None)


def resultado(procedencia: ProcedenciaTradicion, tradicion=ComicTradition.MANGA) -> DiscoveryResult:
    return DiscoveryResult(source=MetadataSource.ANILIST, external_id="30", title="Berserk", start_year=1989,
                           description=None, cover_url=None, site_url=None, tradition_guess=tradicion,
                           tradition_provenance=procedencia)


def buscar(web, monkeypatch, *resultados, q="berserk"):
    monkeypatch.setattr(DiscoveryService, "search_detallada",
                        AsyncMock(return_value=Busqueda(list(resultados), [], {"anilist": "ok"})))
    r = web.get("/ui/descubrir/buscar", params={"q": q})
    assert r.status_code == 200, r.text
    return r


class TestElBoton:
    def test_cada_resultado_ofrece_lo_quiero_y_solo_anadir(self, web, monkeypatch):
        html = buscar(web, monkeypatch, resultado(ProcedenciaTradicion.EXPLICITA),
                      resultado(ProcedenciaTradicion.POR_DEFECTO)).text
        assert len(re.findall(r'<button type="submit" name="intencion" value="quiero">Lo quiero</button>', html)) == 2
        assert len(re.findall(r'<button type="submit">Solo añadir a la biblioteca</button>', html)) == 2
        assert ">Revisar<" not in html and 'class="primary"' not in html

    def test_tradicion_explicita_sale_preseleccionada(self, web, monkeypatch):
        html = buscar(web, monkeypatch, resultado(ProcedenciaTradicion.EXPLICITA)).text
        assert '<option value="manga" selected>' in html
        assert '<option value="" selected disabled>' not in html

    def test_tradicion_por_defecto_hay_que_elegirla(self, web, monkeypatch):
        html = buscar(web, monkeypatch, resultado(ProcedenciaTradicion.POR_DEFECTO)).text
        assert '<option value="" selected disabled>' in html and '<option value="manga">' in html
        assert 'name="tradition" required' in html


class TestVolverADescubrir:
    def test_descubrir_guarda_la_busqueda_en_la_direccion(self, web, monkeypatch):
        r = buscar(web, monkeypatch, q="saga de papel")
        assert r.headers["HX-Replace-Url"] == "/ui/descubrir?q=saga+de+papel"
        assert buscar(web, monkeypatch, q="  ").headers["HX-Replace-Url"] == "/ui/descubrir"


class TestContrato:
    def test_las_rutas_que_buscan_exigen_el_aviso_legal(self, web):
        serie = str(uuid4())
        for ruta, datos in (
            ("/ui/descubrir/lo-quiero", {"token": "x", "alcance": "todos"}),
            ("/ui/wishlist/pedir", {"series_id": serie, "alcance": "todos"}),
            ("/ui/wishlist/numeros-encontrados", {"series_id": serie}),
            ("/ui/wishlist/pedir-numeros", {"series_id": serie, "numeros": "1", "buscar": "true"}),
        ):
            r = web.post(ruta, data=datos, headers={"HX-Request": "true"})
            assert r.status_code == 403, f"{ruta}: {r.status_code}"
            assert r.headers["HX-Redirect"].startswith("/ui/legal"), ruta


class TestPermisoConTotal:
    def test_el_total_viaja_firmado_en_la_candidata_y_en_el_alta(self):
        c = CandidataFirmada("comic_vine", "1", "Saga", 2012, "american", None, None, total=54)
        token = crear_token_candidata(CLAVE_SIN_GRUPO, c, SECRETO)
        assert verificar_token_candidata(token, CLAVE_SIN_GRUPO, SECRETO).total == 54
        alta = AltaFirmada(CLAVE_SIN_GRUPO, "crear", "descubrir", "comic_vine", "1", "Saga", 2012, "american", None,
                           None, None, (), str(uuid4()), total=54)
        assert verificar_token_alta(crear_token_alta(alta, SECRETO), SECRETO).total == 54

    def test_un_permiso_sin_total_sigue_valiendo(self):
        """Los permisos emitidos antes de esta historia no llevan el campo: valen y dicen «sin total»."""
        candidata = crear_token("candidata", CLAVE_SIN_GRUPO, {
            "fuente": "comic_vine", "id": "1", "titulo": "Saga", "anio": 2012, "descripcion": None, "cover_url": None,
        }, SECRETO)
        assert verificar_token_candidata(candidata, CLAVE_SIN_GRUPO, SECRETO).total is None
        alta = crear_token("alta", CLAVE_SIN_GRUPO, {
            "modo": "crear", "origen": "descubrir", "fuente": "comic_vine", "id": "1", "titulo": "Saga", "anio": 2012,
            "tradicion": "american", "descripcion": None, "cover_url": None, "serie_id": None, "vistas": [],
            "operacion": str(uuid4()), "criterio": None,
        }, SECRETO)
        assert verificar_token_alta(alta, SECRETO).total is None
