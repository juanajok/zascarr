# ruff: noqa: E501, F401, F811
"""BL-INT12, fase 1: marcar de una vez los archivos de un título (Postgres real). Contrato: `docs/design/especificacion-BL-INT12.md`.

Nombres inventados. Se saltan sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import html
import os
import re
from urllib.parse import urlencode

import pytest

from tests.test_asistente_vinculacion_pg import (  # fixtures y ayudas compartidas
    RUTA,
    SECRETO,
    Pagina,
    _secreto_en_el_asistente,
    abrir,
    archivos,
    cliente,
    entorno,
    enviar,
    estado_de_la_base,
    huella_disco,
    serie_de_prueba,
    url_bd,
)
from tests.test_vinculacion_previa_pg import previsualizar
from zascarr.services.tokens_revision import verificar_token_vinculacion
from zascarr.services.vinculacion_previa import VistaPreviaDeVinculacion

pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL (Postgres real)")]

SIN_ANIO = "Comics/Zorvak"
BOTON = re.compile(r'<button([^>]*) name="accion" value="marcar_titulo"([^>]*)>(.*?)</button>', re.S)


def z(*ns: int, titulo: str = "Zorvak") -> list[str]:
    return [f"{titulo} {n:02}.cbz" for n in ns]


def ofrece(p: Pagina) -> str | None:
    m = BOTON.search(p.t)
    return " ".join(html.unescape(m.group(3)).split()) if m else None


async def preparar(serie, clave: str = SIN_ANIO, **extra) -> Pagina:
    """Lo que abre la persona al terminar de elegir la serie."""
    async with cliente() as c:
        r = await c.get(RUTA, params={"clave": clave, "series_id": str(serie), "preparar": "1", **extra})
    assert r.status_code == 200, r.text
    return Pagina(r.text, clave)


async def pulsar(p: Pagina, accion: str = "marcar_titulo") -> Pagina:
    r = await enviar(p.formulario() + [("vista", "editor"), ("accion", accion)])
    assert r.status_code == 200, r.text
    return Pagina(r.text, p.clave)


def firmados(p: Pagina) -> set[str]:
    return {a.id for a in verificar_token_vinculacion(html.unescape(p.token), SECRETO).archivos} if p.token else set()


def ids_de(ids: dict, nombres: list[str]) -> set[str]:
    return {str(ids[n]) for n in nombres}


async def test_carpeta_sin_anio_se_marca_de_una_vez(entorno):  # P1
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    ids = await archivos(entorno, *z(*range(1, 41)), carpeta=SIN_ANIO)
    p = await preparar(serie)
    assert p.token is None and ofrece(p) == "Marcar los 40 archivos de «Zorvak»"
    q = await pulsar(p)
    assert firmados(q) == set(map(str, ids.values()))
    assert "40 archivos listos para vincular" in q.visible and "Vincular 40 archivos" in q.visible
    assert ofrece(q) is None and re.search(r'id="vinc-resumen"[^>]*autofocus', q.t)


async def test_ofrecer_o_marcar_no_escribe_nada(entorno):  # P2
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, *z(1, 2, 3), carpeta=SIN_ANIO)
    antes = await estado_de_la_base(entorno.banco), huella_disco(entorno.lib)
    assert (await pulsar(await preparar(serie))).token
    assert (await estado_de_la_base(entorno.banco), huella_disco(entorno.lib)) == antes


async def test_la_propuesta_y_marcar_todos_no_cambian(entorno):  # P3
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, *z(1, 2, 3), carpeta=SIN_ANIO)
    p = await preparar(serie)
    assert p.token is None and not any(f.marcado for f in (await pulsar(p, "marcar_todos")).filas)


async def test_carpeta_mezclada_marca_solo_los_de_la_serie(entorno):  # P4
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    suyos, otros = z(1, 2, 3), z(4, 5, titulo="Mirlena")
    ids = await archivos(entorno, *suyos, *otros, carpeta="Comics/Heroes varios")
    p = await preparar(serie, "Comics/Heroes varios")
    assert ofrece(p) == "Marcar los 3 archivos de «Zorvak»"
    q = await pulsar(p)
    assert firmados(q) == ids_de(ids, suyos)
    assert "2 archivos por revisar" in q.visible and q.visible.count("Su título no es el de la serie.") == 2


async def test_otro_titulo_con_el_mismo_numero_dice_su_motivo(entorno):  # P17
    """Mecanismo: «Comparte número con» tapaba que el archivo es de otra serie."""
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    ids = await archivos(entorno, *z(1, 2), *z(1, 2, titulo="Mirlena"), carpeta="Comics/Heroes varios")
    q = await pulsar(await preparar(serie, "Comics/Heroes varios"))
    assert firmados(q) == ids_de(ids, z(1, 2))
    assert "Comparte número con «Zorvak 01.cbz». Su título no es el de la serie." in q.visible


async def test_titulo_distinto_en_la_fuente_avisa_antes(entorno):  # P5
    serie = await serie_de_prueba(entorno, "Zorvak el Grande", 2019)
    ids = await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak (2019)")
    p = await preparar(serie, "Comics/Zorvak (2019)")
    assert ofrece(p) == "Marcar los 3 archivos de «Zorvak»"
    assert "Los nombres dicen «Zorvak» y la serie es «Zorvak el Grande». Márcalos solo si son la misma." in p.visible
    assert firmados(await pulsar(p)) == set(map(str, ids.values()))


async def test_mezclada_sin_el_titulo_de_la_serie_no_ofrece_nada(entorno):  # P6
    serie = await serie_de_prueba(entorno, "Tarkun", 2019)
    await archivos(entorno, *z(1, 2), *z(3, 4, titulo="Mirlena"), carpeta="Comics/Heroes varios")
    p = await preparar(serie, "Comics/Heroes varios")
    assert ofrece(p) is None and firmados(await pulsar(p)) == set()      # tampoco con una petición directa


async def test_anio_que_no_cuadra_queda_fuera(entorno):  # P7
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    ids = await archivos(entorno, *z(1, 2), "Zorvak 03 (1994).cbz", carpeta=SIN_ANIO)
    q = await pulsar(await preparar(serie))
    assert firmados(q) == ids_de(ids, z(1, 2)) and "Su año no cuadra con la serie." in q.visible
    otra = await serie_de_prueba(entorno, "Mirlena", 2019)
    await archivos(entorno, *z(1, 2, titulo="Mirlena"), carpeta="Comics/Mirlena (1994)")
    assert ofrece(await preparar(otra, "Comics/Mirlena (1994)")) is None


async def test_otro_volumen_queda_fuera(entorno):  # P8
    serie = await serie_de_prueba(entorno, "Zorvak", 2019, volume=1)
    ids = await archivos(entorno, *z(1, 2), "Zorvak Vol. 2 #03.cbz", carpeta=SIN_ANIO)
    q = await pulsar(await preparar(serie))
    assert firmados(q) == ids_de(ids, z(1, 2)) and "Dice otro volumen." in q.visible


async def test_volumenes_distintos_sin_volumen_en_la_serie_no_se_ofrece(entorno):  # P9
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, "Zorvak Vol. 1 #01.cbz", "Zorvak Vol. 1 #02.cbz", "Zorvak Vol. 2 #03.cbz", "Zorvak Vol. 2 #04.cbz", carpeta=SIN_ANIO)
    p = await preparar(serie)
    assert ofrece(p) is None and firmados(await pulsar(p)) == set()


async def test_numeros_repetidos_quedan_fuera(entorno):  # P10
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    ids = await archivos(entorno, *z(1, 2, 3), "Zorvak #03.cbz", carpeta=SIN_ANIO)
    p = await preparar(serie)
    assert ofrece(p) == "Marcar los 2 archivos de «Zorvak»"
    q = await pulsar(p)
    assert firmados(q) == ids_de(ids, z(1, 2)) and "Comparte número con" in q.visible


async def test_calificador_de_carpeta_queda_fuera(entorno):  # P11
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, *z(1, 2, 3), carpeta="Comics/Zorvak - Saga de Tarkun")
    p = await preparar(serie, "Comics/Zorvak - Saga de Tarkun")
    assert ofrece(p) is None and "La carpeta dice algo que la serie no recoge." in p.visible


async def test_un_solo_archivo_no_lo_ofrece(entorno):  # P12
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    ids = await archivos(entorno, *z(1), carpeta=SIN_ANIO)
    assert ofrece(await preparar(serie)) is None
    await archivos(entorno, *z(2, 3), carpeta=SIN_ANIO)
    assert ofrece(await preparar(serie)) and ofrece(await preparar(serie, archivo=str(ids["Zorvak 01.cbz"]))) is None


async def test_varias_paginas_marca_solo_la_visible(entorno):  # P13
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, *[f"Zorvak {n:03}.cbz" for n in range(1, 104)], carpeta=SIN_ANIO)
    p = await preparar(serie)
    assert ofrece(p) == "Marcar los 100 archivos de «Zorvak»"
    q = await pulsar(p)
    assert len(firmados(q)) == 100 and "Esta página: archivos 1–100 de 103" in q.visible


async def test_un_cambio_entre_lecturas_se_avisa(entorno, monkeypatch):  # P14
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    ids = await archivos(entorno, *z(1, 2, 3), carpeta=SIN_ANIO)
    p = await preparar(serie)
    real, veces = VistaPreviaDeVinculacion.previsualizar, []

    async def con_un_borrado(self, *a, **kw):
        r = await real(self, *a, **kw)
        if not veces:
            (entorno.lib / SIN_ANIO / "Zorvak 03.cbz").unlink()
        veces.append(1)
        return r
    monkeypatch.setattr(VistaPreviaDeVinculacion, "previsualizar", con_un_borrado)
    q = await pulsar(p)
    assert firmados(q) == ids_de(ids, z(1, 2)) and "2 archivos listos" in q.visible
    from zascarr.web.asistente_vinculacion import _frase_cambiados
    assert _frase_cambiados(1) in q.visible


async def test_un_boton_principal_por_pantalla(entorno):  # P15
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, *z(1, 2, 3), "Zorvak 04 (2019).cbz", carpeta=SIN_ANIO)
    p = await preparar(serie)                                            # hay uno listo: el principal es «Vincular»
    assert "1 archivo listo para vincular" in p.visible and ofrece(p) == "Marcar los 3 archivos de «Zorvak»"
    principal = r'<button[^>]*class="[^"]*\bprimary\b[^>]*>'
    assert len(re.findall(principal, p.t)) == 1 and "primary" not in "".join(BOTON.search(p.t).groups()[:2])
    otra = await serie_de_prueba(entorno, "Mirlena", 2019)
    await archivos(entorno, *z(1, 2, titulo="Mirlena"), carpeta="Comics/Mirlena")
    p = await preparar(otra, "Comics/Mirlena")
    assert len(re.findall(principal, p.t)) == 1 and "primary" in "".join(BOTON.search(p.t).groups()[:2])


async def test_la_api_no_gana_campos(entorno):  # P16
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, *z(1, 2), carpeta=SIN_ANIO)
    r = (await previsualizar(serie, clave=SIN_ANIO)).json()
    assert set(r) == {"clave", "serie", "pagina", "archivos", "totales", "avisos_de_grupo", "token", "motivo_sin_token"}
    assert "titulo" not in r["archivos"][0] and "volumen" not in r["archivos"][0]


async def test_el_editor_tambien_lo_ofrece(entorno):  # R1
    serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    await archivos(entorno, *z(1, 2, 3), carpeta=SIN_ANIO)
    r = await enviar((await abrir(serie, SIN_ANIO)).formulario() + [("vista", "editor")])
    p = Pagina(r.text, SIN_ANIO)
    assert p.filas and ofrece(p) == "Marcar los 3 archivos de «Zorvak»" and len(firmados(await pulsar(p))) == 3
