# ruff: noqa: E501
"""BL-REC1: una importación que se corta. El proceso muere de verdad en cada paso.

Especificación: `docs/design/especificacion-BL-REC1.md` §3, §4 y §7."""
from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

import pytest

from tests import _rec1_pg as r
from tests._int9_pg import Taller, cbz
from tests.test_b23_flujo_pg import entorno, url_bd  # noqa: F401  (fixtures compartidas)
from zascarr.services.importer import Importer
from zascarr.services.library_adopter import LibraryAdopter

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]

DISCOS = pytest.mark.parametrize("otro_disco", [False, True], ids=["un-disco", "dos-discos"])


@pytest.fixture
def t(entorno) -> Taller:  # noqa: F811
    return Taller(entorno)


async def pedido(t):
    """«Zorvak» con diez números, el 11 pedido y ya en la carpeta del cliente."""
    sid = await t.serie()
    return sid, await t.deseo(sid), cbz(t.transmission / "Zorvak #11.cbz")


@pytest.mark.parametrize(("paso", "otro_disco"), [
    ("antes_de_guardar", False), ("guardar", False), ("colocar", False), ("borrar", False),
    ("copiar", True), ("antes_de_guardar", True), ("guardar", True), ("colocar", True), ("borrar", True),
])
async def test_corte_en_cada_paso(t, url_bd, monkeypatch, paso, otro_disco):  # noqa: F811
    sid, wid, origen = await pedido(t)
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)
    await r.cortar(t, url_bd, paso, otro_disco=otro_disco)

    informe = await r.ciclo(t)

    await t.ha_entrado(sid, wid)
    await r.cuadra(t, 1)
    assert informe.errors == []
    # Lo único que puede sobrar es el original, si murió entre colocar y borrar.
    assert origen.exists() is (paso == "colocar")
    antes = await r.fichas(t)
    await r.ciclo(t)                                            # repetirlo no cambia nada
    assert await r.fichas(t) == antes
    await r.cuadra(t, 1)


@pytest.mark.parametrize("momento", ["copiar", "colocar"])
async def test_parada_normal_del_servicio(t, monkeypatch, momento):
    sid, wid, _ = await pedido(t)
    r.separar_discos(monkeypatch.setattr, t.lib)
    empezado, bucle = asyncio.Event(), asyncio.get_running_loop()
    funcion = "fsync" if momento == "copiar" else "link"
    real = getattr(os, funcion)

    def lento(*a, **k):
        bucle.call_soon_threadsafe(empezado.set)
        time.sleep(.3)
        return real(*a, **k)

    with monkeypatch.context() as m:
        m.setattr(os, funcion, lento)
        tarea = asyncio.create_task(r.ciclo(t))
        await empezado.wait()
        tarea.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarea
        await asyncio.sleep(1)                                  # el hilo que copiaba termina solo

    await r.ciclo(t)
    await t.ha_entrado(sid, wid)
    await r.cuadra(t, 1)


async def test_dos_discos_en_un_ciclo(t, url_bd, monkeypatch):  # noqa: F811
    """R7. Y lo que se completa en el mismo ciclo no se anuncia como desaparecido."""
    sid, wid, _ = await pedido(t)
    r.separar_discos(monkeypatch.setattr, t.lib)
    await r.cortar(t, url_bd, "guardar", otro_disco=True)

    informe = await r.ciclo(t)

    (linea,) = informe.imported
    assert linea.endswith("(recuperado)")
    assert informe.disappeared == [] and informe.duplicates == []
    assert informe.comprobacion.ausentes == 0
    await t.ha_entrado(sid, wid)


async def test_actualizar_la_biblioteca_tras_un_corte(t, url_bd):  # noqa: F811
    sid, wid, _ = await pedido(t)
    await r.cortar(t, url_bd, "guardar")
    antes = list((await r.fichas(t)).values())
    async with t.fabrica() as s:
        informe = await LibraryAdopter(s).rescanear()
    assert informe.nuevos_registrados == 0

    await r.ciclo(t)

    await t.ha_entrado(sid, wid)
    assert list((await r.fichas(t)).values()) == antes


async def test_copia_oculta_se_sustituye(t, url_bd, monkeypatch):  # noqa: F811
    sid, wid, _ = await pedido(t)
    r.separar_discos(monkeypatch.setattr, t.lib)
    await r.cortar(t, url_bd, "copiar", otro_disco=True)
    assert len(r.ocultos(t)) == 1 and r.visibles(t) == []

    await r.ciclo(t)

    assert r.ocultos(t) == []
    await t.ha_entrado(sid, wid)


@DISCOS
@pytest.mark.parametrize("paso", ["guardar", "colocar"])
async def test_recuperar_tambien_se_corta(t, url_bd, monkeypatch, paso, otro_disco):  # noqa: F811
    """R12. Vuelve a llegar un tebeo que faltaba y el proceso muere mientras lo recupera."""
    sid, wid, origen = await pedido(t)
    contenido = origen.read_bytes()
    await r.ciclo(t)
    antes = await r.fichas(t)
    Path(next(iter(antes))).unlink()
    origen.write_bytes(contenido)
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)
        async with t.fabrica() as s:
            await Importer(s)._comprobar_biblioteca()
            await s.commit()
    await r.cortar(t, url_bd, paso, otro_disco=otro_disco)

    await r.ciclo(t)

    await t.ha_entrado(sid, wid)
    await r.cuadra(t, 1)
    assert await r.fichas(t) == antes


async def test_discos_ausentes_siguen_frenando(t, monkeypatch):
    """R7. Si la biblioteca aparece vacía no se marca ni se recupera nada: puede ser un disco sin montar."""
    await t.serie()
    originales = [cbz(t.general / f"Zorvak {n:03d} (2011).cbz") for n in range(1, 11)]
    contenido = originales[0].read_bytes()
    await r.ciclo(t)
    antes = await r.fichas(t)
    assert len(antes) == 10
    aparte = t.lib.rename(t.lib.with_name("desmontada"))
    t.lib.mkdir()
    originales[0].write_bytes(contenido)
    r.separar_discos(monkeypatch.setattr, t.lib)

    informe = await r.ciclo(t)

    assert informe.comprobacion.bajas_omitidas and informe.disappeared == []
    assert informe.imported == [] and originales[0].exists()
    t.lib.rmdir()
    aparte.rename(t.lib)
    assert await r.fichas(t) == antes
