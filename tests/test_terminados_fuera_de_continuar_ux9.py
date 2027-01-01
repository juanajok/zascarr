"""BL-UX9: «Continuar leyendo» no ofrece tebeos terminados (docs/design/especificacion-BL-UX9.md).

Sin base de datos: la sesión falsa devuelve las filas y apunta cualquier intento de escritura.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from zascarr.models import ReadingStatus
from zascarr.services import actividad, inicio, lector
from zascarr.services.lector import (
    LEER,
    RELEER,
    ArchivoDeLectura,
    CandidatoDeLectura,
    elegir_destino_de_serie,
    terminado_para_seguir,
)

AHORA = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


class _Sesion:
    """Una respuesta para la consulta de actividad; escribir es un fallo de la prueba."""

    def __init__(self, filas):
        self.filas = filas

    async def execute(self, consulta):
        assert consulta.is_select, "«Continuar leyendo» solo lee"
        return SimpleNamespace(all=lambda: self.filas)

    def __getattr__(self, nombre):
        raise AssertionError(f"«Continuar leyendo» no debe usar db.{nombre}")


def _fila(serie="s1", numero="1", estado=None, pagina=None, total=32, origen="lector",
          hace=0, titulo="Thorgal"):
    return SimpleNamespace(
        series_id=serie, title=titulo, id=f"{serie}-{numero}", issue_number=numero,
        issue_title=None, sort_order=float(numero), page_count=total,
        metadata_={"page_count_origen": origen} if origen else {},
        status=estado, current_page=pagina, actividad=AHORA - timedelta(days=hace))


def _terminado(numero="1", **kw):
    return _fila(numero=numero, estado=ReadingStatus.READING, pagina=32, **kw)


# ── R1 ──────────────────────────────────────────────────────────────────────────────────

def test_terminado_si_leido():
    assert terminado_para_seguir(ReadingStatus.COMPLETED, 0, None, None)


def test_terminado_en_ultima_pagina_con_total_del_lector():
    assert terminado_para_seguir(ReadingStatus.READING, 32, 32, "lector")
    assert terminado_para_seguir(ReadingStatus.READING, 33, 32, "lector")


@pytest.mark.parametrize("origen", [None, "comicinfo", "comic_vine"])
def test_total_externo_no_cuenta(origen):
    assert not terminado_para_seguir(ReadingStatus.READING, 32, 32, origen)


def test_sin_total_no_cuenta():
    assert not terminado_para_seguir(ReadingStatus.READING, 32, None, "lector")
    assert not terminado_para_seguir(ReadingStatus.READING, None, 32, "lector")


def test_penultima_pagina_no_cuenta():
    assert not terminado_para_seguir(ReadingStatus.READING, 31, 32, "lector")


# ── R2: Escaparate e Inicio ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_escaparate_ofrece_el_siguiente():
    r = await actividad.continuar_leyendo(_Sesion([_terminado("1"), _fila(numero="2")]))
    assert [(x.numero, x.pagina) for x in r] == [("2", 0)]


@pytest.mark.asyncio
async def test_escaparate_omite_serie_sin_siguiente():
    otra = _fila("s2", "4", ReadingStatus.READING, 7, hace=1, titulo="Flash")
    r = await actividad.continuar_leyendo(_Sesion([_terminado("1"), otra]))
    assert [x.series_title for x in r] == ["Flash"]


@pytest.mark.asyncio
async def test_inicio_usa_la_misma_regla():
    v = await inicio.continuar_leyendo(_Sesion([_terminado("1"), _fila(numero="2")]))
    assert (v.series_title, v.issue_number, v.current_page, v.page_count) == (
        "Thorgal", "2", 0, 32)
    assert await inicio.continuar_leyendo(_Sesion([_terminado("1")])) is None


# ── R2: ficha de serie ──────────────────────────────────────────────────────────────────

def _cand(numero, estado=ReadingStatus.UNREAD, pagina=0, total=32, origen="lector"):
    return CandidatoDeLectura(
        issue_id=f"i{numero}", numero=numero, orden=float(numero),
        archivos=[ArchivoDeLectura(str(uuid4()), f"{numero}.cbz", "CBZ")], preferido=None,
        estado=estado, pagina=pagina, file_id_progreso=None, ultima_lectura=AHORA,
        total_paginas=total, origen_total=origen)


def test_ficha_serie_ofrece_leer_el_siguiente():
    destino = elegir_destino_de_serie(
        [_cand("1", ReadingStatus.READING, pagina=32), _cand("2")])
    assert (destino.tipo, destino.issue_id) == (LEER, "i2")


def test_ficha_serie_releer_si_no_queda():
    destino = elegir_destino_de_serie([_cand("1", ReadingStatus.READING, pagina=32)])
    assert (destino.tipo, destino.issue_id, destino.pagina) == (RELEER, "i1", 0)


# ── R3 ──────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_no_escribe_estado():
    fila = _terminado("1")
    await actividad.continuar_leyendo(_Sesion([fila, _fila(numero="2")]))
    assert (fila.status, fila.current_page) == (ReadingStatus.READING, 32)
    assert callable(lector.terminado_para_seguir)
