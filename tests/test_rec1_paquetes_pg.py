# ruff: noqa: E501
"""BL-REC1, R16 y R17: los paquetes comparten el cerrojo del ciclo, y convertir al importar convierte.

Especificación: `docs/design/especificacion-BL-REC1.md` §4 y §7."""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text

from tests import _rec1_pg as r
from tests._int9_pg import Taller, cbz
from tests.test_b23_flujo_pg import entorno, url_bd  # noqa: F401  (fixtures compartidas)
from zascarr.models import PaqueteEstado, PaqueteOperacion
from zascarr.services import comprobacion_disco, conversion
from zascarr.services import paquetes_publicacion as pub

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]


@pytest.fixture
def t(entorno, monkeypatch) -> Taller:  # noqa: F811
    taller = Taller(entorno)
    taller.transmission.mkdir()
    monkeypatch.setattr(pub, "get_settings", lambda: taller.ajustes)
    return taller


async def paquete(t, *nombres: str) -> PaqueteOperacion:
    """Un paquete ya extraído y verificado, a falta de publicarlo."""
    temporal = t.lib.parent / f"extraido-{uuid4().hex[:6]}"
    items = [{"nombre": n, "bytes": cbz(temporal / n).stat().st_size, "sha256": "a" * 64,
              "estado": "verificado"} for n in nombres]
    async with t.fabrica() as s:
        op = PaqueteOperacion(
            id=uuid4(), estado=PaqueteEstado.VERIFICADO, temp_dir=str(temporal), items=items,
            paquete_clave=uuid4().hex, paquete_path=str(t.transmission / "Lote de Zorvak.zip"),
            paquete_dev=1, paquete_ino=1, paquete_size=1, paquete_mtime_ns=1, firma=uuid4().hex[:10])
        s.add(op)
        await s.commit()
        return op


async def publicar(t, op_id) -> PaqueteOperacion:
    async with t.fabrica() as s:
        return await pub.publicar_e_importar(s, op_id)


@asynccontextmanager
async def ciclo_en_marcha(t):
    async with t.fabrica() as s:
        conexion = await s.bind.connect()
        await conexion.execute(text("SELECT pg_advisory_lock(326, 2)"))
        try:
            yield
        finally:
            await conexion.execute(text("SELECT pg_advisory_unlock(326, 2)"))
            await conexion.close()


async def test_paquete_espera_a_que_acabe_el_ciclo(t):
    """R16. Mientras espera no publica nada: el ciclo no puede ver los archivos y adelantarse."""
    await t.serie()
    op = await paquete(t, "Zorvak 003 (2011).cbz")
    async with ciclo_en_marcha(t):
        tarea = asyncio.create_task(publicar(t, op.id))
        await asyncio.sleep(.6)
        assert not tarea.done() and list(t.transmission.rglob("*.cbz")) == []
    assert (await asyncio.wait_for(tarea, 30)).estado is PaqueteEstado.IMPORTADO
    await r.cuadra(t, 1)


async def test_paquete_y_ciclo_a_la_vez(t):
    await t.serie()
    op = await paquete(t, *(f"Zorvak {n:03d} (2011).cbz" for n in range(1, 9)))
    tarea = asyncio.create_task(publicar(t, op.id))
    while not tarea.done():                                     # un ciclo detrás de otro mientras se publica
        await comprobacion_disco.ejecutar_automatico(t.fabrica)
        await asyncio.sleep(.02)
    publicado = await tarea
    assert publicado.estado is PaqueteEstado.IMPORTADO
    assert {i["resultado"] for i in publicado.items} == {"importado"}
    await r.cuadra(t, 8)


async def test_paquete_con_un_archivo_que_falla(t):
    """El fallo de un tebeo no impide leer el resultado de los demás ni reintentar el paquete."""
    await t.serie()
    op = await paquete(t, "Zorvak 003 (2011).cbz", "Zorvak 004 (2011).cbz")
    async with t.fabrica() as s:
        await s.execute(text(
            "CREATE FUNCTION rec1_paquete() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN "
            "IF NEW.file_name LIKE '%003%' THEN RAISE EXCEPTION 'no'; END IF; RETURN NEW; END $$"))
        await s.execute(text("CREATE TRIGGER rec1_paquete BEFORE INSERT ON files FOR EACH ROW "
                             "EXECUTE FUNCTION rec1_paquete()"))
        await s.commit()
    try:
        op = await publicar(t, op.id)
    finally:
        async with t.fabrica() as s:
            await s.execute(text("DROP FUNCTION rec1_paquete() CASCADE"))
            await s.commit()
    assert [i["resultado"] for i in op.items] == ["error", "importado"]
    assert op.estado is PaqueteEstado.ERROR and op.error_codigo == "importacion"
    await r.cuadra(t, 1)


async def test_paquete_que_no_consigue_el_cerrojo(t, monkeypatch):
    monkeypatch.setattr(pub, "ESPERA_MAXIMA_CICLO_S", .3, raising=False)
    op = await paquete(t, "Zorvak 003 (2011).cbz")
    async with ciclo_en_marcha(t):
        with pytest.raises(pub.PaquetePublicacionError):
            await publicar(t, op.id)
    async with t.fabrica() as s:
        op = await s.get(PaqueteOperacion, op.id)
    assert op.estado is PaqueteEstado.ERROR and op.error_codigo == "importacion"
    assert op.error_mensaje == "La importación no terminó correctamente; se puede reintentar."
    assert list(t.transmission.rglob("*.cbz")) == [] and Path(op.temp_dir).is_dir()


@pytest.mark.parametrize("via", ["ciclo", "paquete"])
async def test_convertir_en_el_ciclo(t, via):
    """R17. El CBR acaba en CBZ y el informe, la ficha y el disco dicen lo mismo."""
    t.ajustes.import_convert_cbr = True
    await t.serie()
    nombre = "Zorvak 003 (2011).cbr"
    if via == "ciclo":
        origen = cbz(t.general / nombre)
        informe = await comprobacion_disco.ejecutar_automatico(t.fabrica)
        assert informe.errors == [] and not origen.exists()
        assert informe.imported[0].endswith("Zorvak #003.cbz")
    else:
        assert (await publicar(t, (await paquete(t, nombre)).id)).estado is PaqueteEstado.IMPORTADO
    assert r.visibles(t) == ["Comics/Zorvak (2011)/Zorvak #003.cbz"]
    await r.cuadra(t, 1)


async def test_si_la_conversion_falla_se_queda_el_cbr(t, monkeypatch):
    """R17. La conversión se deshace sola y no cuenta como un fallo al importar."""
    t.ajustes.import_convert_cbr = True
    await t.serie()
    cbz(t.general / "Zorvak 003 (2011).cbr")
    cbz(t.general / "Zorvak 004 (2011).cbz")

    def falla(*_a):
        raise OSError("fallo inventado")

    monkeypatch.setattr(conversion, "_publicar_sin_sobrescribir", falla)
    informe = await comprobacion_disco.ejecutar_automatico(t.fabrica)

    assert informe.errors == [] and len(informe.imported) == 2
    assert r.visibles(t) == ["Comics/Zorvak (2011)/Zorvak #003.cbr", "Comics/Zorvak (2011)/Zorvak #004.cbz"]
    await r.cuadra(t, 2)
