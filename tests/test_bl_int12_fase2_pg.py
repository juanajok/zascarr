# ruff: noqa: E501, F401, F811
"""BL-INT12, fase 2: lista de series que faltan (Postgres real). Contrato: `docs/design/especificacion-BL-INT12-fase2.md`.

Nombres inventados. Se saltan sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import html
import os
import re
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

import pytest

from tests.test_asistente_vinculacion_pg import (  # fixtures y ayudas compartidas
    RUTA,
    SECRETO,
    Pagina,
    _secreto_en_el_asistente,
    archivos,
    cliente,
    entorno,
    estado_de_la_base,
    serie_de_prueba,
    url_bd,
)
from tests.test_bl_int12_pg import firmados, ids_de, ofrece, pulsar, z
from tests.test_vinculacion_previa_pg import escrituras
from zascarr.config import get_settings
from zascarr.models import File, FileFormat

pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL (Postgres real)")]

LISTA = "/ui/pendientes/series-que-faltan"
ASISTENTE = "/ui/pendientes/carpetas/asistente"
CARPETAS = "/ui/pendientes/carpetas"


class Lista:
    def __init__(self, texto: str) -> None:
        self.t = texto
        self.principal = re.search(r"<main.*?</main>", texto, re.S).group(0)
        self.visible = _plano(self.principal)
        self.filas = [(m.group(1), m.group(0)) for m in re.finditer(
            r'<section class="card carpeta" data-estado="(falta|parecida|otra_etapa|ya_la_tienes)".*?</section>', texto, re.S)]

    def titulos(self, *estados: str) -> list[str]:
        return [_plano(re.search(r"<h[23][^>]*>(.*?)</h[23]>", f, re.S).group(1)) for e, f in self.filas if e in (estados or ("falta", "parecida", "otra_etapa"))]

    def fila(self, titulo: str) -> str:
        return next(f for _, f in self.filas if f">{html.escape(titulo)}</h" in f)

    def enlaces(self, titulo: str) -> list[str]:
        return [html.unescape(h) for h in re.findall(r'href="([^"]+)"', self.fila(titulo))]


def _plano(t: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", t)).split())


def q(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


async def pedir(url: str, **params) -> str:
    async with cliente() as c:
        r = await c.get(url, params=params or None)
    assert r.status_code == 200, r.text
    return r.text


async def lista(**params) -> Lista:
    return Lista(await pedir(LISTA, **params))


async def test_agrupa_por_titulo_y_ordena_por_archivos(entorno):  # P1
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak")
    await archivos(entorno, *z(1, 2, 3, 4, titulo="Quendel"), carpeta="Comics/Quendel")
    await archivos(entorno, *z(1, 2, 3, titulo="Mirlena"), "mirlena 04.cbz", carpeta="Comics/Mirlena")
    p = await lista()
    assert p.titulos() == ["Mirlena", "Quendel", "Zorvak"]
    assert "4 archivos" in _plano(p.fila("Quendel")) and "3 archivos" in _plano(p.fila("Zorvak"))


async def test_los_sueltos_tambien_cuentan(entorno):  # P2
    await archivos(entorno, *z(1, 2), carpeta="Comics")
    await archivos(entorno, *z(3), carpeta=".")
    p = await lista()
    assert p.titulos() == ["Zorvak"]
    assert "la carpeta principal de tu biblioteca" in _plano(p.fila("Zorvak"))
    assert {q(u)["clave"] for u in p.enlaces("Zorvak")} == {"Comics", "."}


async def test_nombre_sin_titulo_usa_el_de_la_carpeta(entorno):  # P3
    await archivos(entorno, "01.cbz", "02.cbz", "#03.cbz", carpeta="Comics/Zorvak (2019)")
    await archivos(entorno, "04.cbz", carpeta="Comics")
    p = await lista()
    assert p.titulos() == ["Zorvak"] and "3 archivos" in _plano(p.fila("Zorvak"))
    assert "De 1 archivo no se pudo leer el título." in p.visible


async def test_ignorados_vinculados_y_sugeridos_no_entran(entorno):  # P4
    await archivos(entorno, *z(1, 2), carpeta="Comics/Zorvak")
    await archivos(entorno, *z(3), carpeta="Comics/Zorvak", review_dismissed=True)
    serie = await serie_de_prueba(entorno, "Tarkun", 2019)
    async with entorno.banco.fabrica() as s:
        s.add(File(id=uuid4(), file_path=str(entorno.lib / "Comics/Zorvak/Zorvak 04.cbz"), file_name="Zorvak 04.cbz", file_format=FileFormat.CBZ,
                   metadata_={"match_status": "fuzzy", "candidates": [{"series_id": str(serie), "title": "Tarkun", "score": 0.7}]}))
        await s.commit()
    p = await lista()
    assert p.titulos() == [] and "Otro título, con 1 o 2 archivos, sigue en «Por revisar»." in p.visible


async def test_menos_de_tres_archivos_solo_se_cuenta(entorno):  # P5
    await archivos(entorno, *z(1, 2), *z(1, titulo="Mirlena"), *z(1, 2, 3, titulo="Quendel"), carpeta="Comics/Varios")
    p = await lista()
    assert p.titulos() == ["Quendel"] and "Otros 2 títulos, con 1 o 2 archivos, siguen en «Por revisar»." in p.visible


async def test_tres_archivos_en_dos_carpetas_forman_una_fila(entorno):  # P6
    await archivos(entorno, *z(1, 2), carpeta="Comics/Zorvak")
    await archivos(entorno, *z(3), *z(1, 2, titulo="Mirlena"), carpeta="Comics/Heroes varios")
    p = await lista()
    fila = _plano(p.fila("Zorvak"))
    assert p.titulos() == ["Zorvak"] and "3 archivos en 2 carpetas" in fila
    assert "Los 2 pendientes de «Comics/Zorvak»" in fila and "1 de los 3 pendientes de «Comics/Heroes varios»" in fila


async def test_parecida_avisa_y_sigue_en_la_lista(entorno):  # P7
    await serie_de_prueba(entorno, "Mirlena Azul", 2019)
    await archivos(entorno, *z(1, 2, 3, titulo="Mirlena Azu"), carpeta="Comics/Varios")
    p = await lista()
    assert p.titulos("parecida") == ["Mirlena Azu"]
    assert "Tienes una parecida: «Mirlena Azul» (2019)." in p.visible


async def test_alias_y_volumen_cuentan_como_ya_la_tienes(entorno):  # P8
    await serie_de_prueba(entorno, "100 Bullets", 1999)
    await serie_de_prueba(entorno, "Zorvak Vol 1", 2019)
    await archivos(entorno, *z(1, 2, 3), *z(1, 2, 3, titulo="100 Balas"), carpeta="Comics/Varios")
    p = await lista()
    assert p.titulos() == [] and sorted(p.titulos("ya_la_tienes")) == ["100 Balas", "Zorvak"]
    assert "Títulos que ya tienes (2)" in p.visible and "No faltan series con 3 archivos o más" in p.visible


async def test_tras_crear_la_serie_quedan_las_otras_carpetas(entorno):  # P9
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak")
    await archivos(entorno, *z(4, 5), carpeta="Comics/Heroes varios")
    assert (await lista()).titulos() == ["Zorvak"]
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    p = await lista()
    assert p.titulos() == [] and p.titulos("ya_la_tienes") == ["Zorvak"]
    preparar = [u for u in p.enlaces("Zorvak") if "/vinculacion?" in u]
    assert {(q(u)["clave"], q(u)["series_id"], q(u)["preparar"], q(u)["origen"]) for u in preparar} == {
        (c, str(serie), "1", "faltan") for c in ("Comics/Zorvak", "Comics/Heroes varios")}
    assert "Preparar los archivos para «Zorvak» (2019)" in _plano(p.fila("Zorvak")) and "Es otra serie" in _plano(p.fila("Zorvak"))


async def test_varias_series_con_el_titulo_no_elige_ninguna(entorno):  # P10
    await serie_de_prueba(entorno, "Zorvak", 1994)
    await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak")
    p = await lista()
    fila = _plano(p.fila("Zorvak"))
    assert not any("/vinculacion" in u for u in p.enlaces("Zorvak"))
    assert "Tienes 2 series con este título." in fila and "Elegir la serie" in fila


async def test_mas_de_cinco_carpetas_van_plegadas(entorno):  # P11
    for i in range(7):
        await archivos(entorno, *z(i + 1), carpeta=f"Comics/Caja {chr(65 + i)}")
    fila = (await lista()).fila("Zorvak")
    a_la_vista, plegado = fila.split("<details", 1)
    assert a_la_vista.count("Elegir la serie") == 5 and plegado.count("Elegir la serie") == 2 and "Ver las otras 2 carpetas" in _plano(plegado)


async def test_tope_de_titulos_y_paginas(entorno, monkeypatch):  # P12
    from zascarr.services import series_que_faltan as s
    monkeypatch.setattr(s, "MAX_TITULOS", 5)
    monkeypatch.setattr(s, "POR_PAGINA", 2)
    nombres = ["Arbuk", "Belgor", "Cindra", "Dolmar", "Ferlun", "Gusdra"]
    for n in nombres:
        await archivos(entorno, *z(1, 2, 3, titulo=n), carpeta=f"Comics/{n}")
    p1, p2, p3 = await lista(), await lista(desplazamiento=2), await lista(desplazamiento=4)
    assert (p1.titulos(), p2.titulos(), p3.titulos()) == (nombres[:2], nombres[2:4], nombres[4:5])
    assert "Se han mirado los 5 títulos con más archivos. Al resolverlos aparecerán los demás." in p1.visible
    assert f'href="{LISTA}?desplazamiento=2"' in p1.t and "Títulos 3–4 de 5" in p2.visible
    assert (await lista(desplazamiento=900)).titulos() == nombres[4:5]       # la lista se acortó: última página


async def test_abrir_no_escribe_ni_consulta_fuentes_ni_disco(entorno, monkeypatch):  # P13
    from zascarr.services.discovery import DiscoveryService

    def prohibido(*a, **k):
        raise AssertionError("abrir la lista no consulta fuentes")
    monkeypatch.setattr(DiscoveryService, "__init__", prohibido)
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak", en_disco=False)
    await lista()
    antes, n = await estado_de_la_base(entorno.banco), len(entorno.banco.sentencias)
    assert (await lista()).titulos() == ["Zorvak"]
    assert escrituras(entorno.banco, n) == [] and await estado_de_la_base(entorno.banco) == antes


async def test_fallo_de_lectura_sin_recuentos(entorno, monkeypatch):  # P14
    from zascarr.services import series_que_faltan as s

    async def falla(*a, **k):
        raise RuntimeError("Comics/Zorvak")
    monkeypatch.setattr(s, "series_que_faltan", falla)
    async with cliente() as c:
        r = await c.get(LISTA)
    assert r.status_code == 503 and r.headers["cache-control"] == "no-store"
    assert "Reintentar" in r.text and "Zorvak" not in r.text and 'class="card carpeta"' not in r.text


async def test_vacios(entorno):  # P15
    assert "Nada pendiente" in (await lista()).visible
    await archivos(entorno, *z(1), carpeta="Comics/Zorvak")
    p = await lista()
    assert "No faltan series con 3 archivos o más" in p.visible and "Nada pendiente" not in p.visible


async def test_el_asistente_recibe_el_titulo_de_la_fila(entorno):  # P16
    await archivos(entorno, *z(1, 2, 3), *z(1, 2, titulo="Mirlena"), carpeta="Comics/Heroes varios")
    [url] = (await lista()).enlaces("Zorvak")
    assert url.startswith(f"{ASISTENTE}?") and q(url) == {"clave": "Comics/Heroes varios", "consulta": "Zorvak", "origen": "faltan"}
    t = await pedir(url)
    for campo in ("asistente-consulta", "asistente-local-q"):
        etiqueta = re.search(rf'<input id="{campo}"[^>]*>', t, re.S)
        assert etiqueta is None or 'value="Zorvak"' in etiqueta.group(0)
    assert re.search(r'<input id="asistente-local-q"[^>]*value="Zorvak"', t, re.S)
    assert "load, submit" not in t                                            # no busca sola
    manual = html.unescape(re.search(rf'href="({ASISTENTE}/manual[^"]+)"', t).group(1))
    assert q(manual)["titulo"] == "Zorvak" and q(manual)["origen"] == "faltan"
    async with cliente() as c:
        assert 'value="Zorvak"' in (await c.get(manual, headers={"HX-Request": "true"})).text
    assert re.search(r'id="manual-titulo"[^>]*value="Zorvak"', await pedir(manual))      # también sin htmx


async def test_titulo_enorme_no_rompe_el_enlace(entorno):  # P16: la búsqueda admite 200 caracteres
    largo = "Zorvak " + "muy " * 55 + "largo"
    await archivos(entorno, *z(1, 2, 3, titulo=largo), carpeta="Comics/Varios")
    [(_, fila)] = (await lista()).filas
    await pedir(html.unescape(re.search(r'href="([^"]+)"', fila).group(1)))


async def test_volver_lleva_a_la_lista_en_todo_el_recorrido(entorno, monkeypatch):  # P17
    monkeypatch.setattr(get_settings(), "secret_key", SECRETO)
    serie = await serie_de_prueba(entorno, "Tarkun", 2019)
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak")
    vuelta = f'href="{LISTA}?desplazamiento=50"'
    comun = {"clave": "Comics/Zorvak", "origen": "faltan", "desplazamiento": "50"}
    pantallas = {
        ASISTENTE: {}, f"{ASISTENTE}/alta": {"titulo": "Zorvak", "tradition": "american"},
        f"{ASISTENTE}/alta/resultado": {"series_id": str(serie)}, RUTA: {"series_id": str(serie), "preparar": "1"},
    }
    for url, extra in pantallas.items():
        t = await pedir(url, **comun, **extra)
        assert vuelta in t and "Volver a «Series que faltan»" in t, url
        assert "Volver a «Pendientes por carpeta»" not in t and f'href="{CARPETAS}"' not in t, url
    # Y hasta el resultado de vincular, enviando los formularios como el navegador: a la dirección que traen.
    t = await pedir(RUTA, series_id=str(serie), preparar="1", **comun)
    async with cliente() as c:
        for ruta, extra in (("revisar", [("vista", "editor"), ("accion", "marcar_titulo")]), ("confirmar", [])):
            p = Pagina(t, "Comics/Zorvak")
            campos = p.formulario() + extra if ruta == "revisar" else [("token", html.unescape(p.token))]
            accion = html.unescape(re.search(rf'action="({RUTA}/{ruta}[^"]*)"', t).group(1))
            r = await c.post(accion, content=urlencode(campos), headers={
                "Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"})
            assert r.status_code == 200, r.text
            t = r.text
    assert "vinculacion-resultado" in t and vuelta in t and "Volver a las carpetas" not in t
    # Mecanismo: la página de esta lista se colaba en «Pendientes por carpeta», que es otra lista.
    assert re.findall(rf'href="({CARPETAS}\?serie=[^"]+)"', t) == [f"{CARPETAS}?serie={serie}"]


@pytest.mark.parametrize("origen", ["", "otro", "https://malo.example", "FALTAN", "/ui/"])
async def test_origen_no_valido_se_ignora(entorno, origen):  # P18
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak")
    t = await pedir(ASISTENTE, clave="Comics/Zorvak", origen=origen)
    assert t == await pedir(ASISTENTE, clave="Comics/Zorvak") and "malo.example" not in t


async def test_sin_origen_el_asistente_no_cambia(entorno):  # P19
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Heroes varios")
    t = await pedir(ASISTENTE, clave="Comics/Heroes varios", consulta="Quendel")
    assert f'href="{CARPETAS}">← Volver a «Pendientes por carpeta»' in t and "series-que-faltan" not in t.split("<main")[1]
    assert "value=" not in re.search(r'<input id="asistente-local-q"[^>]*>', t, re.S).group(0)
    assert "titulo=" not in re.search(rf'href="({ASISTENTE}/manual[^"]+)"', t).group(1)


async def test_carpeta_mezclada_de_la_lista_a_vincular_un_titulo(entorno):  # P20
    ids = await archivos(entorno, *z(1, 2, 3), *z(4, 5, titulo="Mirlena"), carpeta="Comics/Heroes varios")
    assert (await lista()).titulos() == ["Zorvak"]
    await serie_de_prueba(entorno, "Zorvak", 2019)
    [preparar] = [u for u in (await lista()).enlaces("Zorvak") if "/vinculacion?" in u]
    p = Pagina(await pedir(preparar), "Comics/Heroes varios")
    assert ofrece(p) == "Marcar los 3 archivos de «Zorvak»"
    assert firmados(await pulsar(p)) == ids_de(ids, z(1, 2, 3))


async def test_enlaces_desde_por_revisar_y_carpetas(entorno):  # P21
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak")
    for url in ("/ui/pendientes", CARPETAS):
        enlace = re.search(rf'<a([^>]*)href="{LISTA}"[^>]*>([^<]+)</a>', await pedir(url))
        assert enlace and enlace.group(2) == "Ver las series que faltan" and "primary" not in enlace.group(1), url


async def test_ningun_boton_principal_y_textos(entorno):  # P22
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak")
    p = await lista()
    assert "primary" not in p.principal and "<button" not in p.principal
    for texto in ("Series que faltan", "Títulos de tus archivos pendientes que no encontramos entre tus series, o que parecen de otra edición.", "¿De dónde salen estos datos?"):
        assert texto in p.visible
    assert "Elegir la serie de «Zorvak» en «Comics/Zorvak»" in p.visible          # enlaces repetidos, distinguibles al oído
