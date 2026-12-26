# ruff: noqa: E501, F401, F811
"""BL-MATCH3 sobre Postgres real: registros existentes, «Series que faltan» y alta de la otra edición.

Contrato: `docs/design/especificacion-BL-MATCH3.md`. Nombres inventados. Se saltan sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import html
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from tests.test_asistente_confirmar_pg import confirmar
from tests.test_asistente_vinculacion_pg import (  # fixtures y ayudas compartidas
    Pagina,
    _secreto_en_el_asistente,
    archivos,
    cliente,
    entorno,
    estado_de_la_base,
    huella_disco,
    sembrar_issue,
    serie_de_prueba,
    url_bd,
)
from tests.test_bl_int12_fase2_pg import _plano, lista, pedir, q
from tests.test_bl_int12_pg import firmados, ids_de, preparar, pulsar, z
from tests.test_importer_recorrido_de_descargas_pg import un_zip
from zascarr.cli import reclasificar as cli
from zascarr.core.matcher import SeriesMatcher
from zascarr.models import File, FileFormat, Issue
from zascarr.services import reclasificar_pendientes as rp
from zascarr.services.importer import decidir_por_nombre, parsear_nombre
from zascarr.services.library_adopter import AdoptionReport, LibraryAdopter

pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL (Postgres real)")]

VERSION = "sha-de-prueba-m3"
MOTIVO = "La carpeta dice {} y «Zorvak Vol. 2» empieza en 2011. Puede ser otra edición: comprueba la serie antes de organizar."


async def ocultos(entorno, serie, *nombres: str, carpeta: str, titulo="Zorvak Vol. 2", anio=2011, **meta) -> dict:
    """Archivos con serie sugerida y sin número: hoy no salen en «Por revisar»."""
    ids = {}
    async with entorno.banco.fabrica() as s:
        for n in nombres:
            f = File(id=uuid4(), file_path=str(entorno.lib / carpeta / n), file_name=n, file_format=FileFormat.CBZ,
                     metadata_={"match_status": "direct", "match_score": 1.0, "notes": ["issue no registrado"],
                                "candidates": [{"series_id": str(serie), "title": titulo, "start_year": anio, "score": 1.0}], **meta})
            s.add(f)
            ids[n] = f.id
        await s.commit()
    return ids


async def meta_de(entorno, fid) -> dict:
    async with entorno.banco.fabrica() as s:
        return dict((await s.get(File, fid)).metadata_)


async def decidir(entorno, ruta: str):
    r = entorno.lib / ruta
    async with entorno.banco.fabrica() as s:
        return await decidir_por_nombre(
            SeriesMatcher(s), SimpleNamespace(path=r, strong_candidate=False, comic_info=None), parsear_nombre(r)[0])


# ── La regla, donde se guarda ───────────────────────────────────────────────────────────────────

async def test_el_registro_lo_deja_en_por_revisar_con_su_motivo(entorno):  # P5
    await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    ruta = entorno.lib / "Saga/1998/01 - Zorvak #701.cbz"
    un_zip(ruta)
    async with entorno.banco.fabrica() as s:
        await LibraryAdopter(s)._adopt_file(ruta, AdoptionReport(started_at=datetime.now(UTC)))
        await s.commit()
    async with entorno.banco.fabrica() as s:
        fila = (await s.execute(select(File).where(File.file_name == ruta.name))).scalar_one()
    assert fila.issue_id is None and ruta.exists()
    assert fila.metadata_["match_status"] == "unsorted" and fila.metadata_["review_motivo"] == MOTIVO.format(1998)
    assert MOTIVO.format(1998) in html.unescape(await pedir("/ui/pendientes"))


async def test_grapa_mal_frenada_se_puede_asignar_a_mano(entorno):  # P10
    """Una cronología por la época de la historia puede guardar en «1987» una grapa de 2011."""
    serie = await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    ids = await archivos(entorno, *z(1, 2, 3), carpeta="Saga/1987")
    assert (await decidir(entorno, "Saga/1987/Zorvak 01.cbz")).anio_incompatible
    p = await pulsar(await preparar(serie, "Saga/1987"))
    assert firmados(p) == set(map(str, ids.values()))
    await confirmar(p)
    async with entorno.banco.fabrica() as s:
        for fid in ids.values():
            assert (await s.get(File, fid)).issue_id is not None


async def test_vinculados_no_cambian(entorno):  # P11
    serie = await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    issue = await sembrar_issue(entorno.banco, serie, "1")
    await archivos(entorno, "Zorvak 01.cbz", carpeta="Saga/1998", issue_id=issue)
    antes = await estado_de_la_base(entorno.banco)
    r = await rp.reclasificar(entorno.banco.fabrica, version=VERSION, ocultos=True)
    assert r.revisados == 0 and await estado_de_la_base(entorno.banco) == antes


# ── Registros que ya existen ────────────────────────────────────────────────────────────────────

async def _mezcla(entorno) -> tuple[dict, dict]:
    serie = await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    malos = await ocultos(entorno, serie, *z(701, 702), carpeta="Saga/1998")
    buenos = await ocultos(entorno, serie, *z(80, 81), carpeta="Saga/2012")
    buenos |= await ocultos(entorno, serie, *z(82), carpeta="Saga/2010")        # un año: indeterminado
    buenos |= await ocultos(entorno, serie, *z(83), carpeta="Comics/Zorvak")
    return malos, buenos


async def test_reclasificar_ocultos_solo_mueve_los_incompatibles(entorno):  # P12
    malos, buenos = await _mezcla(entorno)
    en_cola = await archivos(entorno, "Zorvak 703.cbz", carpeta="Saga/1998")
    antes = {f: await meta_de(entorno, f) for f in (*buenos.values(), *en_cola.values())}
    disco = huella_disco(entorno.lib)
    r = await rp.reclasificar(entorno.banco.fabrica, version=VERSION, ocultos=True)
    assert (r.revisados, r.por_resultado, r.omitidos, r.errores) == (
        2, {"incompatible_por_anio": 2}, {"omitido:compatible": 4}, 0)
    for fid in malos.values():
        m = await meta_de(entorno, fid)
        assert m["match_status"] == "unsorted" and m["review_motivo"] == MOTIVO.format(1998)
        assert m["candidates"][0]["title"] == "Zorvak Vol. 2"
    assert {f: await meta_de(entorno, f) for f in antes} == antes
    assert huella_disco(entorno.lib) == disco
    async with entorno.banco.fabrica() as s:
        assert all([(await s.get(File, f)).issue_id is None for f in malos.values()])


async def test_reclasificar_ocultos_simula_y_deshace(entorno, monkeypatch, capsys):  # P13
    malos, _buenos = await _mezcla(entorno)
    en_cola = await archivos(entorno, "Zorvak 703.cbz", carpeta="Saga/1998")
    antes = await estado_de_la_base(entorno.banco)
    r = await rp.reclasificar(entorno.banco.fabrica, version=VERSION, ocultos=True, simular=True)
    assert r.solo_lectura and r.por_resultado == {"incompatible_por_anio": 2}
    assert await estado_de_la_base(entorno.banco) == antes

    async def metadatos() -> dict:
        return {f: await meta_de(entorno, f) for f in (*malos.values(), *en_cola.values())}
    # Una reclasificación normal anterior no se deshace con `--deshacer --ocultos`.
    await rp.reclasificar(entorno.banco.fabrica, version=VERSION)
    previo = await metadatos()
    assert "reclasificacion" in previo[en_cola["Zorvak 703.cbz"]]
    await rp.reclasificar(entorno.banco.fabrica, version=VERSION, ocultos=True)
    assert await metadatos() != previo
    monkeypatch.setattr(cli, "_fabrica", lambda: entorno.banco.fabrica)
    assert await cli.main_async(["--deshacer", "--ocultos"]) == 0
    assert "restaurados: 2" in capsys.readouterr().out
    assert await metadatos() == previo


async def test_reclasificar_ocultos_por_la_linea_de_ordenes(entorno, monkeypatch, capsys):  # P12, P13
    malos, _ = await _mezcla(entorno)
    monkeypatch.setattr(cli, "_fabrica", lambda: entorno.banco.fabrica)
    monkeypatch.setattr(cli, "_version", lambda: VERSION)
    assert await cli.main_async(["--simular", "--ocultos"]) == 0
    salida = capsys.readouterr().out
    assert "Simulación (no se ha escrito nada)" in salida
    assert "pasan a «Por revisar» porque la serie empezó después: 2" in salida
    assert "el año no contradice su serie: 4" in salida
    assert "Zorvak" not in salida and "Saga" not in salida
    assert (await meta_de(entorno, next(iter(malos.values()))))["match_status"] == "direct"
    assert await cli.main_async(["--ocultos"]) == cli.CODIGO_SIN_ACCION


# ── «Series que faltan» ─────────────────────────────────────────────────────────────────────────

async def test_otra_etapa_sin_boton_de_preparar(entorno):  # P14
    await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    await archivos(entorno, *z(594, 595), carpeta="Saga/1987")
    await archivos(entorno, *z(871), carpeta="Saga/2009")
    p = await lista()
    assert p.titulos("otra_etapa") == ["Zorvak"] and p.titulos("ya_la_tienes") == []
    fila = _plano(p.fila("Zorvak"))
    assert "Tienes «Zorvak Vol. 2» (2011), pero estos archivos están en carpetas de 1987 a 2009. Puede faltarte una edición anterior." in fila
    assert "3 archivos en 2 carpetas" in fila and "Preparar los archivos" not in fila
    assert not any("/vinculacion" in u for u in p.enlaces("Zorvak"))
    assert {q(u)["clave"] for u in p.enlaces("Zorvak")} == {"Saga/1987", "Saga/2009"}
    assert "que no encontramos entre tus series, o que parecen de otra edición." in p.visible


async def test_titulo_mezclado_se_parte_en_dos_filas(entorno):  # P15
    await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    await archivos(entorno, *z(701, 702, 703), carpeta="Saga/1998")
    await archivos(entorno, *z(5), carpeta="Saga/2012")
    p = await lista()
    assert p.titulos("otra_etapa") == ["Zorvak"] and p.titulos("ya_la_tienes") == ["Zorvak"]
    por_estado = {e: _plano(f) for e, f in p.filas}
    assert "3 archivos en 1 carpeta" in por_estado["otra_etapa"] and "de 1998." in por_estado["otra_etapa"]
    assert "1 archivo en 1 carpeta" in por_estado["ya_la_tienes"] and "«Saga/2012»" in por_estado["ya_la_tienes"]
    # Con menos de 3 incompatibles no hay fila propia: se queda en una sola.
    await archivos(entorno, *z(1, 2, titulo="Mirlena"), carpeta="Saga/1998")
    await archivos(entorno, *z(3, titulo="Mirlena"), carpeta="Saga/2012")
    await serie_de_prueba(entorno, "Mirlena", 2011)
    p = await lista()
    assert [e for e, f in p.filas if ">Mirlena</h" in f] == ["ya_la_tienes"]


@pytest.mark.parametrize(("carpeta", "comienzo", "avisa"), [
    ("Saga/2012", 2011, False), ("Comics/Zorvak (2011)", 2011, False),
    ("Comics/Zorvak", 2011, True), ("Saga/2010", 2011, True), ("Saga/2012", None, True),
    ("Comics/Zorvak (2019)", 2011, True),                   # el «(año)» es el comienzo de OTRA serie
])
async def test_por_confirmar_y_compatible(entorno, carpeta, comienzo, avisa):  # P16
    await serie_de_prueba(entorno, "Zorvak", comienzo)
    await archivos(entorno, *z(1, 2, 3), carpeta=carpeta)
    p = await lista()
    fila = _plano(p.fila("Zorvak"))
    assert p.titulos("ya_la_tienes") == ["Zorvak"] and "Preparar los archivos para «Zorvak»" in fila
    nombre = "«Zorvak» (2011)" if comienzo else "«Zorvak»"
    aviso = f"Tienes {nombre}. Por el año no se puede saber si es la misma edición: compruébalo."
    assert (aviso in fila) is avisa


async def test_recopilatorio_de_la_lista_no_es_otra_etapa(entorno):  # P8
    await serie_de_prueba(entorno, "Zorvak", 2020)
    await archivos(entorno, *[f"Zorvak [Facsímil] {n:02}.cbz" for n in (1, 2, 3)], carpeta="Saga/1987")
    assert (await lista()).titulos("otra_etapa") == []


# ── Dar de alta la edición que falta ────────────────────────────────────────────────────────────

async def test_alta_de_la_edicion_antigua_no_se_lleva_los_de_la_nueva(entorno):  # P17
    nueva = await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    for n in ("1", "2"):
        await sembrar_issue(entorno.banco, nueva, n)
    antigua = await serie_de_prueba(entorno, "Zorvak", 1938)
    for ruta in ("Comics/Zorvak Vol. 2 (2011)/Zorvak #1.cbz", "Comics/Zorvak (2011)/Zorvak #1.cbz", "Descargas/Zorvak #1 (2011).cbz"):
        assert (await decidir(entorno, ruta)).series_id == nueva, ruta
    for ruta in ("Saga/1998/01 - Zorvak #701.cbz", "Saga/2010/01 - Zorvak #890.cbz"):
        r = await decidir(entorno, ruta)
        assert r.series_id is None and {c.series_id for c in r.candidates} == {nueva, antigua}, ruta
    await sembrar_issue(entorno.banco, antigua, "701")
    assert (await decidir(entorno, "Saga/1998/01 - Zorvak #701.cbz")).series_id == antigua


async def test_un_titulo_que_ya_dice_su_volumen_no_compite(entorno):  # P17
    segundo = await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    await serie_de_prueba(entorno, "Zorvak Vol. 1", 1938)
    await serie_de_prueba(entorno, "Zorvak Anual", 2012)
    async with entorno.banco.fabrica() as s:
        assert [h.series_id for h in await SeriesMatcher(s).find_series("Zorvak Vol. 2")] == [segundo]
        assert {h.title for h in await SeriesMatcher(s).find_series("Zorvak")} >= {"Zorvak Vol. 1", "Zorvak Vol. 2"}
        assert all(h.score < 1 for h in await SeriesMatcher(s).find_series("Zorvak") if h.title == "Zorvak Anual")


async def test_el_volumen_de_la_carpeta_de_otra_serie_no_decide(entorno):  # P17b
    """Mecanismo: al competir las hermanas, el «Vol. 1» de la carpeta de un evento elegía la edición de 1938."""
    actual = await serie_de_prueba(entorno, "Zorvak", 2011)
    primera = await serie_de_prueba(entorno, "Zorvak Vol. 1", 1938)
    issue = await sembrar_issue(entorno.banco, actual, "9")
    r = await decidir(entorno, "Comics/Mirlena Vol. 1/Zorvak #09.cbz")
    assert (r.series_id, r.issue_id) == (actual, issue)
    for carpeta in ("Comics/Zorvak Vol. 1", "Comics/Zorvak/Vol. 1", "Comics/1938 Zorvak Vol 01 (Incompleto)"):
        assert (await decidir(entorno, f"{carpeta}/Zorvak #09.cbz")).series_id == primera, carpeta


async def test_recorrido_incompatible_alta_y_vinculo(entorno):  # P18
    nueva = await serie_de_prueba(entorno, "Zorvak Vol. 2", 2011)
    await sembrar_issue(entorno.banco, nueva, "1")
    ids = await ocultos(entorno, nueva, *z(701, 702, 703), carpeta="Saga/1998")
    for n in ids:                                             # el asistente comprueba que siguen en el disco
        (entorno.lib / "Saga/1998").mkdir(parents=True, exist_ok=True)
        (entorno.lib / "Saga/1998" / n).write_bytes(b"contenido" + n.encode())
    assert (await lista()).titulos() == []                    # ocultos: ni aquí ni en «Por revisar»
    await rp.reclasificar(entorno.banco.fabrica, version=VERSION, ocultos=True)
    p = await lista()
    assert p.titulos("otra_etapa") == ["Zorvak"]
    [elegir] = p.enlaces("Zorvak")
    assert q(elegir)["consulta"] == "Zorvak" and "Zorvak" in await pedir(elegir)
    antigua = await serie_de_prueba(entorno, "Zorvak", 1938)
    p = await lista()
    assert p.titulos("otra_etapa") == [] and p.titulos("ya_la_tienes") == ["Zorvak"]
    assert "Tienes 2 series con este título." in _plano(p.fila("Zorvak"))
    pagina = await pulsar(await preparar(antigua, "Saga/1998"))
    assert firmados(pagina) == ids_de(ids, z(701, 702, 703))
    await confirmar(pagina)
    async with entorno.banco.fabrica() as s:
        for fid in ids.values():
            assert (await s.get(Issue, (await s.get(File, fid)).issue_id)).series_id == antigua
    assert (await lista()).filas == []
