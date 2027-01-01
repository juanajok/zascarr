# ruff: noqa: E501, F811
"""BL-EXT1 con Postgres y ficheros reales: lo que tiene la extensión en mayúsculas entra, y entra sin renombrarlo.

Especificación: `docs/design/especificacion-BL-EXT1.md`. Títulos y datos inventados."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import select

from tests._int9_pg import Taller, cbz
from tests.test_asociar_fuente_b_pg import entorno_base  # noqa: F401  (fixtures compartidas)
from tests.test_b23_flujo_pg import entorno, url_bd  # noqa: F401
from tests.test_conversion_pg import SECRETO, _EntornoConversion, _montar
from tests.test_rescan_biblioteca_pg import _filas, _nuevo, _rescan, mundo  # noqa: F401
from zascarr.models import File, FileFormat
from zascarr.services.conversion import ConversionDeArchivo

pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL (Postgres real)")]


@pytest.mark.parametrize(("ext", "formato"), [(".CBR", FileFormat.CBR), (".Cbz", FileFormat.CBZ)])
async def test_importa_una_descarga_con_la_extension_en_mayusculas(entorno, ext, formato):
    t = Taller(entorno)
    sid = await t.serie()
    origen = t.transmission / f"Zorvak #05{ext}"
    if formato is FileFormat.CBR:
        origen.parent.mkdir(parents=True, exist_ok=True)
        origen.write_bytes(b"Rar!\x1a\x07\x00" + b"zorvak" * 500)
    else:
        cbz(origen)

    informe = await t.ciclo()

    f = await t.unico()
    assert informe.files_scanned == 1 and not origen.exists()
    assert f.en == ("Zorvak", 2011, "5") and len(await t.numeros(sid, "5")) == 1
    assert f.ruta.suffix == ext                                         # R5: no se renombra la extensión
    async with t.fabrica() as s:
        assert (await s.execute(select(File.file_format).where(File.file_path == str(f.ruta)))).scalar_one() is formato


async def test_actualizar_registra_la_extension_en_mayusculas_en_su_sitio(mundo):
    await _rescan(mundo)
    antes = await _filas(mundo)
    ruta = _nuevo(mundo, "Zorvak 07.CBZ", "mayusculas")

    informe = await _rescan(mundo)

    despues = await _filas(mundo)
    assert set(despues) - set(antes) == {str(ruta)}
    assert informe.nuevos_registrados + informe.nuevos_a_revisar == 1
    assert despues[str(ruta)].file_format is FileFormat.CBZ and despues[str(ruta)].file_name == "Zorvak 07.CBZ"
    assert ruta.read_bytes() == mundo.contenido[ruta]                   # ni movido ni tocado
    await _rescan(mundo)
    assert set(await _filas(mundo)) == set(despues)                     # y repetir no lo duplica


async def test_cambiar_la_caja_de_la_extension_conserva_la_ficha(mundo):
    ruta = _nuevo(mundo, "Zorvak 08.cbz", "caja")
    await _rescan(mundo)
    fila = (await _filas(mundo))[str(ruta)]
    nueva = ruta.rename(ruta.with_suffix(".CBZ"))

    informe = await _rescan(mundo)

    filas = await _filas(mundo)
    assert informe.reenlazados == 1 and str(ruta) not in filas
    assert filas[str(nueva)].id == fila.id and filas[str(nueva)].is_missing is False


async def test_convertir_y_deshacer_una_extension_en_mayusculas(entorno_base, tmp_path):
    sid, fid, ruta, lector = await _montar(entorno_base, tmp_path, nombre="Zorvak 09.CBR")
    ajustes = _EntornoConversion(entorno_base.banco, tmp_path).settings
    async with entorno_base.banco.fabrica() as s:
        servicio = ConversionDeArchivo(s, secret=SECRETO, settings=ajustes, lector=lector)
        assert (await servicio.confirmar((await servicio.previsualizar(sid, fid)).token)).resultado == "convertida"
        assert not ruta.exists() and (tmp_path / "Zorvak 09.cbz").exists()
        deshecho = await servicio.deshacer((await servicio.previsualizar_deshacer(sid, fid)).token)
    assert deshecho.resultado == "revertida"
    async with entorno_base.banco.fabrica() as s:
        f = await s.get(File, fid)
    assert f.file_format is FileFormat.CBR and Path(f.file_path).name == "Zorvak 09.cbr"        # §4.4: vuelve en minúsculas
    assert Path(f.file_path).read_bytes() == b"RAR-falso"
