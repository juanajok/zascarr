# ruff: noqa: E501
"""BL-IA01c: reclasificar los pendientes con el emparejador actual.

Contrato: `docs/design/especificacion-BL-IA01c.md`. R9 es pura; el resto usa Postgres real
(`TEST_DATABASE_URL`) con datos sintéticos que se borran al terminar.
"""
from __future__ import annotations

import json
import os
import re
from uuid import uuid4

import pytest

from zascarr.cli import reclasificar as cli
from zascarr.services import reclasificar_pendientes as rp

URL = os.environ.get("TEST_DATABASE_URL")
pg = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")

#: Título raro y propio de estas pruebas: no choca con datos de otras pruebas ni del catálogo.
SERIE = "Zascprueba Galaxia Remota"
VERSION = "sha-de-prueba-1"


# ── R9: pura ────────────────────────────────────────────────────────────────────────────────────

def test_sin_opcion_no_escribe_y_muestra_la_ayuda(monkeypatch, capsys):
    async def no_debe_llamarse(*_a, **_k):
        raise AssertionError("sin opción no se reclasifica ni se deshace nada")

    monkeypatch.setattr(rp, "reclasificar", no_debe_llamarse)
    monkeypatch.setattr(rp, "deshacer", no_debe_llamarse)
    codigo = cli.main([])
    salida = capsys.readouterr()
    assert codigo != 0
    assert "--aplicar" in salida.out + salida.err and "--simular" in salida.out + salida.err


# ── Datos sintéticos ────────────────────────────────────────────────────────────────────────────

def _url_asyncpg() -> str:
    from tests._pg import url_asyncpg
    return url_asyncpg(URL)


class Banco:
    """Crea series, números y archivos con SQL directo y los borra al terminar."""

    def __init__(self, motor):
        from sqlalchemy.ext.asyncio import async_sessionmaker

        self.motor = motor
        self.fabrica = async_sessionmaker(motor, expire_on_commit=False)
        self.series: list[str] = []
        self.issues: list[str] = []
        self.archivos: list[str] = []

    async def serie(self, titulo: str = SERIE, numeros: tuple[str, ...] = ("1",)) -> str:
        from sqlalchemy import text

        sid = str(uuid4())
        self.series.append(sid)
        async with self.motor.begin() as c:
            await c.execute(text("INSERT INTO series (id, title, tradition) VALUES (:i, :t, 'american')"),
                            {"i": sid, "t": titulo})
            for n in numeros:
                iid = str(uuid4())
                self.issues.append(iid)
                await c.execute(text("INSERT INTO issues (id, series_id, issue_number, volume, format) "
                                     "VALUES (:i, :s, :n, 1, 'single_issue')"), {"i": iid, "s": sid, "n": n})
        return sid

    async def archivo(self, nombre: str, metadata: dict, *, comicinfo: bool = False,
                      dismissed: bool = False, issue_id: str | None = None) -> str:
        from sqlalchemy import text

        fid = str(uuid4())
        self.archivos.append(fid)
        async with self.motor.begin() as c:
            await c.execute(text(
                "INSERT INTO files (id, issue_id, file_path, file_name, file_format, metadata, "
                "review_dismissed, metadata_source) "
                "VALUES (:i, :iss, :p, :n, 'cbz', CAST(:m AS jsonb), :d, :src)"),
                {"i": fid, "iss": issue_id, "p": f"/no/existe/zascprueba/{fid}/{nombre}", "n": nombre,
                 "m": json.dumps(metadata), "d": dismissed, "src": "comicinfo_xml" if comicinfo else None})
        return fid

    async def fila(self, fid: str) -> dict:
        from sqlalchemy import text

        async with self.motor.connect() as c:
            r = (await c.execute(text("SELECT issue_id, review_dismissed, metadata FROM files WHERE id = :i"),
                                 {"i": fid})).mappings().one()
        return dict(r)

    async def sql(self, sentencia: str, **params) -> None:
        from sqlalchemy import text

        async with self.motor.begin() as c:
            await c.execute(text(sentencia), params)

    async def limpiar(self) -> None:
        from sqlalchemy import text

        async with self.motor.begin() as c:
            await c.execute(text("DELETE FROM files WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": self.archivos})
            await c.execute(text("DELETE FROM issues WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": self.issues})
            await c.execute(text("DELETE FROM series WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": self.series})


@pytest.fixture
async def banco():
    from sqlalchemy.ext.asyncio import create_async_engine

    motor = create_async_engine(_url_asyncpg())
    b = Banco(motor)
    try:
        yield b
    finally:
        await b.limpiar()
        await motor.dispose()


def pendiente(notas=("sin título/número tras capas 0-1",), candidatos=(), **extra) -> dict:
    return {"match_status": "unsorted", "notes": list(notas), "candidates": list(candidatos), **extra}


async def aplicar(banco, **k):
    return await rp.reclasificar(banco.fabrica, version=k.pop("version", VERSION), **k)


# ── R1–R8, R10–R12: Postgres real ───────────────────────────────────────────────────────────────

@pg
async def test_solo_pendientes_y_omite_comicinfo_e_ignorados(banco):
    sid = await banco.serie()
    normal = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    de_comicinfo = await banco.archivo(f"{SERIE} 001.cbz", pendiente(), comicinfo=True)
    ignorado = await banco.archivo(f"{SERIE} 001.cbz", pendiente(), dismissed=True)
    vinculado = await banco.archivo(f"{SERIE} 001.cbz", pendiente(), issue_id=banco.issues[0])
    resumen = await aplicar(banco)
    assert "reclasificacion" in (await banco.fila(normal))["metadata"]
    for fid in (de_comicinfo, ignorado, vinculado):
        assert "reclasificacion" not in (await banco.fila(fid))["metadata"]
    assert resumen.omitidos.get("omitido:comicinfo", 0) >= 1
    assert (await banco.fila(normal))["metadata"]["candidates"][0]["series_id"] == sid


@pg
async def test_decide_solo_por_nombre_sin_leer_el_archivo(banco):
    sid = await banco.serie()
    fid = await banco.archivo(f"{SERIE} 001.cbz", pendiente())     # la ruta no existe en disco
    resumen = await aplicar(banco)
    meta = (await banco.fila(fid))["metadata"]
    assert resumen.errores == 0
    assert meta["candidates"] and meta["candidates"][0]["series_id"] == sid
    assert not any("sin título" in n for n in meta["notes"])


@pg
async def test_actualiza_notas_y_candidatos_y_nunca_vincula(banco):
    sid = await banco.serie()
    fid = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    await aplicar(banco)
    fila = await banco.fila(fid)
    assert fila["issue_id"] is None
    assert fila["metadata"]["match_status"] == "unsorted"
    assert fila["metadata"]["candidates"][0]["series_id"] == sid
    assert fila["metadata"]["match_score"] == pytest.approx(1.0)


@pg
async def test_guarda_el_estado_previo_y_el_resultado(banco):
    sid = await banco.serie()
    nueva = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    igual = await banco.archivo(f"{SERIE} 001.cbz", pendiente(
        notas=["ningún candidato supera umbral"],
        candidatos=[{"series_id": sid, "title": SERIE, "start_year": None, "score": 0.5}]))
    nada = await banco.archivo("Qwxyztrv Inexistentisimo 001.cbz", pendiente())
    resumen = await aplicar(banco)
    m_nueva, m_igual, m_nada = [(await banco.fila(f))["metadata"] for f in (nueva, igual, nada)]
    assert m_nueva["reclasificacion"]["resultado"] == "sugerencia_nueva"
    assert m_igual["reclasificacion"]["resultado"] == "sugerencia_igual"
    assert m_nada["reclasificacion"]["resultado"] == "sin_sugerencia"
    previo = m_nueva["reclasificacion"]["previo"]
    assert previo["valores"]["notes"] == ["sin título/número tras capas 0-1"]
    assert previo["valores"]["candidates"] == []
    assert set(previo["ausentes"]) >= {"match_score", "review_motivo", "review_motivo_guarda"}
    assert m_nueva["reclasificacion"]["version"] == VERSION
    assert resumen.por_resultado.get("sugerencia_nueva", 0) >= 1


@pg
async def test_es_idempotente_con_la_misma_version(banco):
    await banco.serie()
    fid = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    await aplicar(banco)
    antes = (await banco.fila(fid))["metadata"]
    resumen = await aplicar(banco)
    assert (await banco.fila(fid))["metadata"] == antes
    assert resumen.omitidos.get("omitido:sin_cambios_de_version", 0) >= 1


@pg
async def test_omite_lo_que_dejo_de_ser_pendiente_tras_el_cerrojo(banco):
    await banco.serie()
    fid = await banco.archivo(f"{SERIE} 001.cbz", pendiente())

    async def vincular_mientras_tanto(file_id: str) -> None:
        if file_id == fid:
            await banco.sql("UPDATE files SET issue_id = :i WHERE id = :f", i=banco.issues[0], f=fid)

    resumen = await aplicar(banco, _al_empezar_archivo=vincular_mientras_tanto)
    fila = await banco.fila(fid)
    assert "reclasificacion" not in fila["metadata"]
    assert fila["metadata"]["notes"] == ["sin título/número tras capas 0-1"]
    assert resumen.omitidos.get("omitido:cambio_durante", 0) >= 1


@pg
async def test_simular_no_escribe_nada(banco):
    await banco.serie()
    fid = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    antes = await banco.fila(fid)
    resumen = await aplicar(banco, simular=True)
    assert await banco.fila(fid) == antes
    assert resumen.solo_lectura is True
    assert resumen.por_resultado.get("sugerencia_nueva", 0) >= 1


@pg
async def test_deshacer_restaura_todas_las_claves_y_distingue_ausente_de_nulo(banco):
    await banco.serie()
    # Antes: motivo de guarda puesto por una decisión anterior, `match_score` ausente.
    con_guarda = await banco.archivo(f"{SERIE} 001.cbz", pendiente(
        notas=["volumen distinto: el archivo dice vol. 2 y «X» es vol. 1; no se enlaza"],
        review_motivo="El archivo dice vol. 2", review_motivo_guarda="El archivo dice vol. 2"))
    # Antes: `match_score` presente con valor nulo.
    con_nulo = await banco.archivo(f"{SERIE} 001.cbz", pendiente(match_score=None))
    meta_antes = {f: (await banco.fila(f))["metadata"] for f in (con_guarda, con_nulo)}
    await aplicar(banco)
    tras_aplicar = (await banco.fila(con_guarda))["metadata"]
    assert "review_motivo_guarda" not in tras_aplicar and "match_score" in tras_aplicar
    resumen = await rp.deshacer(banco.fabrica)
    for fid, antes in meta_antes.items():
        assert (await banco.fila(fid))["metadata"] == antes
    assert "match_score" in (await banco.fila(con_nulo))["metadata"]
    assert "match_score" not in (await banco.fila(con_guarda))["metadata"]
    assert resumen.restaurados >= 2


@pg
async def test_deshacer_omite_lo_vinculado_y_lo_cambiado_despues(banco):
    await banco.serie()
    vinculado = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    cambiado = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    await aplicar(banco)
    await banco.sql("UPDATE files SET issue_id = :i WHERE id = :f", i=banco.issues[0], f=vinculado)
    await banco.sql("UPDATE files SET metadata = jsonb_set(metadata, '{review_motivo}', '\"puesto después\"') "
                    "WHERE id = :f", f=cambiado)
    antes = {f: (await banco.fila(f))["metadata"] for f in (vinculado, cambiado)}
    resumen = await rp.deshacer(banco.fabrica)
    for fid, meta in antes.items():
        assert (await banco.fila(fid))["metadata"] == meta          # ninguno se toca
    assert resumen.omitidos.get("omitido:ya_no_pendiente", 0) >= 1
    assert resumen.omitidos.get("omitido:cambio_posterior", 0) >= 1


@pg
async def test_salida_y_registro_sin_rutas_nombres_ni_titulos(banco, monkeypatch, capsys):
    await banco.serie()
    await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    monkeypatch.setattr(cli, "_fabrica", lambda: banco.fabrica)
    monkeypatch.setattr(cli, "_version", lambda: VERSION)
    codigo = await cli.main_async(["--aplicar"])     # la prueba es asíncrona: no puede usar asyncio.run
    salida = capsys.readouterr()
    assert codigo == 0, salida.err
    texto = salida.out + salida.err
    assert "Zascprueba" not in texto and "/no/existe" not in texto and ".cbz" not in texto
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", texto, re.I)
    assert "sugerencia" in salida.out.lower()


@pg
async def test_un_error_en_un_archivo_no_para_el_lote(banco, monkeypatch):
    await banco.serie()
    malo = await banco.archivo("Zascprueba Rompe 001.cbz", pendiente())
    bueno = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    original = rp.decidir_por_nombre

    async def decidir(matcher, tr, parsed):
        if "Rompe" in tr.path.name:
            raise RuntimeError("fallo simulado")
        return await original(matcher, tr, parsed)

    monkeypatch.setattr(rp, "decidir_por_nombre", decidir)
    resumen = await aplicar(banco)
    assert resumen.errores >= 1
    assert "reclasificacion" in (await banco.fila(bueno))["metadata"]
    assert "reclasificacion" not in (await banco.fila(malo))["metadata"]


@pg
async def test_la_sugerencia_de_por_revisar_muestra_la_serie_nueva(banco):
    from sqlalchemy import select

    from zascarr.models import File
    from zascarr.web.pendientes import _suggestion

    sid = await banco.serie()
    fid = await banco.archivo(f"{SERIE} 001.cbz", pendiente())
    await aplicar(banco)
    async with banco.fabrica() as s:
        archivo = (await s.execute(select(File).where(File.id == fid))).scalar_one()
    sugerencia = _suggestion(archivo)
    assert sugerencia is not None and sugerencia["series_id"] == sid
