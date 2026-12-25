# ruff: noqa: E501
"""BL-ASIG1 §3: la página «Recuperar números» y el aviso de la ficha (sin base de datos)."""
from __future__ import annotations

import re
from types import SimpleNamespace
from uuid import uuid4

import pytest

from tests.test_pendientes import FakeExecResult, FakeSession, use_fake_session

SERIE = uuid4()
URL = f"/ui/series/{SERIE}/recuperar-numeros"


def _texto(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace(" .", ".").replace(" ,", ",").replace(" :", ":")


def _previa(n=25, *, originales=None, sin_numero=1, fuera=(), por_retirar=0, normal=True):
    archivos = [SimpleNamespace(numero=str(600 + i), original=f"/media/library/Comics/Superman/2008/{i:02d} - Superman #{600 + i}.cbz",
                                nombre=f"SUPERMAN #{600 + i}.cbz") for i in range(n)]
    return SimpleNamespace(titulo="SUPERMAN", elegibles=archivos, fuera=list(fuera), pasa_a_serie_normal=normal,
                           sin_numero=sin_numero, originales=n if originales is None else originales,
                           bytes=317_499_224, por_retirar=por_retirar, token="firmado" if n else None)


@pytest.fixture
def web(monkeypatch):
    """Cliente con el servicio sustituido: solo se prueba lo que dice y lo que envía la pantalla."""
    from zascarr.web import recuperar_numeros as modulo
    estado = SimpleNamespace(previa=_previa(), resultado=None, retirados=[], confirmados=[])

    class Servicio:
        def __init__(self, *_a, **_k): ...

        async def previsualizar(self, _serie):
            return estado.previa

        async def confirmar(self, serie, token):
            estado.confirmados.append((serie, token))
            if isinstance(estado.resultado, Exception):
                raise estado.resultado
            return estado.resultado

    monkeypatch.setattr(modulo, "RecuperacionDeNumeros", Servicio)
    monkeypatch.setattr(modulo, "lanzar_retirada", lambda s, ops: estado.retirados.append((s, list(ops))))
    monkeypatch.setattr(modulo, "get_settings", lambda: SimpleNamespace(secret_key="x" * 32))
    serie = SimpleNamespace(id=SERIE, title="SUPERMAN")
    with use_fake_session(FakeSession(exec_queue=[FakeExecResult([serie]) for _ in range(4)])) as client:
        estado.client = client
        yield estado


def test_la_vista_previa_dice_numeros_originales_y_lo_que_no_se_toca(web):
    r = web.client.get(URL)
    t = _texto(r.text)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert "25 números vuelven a su sitio." in t
    assert "«SUPERMAN» deja de ser tomo único y pasa a serie normal." in t
    assert "Se borran 25 archivos originales (303 MB), cada uno solo si su copia en la biblioteca es idéntica." in t
    assert "1 publicación sin número se queda como está." in t
    assert "Ver los 25 archivos" in t and "00 - Superman #600.cbz" in t and "SUPERMAN #600.cbz" in t
    assert "Si alguno no es de esta serie, recupéralo igual y usa después «Desvincular» en la ficha." in t
    assert "Recuperar 25 números y borrar los originales" in t and "Volver a la serie" in t
    assert 'name="token" value="firmado"' in r.text
    assert web.confirmados == [] and web.retirados == []


def test_la_carpeta_del_original_se_parte_en_pantallas_estrechas(web):
    """A 375 px una ruta larga ensanchaba la página entera: va con la clase que permite partirla."""
    html = web.client.get(URL).text
    assert '<span class="nombre-archivo muted">/media/library/Comics/Superman/2008</span>' in html


def test_con_un_solo_archivo_los_textos_van_en_singular(web):
    web.previa = _previa(1, sin_numero=0, normal=False)
    t = _texto(web.client.get(URL).text)
    assert "1 número vuelve a su sitio." in t
    assert "Se borra 1 archivo original (303 MB), solo si su copia en la biblioteca es idéntica." in t
    assert "Recuperar 1 número y borrar el original" in t
    assert "sin número se queda" not in t and "deja de ser tomo único" not in t


def test_sin_originales_no_habla_de_borrar(web):
    web.previa = _previa(2, originales=0)
    t = _texto(web.client.get(URL).text)
    assert "Recuperar 2 números" in t and "borra" not in t.lower()


def test_lo_que_no_se_puede_recuperar_dice_por_que(web):
    web.previa = _previa(2, fuera=[SimpleNamespace(numero="670", original="/l/a #670.cbz", nombre="b.cbz")])
    t = _texto(web.client.get(URL).text)
    assert "a #670.cbz: ya hay otro nº 670 en esta serie." in t


def test_confirmar_lanza_la_retirada_solo_de_lo_confirmado(web):
    ops = [uuid4(), uuid4()]
    web.resultado = SimpleNamespace(resultado="recuperado", recuperados=25, operaciones=ops)
    r = web.client.post(URL, data={"token": "firmado"})
    t = _texto(r.text)
    assert "25 números recuperados." in t
    assert "ZascArr comprueba cada copia antes de borrar su original." in t
    assert web.confirmados == [(SERIE, "firmado")] and web.retirados == [(SERIE, ops)]


def test_token_falso_o_caducado_no_escribe(web):
    from zascarr.services.recuperar_numeros import TokenNoValidoError
    web.resultado = TokenNoValidoError()
    r = web.client.post(URL, data={"token": "falso"})
    assert "Esta página ha caducado o no es válida. No se ha cambiado nada" in _texto(r.text)
    assert web.retirados == []


@pytest.mark.parametrize(("resultado", "texto"), [
    ("cambio", "Algo ha cambiado desde que abriste esta página. No se ha cambiado nada"),
    ("nada", "No hay nada que recuperar en esta serie."),
])
def test_si_no_se_escribe_no_se_retira_nada(web, resultado, texto):
    web.resultado = SimpleNamespace(resultado=resultado, recuperados=0, operaciones=[])
    assert texto in _texto(web.client.post(URL, data={"token": "firmado"}).text)
    assert web.retirados == []


def test_un_fallo_inesperado_no_promete_nada(web):
    web.resultado = RuntimeError("conexión perdida en /media/library/x.cbz")
    r = web.client.post(URL, data={"token": "firmado"})
    assert "No se pudo comprobar si se guardó" in _texto(r.text) and "/media/library" not in r.text
    assert web.retirados == []


@pytest.mark.parametrize(("n", "texto"), [
    (0, "No hay nada que recuperar en esta serie."),
    (1, "Queda 1 original por retirar. ZascArr lo vuelve a intentar cada vez que arranca."),
    (3, "Quedan 3 originales por retirar. ZascArr lo vuelve a intentar cada vez que arranca."),
])
def test_el_resultado_dice_cuantos_originales_quedan(web, n, texto):
    web.previa = _previa(0, por_retirar=n)
    r = web.client.get(URL)
    assert texto in _texto(r.text) and "<form" not in r.text.split('id="recuperar-numeros"')[1]


@pytest.mark.parametrize(("n", "texto"), [
    (0, ""),
    (1, "1 archivo se organizó sin guardar su número, y su original sigue ocupando sitio."),
    (25, "25 archivos se organizaron sin guardar su número, y su original sigue ocupando sitio."),
])
def test_la_ficha_avisa_solo_si_hay_afectados(n, texto):
    from zascarr.web.series import templates
    html = templates.env.get_template("_aviso_numeros_perdidos.html").render(
        numeros_perdidos=n, series=SimpleNamespace(id=SERIE))
    if not n:
        assert html.strip() == ""
        return
    assert texto in _texto(html)
    assert f'href="{URL}"' in html and "Recuperar los números" in html


def test_la_ficha_incluye_el_aviso_y_pregunta_por_los_afectados():
    from pathlib import Path

    import zascarr.web.series as modulo
    plantilla = Path(modulo.__file__).parent / "templates" / "series_detail.html"
    assert '{% include "_aviso_numeros_perdidos.html" %}' in plantilla.read_text(encoding="utf-8")
    assert '"numeros_perdidos": await _numeros_perdidos(db, series_id)' in Path(
        modulo.__file__).read_text(encoding="utf-8")


async def test_un_fallo_al_contar_no_rompe_la_ficha(monkeypatch):
    from zascarr.web import series as modulo

    async def rota(*_a):
        raise RuntimeError("sin tabla")
    monkeypatch.setattr(modulo, "contar_afectados", rota)
    assert await modulo._numeros_perdidos(None, SERIE) == 0
