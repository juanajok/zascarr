# ruff: noqa: E501
"""BL-CICLO1 con Postgres real: turnos (R1), cierre (R2), envío seguro (R3) y motivos (R4).

Cada prueba usa una base efímera: el ciclo confirma lo hecho con cada deseo, y un fixture con rollback no lo admite.
"""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests._pg import bd_efimera_sync, migrar_a_head, url_asyncpg
from zascarr.config import get_settings
from zascarr.models import (
    AliasImportado,
    ComicTradition,
    EstadoAlias,
    File,
    FileFormat,
    Issue,
    IssueFormat,
    LegalAcknowledgment,
    LocalAlias,
    OrigenAlias,
    Series,
    SeriesKind,
    Wishlist,
    WishlistOrigin,
    WishlistStatus,
)
from zascarr.services.apartados import agrupar
from zascarr.services.legal import current_legal_version
from zascarr.services.orchestrator import Orchestrator
from zascarr.services.prowlarr import SearchResult
from zascarr.services.wishlist import WishlistService

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")]

ELIGE_TU = "Hay opciones, pero ninguna coincide sin duda con lo que pediste"
OTRO_NOMBRE = "Se encontraron resultados, pero con otro nombre de serie"


def resultado(titulo: str, *, ed2k: bool = False, seeders: int = 10) -> SearchResult:
    ref = uuid4().hex
    url = f"ed2k://|file|{titulo}|100|{ref}|/" if ed2k else f"magnet:?xt=urn:btih:{ref}"
    return SearchResult(titulo, "prueba", url, 1024, seeders, "comics")


@pytest.fixture
def ajustes(monkeypatch):
    s = get_settings()
    for campo, valor in {
        "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr.test", "prowlarr_api_key": "clave",
        "forum_enabled": False, "blog_feed_enabled": False, "transmission_enabled": True,
        "amule_enabled": False, "politica_busquedas_por_hora": 2,
    }.items():
        monkeypatch.setattr(s, campo, valor)
    return s


class Mundo:
    def __init__(self, url: str):
        self.motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        self.fab = async_sessionmaker(self.motor, expire_on_commit=False)
        self.resultados: list[SearchResult] = []
        self.buscadas: list[str] = []
        self.enviadas: list[str] = []
        self.rechaza: set[str] = set()

    async def guardar(self, *filas):
        async with self.fab() as s:
            for fila in filas:
                s.add(fila)
                await s.flush()
            await s.commit()
        return filas[0]

    async def serie(self, titulo="Batman", **campos) -> Series:
        return await self.guardar(
            Series(id=uuid4(), title=titulo, tradition=ComicTradition.AMERICAN, **campos))

    async def numero(self, serie, numero: str, formato=IssueFormat.SINGLE_ISSUE) -> Issue:
        return await self.guardar(
            Issue(id=uuid4(), series_id=serie.id, issue_number=numero, format=formato))

    async def deseo(self, serie=None, **campos) -> Wishlist:
        campos.setdefault("status", WishlistStatus.WANTED)
        return await self.guardar(
            Wishlist(id=uuid4(), series_id=serie.id if serie else None, **campos))

    async def archivo(self, issue) -> File:
        return await self.guardar(self.fila_de_archivo(issue))

    @staticmethod
    def fila_de_archivo(issue) -> File:
        return File(id=uuid4(), issue_id=issue.id, file_path=f"/lib/{uuid4()}.cbz", file_name="x.cbz",
                    file_format=FileFormat.CBZ)

    def orquestador(self, s) -> Orchestrator:
        async def buscar(consulta, **_k):
            self.buscadas.append(consulta)
            return list(self.resultados)

        async def enviar(url):
            titulo = next(r.title for r in self.resultados if r.download_url == url)
            self.enviadas.append(titulo)
            return None if titulo in self.rechaza else {"hashString": uuid4().hex}

        o = Orchestrator(s)
        o._prowlarr, o._transmission = AsyncMock(), AsyncMock()
        o._prowlarr.search.side_effect = buscar
        o._transmission.add_torrent.side_effect = enviar
        return o

    async def ciclo(self, limit: int = 2) -> int:
        async with self.fab() as s:
            enviados = await self.orquestador(s).process_wishlist(limit=limit)
            await s.commit()
            return enviados

    async def cerrar_llegados(self) -> int:
        async with self.fab() as s:
            hechos = await self.orquestador(s).check_completions()
            await s.commit()
            return hechos

    async def pasan(self, minutos: int) -> None:
        async with self.fab() as s:
            await s.execute(text(
                "update wishlist set last_searched_at = last_searched_at - make_interval(mins => :m), "
                "next_retry_at = next_retry_at - make_interval(mins => :m)"), {"m": minutos})
            await s.commit()

    async def ver(self, deseo) -> Wishlist:
        async with self.fab() as s:
            return (await s.execute(select(Wishlist).where(Wishlist.id == deseo.id))).scalar_one()


@pytest.fixture
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def mundo(url_bd, ajustes):
    m = Mundo(url_bd)
    await m.guardar(LegalAcknowledgment(id=uuid4(), legal_version=current_legal_version()))
    yield m
    await m.motor.dispose()


# ── R1: turnos ───────────────────────────────────────────────────────────────

async def test_82_deseos_se_buscan_todos_antes_de_repetir_ninguno(mundo):
    for n in range(82):
        await mundo.deseo(await mundo.serie(f"Serie {n:03d}"))
    for _ in range(41):
        await mundo.ciclo()
        await mundo.pasan(61)
    assert len(mundo.buscadas) == 82
    assert len(set(mundo.buscadas)) == 82


async def test_entre_los_nunca_buscados_manda_la_prioridad(mundo):
    await mundo.deseo(await mundo.serie("Normal"), priority=5)
    await mundo.deseo(await mundo.serie("Urgente"), priority=1)
    await mundo.ciclo(limit=1)
    assert mundo.buscadas == ["Urgente"]


async def test_los_de_completar_tambien_rotan_y_respetan_su_techo(mundo):
    serie = await mundo.serie("Completar")
    for n in range(1, 21):
        await mundo.deseo(serie, numero=n, origen=WishlistOrigin.POLICY, priority=8)
    for vuelta in range(1, 11):
        await mundo.ciclo()
        assert len(mundo.buscadas) == 2 * vuelta
        await mundo.pasan(61)
    assert len(set(mundo.buscadas)) == 20


async def test_un_envio_fallido_vencido_espera_su_turno(mundo):
    fallido = await mundo.deseo(await mundo.serie("Fallido"), status=WishlistStatus.FAILED, priority=1)
    async with mundo.fab() as s:
        await s.execute(text("update wishlist set last_searched_at = now() - interval '1 hour', retry_count = 1, "
                             "next_retry_at = now() - interval '50 minutes' where id = :i"), {"i": fallido.id})
        await s.commit()
    await mundo.deseo(await mundo.serie("Nuevo"))
    await mundo.ciclo(limit=1)
    await mundo.ciclo(limit=1)
    assert mundo.buscadas == ["Nuevo", "Fallido"]


async def test_no_se_busca_antes_de_las_seis_horas(mundo):
    await mundo.deseo(await mundo.serie("Sola"))
    await mundo.ciclo()
    await mundo.pasan(5 * 60)
    await mundo.ciclo()
    assert mundo.buscadas == ["Sola"]
    await mundo.pasan(61)
    await mundo.ciclo()
    assert mundo.buscadas == ["Sola", "Sola"]


async def test_reintentar_pone_el_deseo_delante(mundo):
    reciente = await mundo.deseo(await mundo.serie("Reciente"))
    await mundo.ciclo()
    otro = await mundo.deseo(await mundo.serie("Otro"))
    async with mundo.fab() as s:
        await s.execute(text("update wishlist set last_searched_at = now() - interval '9 hours' where id = :i"),
                        {"i": otro.id})
        await WishlistService(s).retry(reciente.id)
        await s.commit()
    mundo.buscadas.clear()
    await mundo.ciclo(limit=1)
    assert mundo.buscadas == ["Reciente"]


async def test_un_deseo_sin_consulta_gasta_su_turno(mundo):
    vacio = await mundo.deseo(await mundo.serie(""), priority=1)
    await mundo.deseo(await mundo.serie("Buena"))
    await mundo.ciclo(limit=1)
    await mundo.ciclo(limit=1)
    assert (await mundo.ver(vacio)).last_searched_at is not None
    assert mundo.buscadas == ["Buena"]


# ── R2: cierre ───────────────────────────────────────────────────────────────

async def _descargando(mundo, titulo: str, *, llegado: bool) -> Wishlist:
    serie = await mundo.serie(titulo)
    issue = await mundo.numero(serie, "1")
    deseo = await mundo.deseo(issue_id=issue.id, status=WishlistStatus.DOWNLOADING)
    if llegado:
        await mundo.archivo(issue)
    return deseo


async def test_dos_descargas_atascadas_no_impiden_cerrar_las_demas(mundo):
    for n in range(60):
        await _descargando(mundo, f"Atascada {n}", llegado=False)
    llegados = [await _descargando(mundo, f"Llegada {n}", llegado=True) for n in range(2)]
    assert await mundo.cerrar_llegados() == 2
    for deseo in llegados:
        assert (await mundo.ver(deseo)).status is WishlistStatus.IMPORTED


def _importador(mundo, issue, *, importa=True, reaparece=False):
    from datetime import UTC, datetime

    from zascarr.services.importer import ImportReport

    class Importador:
        def __init__(self, sesion):
            self.sesion = sesion

        async def scan_and_import(self, **_k):
            if importa or reaparece:
                self.sesion.add(mundo.fila_de_archivo(issue))
                await self.sesion.flush()
            return ImportReport(started_at=datetime.now(UTC), imported=["x.cbz"] if importa else [],
                                reappeared=["x.cbz"] if reaparece else [])

    return Importador


@pytest.mark.parametrize("caso", [{"importa": True}, {"importa": False, "reaparece": True}])
async def test_importar_cierra_el_deseo_sin_esperar_al_ciclo(mundo, caso):
    from zascarr.services.ciclo_importador import ejecutar_ciclo_y_avisar
    issue = await mundo.numero(await mundo.serie(), "1")
    deseo = await mundo.deseo(issue_id=issue.id, status=WishlistStatus.DOWNLOADING)
    await ejecutar_ciclo_y_avisar(AsyncMock(), mundo.fab, _importador(mundo, issue, **caso))
    assert (await mundo.ver(deseo)).status is WishlistStatus.IMPORTED


async def test_comprobar_el_disco_a_mano_tambien_cierra(mundo, monkeypatch):
    from zascarr.services import comprobacion_disco as disco
    issue = await mundo.numero(await mundo.serie(), "1")
    deseo = await mundo.deseo(issue_id=issue.id, status=WishlistStatus.DOWNLOADING)
    monkeypatch.setattr(disco, "Importer", _importador(mundo, issue))
    monkeypatch.setattr(disco, "Notifier", lambda: AsyncMock())
    disco.reiniciar_para_pruebas()
    assert disco.iniciar_manual(mundo.fab)
    await disco._tarea
    disco.reiniciar_para_pruebas()
    assert (await mundo.ver(deseo)).status is WishlistStatus.IMPORTED


async def test_importar_nada_no_revisa(mundo, monkeypatch):
    from zascarr.services.ciclo_importador import ejecutar_ciclo_y_avisar
    issue = await mundo.numero(await mundo.serie(), "1")
    espia = AsyncMock(return_value=0)
    monkeypatch.setattr(Orchestrator, "check_completions", espia)
    await ejecutar_ciclo_y_avisar(AsyncMock(), mundo.fab, _importador(mundo, issue, importa=False))
    espia.assert_not_awaited()
    await ejecutar_ciclo_y_avisar(AsyncMock(), mundo.fab, _importador(mundo, issue))
    espia.assert_awaited_once()


async def test_quitar_un_deseo_durante_el_cierre_no_falla(mundo):
    quitado = await _descargando(mundo, "Quitada", llegado=True)
    otro = await _descargando(mundo, "Otra", llegado=True)
    async with mundo.fab() as persona:
        await WishlistService(persona).remove(quitado.id)
        await persona.flush()                       # borrado en curso, aún sin confirmar
        async with mundo.fab() as s:
            await s.execute(text("set local lock_timeout = '3s'"))
            assert await mundo.orquestador(s).check_completions() == 1
            await s.commit()
        await persona.commit()
    assert (await mundo.ver(otro)).status is WishlistStatus.IMPORTED


async def test_un_error_posterior_no_borra_lo_enviado(mundo):
    deseo = await mundo.deseo(await mundo.serie())
    mundo.resultados = [resultado("Batman 012.cbz")]
    async with mundo.fab() as s:
        assert await mundo.orquestador(s).process_wishlist(limit=2) == 1
        await s.rollback()                          # lo que haría un fallo posterior del ciclo
    guardado = await mundo.ver(deseo)
    assert guardado.status is WishlistStatus.DOWNLOADING
    assert guardado.last_searched_at is not None


async def test_si_falla_el_cierre_la_importacion_y_el_aviso_siguen(mundo, monkeypatch):
    from zascarr.services.ciclo_importador import ejecutar_ciclo_y_avisar
    issue = await mundo.numero(await mundo.serie(), "1")
    fallo = AsyncMock(side_effect=RuntimeError("boom"))
    monkeypatch.setattr(Orchestrator, "check_completions", fallo)
    avisador = AsyncMock()
    informe = await ejecutar_ciclo_y_avisar(avisador, mundo.fab, _importador(mundo, issue))
    fallo.assert_awaited_once()
    assert informe.imported == ["x.cbz"]
    avisador.notify_imported.assert_awaited_once()


# ── R3: solo lo seguro se envía solo ─────────────────────────────────────────

async def test_batman_nunca_envia_superman_batman(mundo):
    deseo = await mundo.deseo(await mundo.serie())
    mundo.resultados = [resultado("Superman Batman 12.cbz", seeders=90), resultado("Batman Beyond 012.cbz")]
    await mundo.ciclo()
    assert mundo.enviadas == []
    assert (await mundo.ver(deseo)).status is WishlistStatus.WANTED


async def test_si_falla_el_seguro_no_se_envia_uno_dudoso(mundo):
    deseo = await mundo.deseo(await mundo.serie())
    mundo.resultados = [resultado("Batman 012.cbz", seeders=50), resultado("Batman 013.cbz", seeders=40),
                        resultado("Superman Batman 12.cbz", seeders=90)]
    mundo.rechaza = {"Batman 012.cbz", "Batman 013.cbz"}
    await mundo.ciclo()
    assert mundo.enviadas == ["Batman 012.cbz", "Batman 013.cbz"]
    assert (await mundo.ver(deseo)).status is WishlistStatus.FAILED


async def test_deseo_de_saga_acepta_el_numero_con_ceros(mundo):
    issue = await mundo.numero(await mundo.serie(), "12")
    deseo = await mundo.deseo(issue_id=issue.id)
    mundo.resultados = [resultado("Superman Batman 12.cbz", seeders=90), resultado("Batman 012 (2012).cbz")]
    await mundo.ciclo()
    assert mundo.enviadas == ["Batman 012 (2012).cbz"]
    assert (await mundo.ver(deseo)).status is WishlistStatus.DOWNLOADING


async def test_deseo_de_saga_usa_los_alias_de_su_serie(mundo):
    from zascarr.core.matcher import normalize_title
    serie = await mundo.serie("X-Men")
    await mundo.guardar(LocalAlias(id=uuid4(), series_id=serie.id, pattern_norm=normalize_title("La Patrulla-X"),
                                   estado=EstadoAlias.ACTIVO))
    await mundo.deseo(issue_id=(await mundo.numero(serie, "12")).id)
    mundo.resultados = [resultado("La Patrulla-X 012.cbz")]
    await mundo.ciclo()
    assert mundo.enviadas == ["La Patrulla-X 012.cbz"]


async def test_deseo_de_anual_nunca_se_envia_solo(mundo):
    issue = await mundo.numero(await mundo.serie(), "Annual 1")
    deseo = await mundo.deseo(issue_id=issue.id)
    mundo.resultados = [resultado("Batman Annual 01.cbz"), resultado("Batman 001.cbz")]
    await mundo.ciclo()
    assert mundo.enviadas == []
    assert (await mundo.ver(deseo)).last_error == ELIGE_TU


async def test_el_volumen_de_la_serie_cuenta(mundo):
    await mundo.deseo(await mundo.serie(volume=1), numero=12)
    mundo.resultados = [resultado("Batman Vol 2 012.cbz")]
    await mundo.ciclo()
    assert mundo.enviadas == []


async def test_una_obra_autoconclusiva_se_envia_sin_numero(mundo):
    await mundo.deseo(await mundo.serie("Watchmen", kind=SeriesKind.ONE_SHOT))
    mundo.resultados = [resultado("Watchmen Integral.cbz")]
    await mundo.ciclo()
    assert mundo.enviadas == ["Watchmen Integral.cbz"]


async def test_buscar_ahora_ensena_las_dudosas(mundo):
    deseo = await mundo.deseo(await mundo.serie())
    mundo.resultados = [resultado("Superman Batman 12.cbz"), resultado("Batman 01-12.cbz")]
    async with mundo.fab() as s:
        item = await s.get(Wishlist, deseo.id)
        orquestador = mundo.orquestador(s)
        vistas = await orquestador.preview_candidates(item)
        grupos = agrupar(orquestador.apartados[item.id])
    assert vistas == []
    assert {c.title for g in grupos for c in g.visibles} == {
        "Superman Batman 12.cbz", "Batman 01-12.cbz"}
    assert mundo.enviadas == []


async def test_la_persona_puede_enviar_una_dudosa(mundo):
    deseo = await mundo.deseo(await mundo.serie())
    mundo.resultados = [resultado("Batman 01-12.cbz")]
    await mundo.ciclo()
    assert mundo.enviadas == []
    async with mundo.fab() as s:
        item = await s.get(Wishlist, deseo.id)
        assert await mundo.orquestador(s).send_manual_candidate(item, mundo.resultados[0])
        await s.commit()
    guardado = await mundo.ver(deseo)
    assert guardado.status is WishlistStatus.DOWNLOADING and guardado.last_error is None


# ── R4: motivos ──────────────────────────────────────────────────────────────

async def test_motivo_necesita_que_elijas(mundo):
    deseo = await mundo.deseo(await mundo.serie())
    mundo.resultados = [resultado("Batman 01-12.cbz")]
    await mundo.ciclo()
    guardado = await mundo.ver(deseo)
    assert (guardado.status, guardado.last_error) == (WishlistStatus.WANTED, ELIGE_TU)
    assert not guardado.retry_count and guardado.next_retry_at is None


async def test_motivo_otro_nombre_de_serie(mundo):
    deseo = await mundo.deseo(await mundo.serie("X-Men"))
    mundo.resultados = [resultado("La Patrulla-X 012.cbz")]
    await mundo.ciclo()
    assert (await mundo.ver(deseo)).last_error == OTRO_NOMBRE


@pytest.mark.parametrize(("resultados", "motivo"), [
    (["Batman 01-12.cbz|ed2k", "Batman 7.cbz|ed2k"], "MOTIVO_CANDIDATO_RECHAZADO"),
    (["Batman Especial 12.cbz", "Batman 013.cbz"], "MOTIVO_ELIGE_TU"),
    (["Batman 013.cbz", "Zarpa 12.cbz"], "MOTIVO_NUMERO_DISTINTO"),
    (["Zarpa 12.cbz"], "MOTIVO_OTRO_NOMBRE"),
    ([], "MOTIVO_SIN_RESULTADOS"),
])
async def test_orden_de_los_motivos(mundo, resultados, motivo):
    from zascarr.services import orchestrator as o
    numero = None if motivo == "MOTIVO_CANDIDATO_RECHAZADO" else 12
    deseo = await mundo.deseo(await mundo.serie(), numero=numero)
    mundo.resultados = [resultado(r.split("|")[0], ed2k="|" in r) for r in resultados]
    await mundo.ciclo()
    assert (await mundo.ver(deseo)).last_error == getattr(o, motivo)


# ── BL-ALIAS1: la consulta incorpora los alias activos ───────────────────────

async def test_el_alias_local_activo_se_consulta_en_prowlarr(mundo):
    from zascarr.core.matcher import normalize_title
    serie = await mundo.serie("X-Men")
    await mundo.guardar(LocalAlias(
        id=uuid4(), series_id=serie.id, pattern_norm=normalize_title("La Patrulla-X"),
        estado=EstadoAlias.ACTIVO))
    await mundo.deseo(serie=serie, numero=12)
    mundo.resultados = [resultado("La Patrulla-X 012.cbz")]
    await mundo.ciclo()

    assert mundo.buscadas == ["X-Men 12", "patrulla x"]
    assert mundo.enviadas == ["La Patrulla-X 012.cbz"]


async def test_el_alias_importado_activo_se_consulta(mundo):
    from zascarr.core.matcher import normalize_title
    serie = await mundo.serie("X-Men")
    await mundo.guardar(AliasImportado(
        id=uuid4(), alias_id=uuid4(), version=1,
        patron_norm=normalize_title("The Uncanny X-Men"), series_id=serie.id,
        origen=OrigenAlias.IMPORTADO, estado=EstadoAlias.ACTIVO))
    await mundo.deseo(serie=serie, numero=12)
    mundo.resultados = [resultado("The Uncanny X-Men 012.cbz")]
    await mundo.ciclo()

    assert mundo.buscadas == ["X-Men 12", "uncanny x men"]
    assert mundo.enviadas == ["The Uncanny X-Men 012.cbz"]


async def test_el_alias_importado_propuesto_no_se_consulta(mundo):
    from zascarr.core.matcher import normalize_title
    serie = await mundo.serie("X-Men")
    await mundo.guardar(AliasImportado(
        id=uuid4(), alias_id=uuid4(), version=1,
        patron_norm=normalize_title("The Uncanny X-Men"), series_id=serie.id,
        origen=OrigenAlias.IMPORTADO, estado=EstadoAlias.PROPUESTO))
    await mundo.deseo(serie=serie, numero=12)
    mundo.resultados = [resultado("X-Men 012.cbz")]
    await mundo.ciclo()

    assert mundo.buscadas == ["X-Men 12"]


async def test_una_busqueda_a_mano_no_expande_alias(mundo):
    from zascarr.core.matcher import normalize_title
    serie = await mundo.serie("X-Men")
    await mundo.guardar(LocalAlias(
        id=uuid4(), series_id=serie.id, pattern_norm=normalize_title("La Patrulla-X"),
        estado=EstadoAlias.ACTIVO))
    await mundo.deseo(serie=serie, search_query="X-Men 12")
    mundo.resultados = [resultado("X-Men 012.cbz")]
    await mundo.ciclo()

    assert mundo.buscadas == ["X-Men 12"]


# ── BL-CAND1: un candidato guardado evita la segunda búsqueda ─────────────────

async def test_un_deseo_con_candidato_guardado_se_envia_sin_buscar(mundo):
    from zascarr.services.candidatos import serializar_candidato
    serie = await mundo.serie("Batman")
    candidato = resultado("Batman 012.cbz")
    mundo.resultados = [candidato]
    deseo = await mundo.deseo(serie=serie, numero=12,
                              candidates=[serializar_candidato(candidato)])
    await mundo.ciclo()

    assert mundo.buscadas == []
    assert mundo.enviadas == ["Batman 012.cbz"]
    assert (await mundo.ver(deseo)).status is WishlistStatus.DOWNLOADING


# ── BL-CAD1: la cadencia se estira con la antigüedad ─────────────────────────

async def _envejecer(mundo, deseo, *, dias: int, ultima_hace_horas: int) -> None:
    async with mundo.fab() as s:
        await s.execute(text(
            "update wishlist set added_at = now() - make_interval(days => :d), "
            "last_searched_at = now() - make_interval(hours => :h) where id = :i"),
            {"d": dias, "h": ultima_hace_horas, "i": deseo.id})
        await s.commit()


async def test_un_deseo_de_tres_dias_espera_un_dia(mundo):
    serie = await mundo.serie("Antigua")
    deseo = await mundo.deseo(serie=serie, numero=12)
    await _envejecer(mundo, deseo, dias=3, ultima_hace_horas=7)
    await mundo.ciclo()
    assert mundo.buscadas == []
    await _envejecer(mundo, deseo, dias=3, ultima_hace_horas=25)
    await mundo.ciclo()
    assert mundo.buscadas == ["Antigua 12"]


async def test_un_deseo_de_tres_semanas_espera_una_semana(mundo):
    serie = await mundo.serie("Muy antigua")
    deseo = await mundo.deseo(serie=serie, numero=12)
    await _envejecer(mundo, deseo, dias=21, ultima_hace_horas=48)
    await mundo.ciclo()
    assert mundo.buscadas == []
    await _envejecer(mundo, deseo, dias=21, ultima_hace_horas=8 * 24)
    await mundo.ciclo()
    assert mundo.buscadas == ["Muy antigua 12"]


# ── BL-CAD2: la espera de la fuente no consume la cadencia ───────────────────

HOST_FORO = "https://foro.example:443"


def _foro_en_espera(*, segundos: float = 3600, bloqueo: bool = True):
    from zascarr.services.forum_scraper import ForumFloodControl
    from zascarr.utils.cortesia import cortesia_de_proceso

    if bloqueo:
        cortesia_de_proceso().bloquear("foro", HOST_FORO, segundos, "flood")
    return AsyncMock(side_effect=ForumFloodControl(HOST_FORO, segundos))


async def test_espera_de_fuente_programa_next_retry_en_el_ciclo(mundo, ajustes):
    from zascarr.models import BloqueoCortesia
    from zascarr.services.orchestrator import MOTIVO_FORO_ESPERA
    from zascarr.utils.cortesia import cortesia_de_proceso

    serie = await mundo.serie("Foro")
    ahora = datetime.now(UTC)
    item = await mundo.deseo(
        serie, numero=1, origen=WishlistOrigin.POLICY,
        added_at=ahora - timedelta(days=30), last_searched_at=None)
    async with mundo.fab() as s:
        orq = mundo.orquestador(s)
        orq._forum_candidates = _foro_en_espera()
        await orq.process_wishlist(limit=2)
        await s.commit()

    visto = await mundo.ver(item)
    assert visto.next_retry_at is not None
    assert visto.next_retry_at > ahora + timedelta(minutes=50)
    assert visto.last_searched_at is None
    assert visto.retry_count == 0
    assert visto.last_error == MOTIVO_FORO_ESPERA
    assert visto.status is WishlistStatus.WANTED
    async with mundo.fab() as s:
        fila = (await s.execute(select(BloqueoCortesia).where(
            BloqueoCortesia.fuente == "foro",
            BloqueoCortesia.host == HOST_FORO))).scalar_one_or_none()
    assert fila is not None and fila.motivo == "flood"
    assert cortesia_de_proceso().bloqueo_vigente("foro", HOST_FORO) is not None


async def test_espera_se_confirma_en_preview(mundo, ajustes):
    from zascarr.services.orchestrator import MOTIVO_FORO_ESPERA

    serie = await mundo.serie("Foro")
    ahora = datetime.now(UTC)
    antes = ahora - timedelta(days=2)
    item = await mundo.deseo(
        serie, numero=1, origen=WishlistOrigin.POLICY,
        added_at=ahora - timedelta(days=30), last_searched_at=antes)
    async with mundo.fab() as s:
        orq = mundo.orquestador(s)
        orq._forum_candidates = _foro_en_espera()
        cargado = await s.get(Wishlist, item.id)
        await orq.preview_candidates(cargado)
        await s.commit()

    visto = await mundo.ver(item)
    assert visto.next_retry_at is not None
    assert abs((visto.last_searched_at - antes).total_seconds()) < 1
    assert visto.last_error == MOTIVO_FORO_ESPERA
    assert visto.retry_count == 0
    assert visto.status is WishlistStatus.WANTED


async def test_cadencia_vuelve_tras_busqueda_real(mundo, ajustes):
    from zascarr.services.orchestrator import MOTIVO_FORO_ESPERA, MOTIVO_SIN_RESULTADOS

    serie = await mundo.serie("Foro")
    ahora = datetime.now(UTC)
    item = await mundo.deseo(
        serie, numero=1, origen=WishlistOrigin.POLICY,
        added_at=ahora - timedelta(days=30), last_searched_at=ahora - timedelta(days=2))
    async with mundo.fab() as s:
        orq = mundo.orquestador(s)
        orq._forum_candidates = _foro_en_espera()
        cargado = await s.get(Wishlist, item.id)
        await orq.preview_candidates(cargado)
        await s.commit()
    assert (await mundo.ver(item)).next_retry_at is not None

    async with mundo.fab() as s:
        orq = mundo.orquestador(s)
        orq._forum_candidates = AsyncMock(return_value=[])
        cargado = await s.get(Wishlist, item.id)
        assert (await orq.preview_candidates(cargado)) == []
        await s.commit()
    visto = await mundo.ver(item)
    assert visto.next_retry_at is None
    assert visto.last_error == MOTIVO_SIN_RESULTADOS
    assert visto.last_error != MOTIVO_FORO_ESPERA
    assert visto.last_searched_at is not None
    assert visto.last_searched_at >= ahora


async def test_candidatos_de_prowlarr_no_se_posponen(mundo, ajustes):
    from zascarr.models import BloqueoCortesia

    serie = await mundo.serie("Foro")
    ahora = datetime.now(UTC)
    item = await mundo.deseo(
        serie, numero=1, origen=WishlistOrigin.POLICY,
        added_at=ahora - timedelta(days=30), last_searched_at=ahora - timedelta(days=2))
    mundo.resultados = [resultado("Foro 1.cbz")]
    async with mundo.fab() as s:
        orq = mundo.orquestador(s)
        orq._forum_candidates = _foro_en_espera()
        cargado = await s.get(Wishlist, item.id)
        candidatos = await orq.preview_candidates(cargado)
        await s.commit()
    assert len(candidatos) == 1
    visto = await mundo.ver(item)
    assert visto.next_retry_at is None
    assert visto.last_error is None
    assert visto.last_searched_at is not None
    async with mundo.fab() as s:
        fila = (await s.execute(select(BloqueoCortesia).where(
            BloqueoCortesia.fuente == "foro",
            BloqueoCortesia.host == HOST_FORO))).scalar_one_or_none()
    assert fila is not None


async def test_cupo_politica_no_se_consume_por_espera(mundo, ajustes):
    serie = await mundo.serie("Foro")
    ahora = datetime.now(UTC)
    item = await mundo.deseo(
        serie, numero=1, origen=WishlistOrigin.POLICY,
        added_at=ahora - timedelta(days=30), last_searched_at=ahora - timedelta(days=2))
    async with mundo.fab() as s:
        orq = mundo.orquestador(s)
        orq._forum_candidates = _foro_en_espera()
        cargado = await s.get(Wishlist, item.id)
        await orq.preview_candidates(cargado)
        await s.commit()
        assert await orq._usadas_en_la_hora() == 0
    visto = await mundo.ver(item)
    assert visto.next_retry_at is not None
