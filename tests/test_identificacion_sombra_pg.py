# ruff: noqa: E501, F811
"""BL-INT8, fase de diagnóstico, con Postgres y el matcher real. Contrato: `docs/design/especificacion-BL-INT8.md`. Nombres sintéticos."""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from tests.test_descubrimiento_grupo_pg import url_bd  # noqa: F401
from tests.test_revision_carpetas_pg import BIB, Banco, archivo
from zascarr import database
from zascarr.cli import interpretar as cli
from zascarr.core.identificacion_sombra import Causa, Subcausa
from zascarr.core.matcher import SeriesMatcher
from zascarr.models import Issue, IssueFormat
from zascarr.services import identificacion_sombra as servicio
from zascarr.services.importer import decidir_por_nombre, parsear_nombre

pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere PostgreSQL real")]


@pytest.fixture
async def banco(url_bd, monkeypatch):
    b = Banco(url_bd)
    await b.limpiar()
    monkeypatch.setattr(database, "async_session_factory", b.fabrica)
    yield b
    await b.limpiar()
    await b.cerrar()


async def numeros(b: Banco, sid: UUID, *ns: str | None, formato=IssueFormat.SINGLE_ISSUE) -> list[UUID]:
    filas = [Issue(id=uuid4(), series_id=sid, issue_number=n, format=formato) for n in ns]
    async with b.fabrica() as s:
        s.add_all(filas)
        await s.commit()
    return [f.id for f in filas]


async def medir(b: Banco):
    async with b.fabrica() as db:
        await db.execute(text(cli.SENTENCIA_INSTANTANEA))
        m = await servicio.medir(db, biblioteca=BIB)
        await db.rollback()
    return m


async def causas(b: Banco, **por_nombre: str) -> dict[str, tuple]:
    fs = {k: archivo(ruta) for k, ruta in por_nombre.items()}
    await b.sembrar(*fs.values())
    por_id = {f.id: f for f in (await medir(b)).fichas}
    return {k: (por_id[str(f.id)].causa, por_id[str(f.id)].sub) for k, f in fs.items()}


async def test_a_es_la_decision_del_importador(banco):  # P1
    sid = await banco.serie("Zorvak", 2001)
    await numeros(banco, sid, "1", "2")
    rutas = ["Comics/Zorvak (2001)/Zorvak #1.cbz", "Comics/Zorvak (2001)/Zorvak #9.cbz", "Comics/Quendel/Quendel #1.cbz"]
    fs = [archivo(r) for r in rutas]
    await banco.sembrar(*fs)
    por_id = {f.id: f for f in (await medir(banco)).fichas}
    for f in fs:
        ruta = Path(f.file_path)
        async with banco.fabrica() as db:
            r = await decidir_por_nombre(SeriesMatcher(db), SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None), parsear_nombre(ruta)[0])
        assert por_id[str(f.id)].firma == servicio.firma(r)


async def test_a_repetida_coincide_con_otro_orden_y_otro_plan(banco):  # P2
    for t in ("Zorvak", "Zorvak Kids", "Quendel"):
        await numeros(banco, await banco.serie(t, 2001), "1", "2")
    await banco.sembrar(*(archivo(f"Comics/{t}/{t} #{n}.cbz") for t in ("Zorvak", "Zorvak Kids", "Quendel") for n in (1, 2, 3)))
    banco.sentencias.clear()
    m = await medir(banco)
    assert m.informe["inestables"]["archivos"] == 0 and all(f.estable for f in m.fichas)
    assert any("enable_indexscan" in s and "off" in s.lower() for s in banco.sentencias)
    assert any("enable_indexscan" in s and "default" in s.lower() for s in banco.sentencias)


async def test_cada_pasada_repite_sus_consultas_sin_repetirlas_por_archivo(banco):  # P41
    await numeros(banco, await banco.serie("Zorvak", 2001), "1")
    await banco.sembrar(*(archivo(f"Comics/Zorvak/Zorvak #{n}.cbz") for n in range(1, 6)))
    banco.sentencias.clear()
    await medir(banco)
    exactas = [s for s in banco.sentencias if "OR f_title_norm" in s]
    assert len(exactas) == 2                                                   # una por pasada: la segunda no reutiliza la primera


async def test_un_error_sql_no_invalida_los_demas(banco, monkeypatch):  # P42 (§3.1: errores aislados)
    await numeros(banco, await banco.serie("Zorvak", 2001), "1")
    await banco.sembrar(archivo("Comics/Quendel/Quendel #1.cbz"), archivo("Comics/Zorvak/Zorvak #1.cbz"))
    real = SeriesMatcher.find_alias

    async def rota(self, titulo):
        if titulo == "Quendel":
            await self.db.execute(text("SELECT 1/0"), {})
        return await real(self, titulo)
    monkeypatch.setattr(SeriesMatcher, "find_alias", rota)
    m = await medir(banco)
    assert {(f.causa, f.sub) for f in m.fichas} == {(Causa.SIN_CLASIFICAR, Subcausa.ERROR), (Causa.IDENTIFICADO, None)}


async def test_un_archivo_inestable_sale_de_la_comparacion(banco, monkeypatch):  # P3
    await numeros(banco, await banco.serie("Zorvak", 2001), "1")
    await banco.sembrar(archivo("Comics/Zorvak/Zorvak #1.cbz"), archivo("Comics/Zorvak/Zorvak #7.cbz"))
    real, vistas = servicio.decidir_por_nombre, []

    async def cambiante(matcher, tr, parsed):
        r = await real(matcher, tr, parsed)
        vistas.append(parsed.issue_number)
        if vistas.count("7") == 2 and parsed.issue_number == "7":
            r.series_id = None
        return r
    monkeypatch.setattr(servicio, "decidir_por_nombre", cambiante)
    i = (await medir(banco)).informe
    assert i["inestables"]["archivos"] == 1 and sum(x["archivos"] for x in i["causas"].values()) == 1


async def test_corte_empatado_se_cuenta(banco):  # P4
    for letra in "abcdef":
        await banco.serie(f"Zorvakiano Eterno {letra}", 2001)
    await banco.sembrar(archivo("Comics/Z/Zorvakiano Eterno #1.cbz"), archivo("Comics/Q/Quendel #1.cbz"))
    assert (await medir(banco)).informe["corte_empatado"] == {"titulos": 1, "archivos": 1}


async def test_causas_reales_del_matcher(banco):  # P5
    zorvak = await banco.serie("Zorvak", 2001)
    await numeros(banco, zorvak, "1", "2")
    await numeros(banco, zorvak, "5", formato=IssueFormat.OMNIBUS)
    for anio in (1990, 2010):
        await numeros(banco, await banco.serie("Brumalia", anio), "1")
    r = await causas(
        banco, si="Comics/Zorvak/Zorvak #1.cbz", falta="Comics/Zorvak/Zorvak #9.cbz", formato="Comics/Zorvak/Zorvak #5.cbz",
        ninguna="Comics/Quendel/Quendel #1.cbz", empate="Comics/Varios/Brumalia #1.cbz", sin_numero="Comics/Zorvak/Zorvak.cbz",
        anual="Comics/Zorvak/Zorvak Annual #1.cbz")
    assert {k: v[0] for k, v in r.items()} == {
        "si": Causa.IDENTIFICADO, "falta": Causa.SERIE_SIN_ESE_NUMERO, "formato": Causa.FORMATO_INCOMPATIBLE,
        "ninguna": Causa.SIN_SERIE_CANDIDATA, "empate": Causa.VARIAS_EDICIONES, "sin_numero": Causa.INFORMACION_INSUFICIENTE,
        "anual": Causa.NUMERACION_INCOMPATIBLE}
    assert r["anual"][1] is Subcausa.ACREDITADA and r["sin_numero"][1] is Subcausa.SIN_NUMERO


async def test_titulo_quiza_mal_leido_no_afirma_el_titulo(banco):  # P7
    await numeros(banco, await banco.serie("Zorvak", 2001), "1")
    await banco.sembrar(archivo("Comics/Zorvak (2001)/Equipo Quendel presenta #1.cbz"))
    m = await medir(banco)
    f = m.fichas[0]
    assert f.causa is Causa.TITULO_QUIZA_MAL_LEIDO and f.serie is None        # sospecha: no propone serie
    assert "zorvak" not in json.dumps(m.informe).lower()


async def test_obra_entera_posible_no_propone_destino(banco):  # P9
    await numeros(banco, await banco.serie("Zorvak", 2001), None)
    await numeros(banco, await banco.serie("Quendel", 2001), None, "1")
    await banco.sembrar(archivo("Comics/Zorvak/Zorvak.cbz"), archivo("Comics/Quendel/Quendel.cbz"))
    m = await medir(banco)
    assert m.informe["obra_entera_posible"]["archivos"] == 1
    assert {f.causa for f in m.fichas} == {Causa.INFORMACION_INSUFICIENTE}


async def test_poblacion_sin_desaparecidos_ni_ignorados(banco):  # P31
    sid = await banco.serie("Zorvak", 2001)
    (uno,) = await numeros(banco, sid, "1")
    falta = archivo("Comics/Zorvak/Zorvak #4.cbz")
    falta.is_missing = True
    await banco.sembrar(archivo("Comics/Zorvak/Zorvak #1.cbz", issue_id=uno), archivo("Comics/Zorvak/Zorvak #2.cbz"),
                        archivo("Comics/Zorvak/Zorvak #3.cbz", descartado=True), falta)
    i = (await medir(banco)).informe
    assert (i["pendientes"]["archivos"], i["vinculados"]["archivos"]) == (1, 1)
    assert i["contraste"]["resto"]["mismo_numero"] == 1


async def _sembrar_consola(banco) -> list[str]:
    await numeros(banco, await banco.serie("Zorvak", 2001), "1")
    fs = [archivo(f"Comics/Quendel Secreto/Quendel Secreto #{n}.cbz") for n in (1, 2, 3)] + [archivo("Comics/Zorvak/Zorvak #1.cbz")]
    await banco.sembrar(*fs)
    return [str(f.id) for f in fs]


async def _consola(*args: str) -> int:
    return await cli.ejecutar(cli.construir_parser().parse_args(list(args)))


async def test_no_escribe_nada_y_termina_en_rollback(banco):  # P28
    await _sembrar_consola(banco)
    banco.sentencias.clear()
    assert await _consola("--registrados", "--sombra") == 0
    assert banco.sentencias[0] == cli.SENTENCIA_INSTANTANEA
    verbos = {s.lstrip().split()[0].upper() for s in banco.sentencias}
    assert verbos <= {"SELECT", "SET", "SAVEPOINT", "RELEASE", "ROLLBACK", "WITH"}


async def test_la_salida_no_lleva_nombres_rutas_ni_titulos(banco, capsys, tmp_path):  # P29
    ids = await _sembrar_consola(banco)
    casos = tmp_path / "casos.json"
    await _consola("--registrados", "--sombra", "--casos", str(casos))
    consola, privado = capsys.readouterr().out.lower(), casos.read_text().lower()
    for salida in (consola, privado):
        assert not any(x in salida for x in ("quendel", "zorvak", "secreto", "/comics", BIB.lower(), ".cbz"))
    assert not any(i in consola for i in ids)
    assert "sin serie candidata" in consola and "acumulado" in consola


async def test_casos_se_crea_con_0600_y_no_pisa_un_fichero(banco, tmp_path):  # P30
    ids = await _sembrar_consola(banco)
    casos = tmp_path / "casos.json"
    anterior = os.umask(0)
    try:
        assert await _consola("--registrados", "--sombra", "--casos", str(casos)) == 0
    finally:
        os.umask(anterior)
    assert stat.S_IMODE(casos.stat().st_mode) == 0o600
    datos = json.loads(casos.read_text())
    assert {c["id"] for c in datos["casos"]} == set(ids)
    assert set(datos["casos"][0]) == {"id", "causa", "subcausa", "estable", "lectura_adicional", "en_interfaz", "grupo"}
    antes = casos.read_bytes()
    banco.sentencias.clear()
    assert await _consola("--registrados", "--sombra", "--casos", str(casos)) == 2
    assert casos.read_bytes() == antes and not banco.sentencias                # se niega antes de medir


@pytest.mark.parametrize("args", [["--sombra", "--carpeta", "/x"], ["--registrados"], ["--casos", "/x", "--registrados"], ["--registrados", "--sombra", "--contrastar"]])
async def test_opciones_incompatibles_se_rechazan(args):  # §3.1
    with pytest.raises(SystemExit):
        cli.construir_parser().parse_args(args)


async def test_las_opciones_actuales_no_cambian_su_salida(banco, capsys, tmp_path):  # P33
    (tmp_path / "Zorvak #1.cbz").touch()
    await numeros(banco, await banco.serie("Zorvak", 2001), "1")
    args = cli.construir_parser().parse_args(["--carpeta", str(tmp_path), "--contrastar"])
    cli.imprimir(await cli.medir(args))
    directo = capsys.readouterr().out
    assert await cli.ejecutar(args) == 0
    assert capsys.readouterr().out == directo and directo.startswith(cli.TEXTO_ENTRADA)
