# ruff: noqa: E501
"""BL-ASIG1 §3: recuperar los números que un tomo único perdió al organizar (Postgres y ficheros reales).

Contrato: `docs/design/especificacion-BL-ASIG1.md`. El estado de partida es el que se leyó en la instalación real:
operación `confirmada`, archivo en su destino, publicación SIN número y el original todavía en su carpeta.
"""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from tests._pg import bd_efimera_sync, migrar_a_head
from tests._raices_pg import allowlist
from tests.test_asignacion_servicio_pg import Mundo, hacer_cbz
from zascarr.models import File, FileFormat, Issue, IssueFormat, Series, SeriesKind

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")
SECRETO = "clave-de-prueba-de-32-caracteres!"


@pytest.fixture(scope="module")
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def mundo(url_bd, tmp_path, monkeypatch):
    m = await Mundo(url_bd, tmp_path).sembrar()
    allowlist(monkeypatch, m.lib)
    yield m
    await m.cerrar()


async def _ejecutar(mundo, sql: str, **p):
    async with mundo.fabrica() as s:
        await s.execute(text(sql), p)
        await s.commit()


async def _archivo(mundo, nombre: str, marca: str) -> tuple[UUID, Path]:
    ruta = mundo.lib / "Superman" / "2008" / nombre
    contenido = hacer_cbz(ruta, marca)
    async with mundo.fabrica() as s:
        f = File(id=uuid4(), file_path=str(ruta), file_name=nombre, file_format=FileFormat.CBZ,
                 file_size_bytes=len(contenido), metadata_={"match_status": "unsorted"})
        s.add(f)
        await s.commit()
        return f.id, ruta


def _no_borra(_ruta):
    raise OSError("no se retira")


async def _afectar(mundo, numeros=("672", "670"), *, tomo=True):
    """Deja la serie como la dejaba el defecto. Devuelve los originales por número."""
    originales, ids = {}, []
    for n, numero in enumerate(numeros):
        fid, ruta = await _archivo(mundo, f"{n:02d} - Superman #{numero}.cbz", chr(ord("b") + n))
        r = await mundo.servicio(borrar=_no_borra).asignar(fid, mundo.serie_id, numero)
        assert r.estado == "asignado_limpieza_pendiente", r.motivo
        ids.append(fid)
        originales.setdefault(numero, []).append(ruta)
    # Cada operación tenía su propia publicación sin número: también las que comparten número.
    async with mundo.fabrica() as s:
        for fid in ids:
            i = Issue(series_id=mundo.serie_id, issue_number=None, format=IssueFormat.GRAPHIC_NOVEL,
                      locked_fields=["series_id", "issue_number"])
            s.add(i)
            await s.flush()
            await s.execute(text("UPDATE files SET issue_id = :i WHERE id = :f"), {"i": i.id, "f": fid})
        await s.execute(text("DELETE FROM issues WHERE series_id = :s AND issue_number IS NOT NULL"),
                        {"s": mundo.serie_id})
        if tomo:     # el tomo con el que se creó la serie: sin número a propósito y sin operación
            i = Issue(series_id=mundo.serie_id, issue_number=None, title="DOOMSDAY",
                      format=IssueFormat.GRAPHIC_NOVEL, locked_fields=["series_id"])
            s.add(i)
            await s.flush()
            await s.execute(text("UPDATE files SET issue_id = :i WHERE id = :f"),
                            {"i": i.id, "f": mundo.file_id})
        await s.execute(text("UPDATE series SET kind = 'one_shot' WHERE id = :s"), {"s": mundo.serie_id})
        await s.commit()
    return originales


async def _foto(mundo):
    async with mundo.fabrica() as s:
        issues = (await s.execute(text(
            "SELECT issue_number, format::text, title FROM issues WHERE series_id = :s "
            "ORDER BY issue_number NULLS LAST"), {"s": mundo.serie_id})).all()
        ops = [o for (o,) in (await s.execute(text(
            "SELECT estado::text FROM asignacion_operaciones ORDER BY creada"))).all()]
        serie = await s.get(Series, mundo.serie_id)
    return SimpleNamespace(issues=[tuple(i) for i in issues], ops=ops, kind=serie.kind)


async def _previa(mundo):
    from zascarr.services.recuperar_numeros import RecuperacionDeNumeros
    async with mundo.fabrica() as s:
        return await RecuperacionDeNumeros(s, secret=SECRETO).previsualizar(mundo.serie_id)


async def _confirmar(mundo, token):
    from zascarr.services.recuperar_numeros import RecuperacionDeNumeros
    async with mundo.fabrica() as s:
        return await RecuperacionDeNumeros(s, secret=SECRETO).confirmar(mundo.serie_id, token)


async def test_reiniciar_no_borra_originales_con_el_numero_perdido(mundo):
    originales = await _afectar(mundo)
    resultados = await mundo.servicio().reconciliar()
    assert [r.estado for r in resultados] == ["reparacion_pendiente"] * 2
    assert all(r.exists() for rutas in originales.values() for r in rutas)
    assert (await _foto(mundo)).ops == ["confirmada"] * 2


async def test_detecta_solo_operaciones_confirmadas_con_publicacion_sin_numero(mundo):
    from zascarr.services.recuperar_numeros import contar_afectados
    await _afectar(mundo, ("672", "670", "669", "668"))

    async def cuantos():
        async with mundo.fabrica() as s:
            return await contar_afectados(s, mundo.serie_id)

    assert await cuantos() == 4                       # el tomo sin operación no cuenta
    await _ejecutar(mundo, "UPDATE asignacion_operaciones SET estado = 'limpiada' WHERE issue_number = '672'")
    assert await cuantos() == 3
    await _ejecutar(mundo, "UPDATE files SET file_path = '/otra/ruta.cbz' WHERE id = "
                           "(SELECT file_id FROM asignacion_operaciones WHERE issue_number = '670')")
    assert await cuantos() == 2
    await _ejecutar(mundo, "UPDATE issues SET issue_number = '669' WHERE id = (SELECT f.issue_id FROM files f "
                           "JOIN asignacion_operaciones o ON o.file_id = f.id WHERE o.issue_number = '669')")
    assert await cuantos() == 1
    async with mundo.fabrica() as s:
        otra = Series(title="Otra serie")
        s.add(otra)
        await s.flush()
        await s.execute(text("UPDATE issues SET series_id = :o WHERE id = (SELECT f.issue_id FROM files f JOIN "
                             "asignacion_operaciones o ON o.file_id = f.id WHERE o.issue_number = '668')"), {"o": otra.id})
        await s.commit()
    assert await cuantos() == 0


async def test_la_vista_previa_no_escribe(mundo):
    originales = await _afectar(mundo)
    antes = await _foto(mundo)
    p = await _previa(mundo)
    assert [a.numero for a in p.elegibles] == ["670", "672"]
    assert p.elegibles[1].original == str(originales["672"][0])
    assert p.elegibles[1].nombre == "Saga del Faro #672.cbz"
    assert p.pasa_a_serie_normal and p.sin_numero == 1 and p.originales == 2
    assert p.bytes == sum(r[0].stat().st_size for r in originales.values())
    assert p.token and p.fuera == []
    assert (await _foto(mundo)) == antes and all(r[0].exists() for r in originales.values())


async def test_un_original_que_ya_no_esta_no_se_cuenta(mundo):
    originales = await _afectar(mundo)
    originales["672"][0].unlink()
    p = await _previa(mundo)
    assert len(p.elegibles) == 2 and p.originales == 1
    assert p.bytes == originales["670"][0].stat().st_size


async def test_confirmar_pone_numero_formato_y_serie_normal(mundo):
    originales = await _afectar(mundo)
    r = await _confirmar(mundo, (await _previa(mundo)).token)
    foto = await _foto(mundo)
    assert r.resultado == "recuperado" and r.recuperados == 2 and len(r.operaciones) == 2
    assert foto.issues == [("670", "single_issue", None), ("672", "single_issue", None),
                           (None, "graphic_novel", "DOOMSDAY")]
    assert foto.kind == SeriesKind.REGULAR
    # Confirmar no borra: los originales se retiran después, por el camino de siempre.
    assert foto.ops == ["confirmada"] * 2 and all(r[0].exists() for r in originales.values())


async def test_un_formato_fijado_a_mano_se_respeta(mundo):
    await _afectar(mundo, ("672",), tomo=False)
    await _ejecutar(mundo, "UPDATE issues SET locked_fields = array_append(locked_fields, 'format')")
    await _confirmar(mundo, (await _previa(mundo)).token)
    assert (await _foto(mundo)).issues == [("672", "graphic_novel", None)]


async def test_si_algo_cambio_desde_la_vista_previa_no_escribe(mundo):
    await _afectar(mundo)
    token = (await _previa(mundo)).token
    await _ejecutar(mundo, "UPDATE asignacion_operaciones SET estado = 'limpiada' WHERE issue_number = '672'")
    antes = await _foto(mundo)
    r = await _confirmar(mundo, token)
    assert r.resultado == "cambio" and r.operaciones == []
    assert (await _foto(mundo)) == antes and antes.kind == SeriesKind.ONE_SHOT


async def test_un_original_que_aparece_despues_de_la_vista_previa_no_se_borra_sin_avisar(mundo):
    """El disco no respondía al abrir la página y no se habló de borrar: confirmar tiene que volver a enseñarlo."""
    originales = await _afectar(mundo, ("672",))
    ruta = originales["672"][0]
    apartado = ruta.with_name("apartado")
    ruta.rename(apartado)
    p = await _previa(mundo)
    assert p.originales == 0
    apartado.rename(ruta)
    assert (await _confirmar(mundo, p.token)).resultado == "cambio"
    assert (await _foto(mundo)).kind == SeriesKind.ONE_SHOT and ruta.exists()


async def test_un_token_de_otra_serie_o_falso_no_escribe(mundo):
    from zascarr.services.recuperar_numeros import PROPOSITO, TokenNoValidoError
    from zascarr.services.tokens_revision import crear_token
    await _afectar(mundo)
    antes = await _foto(mundo)
    bueno = (await _previa(mundo)).token
    ajeno = crear_token(PROPOSITO, str(uuid4()), {"huella": "0" * 64}, SECRETO)
    caducado = crear_token(PROPOSITO, str(mundo.serie_id), {"huella": "0" * 64}, SECRETO, ahora=1.0)
    for token in ("", "x", bueno[:-2], ajeno, caducado):
        with pytest.raises(TokenNoValidoError):
            await _confirmar(mundo, token)
    assert (await _foto(mundo)) == antes


async def test_confirmar_dos_veces_no_cambia_nada(mundo):
    await _afectar(mundo)
    token = (await _previa(mundo)).token
    await _confirmar(mundo, token)
    antes = await _foto(mundo)
    r = await _confirmar(mundo, token)
    assert r.resultado == "nada" and r.operaciones == []
    assert (await _foto(mundo)) == antes
    assert (await _previa(mundo)).token is None


async def test_un_numero_repetido_queda_fuera_con_su_motivo(mundo):
    await _afectar(mundo, ("672", "670", "669", "669"), tomo=False)
    async with mundo.fabrica() as s:
        s.add(Issue(series_id=mundo.serie_id, issue_number="670", format=IssueFormat.SINGLE_ISSUE))
        await s.commit()
    p = await _previa(mundo)
    assert [a.numero for a in p.elegibles] == ["672"]
    assert sorted(a.numero for a in p.fuera) == ["669", "669", "670"]
    r = await _confirmar(mundo, p.token)
    assert r.recuperados == 1
    assert [i[0] for i in (await _foto(mundo)).issues] == ["670", "672", None, None, None]


async def test_tras_confirmar_se_retiran_los_originales_y_se_cierran_las_operaciones(mundo):
    from zascarr.services.recuperar_numeros import retirar_originales
    originales = await _afectar(mundo)
    ajena_id, ajena = await _archivo(mundo, "Otra 1.cbz", "z")
    async with mundo.fabrica() as s:
        otra = Series(title="Otra serie")
        s.add(otra)
        await s.commit()
    await mundo.servicio(borrar=_no_borra).asignar(ajena_id, otra.id, "1")   # pendiente de otra serie
    r = await _confirmar(mundo, (await _previa(mundo)).token)
    quedan = await retirar_originales(mundo.serie_id, r.operaciones, mundo.servicio())
    assert quedan == 0
    assert not any(o[0].exists() for o in originales.values())
    assert ajena.exists(), "solo se retiran los originales de lo que se confirmó"
    assert sorted((await _foto(mundo)).ops) == ["confirmada", "limpiada", "limpiada"]
    assert len(list(mundo.lib.rglob("Saga del Faro #67*.cbz"))) == 2


async def test_con_la_copia_danada_el_original_se_conserva(mundo):
    from zascarr.services.recuperar_numeros import retirar_originales
    originales = await _afectar(mundo)
    r = await _confirmar(mundo, (await _previa(mundo)).token)
    copia = next(mundo.lib.rglob("Saga del Faro #672.cbz"))
    datos = bytearray(copia.read_bytes())
    datos[20] ^= 0xFF
    copia.write_bytes(bytes(datos))
    assert await retirar_originales(mundo.serie_id, r.operaciones, mundo.servicio()) == 1
    assert originales["672"][0].exists() and not originales["670"][0].exists()
    p = await _previa(mundo)
    assert p.token is None and p.por_retirar == 1


async def test_si_se_corta_lo_termina_el_siguiente_arranque(mundo):
    originales = await _afectar(mundo)
    await _confirmar(mundo, (await _previa(mundo)).token)       # y aquí se apaga: nadie retiró nada
    resultados = await mundo.servicio().reconciliar()
    assert [r.estado for r in resultados] == ["asignado"] * 2
    assert not any(o[0].exists() for o in originales.values())
    assert (await _foto(mundo)).ops == ["limpiada"] * 2
