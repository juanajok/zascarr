# ruff: noqa: E501, F811
"""BL-VINC2 C2–C5, C7–C12 y C14 sobre Postgres real: devolver un lote de vínculos a «Por revisar». Se salta sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from zascarr.services.desvinculacion_lote import MAX_ARCHIVOS_LOTE, DesvinculacionDeLote

from tests.test_vinculacion_previa_pg import (  # noqa: F401  (fixtures y ayudas compartidas)
    archivos,
    entorno,
    serie_de_prueba,
    url_bd,
)
from tests.test_vinculos_dudosos_pg import _vincular
from zascarr.models import (
    AsignacionEstado,
    AsignacionOperacion,
    ReadingProgress,
)
from zascarr.services import desvinculacion_lote
from zascarr.services.tokens_revision import verificar_token_lote

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)"),
]

SECRETO = "clave-de-prueba-para-firmar"
CARPETA = "Comics/Carpeta A"


async def nada(_db, _ids):
    """El matcher de hoy no volvería a enlazar ninguno."""
    return set()


def reproduce(*ids):
    async def _r(_db, pedidos):
        return {i for i in pedidos if i in ids}
    return _r


async def _sembrar(entorno, n: int = 3, titulo="Serie inventada", carpeta=CARPETA):
    """Una serie con `n` archivos vinculados, cada uno a su número. Devuelve (serie, {nombre: file_id}, {nombre: issue_id})."""
    sid = await serie_de_prueba(entorno, titulo, 2010)
    nombres = [f"Inventada {i:03d}.cbz" for i in range(1, n + 1)]
    ids = await archivos(entorno, *nombres, carpeta=carpeta, en_disco=False)
    issues = await _vincular(entorno, sid, ids)
    return sid, ids, issues


async def _previa(entorno, sid, ids, repro=nada):
    async with entorno.banco.fabrica() as s:
        return await DesvinculacionDeLote(s, secret=SECRETO, reproduce=repro).previsualizar(sid, list(ids))


async def _confirmar(entorno, token, repro=nada):
    async with entorno.banco.fabrica() as s:
        return await DesvinculacionDeLote(s, secret=SECRETO, reproduce=repro).confirmar(token)


async def _foto(entorno, *tablas):
    async with entorno.banco.fabrica() as s:
        return {t: [tuple(r) for r in (await s.execute(text(f"SELECT * FROM {t} ORDER BY 1"))).all()] for t in tablas}


TABLAS = ("files", "issues", "series", "wishlist", "reading_progress", "asignacion_operaciones")


# ── Elegibilidad (R2) ──────────────────────────────────────────────────────────────────────────

async def test_archivo_que_cambio_de_vinculo_no_es_elegible(entorno):
    sid, ids, issues = await _sembrar(entorno, 3)
    otra, otros, _ = await _sembrar(entorno, 1, titulo="Otra serie inventada", carpeta="Comics/Carpeta B")
    nombres = list(ids)
    async with entorno.banco.fabrica() as s:
        await s.execute(text("UPDATE files SET issue_id = NULL WHERE id = :f"), {"f": ids[nombres[0]]})
        await s.execute(text("UPDATE files SET issue_id = (SELECT issue_id FROM files WHERE id = :o) WHERE id = :f"),
                        {"o": next(iter(otros.values())), "f": ids[nombres[1]]})
        await s.commit()
    p = await _previa(entorno, sid, ids.values())
    assert [e.file_id for e in p.elegibles] == [str(ids[nombres[2]])]
    assert {n.file_id: n.motivo for n in p.no_elegibles} == {
        str(ids[nombres[0]]): "no_vinculado", str(ids[nombres[1]]): "otra_serie_ahora"}


async def test_asignacion_viva_excluye_el_archivo(entorno):
    sid, ids, _ = await _sembrar(entorno, 2)
    primero = list(ids.values())[0]
    async with entorno.banco.fabrica() as s:
        s.add(AsignacionOperacion(
            id=uuid4(), file_id=primero, series_id=sid, estado=AsignacionEstado.PREPARADA, origen="/tmp/a.cbz",
            destino="/tmp/b.cbz", temporal="/tmp/.b.part", size_bytes=1, mtime_ns=1, sha256="a" * 64,
            issue_number="1", formato="single_issue"))
        await s.commit()
    p = await _previa(entorno, sid, ids.values())
    assert [n.motivo for n in p.no_elegibles] == ["en_curso"] and len(p.elegibles) == 1


async def test_archivo_que_el_matcher_reproduce_no_es_elegible(entorno):
    sid, ids, _ = await _sembrar(entorno, 3)
    uno = list(ids.values())[0]
    p = await _previa(entorno, sid, ids.values(), reproduce(uno))
    assert {n.file_id: n.motivo for n in p.no_elegibles} == {str(uno): "el_matcher_lo_enlazaria"}
    assert len(p.elegibles) == 2


# ── Vista previa (R3) ──────────────────────────────────────────────────────────────────────────

async def test_vista_previa_del_lote_no_escribe(entorno):
    sid, ids, issues = await _sembrar(entorno, 3)
    primero = list(issues.values())[0]
    async with entorno.banco.fabrica() as s:
        s.add(ReadingProgress(issue_id=primero))
        await s.commit()
    antes = await _foto(entorno, *TABLAS)
    p = await _previa(entorno, sid, ids.values())
    assert await _foto(entorno, *TABLAS) == antes
    assert p.puede_devolver and len(p.elegibles) == 3
    assert p.numeros_sin_archivo == 3 and p.lecturas == 1 and p.deseados_abiertos == 0
    firmado = verificar_token_lote(p.token, SECRETO)
    assert firmado is not None and set(firmado.archivos) == {str(i) for i in ids.values()} and firmado.serie_id == str(sid)


async def test_un_numero_con_otro_archivo_no_se_queda_sin_archivo(entorno):
    sid, ids, issues = await _sembrar(entorno, 2)
    primero = list(ids.values())[0]
    async with entorno.banco.fabrica() as s:               # otro archivo (fuera del lote) en el mismo número
        otro = await archivos(entorno, "Copia 001.cbz", carpeta="Comics/Otra", en_disco=False)
        await s.execute(text("UPDATE files SET issue_id = (SELECT issue_id FROM files WHERE id = :p) WHERE id = :o"),
                        {"p": primero, "o": list(otro.values())[0]})
        await s.commit()
    p = await _previa(entorno, sid, ids.values())
    assert len(p.elegibles) == 2 and p.numeros_sin_archivo == 1


# ── Confirmación (R4–R6) ───────────────────────────────────────────────────────────────────────

async def test_confirmar_lote_desvincula_todos(entorno):
    sid, ids, issues = await _sembrar(entorno, 4)
    p = await _previa(entorno, sid, ids.values())
    r = await _confirmar(entorno, p.token)
    operacion = verificar_token_lote(p.token, SECRETO).operacion
    assert (r.resultado, r.devueltos, r.operacion_id) == ("devuelto", 4, operacion)
    async with entorno.banco.fabrica() as s:
        filas = (await s.execute(text(
            "SELECT issue_id, review_dismissed, metadata -> 'match_status', metadata -> 'vinculo_historial' FROM files"))).all()
    assert len(filas) == 4
    for issue_id, ignorado, estado, historial in filas:
        assert issue_id is None and ignorado is False and estado == "unsorted"
        assert len(historial) == 1 and historial[0]["deshecho"]["operacion_id"] == operacion


async def test_lote_cambiado_no_escribe_nada(entorno):
    sid, ids, _ = await _sembrar(entorno, 3)
    p = await _previa(entorno, sid, ids.values())
    async with entorno.banco.fabrica() as s:               # otro proceso cambia un archivo tras la vista previa
        await s.execute(text("UPDATE files SET sha256_hash = :h WHERE id = :f"), {"h": "b" * 64, "f": list(ids.values())[1]})
        await s.commit()
    antes = await _foto(entorno, *TABLAS)
    r = await _confirmar(entorno, p.token)
    assert (r.resultado, r.motivo, r.devueltos) == ("omitido", "cambio_desde_la_vista_previa", 0)
    assert await _foto(entorno, *TABLAS) == antes


async def test_repetir_la_confirmacion_no_reescribe(entorno):
    sid, ids, _ = await _sembrar(entorno, 3)
    p = await _previa(entorno, sid, ids.values())
    primera = await _confirmar(entorno, p.token)
    despues = await _foto(entorno, *TABLAS)
    segunda = await _confirmar(entorno, p.token)
    assert primera.resultado == "devuelto" and segunda.resultado == "ya_devuelto" and segunda.devueltos == 3
    assert await _foto(entorno, *TABLAS) == despues


async def test_fallo_a_mitad_del_lote_revierte(entorno, monkeypatch):
    sid, ids, _ = await _sembrar(entorno, 4)
    p = await _previa(entorno, sid, ids.values())
    original = desvinculacion_lote.aplicar_desvinculacion
    llamadas = []

    async def falla_en_la_segunda(*args, **kwargs):
        llamadas.append(1)
        if len(llamadas) == 2:
            raise RuntimeError("fallo inventado")
        return await original(*args, **kwargs)
    monkeypatch.setattr(desvinculacion_lote, "aplicar_desvinculacion", falla_en_la_segunda)
    antes = await _foto(entorno, *TABLAS)
    with pytest.raises(RuntimeError):
        await _confirmar(entorno, p.token)
    assert await _foto(entorno, *TABLAS) == antes             # ni siquiera el primero


async def test_lote_no_toca_numeros_ni_ficheros(entorno):
    sid, ids, issues = await _sembrar(entorno, 3)
    async with entorno.banco.fabrica() as s:
        await s.execute(text("UPDATE series SET locked_fields = ARRAY['description']::varchar[] WHERE id = :s"), {"s": sid})
        await s.execute(text("UPDATE files SET sha256_hash = :h, file_size_bytes = 123"), {"h": "c" * 64})
        await s.commit()
    p = await _previa(entorno, sid, ids.values())
    cols = "id, file_path, file_name, file_size_bytes, sha256_hash, is_missing"
    async with entorno.banco.fabrica() as s:
        fijos = (await s.execute(text(f"SELECT {cols} FROM files ORDER BY id"))).all()
    antes = await _foto(entorno, "issues", "series", "wishlist", "reading_progress")
    await _confirmar(entorno, p.token)
    async with entorno.banco.fabrica() as s:
        assert (await s.execute(text(f"SELECT {cols} FROM files ORDER BY id"))).all() == fijos
        assert (await s.execute(text("SELECT count(*) FROM files"))).scalar_one() == 3     # ninguna fila borrada
    assert await _foto(entorno, "issues", "series", "wishlist", "reading_progress") == antes


async def test_archivos_devueltos_aparecen_en_por_revisar(entorno):
    sid, ids, issues = await _sembrar(entorno, 3)
    p = await _previa(entorno, sid, ids.values())
    await _confirmar(entorno, p.token)
    async with entorno.banco.fabrica() as s:
        pendientes = {UUID(str(r[0])) for r in (await s.execute(text(
            "SELECT id FROM files WHERE issue_id IS NULL AND review_dismissed = false "
            "AND metadata ->> 'match_status' = 'unsorted' AND is_missing = false"))).all()}
    assert pendientes == set(ids.values())
    assert verificar_token_lote(p.token, SECRETO).operacion          # el rastro es el de ESTA operación


# ── Tope (R8) ──────────────────────────────────────────────────────────────────────────────────

async def test_lote_mayor_de_200_se_trata_por_tandas(entorno):
    extra = 5
    sid, ids, _ = await _sembrar(entorno, MAX_ARCHIVOS_LOTE + extra)
    p = await _previa(entorno, sid, ids.values())
    assert len(p.elegibles) == MAX_ARCHIVOS_LOTE and p.quedan_fuera_por_tope == extra
    r = await _confirmar(entorno, p.token)
    assert r.devueltos == MAX_ARCHIVOS_LOTE
    resto = await _previa(entorno, sid, ids.values())              # la segunda tanda: lo que quedaba vinculado
    assert len(resto.elegibles) == extra and resto.quedan_fuera_por_tope == 0
    assert {n.motivo for n in resto.no_elegibles} == {"no_vinculado"}


# ── El matcher real (R2.3, sin sustituto) ──────────────────────────────────────────────────────

async def test_matcher_real_reproduce_el_vinculo_de_un_archivo_y_no_el_de_otro(entorno):
    sid = await serie_de_prueba(entorno, "Flash", 1987)
    ids = await archivos(entorno, "Flash 1.cbz", "Flash 2.cbz", carpeta="Comics/Flash (1987)", en_disco=False)
    issues = await _vincular(entorno, sid, ids)
    async with entorno.banco.fabrica() as s:        # el 2.º archivo pasa a estar vinculado al número 1 (el nombre dice «2»)
        await s.execute(text("UPDATE files SET issue_id = :i WHERE id = :f"),
                        {"i": issues["Flash 1.cbz"], "f": ids["Flash 2.cbz"]})
        await s.commit()
    async with entorno.banco.fabrica() as s:
        p = await DesvinculacionDeLote(s, secret=SECRETO).previsualizar(sid, list(ids.values()))   # matcher por defecto
    assert {e.nombre for e in p.elegibles} == {"Flash 2.cbz"}
    assert {(n.nombre, n.motivo) for n in p.no_elegibles} == {("Flash 1.cbz", "el_matcher_lo_enlazaria")}
