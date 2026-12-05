"""BL-LEC9: el «siguiente» del lector sigue la lista de lectura (servicio, con FakeSession)."""
from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from tests.test_pendientes import FakeExecResult, FakeSession
from zascarr.models import File, FileFormat, Issue, ReadingList
from zascarr.services import lector


def _serie(titulo):
    return SimpleNamespace(id=uuid4(), title=titulo)


def _numero(serie, n):
    return SimpleNamespace(id=uuid4(), series_id=serie.id, issue_number=n, metadata_={})


def _archivo(issue, nombre="x.cbz", formato=FileFormat.CBZ):
    return File(id=uuid4(), issue_id=issue.id, file_path=f"/biblioteca/{nombre}",
                file_name=nombre, file_format=formato, metadata_={})


def _lista(nombre="Crisis"):
    return SimpleNamespace(id=uuid4(), name=nombre)


def _filas(*pares):
    """Filas de la lista como las devuelve la consulta: (fila, número, serie), por posición."""
    return [(SimpleNamespace(issue_id=i.id, position=p, reading_list_id=None), i, s)
            for p, (i, s) in enumerate(pares, 1)]


def _db(f, lista, filas):
    return FakeSession(get_map={(File, f.id): f, (ReadingList, lista.id): lista},
                       exec_queue=[FakeExecResult(filas)])


def _con_archivos(monkeypatch, archivos: dict):
    """Sustituye el cálculo por lotes: `archivos` = {issue_id: ArchivoDeLectura}."""
    async def _por_lotes(_db, issue_ids):
        return {i: archivos[i] for i in issue_ids if i in archivos}
    monkeypatch.setattr(lector, "archivos_por_defecto", _por_lotes, raising=False)


def _lectura(issue):
    return lector.ArchivoDeLectura(str(uuid4()), f"{issue.issue_number}.cbz", "CBZ")


@pytest.mark.asyncio
async def test_siguiente_de_la_lista_salta_a_otra_serie(monkeypatch):
    a, b = _serie("A"), _serie("B")
    a1, b7, a2 = _numero(a, "1"), _numero(b, "7"), _numero(a, "2")
    f = _archivo(a1)
    lista = _lista()
    archivos = {b7.id: _lectura(b7), a2.id: _lectura(a2)}
    _con_archivos(monkeypatch, archivos)
    r = await lector.siguiente_de_la_lista(
        _db(f, lista, _filas((a1, a), (b7, b), (a2, a))), f.id, lista.id)
    assert r.estado == lector.LEER
    assert r.issue is b7 and r.serie is b and r.archivo == archivos[b7.id]
    assert r.lista is lista and r.saltados == 0


@pytest.mark.asyncio
async def test_siguiente_de_la_lista_salta_los_que_no_tienen_archivo(monkeypatch):
    a, b = _serie("A"), _serie("B")
    a1, b7, a2 = _numero(a, "1"), _numero(b, "7"), _numero(a, "2")
    f = _archivo(a1)
    lista = _lista()
    _con_archivos(monkeypatch, {a2.id: _lectura(a2)})
    r = await lector.siguiente_de_la_lista(
        _db(f, lista, _filas((a1, a), (b7, b), (a2, a))), f.id, lista.id)
    assert r.estado == lector.LEER
    assert r.issue is a2 and r.serie is a and r.saltados == 1


@pytest.mark.asyncio
async def test_ultimo_de_la_lista_es_fin_de_lista(monkeypatch):
    a, b = _serie("A"), _serie("B")
    a1, b7, a2 = _numero(a, "1"), _numero(b, "7"), _numero(a, "2")
    f = _archivo(a2)
    lista = _lista()
    _con_archivos(monkeypatch, {a1.id: _lectura(a1), b7.id: _lectura(b7)})
    r = await lector.siguiente_de_la_lista(
        _db(f, lista, _filas((a1, a), (b7, b), (a2, a))), f.id, lista.id)
    assert r.estado == lector.FIN_DE_LISTA
    assert r.lista is lista and r.saltados == 0 and r.archivo is None


@pytest.mark.asyncio
async def test_lo_que_queda_sin_archivo_es_fin_de_lista_con_saltados(monkeypatch):
    a, b = _serie("A"), _serie("B")
    a2, b8, b9 = _numero(a, "2"), _numero(b, "8"), _numero(b, "9")
    f = _archivo(a2)
    lista = _lista()
    _con_archivos(monkeypatch, {})
    r = await lector.siguiente_de_la_lista(
        _db(f, lista, _filas((a2, a), (b8, b), (b9, b))), f.id, lista.id)
    assert r.estado == lector.FIN_DE_LISTA
    assert r.saltados == 2


@pytest.mark.asyncio
async def test_un_pack_toma_la_mayor_posicion_de_la_lista(monkeypatch):
    a, x = _serie("A"), _serie("X")
    a1, x5, a2, a3 = _numero(a, "1"), _numero(x, "5"), _numero(a, "2"), _numero(a, "3")
    f = _archivo(a1, "pack.cbz")
    f.covered_issue_ids = [a1.id, a2.id]
    lista = _lista()
    archivos = {x5.id: _lectura(x5), a3.id: _lectura(a3)}
    _con_archivos(monkeypatch, archivos)
    r = await lector.siguiente_de_la_lista(
        _db(f, lista, _filas((a1, a), (x5, x), (a2, a), (a3, a))), f.id, lista.id)
    assert r.estado == lector.LEER
    assert r.issue is a3 and r.saltados == 0


@pytest.mark.asyncio
async def test_archivos_por_defecto_por_lotes_igual_que_uno_a_uno():
    s = _serie("A")
    i1, i2, i3 = _numero(s, "1"), _numero(s, "2"), _numero(s, "3")
    f1a, f1b = _archivo(i1, "1a.cbz"), _archivo(i1, "1b.cbz")
    f1c = _archivo(i1, "1c.cbz")
    i1.metadata_ = {"lector_archivo": str(f1c.id)}       # preferido: gana al progreso
    f2a, f2b = _archivo(i2, "2a.cbz"), _archivo(i2, "2b.cbz")
    f3 = _archivo(i3, "3.pdf", FileFormat.PDF)            # sin archivo legible
    p1 = SimpleNamespace(issue_id=i1.id, file_id=f1b.id)
    p2 = SimpleNamespace(issue_id=i2.id, file_id=f2b.id)  # sin preferido: gana el progreso

    por_lotes = await lector.archivos_por_defecto(FakeSession(exec_queue=[
        FakeExecResult([f1a, f1b, f1c, f2a, f2b, f3]),
        FakeExecResult([i1, i2, i3]),
        FakeExecResult([p1, p2]),
    ]), [i1.id, i2.id, i3.id])

    uno_a_uno = {}
    for issue, archivos, progreso in ((i1, [f1a, f1b, f1c], p1), (i2, [f2a, f2b], p2),
                                      (i3, [f3], None)):
        db = FakeSession(get_map={(Issue, issue.id): issue},
                         exec_queue=[FakeExecResult(archivos), FakeExecResult([progreso])])
        elegido = await lector.archivo_por_defecto(db, issue.id)
        if elegido is not None:
            uno_a_uno[issue.id] = elegido
    assert por_lotes == uno_a_uno
    assert por_lotes[i1.id].id == str(f1c.id) and por_lotes[i2.id].id == str(f2b.id)
    assert i3.id not in por_lotes
