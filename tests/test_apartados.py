"""BL-QUIERO2: lo que una búsqueda aparta se ve con su motivo y se puede elegir a mano.

Especificación: docs/design/especificacion-BL-QUIERO2.md (§5, una prueba por criterio).
"""
from __future__ import annotations

import base64
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from zascarr.config import get_settings
from zascarr.core.identidad_descarga import ObjetivoDeDeseo
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import ComicTradition, LegalAcknowledgment, Series, Wishlist, WishlistStatus
from zascarr.services import orchestrator as o
from zascarr.services.causa_deseo import causa_de_motivo
from zascarr.services.orchestrator import (
    MOTIVO_ELIGE_TU,
    Orchestrator,
    crear_token_candidato,
    verificar_token_candidato,
)
from zascarr.services.prowlarr import SearchResult

CLAVE = "claveDeProwlarrDePrueba0123456789"
SECRETO = "secreto-de-pruebas"
MB = 1024 * 1024


@pytest.fixture(autouse=True)
def _ajustes(monkeypatch):
    ajustes = get_settings().model_copy(update={
        "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696", "prowlarr_api_key": CLAVE,
        "transmission_enabled": True, "amule_enabled": True, "forum_enabled": False,
        "blog_feed_enabled": False, "secret_key": SECRETO,
    })
    monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: ajustes)
    monkeypatch.setattr("zascarr.web.wishlist.get_settings", lambda: ajustes)
    return ajustes


def _r(titulo: str, *, n: int = 0, seeders: int = 5, size: int | None = None,
       url: str | None = None) -> SearchResult:
    # Tamaño distinto por `n`: Prowlarr funde los que se llaman igual y pesan lo mismo.
    return SearchResult(title=titulo, indexer="test", category="comics", seeders=seeders,
                        download_url=url or f"magnet:?xt=urn:btih:{n}", size_bytes=size or MB + n)


#: Uno por cada destino posible, para un deseo de «Batman» #12.
BUENO_CBZ = _r("Batman 012.cbz", n=1)
BUENO_CBR = _r("Batman 012 (digital).cbr", n=2, seeders=40)
SIN_FUENTES = _r("Batman 012", n=3, seeders=0)
ENORME = _r("Batman 012", n=4, size=600 * MB)
TOMO = _r("Batman Omnibus 1", n=5)
OTRO_NUMERO = _r("Batman 011", n=6)
SIN_NUMERO = _r("Batman.cbz", n=7)
OTRA_SERIE = _r("Superman Batman 12", n=8)
SIN_NOMBRE = _r("Manual de ginecologia 12", n=9)
MEZCLA = [BUENO_CBZ, BUENO_CBR, SIN_FUENTES, ENORME, TOMO, OTRO_NUMERO, SIN_NUMERO, OTRA_SERIE,
          SIN_NOMBRE]
#: El motivo nuevo (R4).
ESCONDIDO = "Hay resultados que encajan, pero nadie los comparte o pesan más de 500 MB"


class _Marca:
    rowcount = 1

    def scalar_one(self):
        return datetime.now(UTC)


class _Sesion:
    """Con `search_query` y `numero`, la búsqueda solo escribe la marca del intento."""

    def __init__(self):
        self.flush = AsyncMock()
        self.commit = AsyncMock()

    async def execute(self, _sentencia):
        return _Marca()


def _deseo(estado=WishlistStatus.WANTED) -> Wishlist:
    return Wishlist(id=uuid4(), search_query="Batman", numero=12, status=estado)


def _orquestador(resultados) -> Orchestrator:
    orq = Orchestrator(db=_Sesion())
    orq._prowlarr = AsyncMock()
    orq._prowlarr.search.return_value = list(resultados)
    orq._transmission = AsyncMock()
    orq._amule = AsyncMock()
    return orq


async def _grupos(resultados, objetivo: ObjetivoDeDeseo | None = None):
    from zascarr.services.apartados import agrupar

    orq, deseo = _orquestador(resultados), _deseo()
    if objetivo is not None:
        orq._objetivo_de = AsyncMock(return_value=objetivo)
    await orq.preview_candidates(deseo)
    return agrupar(orq.apartados[deseo.id])


# ── R1: lo que se envía no cambia ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_lo_que_pasa_y_su_orden_no_cambian():
    candidatos = await _orquestador(MEZCLA).preview_candidates(_deseo())

    assert candidatos == [BUENO_CBR, BUENO_CBZ]


@pytest.mark.asyncio
async def test_lo_apartado_nunca_se_envia_solo():
    orq = _orquestador([c for c in MEZCLA if c not in (BUENO_CBZ, BUENO_CBR)])

    enviado = await orq._process_item(_deseo())

    assert enviado is False
    orq._transmission.add_torrent.assert_not_called()
    orq._amule.add_ed2k_link.assert_not_called()


# ── R2: «Otros resultados» ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_cada_apartado_cae_en_su_grupo():
    grupos = await _grupos(MEZCLA)

    assert [(g.titulo, g.visibles) for g in grupos] == [
        ("Encaja, pero nadie lo comparte ahora", [SIN_FUENTES]),
        ("Encaja, pero pesa más de 500 MB", [ENORME]),
        ("Tomo o recopilatorio", [TOMO]),
        ("Otro número", [OTRO_NUMERO]),
        ("Sin número en el nombre", [SIN_NUMERO]),
        ("Otra serie", [OTRA_SERIE]),
        ("No lleva el nombre de la serie", [SIN_NOMBRE]),
    ]


@pytest.mark.asyncio
async def test_volumen_y_subtitulo_van_a_otra_edicion():
    volumen = _r("Batman Vol 2 012.cbz", n=10)
    subtitulo = _r("Batman - Hush 01.cbz", n=11)

    grupos = await _grupos(
        [volumen, subtitulo], ObjetivoDeDeseo(titulo="Batman", numero=12, volumen=1))

    assert [(g.titulo, g.visibles) for g in grupos] == [
        ("Otra edición o versión", [volumen, subtitulo]),
    ]


@pytest.mark.asyncio
async def test_tope_por_grupo_y_cbz_primero():
    otros = [_r(f"Batman {n:03d}", n=n) for n in (1, 2, 3, 4, 5, 6)]
    con_extension = [_r("Batman 007.cbr", n=7), _r("Batman 008.cbz", n=8)]

    (grupo,) = await _grupos(otros + con_extension)

    assert grupo.total == 8
    assert grupo.visibles == [*con_extension, *otros[:3]]
    assert grupo.resto == 3


@pytest.mark.asyncio
async def test_lo_de_un_cliente_apagado_no_se_ensena(_ajustes, monkeypatch):
    sin_amule = _ajustes.model_copy(update={"amule_enabled": False})
    monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: sin_amule)
    ed2k = _r("Batman 011", url="ed2k://|file|Batman_011.cbr|1|ABC|/", seeders=0)

    assert await _grupos([ed2k]) == []


# ── R4: el motivo dice la verdad ─────────────────────────────────────────────

@pytest.mark.parametrize(("resultados", "motivo"), [
    ([SIN_FUENTES], ESCONDIDO),
    ([ENORME, OTRO_NUMERO], ESCONDIDO),
    ([_r("Batman 011", seeders=0)], o.MOTIVO_NUMERO_DISTINTO),
    ([_r("Manual de ginecologia 12", seeders=0)], o.MOTIVO_OTRO_NOMBRE),
    ([], o.MOTIVO_SIN_RESULTADOS),
])
@pytest.mark.asyncio
async def test_el_motivo_no_dice_que_no_hay_nada_si_lo_hay(resultados, motivo):
    deseo = _deseo()

    await _orquestador(resultados).preview_candidates(deseo)

    assert deseo.last_error == motivo


def test_todos_los_motivos_de_identidad_tienen_grupo():
    from zascarr.core.identidad_descarga import MotivoIdentidad
    from zascarr.services.apartados import MotivoApartado, motivo_de_identidad

    assert {motivo_de_identidad(m) for m in MotivoIdentidad} <= set(MotivoApartado)


def test_el_motivo_nuevo_pide_elegir_y_dice_donde():
    causa = causa_de_motivo(ESCONDIDO)

    assert (causa.tipo, causa.etiqueta) == ("elegir", "Necesita que elijas")
    assert "«Otros resultados»" in causa.accion


# ── La pantalla (R2.1, R2.7, R3, R5) ─────────────────────────────────────────

class _Filas:
    def __init__(self, filas):
        self._filas = filas
        self.rowcount = len(filas)

    def scalars(self):
        return self

    def all(self):
        return self._filas

    def one(self):
        return self._filas[0]

    def scalar_one(self):
        return self._filas[0]

    def scalar_one_or_none(self):
        return self._filas[0] if self._filas else None


class _SesionWeb:
    def __init__(self, cola=(), objetos=()):
        self._cola = list(cola)
        self._objetos = {(type(x), x.id): x for x in objetos}
        self.flush = AsyncMock()

    async def get(self, modelo, ident):
        return self._objetos.get((modelo, ident))

    async def execute(self, _sentencia):
        return self._cola.pop(0)


def _aceptado() -> _Filas:
    return _Filas([LegalAcknowledgment(legal_version="x")])


@pytest.fixture
def web():
    def _abrir(sesion):
        async def _get_db():
            yield sesion
        app.dependency_overrides[get_db] = _get_db
        return TestClient(app)
    yield _abrir
    app.dependency_overrides.pop(get_db, None)


def _busqueda_fingida(monkeypatch, resultados):
    """«Buscar ahora» real sobre resultados fijos: solo se sustituye Prowlarr."""
    async def _prowlarr(self, _consulta, _ajustes):
        return list(resultados), None
    monkeypatch.setattr(Orchestrator, "_prowlarr_candidates", _prowlarr)
    monkeypatch.setattr(Orchestrator, "_marcar_busqueda", AsyncMock())


def _texto(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


@pytest.mark.parametrize(
    "resultados", [MEZCLA, [OTRO_NUMERO]], ids=["con_normales", "sin_normales"])
def test_otros_resultados_sale_cerrado(web, monkeypatch, resultados):
    deseo = _deseo()
    _busqueda_fingida(monkeypatch, resultados)

    r = web(_SesionWeb([_aceptado()], [deseo])).post(f"/ui/wishlist/{deseo.id}/buscar-ahora")

    assert r.status_code == 200
    bloque = re.search(r"<details class=\"candidatos-apartados\"([^>]*)>", r.text)
    assert bloque and "open" not in bloque.group(1)
    total = len([c for c in resultados if c not in (BUENO_CBZ, BUENO_CBR)])
    assert f"Otros resultados ({total})" in r.text
    assert "Otro número (1)" in _texto(r.text)
    if resultados == [OTRO_NUMERO]:
        assert o.MOTIVO_NUMERO_DISTINTO in r.text


def test_otros_resultados_tambien_en_la_busqueda_por_tandas(web, monkeypatch):
    deseo = _deseo()
    _busqueda_fingida(monkeypatch, MEZCLA)

    cliente = web(_SesionWeb([_aceptado()], [deseo]))
    r = cliente.post("/ui/wishlist/buscar-lote", data={"item_id": str(deseo.id)})

    assert r.status_code == 200
    assert "Otros resultados (7)" in r.text


def test_cada_fila_tiene_su_identificador(web, monkeypatch):
    deseo = _deseo()
    _busqueda_fingida(monkeypatch, MEZCLA)

    r = web(_SesionWeb([_aceptado()], [deseo])).post(f"/ui/wishlist/{deseo.id}/buscar-ahora")

    indices = re.findall(rf'id="candidato-{deseo.id}-(\d+)"', r.text)
    assert indices == [str(n) for n in range(len(MEZCLA))]


def test_la_confirmacion_dice_por_que_estaba_apartado(web, monkeypatch):
    deseo = _deseo()
    _busqueda_fingida(monkeypatch, [BUENO_CBZ, SIN_FUENTES, OTRO_NUMERO])

    r = web(_SesionWeb([_aceptado()], [deseo])).post(f"/ui/wishlist/{deseo.id}/buscar-ahora")

    texto = _texto(r.text)
    assert "ZascArr lo había apartado: encaja, pero nadie lo comparte ahora." in texto
    assert "ZascArr lo había apartado: otro número." in texto
    assert texto.count("ZascArr lo había apartado") == 2
    aviso = "Puede que no llegue a descargarse; si se queda parado, usa «Volver a buscar»."
    assert texto.count(aviso) == 1


def test_enviar_un_apartado_exige_el_aviso_legal(web, monkeypatch):
    deseo = _deseo()
    token = crear_token_candidato(deseo.id, SIN_FUENTES, SECRETO)
    enviado = AsyncMock(return_value=True)
    monkeypatch.setattr(Orchestrator, "send_manual_candidate", enviado)
    monkeypatch.setattr("zascarr.web.wishlist._get_row", AsyncMock(return_value={
        "item": deseo, "estado": "Descargando…", "aspecto": "info", "causa": None, "motivo": None}))
    ruta = f"/ui/wishlist/{deseo.id}/enviar-candidato"

    sin_aceptar = web(_SesionWeb([_Filas([])], [deseo])).post(ruta, data={"token": token})
    aceptado = web(_SesionWeb([_aceptado()], [deseo])).post(ruta, data={"token": token})

    assert sin_aceptar.status_code == 403
    assert aceptado.status_code == 200
    enviado.assert_awaited_once()
    assert enviado.await_args.args[1] == SIN_FUENTES


def test_volver_a_buscar_desde_descargando(web):
    serie = Series(id=uuid4(), title="Batman", tradition=ComicTradition.AMERICAN)
    deseo = Wishlist(id=uuid4(), series_id=serie.id, status=WishlistStatus.DOWNLOADING)
    deseo.series, deseo.issue = serie, None

    lista = web(_SesionWeb([_Filas([deseo]), _aceptado()])).get("/ui/wishlist")

    assert "Volver a buscar" in lista.text
    assert f'hx-post="/ui/wishlist/{deseo.id}/reintentar"' in lista.text
    assert "La descarga actual no se cancela: si llega, se importará." in lista.text

    cliente = web(_SesionWeb([_aceptado(), _Filas([deseo])], [deseo]))
    r = cliente.post(f"/ui/wishlist/{deseo.id}/reintentar")

    assert r.status_code == 200
    assert deseo.status == WishlistStatus.WANTED
    assert "Por buscar" in r.text and "Volver a buscar" not in r.text


def test_el_boton_queda_debajo_del_nombre_de_cada_resultado():
    """Sin saltar de línea, la confirmación estrechaba el nombre y en el móvil salía encima."""
    css = (Path(__file__).parents[1] / "src/zascarr/static/web.css").read_text(encoding="utf-8")

    assert re.search(r"^\.candidato-fila \{[^}]*flex-wrap: wrap;", css, re.M)
    assert re.search(r"^\.candidato-confirmar \{[^}]*order: 3;", css, re.M)


# ── R6: la clave de Prowlarr no sale del servidor ────────────────────────────

def _cuerpo(token: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(token.split(".", 1)[0]))


def test_el_boton_no_lleva_la_clave_de_prowlarr():
    url = f"http://prowlarr:9696/3/download?apikey={CLAVE}&link=abc&file=Batman"
    candidato = _r("Batman 012", url=url)

    token = crear_token_candidato("item", candidato, SECRETO)

    assert CLAVE not in json.dumps(_cuerpo(token))
    assert verificar_token_candidato(token, "item", SECRETO).download_url == url


def test_un_enlace_ajeno_con_la_marca_no_recibe_la_clave():
    """Un indexador no puede poner la marca en su enlace para que el servidor le mande la clave."""
    token = crear_token_candidato("item", _r("Batman 012", url="http://ajeno.example/x?k=__clave_de_prowlarr__"),
                                  SECRETO)

    assert CLAVE not in verificar_token_candidato(token, "item", SECRETO).download_url


# ── BL-IDIOMA1: el idioma del deseo filtra los releases ───────────────────────

def _motivo(titulo, idioma):
    from zascarr.services.orchestrator import Orchestrator

    objetivo = ObjetivoDeDeseo(titulo="Batman", numero=12, language=idioma)
    return Orchestrator._motivo_de_apartado(_r(titulo), "Batman", objetivo)


def test_el_release_en_el_idioma_pedido_es_seguro():
    assert _motivo("Batman 012 [ESP].cbz", "es") is None


def test_el_release_de_otro_idioma_se_aparta_y_no_se_envia_solo():
    from zascarr.services.apartados import MotivoApartado

    assert _motivo("Batman 012 [ENG].cbz", "es") is MotivoApartado.OTRO_IDIOMA
    assert _motivo("Batman 012.cbz", "es") is MotivoApartado.IDIOMA_SIN_DECLARAR


def test_sin_idioma_en_el_deseo_no_se_filtra_por_idioma():
    from zascarr.services.apartados import MotivoApartado

    assert _motivo("Batman 012 [ENG].cbz", None) is None
    assert _motivo("Batman 012.cbz", None) is None
    assert MotivoApartado.IDIOMA_SIN_DECLARAR.titulo == "Idioma sin declarar"


@pytest.mark.asyncio
async def test_el_ciclo_no_envia_un_release_de_otro_idioma():
    objetivo = ObjetivoDeDeseo(titulo="Batman", numero=12, language="es")
    orq = _orquestador([_r("Batman 012 [ESP].cbz", n=1), _r("Batman 012 [ENG].cbz", n=2)])
    orq._objetivo_de = AsyncMock(return_value=objetivo)
    deseo = _deseo()
    deseo.language = "es"

    assert await orq._process_item(deseo) is True

    orq._transmission.add_torrent.assert_awaited_once()
    assert orq._transmission.add_torrent.await_args.args[0] == "magnet:?xt=urn:btih:1"
    orq._amule.add_ed2k_link.assert_not_called()


@pytest.mark.asyncio
async def test_un_release_de_otro_idioma_deja_el_deseo_a_eleccion():
    orq = _orquestador([_r("Batman 012 [ENG].cbz")])
    orq._objetivo_de = AsyncMock(return_value=ObjetivoDeDeseo(
        titulo="Batman", numero=12, language="es"))
    deseo = _deseo()
    deseo.language = "es"

    assert await orq._process_item(deseo) is False
    assert deseo.last_error == MOTIVO_ELIGE_TU
    orq._transmission.add_torrent.assert_not_awaited()
