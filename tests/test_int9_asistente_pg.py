# ruff: noqa: E501, F401, F811
"""BL-INT9, parte B: el asistente dice si el número figura en la lista de Comic Vine (Postgres real).

Contrato: `docs/design/especificacion-BL-INT9.md` §6. Nombres inventados."""
from __future__ import annotations

import html
import os
from uuid import UUID, uuid4

import pytest

from tests.test_asistente_vinculacion_pg import (  # fixtures y ayudas compartidas
    SECRETO,
    Pagina,
    _secreto_en_el_asistente,
    archivos,
    cliente,
    entorno,
    enviar,
    serie_de_prueba,
    url_bd,
)
from tests.test_bl_int12_pg import SIN_ANIO, firmados, ids_de, ofrece, preparar, pulsar, z
from zascarr.models import File, FileFormat, Issue, IssueFormat
from zascarr.services.tokens_revision import verificar_token_vinculacion

pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL (Postgres real)")]

CON_ANIO = "Comics/Zorvak (2019)"
FIGURA = "El número figura en la lista de Comic Vine de esta serie."
NO_FIGURA = "El número no figura en la lista de Comic Vine. Comprueba la edición y la numeración."
POR_QUE = "Su número no figura en la lista de Comic Vine."


async def con_lista(entorno, *numeros: int, titulo: str = "Zorvak", **campos) -> UUID:
    return await serie_de_prueba(
        entorno, titulo, 2019, comic_vine_id=77,
        metadata_={"numeros_fuente": {"volumen": 77, "numeros": list(numeros), "fecha": "2026-01-01T00:00:00+00:00"}}, **campos)


async def ya_tienes(entorno, serie: UUID, *numeros: str) -> None:
    async with entorno.banco.fabrica() as s:
        for n in numeros:
            iid = uuid4()
            s.add(Issue(id=iid, series_id=serie, issue_number=n, format=IssueFormat.SINGLE_ISSUE))
            await s.flush()
            s.add(File(id=uuid4(), issue_id=iid, file_path=f"/inventada/{iid}.cbz", file_name=f"{iid}.cbz", file_format=FileFormat.CBZ))
        await s.commit()


def dice(p: Pagina, nombre: str) -> str | None:
    texto = html.unescape(p.fila(nombre).cuerpo)
    vistos = [t for t in (FIGURA, NO_FIGURA) if t in texto]
    assert len(vistos) <= 1 and texto.count(FIGURA) + texto.count(NO_FIGURA) == len(vistos)      # una sola vez
    return vistos[0] if vistos else None


async def editor(serie, clave: str = SIN_ANIO) -> Pagina:
    return await pulsar(await preparar(serie, clave), "")


async def escribir(p: Pagina, nombre: str, numero: str) -> Pagina:
    r = await enviar([*p.formulario(numeros={nombre: numero}), ("vista", "editor")])
    assert r.status_code == 200, r.text
    q = Pagina(r.text, p.clave)
    assert q.fila(nombre).numero == numero
    return q


async def test_dice_si_el_numero_figura(entorno):  # R12, R13
    serie = await con_lista(entorno, *range(1, 11))
    await archivos(entorno, *z(2, 11), carpeta=SIN_ANIO)
    p = await editor(serie)
    assert (dice(p, "Zorvak 02.cbz"), dice(p, "Zorvak 11.cbz")) == (FIGURA, NO_FIGURA)


@pytest.mark.parametrize("caso", ["sin-lista", "la-mayoria-fuera", "total-escrito-a-mano"])
async def test_sin_lista_fiable_no_dice_nada(entorno, caso):  # R14
    if caso == "sin-lista":
        serie = await serie_de_prueba(entorno, "Zorvak", 2019)
    elif caso == "total-escrito-a-mano":
        serie = await con_lista(entorno, *range(1, 11), locked_fields=["total_issues"])
    else:
        serie = await con_lista(entorno, *range(1, 11))
        await ya_tienes(entorno, serie, "1", "20", "21")
    ids = await archivos(entorno, *z(2, 11), carpeta=CON_ANIO)
    r = await preparar(serie, CON_ANIO)
    assert firmados(r) == set(map(str, ids.values()))
    p = await pulsar(r, "")
    assert [dice(p, f.nombre) for f in p.filas] == [None, None]


async def test_que_figure_no_marca_mas_que_hoy(entorno):  # R12, D-4
    serie = await con_lista(entorno, *range(1, 11))
    await archivos(entorno, *z(2, 3), carpeta=SIN_ANIO)
    p = await preparar(serie)
    assert p.token is None and not any(f.marcado for f in (await pulsar(p, "marcar_todos")).filas)
    assert ofrece(p) == "Marcar los 2 archivos de «Zorvak»"


@pytest.mark.parametrize("clave,accion", [
    (CON_ANIO, None), (CON_ANIO, "marcar_todos"), (SIN_ANIO, "marcar_titulo")],
    ids=["propuesta", "marcar-todos", "marcar-titulo"])
async def test_si_no_figura_no_entra_en_ninguna_seleccion(entorno, clave, accion):  # R13
    serie = await con_lista(entorno, *range(1, 11))
    ids = await archivos(entorno, *z(2, 3, 11), carpeta=clave)
    p = await preparar(serie, clave)
    if accion == "marcar_titulo":
        assert ofrece(p) == "Marcar los 2 archivos de «Zorvak»"
    if accion:
        p = await pulsar(await pulsar(p, "desmarcar_todos"), accion)
        p = p if p.token else await p.reenviar()                # el token solo está en el resumen
    assert firmados(p) == ids_de(ids, z(2, 3))


async def test_si_no_figura_se_marca_a_mano_y_la_senal_se_firma(entorno):  # R15, R17
    serie = await con_lista(entorno, *range(1, 11))
    ids = await archivos(entorno, *z(11), carpeta=CON_ANIO)
    p = await editor(serie, CON_ANIO)
    assert p.fila("Zorvak 11.cbz").marcable and not p.fila("Zorvak 11.cbz").marcado
    q = await p.reenviar(marcar=("Zorvak 11.cbz",))
    assert firmados(q) == set(map(str, ids.values()))
    (firmado,) = verificar_token_vinculacion(html.unescape(q.token), SECRETO).archivos
    assert firmado.conflictos == ("numero_fuera_de_la_fuente",)


async def test_numero_escrito_por_la_persona_manda(entorno):  # R15
    serie = await con_lista(entorno, *range(1, 11))
    ids = await archivos(entorno, "Zorvak.cbz", *z(12), carpeta=CON_ANIO)
    p = await escribir(await editor(serie, CON_ANIO), "Zorvak.cbz", "11")
    assert dice(p, "Zorvak.cbz") == NO_FIGURA                       # se le dice igual
    q = await pulsar(p, "marcar_todos")
    q = q if q.token else await q.reenviar()
    assert firmados(q) == ids_de(ids, ["Zorvak.cbz"])


async def test_explica_por_que_queda_fuera(entorno):  # R16
    serie = await con_lista(entorno, *range(1, 11))
    await archivos(entorno, *z(2, 3, 11), carpeta=SIN_ANIO)
    q = await pulsar(await preparar(serie))
    assert "2 archivos listos para vincular" in q.visible
    assert f"Zorvak 11.cbz — Sin marcar: márcalo si quieres vincularlo. {POR_QUE}" in q.visible


@pytest.mark.parametrize("nombre,numero", [
    ("Zorvak 12a.cbz", None), ("Zorvak Tomo 02.cbz", None), ("Zorvak Annual 01.cbz", None),
    ("Zorvak 05.cbz", None), ("Zorvak.cbz", "1.5"), ("Zorvak.cbz", "²"), ("Zorvak.cbz", "99999999999")],
    ids=["con-letra", "tomo", "anual", "ya-lo-tienes", "decimal", "superindice", "desmesurado"])
async def test_sin_texto_si_no_es_una_grapa_que_falte(entorno, nombre, numero):  # R12, R18
    serie = await con_lista(entorno, *range(1, 11))
    await ya_tienes(entorno, serie, "5")
    await archivos(entorno, nombre, carpeta=CON_ANIO)
    p = await editor(serie, CON_ANIO)
    if numero:
        p = await escribir(p, nombre, numero)
    assert dice(p, nombre) is None


async def test_en_una_serie_de_anuales_si_se_comparan(entorno):  # R18
    serie = await con_lista(entorno, 1, 2, titulo="Zorvak Annual")
    carpeta = "Comics/Zorvak Annual (2019)"
    await archivos(entorno, "Zorvak Annual 01.cbz", "Zorvak Annual 07.cbz", carpeta=carpeta)
    p = await editor(serie, carpeta)
    assert (dice(p, "Zorvak Annual 01.cbz"), dice(p, "Zorvak Annual 07.cbz")) == (FIGURA, NO_FIGURA)
