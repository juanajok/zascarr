"""BL-SAGA1: el «siguiente» del lector sigue la saga (servicio, con FakeSession)."""
from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from tests.test_pendientes import FakeExecResult, FakeSession
from zascarr.models import File, FileFormat, ReadingStatus, StoryArc
from zascarr.services import lector


def _serie(titulo):
    return SimpleNamespace(id=uuid4(), title=titulo)


def _numero(serie, n, titulo=None):
    return SimpleNamespace(id=uuid4(), series_id=serie.id, issue_number=n, title=titulo,
                           metadata_={})


def _archivo(issue):
    return File(id=uuid4(), issue_id=issue.id, file_path="/biblioteca/x.cbz",
                file_name="x.cbz", file_format=FileFormat.CBZ, metadata_={})


def _filas(*pares, posiciones=None):
    """(fila, número, serie) en el orden en que las devuelve la consulta."""
    posiciones = posiciones or range(1, len(pares) + 1)
    return [(SimpleNamespace(issue_id=i.id, reading_order=p), i, s)
            for p, (i, s) in zip(posiciones, pares, strict=True)]


def _propio(issue, archivo=None):
    ident = str(archivo.id) if archivo is not None else str(uuid4())
    return lector.LecturaDeNumero(
        disponible=True, propio=True,
        archivo=lector.ArchivoDeLectura(ident, "x.cbz", "CBZ"))


def _en_tomo(tomo):
    return lector.LecturaDeNumero(
        disponible=True, por_tomo=True, tomo_id=str(tomo.id),
        archivo=lector.ArchivoDeLectura(str(tomo.id), "tomo.cbz", "CBZ"))


async def _siguiente(monkeypatch, f, en, filas, lecturas, saga=None):
    async def _por_numero(_db, issue_ids):
        return {i: lecturas.get(i, lector.LecturaDeNumero()) for i in issue_ids}
    monkeypatch.setattr(lector, "lecturas_por_numero", _por_numero)
    saga = saga or SimpleNamespace(id=uuid4(), title="Crisis")
    db = FakeSession(get_map={(File, f.id): f, (StoryArc, saga.id): saga},
                     exec_queue=[FakeExecResult(filas)])
    return await lector.siguiente_de_la_saga(db, f.id, saga.id, en.id)


async def test_siguiente_de_la_saga_cruza_de_serie(monkeypatch):
    a, b = _serie("A"), _serie("B")
    a1, b7, a2 = _numero(a, "1"), _numero(b, "7"), _numero(a, "2")
    f = _archivo(a1)
    r = await _siguiente(monkeypatch, f, a1, _filas((a1, a), (b7, b), (a2, a)),
                         {a1.id: _propio(a1, f), b7.id: _propio(b7), a2.id: _propio(a2)})
    assert r.estado == lector.LEER
    assert r.issue is b7 and r.serie is b and r.nombre == "B #7"
    assert r.saga.title == "Crisis" and r.en == str(a1.id)
    assert r.no_legibles == () and r.en_tomo is False


async def test_siguiente_de_la_saga_no_pierde_posiciones_empatadas(monkeypatch):
    """La posición no es única: «mayor que la actual» se saltaría el empatado."""
    a, b, c = _serie("A"), _serie("B"), _serie("C")
    a2, b7, c1 = _numero(a, "2"), _numero(b, "7"), _numero(c, "1")
    f = _archivo(a2)
    r = await _siguiente(monkeypatch, f, a2,
                         _filas((a2, a), (b7, b), (c1, c), posiciones=(2, 2, 3)),
                         {a2.id: _propio(a2, f), b7.id: _propio(b7), c1.id: _propio(c1)})
    assert r.issue is b7


async def test_siguiente_de_la_saga_nombra_lo_que_salta(monkeypatch):
    a, b = _serie("A"), _serie("B")
    a1, b7, a2 = _numero(a, "1"), _numero(b, "7"), _numero(a, "2")
    f = _archivo(a1)
    r = await _siguiente(monkeypatch, f, a1, _filas((a1, a), (b7, b), (a2, a)),
                         {a1.id: _propio(a1, f), a2.id: _propio(a2)})
    assert r.issue is a2 and r.no_legibles == ("B #7",)
    assert r.texto_no_legibles == "B #7"


async def test_fin_de_saga_acota_los_nombres_saltados(monkeypatch):
    a, b = _serie("A"), _serie("B")
    a1 = _numero(a, "1")
    resto = [_numero(b, str(n)) for n in range(1, 6)]
    f = _archivo(a1)
    r = await _siguiente(monkeypatch, f, a1, _filas((a1, a), *((i, b) for i in resto)),
                         {a1.id: _propio(a1, f)})
    assert r.estado == lector.FIN_DE_SAGA and len(r.no_legibles) == 5
    assert r.texto_no_legibles == "B #1, B #2, B #3 y 2 más"


async def test_un_tomo_intercalado_no_crea_un_bucle(monkeypatch):
    """A #1 y A #2 están en el mismo tomo, con B #7 en medio: `en` dice por dónde vas."""
    a, b, c = _serie("A"), _serie("B"), _serie("C")
    a1, b7, a2, c1 = _numero(a, "1"), _numero(b, "7"), _numero(a, "2"), _numero(c, "1")
    tomo = _archivo(_numero(a, None, "Recopilatorio"))
    f7 = _archivo(b7)
    filas = _filas((a1, a), (b7, b), (a2, a), (c1, c))
    lecturas = {a1.id: _en_tomo(tomo), a2.id: _en_tomo(tomo), b7.id: _propio(b7, f7),
                c1.id: _propio(c1)}
    r1 = await _siguiente(monkeypatch, tomo, a1, filas, lecturas)
    assert r1.issue is b7
    r2 = await _siguiente(monkeypatch, f7, b7, filas, lecturas)
    assert r2.issue is a2 and r2.en_tomo is True and r2.archivo.id == str(tomo.id)
    r3 = await _siguiente(monkeypatch, tomo, a2, filas, lecturas)
    assert r3.issue is c1


async def test_los_numeros_del_mismo_tomo_no_se_repiten(monkeypatch):
    a, b = _serie("A"), _serie("B")
    a1, a2, b7 = _numero(a, "1"), _numero(a, "2"), _numero(b, "7")
    tomo = _archivo(_numero(a, None, "Recopilatorio"))
    r = await _siguiente(monkeypatch, tomo, a1, _filas((a1, a), (a2, a), (b7, b)),
                         {a1.id: _en_tomo(tomo), a2.id: _en_tomo(tomo), b7.id: _propio(b7)})
    assert r.issue is b7 and r.no_legibles == ()


async def test_contexto_de_saga_no_valido_devuelve_none(monkeypatch):
    """CA-8: número ajeno a la saga, archivo que no es el suyo y saga inexistente."""
    a = _serie("A")
    a1, a2, ajeno = _numero(a, "1"), _numero(a, "2"), _numero(a, "9")
    f = _archivo(a1)
    filas = _filas((a1, a), (a2, a))
    lecturas = {a1.id: _propio(a1, f), a2.id: _propio(a2)}
    assert await _siguiente(monkeypatch, f, ajeno, filas, lecturas) is None
    assert await _siguiente(monkeypatch, f, a2, filas, lecturas) is None
    db = FakeSession(get_map={(File, f.id): f})
    assert await lector.siguiente_de_la_saga(db, f.id, uuid4(), a1.id) is None


def test_numero_sin_numerar_se_nombra_por_su_titulo():
    a = _serie("A")
    assert lector.nombre_de_numero(a, _numero(a, "3")) == "A #3"
    assert lector.nombre_de_numero(a, _numero(a, None, "Especial")) == "Especial"
    assert lector.nombre_de_numero(a, _numero(a, None)) == "Sin número"
    assert lector.LecturaDeNumero().estado is ReadingStatus.UNREAD
