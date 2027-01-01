# ruff: noqa: E501, F401, F811
"""«Lo quiero» (BL-QUIERO1) sobre Postgres real, por la aplicación real y con las fuentes y el envío simulados.

Contrato: `docs/design/especificacion-BL-QUIERO1.md`. Nada sale a la red. Se saltan sin `TEST_DATABASE_URL`.
"""
from __future__ import annotations

import asyncio
import os
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text

import zascarr.database
from tests.test_alta_serie_pg import CARPETA, SECRETO, cliente, entorno, serie_en_bd, url_bd
from tests.test_descubrir_dos_pasos_pg import buscar, post, resultado, valor
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import (
    Collection,
    CollectionAutoSearch,
    ComicTradition,
    EstadoAlias,
    File,
    FileFormat,
    Issue,
    IssueFormat,
    LegalAcknowledgment,
    LocalAlias,
    MetadataSource,
    Series,
    SeriesKind,
    Wishlist,
    WishlistOrigin,
    WishlistPolicy,
    WishlistStatus,
    collection_series,
)
from zascarr.services.discovery import ProcedenciaTradicion
from zascarr.services.forum_scraper import ForumFloodControl
from zascarr.services.legal import current_legal_version
from zascarr.services.orchestrator import MOTIVO_FORO_ESPERA, Orchestrator
from zascarr.services.prowlarr import SearchResult

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")


# ── Entorno: aviso aceptado, fuente y cliente encendidos, y ambos simulados ──────────────────────

class Fuentes:
    """Prowlarr, foro y cliente de descarga de mentira."""

    def __init__(self):
        self.consultas: list[str] = []
        self.enviados: list[str] = []
        self.nombres: list[str] = []
        self.foro_espera = False
        self.puerta: asyncio.Event | None = None
        self.puerta_envio: asyncio.Event | None = None


def release(nombre: str, n: int = 0) -> SearchResult:
    return SearchResult(nombre, "indexer", f"magnet:?xt=urn:btih:{abs(hash((nombre, n))):040d}", 30_000_000, 5, "comics")


@pytest.fixture
async def fuentes(entorno, monkeypatch):
    b = entorno.banco
    async with b.motor.begin() as c:
        await c.execute(text("TRUNCATE legal_acknowledgments, collections CASCADE"))
    async with b.fabrica() as s:
        s.add(LegalAcknowledgment(accepted_at=datetime.now(UTC), legal_version=current_legal_version()))
        await s.commit()
    ajustes = get_settings()
    for campo, v in (("secret_key", SECRETO), ("prowlarr_enabled", True), ("prowlarr_url", "http://prowlarr:9696"),
                     ("prowlarr_api_key", "clave"), ("transmission_enabled", True), ("forum_enabled", False),
                     ("blog_feed_enabled", False), ("max_concurrent_downloads", 2), ("politica_busquedas_por_hora", 2)):
        monkeypatch.setattr(ajustes, campo, v)
    monkeypatch.setattr(zascarr.database, "async_session_factory", b.fabrica)
    f = Fuentes()

    async def prowlarr(self, query, settings):
        f.consultas.append(query)
        if f.puerta is not None:
            await f.puerta.wait()
        return [release(n, i) for i, n in enumerate(f.nombres)], None

    async def foro(self, query, numero=None):
        if f.foro_espera:
            raise ForumFloodControl("foro.example:80", 30.0)
        return []

    async def enviar(self, backend, candidato):
        f.enviados.append(candidato.title)
        if f.puerta_envio is not None:
            await f.puerta_envio.wait()
        return "hash"

    monkeypatch.setattr(Orchestrator, "_prowlarr_candidates", prowlarr)
    monkeypatch.setattr(Orchestrator, "_forum_candidates", foro)
    monkeypatch.setattr(Orchestrator, "_send", enviar)
    yield f
    for puerta in (f.puerta, f.puerta_envio):
        if puerta is not None:
            puerta.set()
    await terminar_busquedas()


async def terminar_busquedas() -> None:
    try:
        from zascarr.services import quiero
    except ImportError:
        return
    await asyncio.wait_for(quiero.esperar_busquedas(), 10)


async def get(ruta: str, **params):
    async with cliente() as c:
        return await c.get(ruta, params=params)


async def confirmacion(monkeypatch, tradicion="american", total: int | None = 54, **kw) -> str:
    """El HTML de la confirmación de «Lo quiero» sobre un resultado recién buscado."""
    kw.setdefault("title", "Saga")
    kw.setdefault("start_year", 2012)
    kw.setdefault("cover_url", None)
    html = await buscar(monkeypatch, resultado(numeros_declarados=total, **kw))
    r = await post("/ui/descubrir/revisar", candidata=valor(html, "candidata"), tradition=tradicion, intencion="quiero")
    assert r.status_code == 200, r.text
    return r.text


async def lo_quiero(monkeypatch, alcance: str, numero: str = "", **kw):
    html = await confirmacion(monkeypatch, **kw)
    r = await post("/ui/descubrir/lo-quiero", token=valor(html, "token"), alcance=alcance, numero=numero)
    assert r.status_code == 200, r.text
    return r


async def pedir(serie_id, alcance: str, numero: str = ""):
    r = await post("/ui/wishlist/pedir", series_id=str(serie_id), alcance=alcance, numero=numero)
    assert r.status_code == 200, r.text
    return r


async def sembrar_serie(b, *, titulo="Saga", total: int | None = 3, fuente: str | None = "comic_vine", **kw) -> UUID:
    sid = uuid4()
    async with b.fabrica() as s:
        s.add(Series(id=sid, title=titulo, tradition=ComicTradition.AMERICAN, start_year=2012, total_issues=total,
                     metadata_source=fuente, **kw))
        await s.commit()
    return sid


async def sembrar_numero(b, serie_id: UUID, numero: int, *, archivo: bool = True) -> None:
    async with b.fabrica() as s:
        issue = Issue(id=uuid4(), series_id=serie_id, issue_number=str(numero), format=IssueFormat.SINGLE_ISSUE,
                      sort_order=float(numero))
        s.add(issue)
        if archivo:
            s.add(File(id=uuid4(), file_path=f"/b/{serie_id}/{numero}.cbz", file_name=f"{numero}.cbz",
                       file_format=FileFormat.CBZ, issue_id=issue.id, metadata_={}))
        await s.commit()


async def sembrar_deseo(b, serie_id: UUID, **kw) -> UUID:
    wid = uuid4()
    async with b.fabrica() as s:
        s.add(Wishlist(id=wid, series_id=serie_id, **kw))
        await s.commit()
    return wid


async def deseos(b) -> list[Wishlist]:
    async with b.fabrica() as s:
        return list((await s.execute(select(Wishlist).order_by(Wishlist.numero, Wishlist.added_at))).scalars().all())


async def la_serie(b, titulo="Saga") -> Series:
    (serie,) = await serie_en_bd(b, titulo)
    return serie


# ── R1 ───────────────────────────────────────────────────────────────────────────────────────────

class TestElBoton:
    @pytest.mark.asyncio
    async def test_el_asistente_de_carpeta_no_ofrece_lo_quiero(self, entorno, fuentes, monkeypatch):
        r = await post("/ui/descubrir/revisar", clave=CARPETA, titulo="Flash", anio="1987", tradition="american",
                       intencion="quiero")
        assert r.status_code == 200 and "Crear serie vacía" in r.text
        assert "Lo quiero" not in r.text and "lo-quiero" not in r.text

    @pytest.mark.asyncio
    async def test_la_confirmacion_no_escribe_ni_consulta_fuentes(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch)
        assert "Sí, lo quiero" in html and 'hx-post="/ui/descubrir/lo-quiero"' in html
        assert "Saga (2012)" in html and "Grapa americana" in html and "¿Qué quieres?" in html
        assert "Se añadirá a tu biblioteca y se buscará ahora. Si aparece sin dudas, se descargará." in html
        assert await serie_en_bd(entorno.banco) == [] and await deseos(entorno.banco) == []
        assert fuentes.consultas == []

    @pytest.mark.asyncio
    async def test_con_parecidas_se_decide_antes_de_confirmar(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco)
        html = await confirmacion(monkeypatch)
        assert "Es esta" in html and "Es distinta: crear otra" in html and "Sí, lo quiero" not in html
        assert 'name="intencion" value="quiero"' in html
        r = await post("/ui/descubrir/revisar", candidata=valor(html, "candidata"), tradition="american",
                       intencion="quiero", decision="reutilizar", serie_id=str(sid))
        assert "Sí, lo quiero" in r.text and "Ya la tienes en tu biblioteca." in r.text


# ── R2 ───────────────────────────────────────────────────────────────────────────────────────────

def marcada(html: str) -> str:
    return re.search(r'name="alcance" value="(\w+)"[^>]*\bchecked\b', html).group(1)


def opciones(html: str) -> list[str]:
    return re.findall(r'name="alcance" value="(\w+)"', html)


class TestLaConfirmacion:
    @pytest.mark.asyncio
    async def test_opciones_con_total_fiable(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch)
        assert opciones(html) == ["todos", "nuevos", "numero", "tomo"] and marcada(html) == "todos"
        assert "Todos los números (54) y los que salgan" in html
        assert "Solo los que salgan desde ahora" in html and "Un número:" in html and "Es un solo tomo" in html
        assert "No sabemos cuántos números" not in html

    @pytest.mark.asyncio
    async def test_opciones_sin_total_fiable_lo_dicen(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch, total=None)
        assert opciones(html) == ["ahora_y_salgan", "encontrados", "nuevos", "numero", "tomo"]
        assert marcada(html) == "ahora_y_salgan"
        assert "No sabemos cuántos números tiene esta serie." in html
        assert "Los que haya ahora: los eliges en el paso siguiente" in html
        assert "Lo que haya ahora y lo que salga: eliges lo de ahora y se pedirán los nuevos" in html

    @pytest.mark.asyncio
    async def test_anilist_no_ofrece_todos(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch, "manga", total=300, source=MetadataSource.ANILIST,
                                  tradition_provenance=ProcedenciaTradicion.EXPLICITA)
        assert "todos" not in opciones(html) and marcada(html) == "ahora_y_salgan"

    @pytest.mark.asyncio
    async def test_total_uno_no_se_da_por_tomo_unico(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch, total=1)
        assert marcada(html) == "todos" and "Todos los números (1) y los que salgan" in html

    @pytest.mark.asyncio
    async def test_obra_unica_no_pregunta(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=1, kind=SeriesKind.ONE_SHOT)
        r = await get("/ui/wishlist/pedir", series_id=str(sid))
        assert r.status_code == 200
        assert 'type="radio"' not in r.text and 'type="hidden" name="alcance" value="tomo"' in r.text

    @pytest.mark.asyncio
    async def test_serie_existente_ofrece_lo_mismo(self, entorno, fuentes, monkeypatch):
        await sembrar_serie(entorno.banco, total=54, comic_vine_id=796)
        html = await confirmacion(monkeypatch)
        assert "Ya la tienes en tu biblioteca." in html
        assert opciones(html) == ["todos", "nuevos", "numero", "tomo"]
        sid = (await la_serie(entorno.banco)).id
        await sembrar_numero(entorno.banco, sid, 1)
        await sembrar_numero(entorno.banco, sid, 2)
        assert "tomo" not in opciones(await confirmacion(monkeypatch))

    @pytest.mark.asyncio
    @pytest.mark.parametrize("caso", ["legal", "sin_fuente", "cupo_cero", "veto", "deseo_de_serie"])
    async def test_avisos_de_la_confirmacion(self, entorno, fuentes, monkeypatch, caso):
        b = entorno.banco
        sid = await sembrar_serie(b)
        textos = {
            "legal": "Antes de buscar tienes que aceptar el aviso legal.",
            "sin_fuente": "No hay ninguna fuente de descarga encendida. Se guardará y se buscará cuando enciendas una.",
            "cupo_cero": "La búsqueda automática de números que faltan está desactivada en la configuración.",
            "veto": "La colección «Cerrada» veta la búsqueda automática.",
            "deseo_de_serie": "Sustituye al deseo de toda la serie que ya tenías.",
        }
        limpia = (await get("/ui/wishlist/pedir", series_id=str(sid))).text
        assert not any(t in limpia for t in textos.values())
        if caso == "legal":
            async with b.motor.begin() as c:
                await c.execute(text("TRUNCATE legal_acknowledgments"))
        elif caso == "sin_fuente":
            monkeypatch.setattr(get_settings(), "prowlarr_enabled", False)
        elif caso == "cupo_cero":
            monkeypatch.setattr(get_settings(), "politica_busquedas_por_hora", 0)
        elif caso == "veto":
            async with b.fabrica() as s:
                col = Collection(id=uuid4(), name="Cerrada", auto_search=CollectionAutoSearch.EXCLUIR)
                s.add(col)
                await s.flush()
                await s.execute(collection_series.insert().values(collection_id=col.id, series_id=sid))
                await s.commit()
        else:
            await sembrar_deseo(b, sid)
        html = (await get("/ui/wishlist/pedir", series_id=str(sid))).text
        assert textos[caso] in html
        assert [t for t in textos.values() if t in html] == [textos[caso]]
        if caso == "legal":
            assert 'href="/ui/legal' in html and 'type="submit"' not in html
        else:
            assert 'type="submit"' in html
        if caso == "sin_fuente":
            assert 'href="/ui/ajustes' in html

    @pytest.mark.asyncio
    async def test_desde_ahora_no_promete_buscar(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch)
        assert "Se añadirá a tu biblioteca y se pedirá cada número nuevo cuando salga." in html
        css = (await get("/static/web.css")).text
        assert '.quiero:has([value="nuevos"]:checked) .quiero-texto-buscar' in css
        r = await lo_quiero(monkeypatch, "nuevos")
        await terminar_busquedas()
        assert "Hecho. Se pedirá cada número nuevo cuando salga." in r.text
        assert "se está buscando" not in r.text.lower() and fuentes.consultas == []


# ── R3 ───────────────────────────────────────────────────────────────────────────────────────────

class TestQueSeGuarda:
    @pytest.mark.asyncio
    async def test_todos_activa_completar_y_seguimiento(self, entorno, fuentes, monkeypatch):
        r = await lo_quiero(monkeypatch, "todos", total=3)
        serie = await la_serie(entorno.banco)
        assert serie.wishlist_policy == WishlistPolicy.MISSING and serie.follow_new_issues is True
        assert serie.follow_new_issues_since is not None
        await terminar_busquedas()
        assert [(d.numero, d.origen) for d in await deseos(entorno.banco)] == [
            (n, WishlistOrigin.POLICY) for n in (1, 2, 3)]
        assert "Ver en Deseados" in r.text and "Ver la ficha" in r.text

    @pytest.mark.asyncio
    async def test_desde_ahora_no_cambia_la_politica(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco)
        await pedir(sid, "nuevos")
        serie = await la_serie(entorno.banco)
        assert serie.wishlist_policy == WishlistPolicy.NONE and serie.follow_new_issues is True
        assert await deseos(entorno.banco) == []

    @pytest.mark.asyncio
    async def test_un_numero_crea_un_deseo_con_numero(self, entorno, fuentes, monkeypatch):
        await lo_quiero(monkeypatch, "numero", "7")
        (d,) = await deseos(entorno.banco)
        assert (d.numero, d.issue_id, d.origen) == (7, None, WishlistOrigin.MANUAL)
        serie = await la_serie(entorno.banco)
        assert serie.wishlist_policy == WishlistPolicy.NONE and serie.follow_new_issues is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize("numero", ["", "-1", "10000", "1.5", "doce"])
    async def test_un_numero_fuera_de_rango_no_escribe(self, entorno, fuentes, monkeypatch, numero):
        sid = await sembrar_serie(entorno.banco)
        r = await post("/ui/wishlist/pedir", series_id=str(sid), alcance="numero", numero=numero)
        assert "Escribe un número entre 0 y 9999." in r.text and await deseos(entorno.banco) == []

    @pytest.mark.asyncio
    async def test_un_solo_tomo_marca_la_obra(self, entorno, fuentes, monkeypatch):
        await lo_quiero(monkeypatch, "tomo")
        serie = await la_serie(entorno.banco)
        assert serie.kind == SeriesKind.ONE_SHOT and serie.follow_new_issues is False
        (d,) = await deseos(entorno.banco)
        assert (d.numero, d.issue_id, d.series_id) == (None, None, serie.id)

    @pytest.mark.asyncio
    async def test_el_total_de_comic_vine_llega_firmado_a_la_serie(self, entorno, fuentes, monkeypatch):
        await lo_quiero(monkeypatch, "todos", total=3)
        assert (await la_serie(entorno.banco)).total_issues == 3

    @pytest.mark.asyncio
    async def test_seguir_otra_vez_no_mueve_la_fecha(self, entorno, fuentes, monkeypatch):
        antes = datetime(2020, 1, 1, tzinfo=UTC)
        sid = await sembrar_serie(entorno.banco, follow_new_issues=True, follow_new_issues_since=antes)
        await pedir(sid, "nuevos")
        assert (await la_serie(entorno.banco)).follow_new_issues_since == antes

    @pytest.mark.asyncio
    @pytest.mark.parametrize("alcance", ["todos", "nuevos", "numero", "encontrados", "tomo"])
    async def test_pedir_quita_el_deseo_de_serie_que_lo_frenaba(self, entorno, fuentes, monkeypatch, alcance):
        sid = await sembrar_serie(entorno.banco)
        viejo = await sembrar_deseo(entorno.banco, sid, status=WishlistStatus.FAILED)
        if alcance == "encontrados":                       # nada hasta elegirlos (R5)
            r = await post("/ui/wishlist/pedir-numeros", series_id=str(sid), numeros="2", buscar="false")
            assert r.status_code == 200
        else:
            await pedir(sid, alcance, "2")
        ids = [d.id for d in await deseos(entorno.banco)]
        if alcance == "tomo":
            assert ids == [viejo]                          # es el mismo deseo de la obra: se usa
        else:
            assert viejo not in ids

    @pytest.mark.asyncio
    async def test_un_deseo_de_serie_descargando_no_se_toca(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco)
        viejo = await sembrar_deseo(entorno.banco, sid, status=WishlistStatus.DOWNLOADING)
        r = await pedir(sid, "nuevos")
        assert [d.id for d in await deseos(entorno.banco)] == [viejo]
        assert "se está buscando o descargando: no se toca" in r.text

    @pytest.mark.asyncio
    async def test_doble_envio_no_duplica(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch)
        token = valor(html, "token")
        datos = {"token": token, "alcance": "numero", "numero": "4"}
        respuestas = await asyncio.gather(post("/ui/descubrir/lo-quiero", **datos),
                                          post("/ui/descubrir/lo-quiero", **datos))
        assert [r.status_code for r in respuestas] == [200, 200]
        sid = (await la_serie(entorno.banco)).id
        await asyncio.gather(pedir(sid, "numero", "4"), pedir(sid, "numero", "4"))
        assert [d.numero for d in await deseos(entorno.banco)] == [4]

    @pytest.mark.asyncio
    async def test_numero_que_ya_tienes_no_se_pide(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco)
        await sembrar_numero(entorno.banco, sid, 2)
        r = await pedir(sid, "numero", "2")
        assert "Ya tienes el número 2." in r.text and await deseos(entorno.banco) == []

    @pytest.mark.asyncio
    async def test_si_falla_lo_pedido_la_serie_queda_y_se_dice(self, entorno, fuentes, monkeypatch):
        from zascarr.services import quiero

        async def roto(*a, **kw):
            raise RuntimeError("secreto que no se enseña")
        monkeypatch.setattr(quiero, "pedir", roto)
        r = await lo_quiero(monkeypatch, "numero", "3")
        assert "La serie se ha añadido a tu biblioteca, pero no se ha podido guardar lo que pediste." in r.text
        assert "Volver a intentarlo" in r.text and "secreto" not in r.text
        assert (await la_serie(entorno.banco)).title == "Saga" and await deseos(entorno.banco) == []


# ── R4 ───────────────────────────────────────────────────────────────────────────────────────────

class TestLaBusquedaInmediata:
    @pytest.mark.asyncio
    async def test_la_respuesta_no_espera_a_las_fuentes(self, entorno, fuentes, monkeypatch):
        fuentes.puerta = asyncio.Event()
        r = await asyncio.wait_for(lo_quiero(monkeypatch, "numero", "1"), 5)
        assert "Pedido. Se está buscando ahora." in r.text and fuentes.enviados == []
        fuentes.nombres = ["Saga 001 (2012).cbz"]
        fuentes.puerta.set()
        await terminar_busquedas()
        assert fuentes.enviados == ["Saga 001 (2012).cbz"]

    @pytest.mark.asyncio
    async def test_los_deseos_se_guardan_antes_de_buscar(self, entorno, fuentes, monkeypatch):
        fuentes.puerta = asyncio.Event()
        await lo_quiero(monkeypatch, "todos", total=3)
        # Otra sesión ya los ve: un reinicio aquí no pierde nada.
        assert [(d.numero, d.status) for d in await deseos(entorno.banco)] == [
            (n, WishlistStatus.WANTED) for n in (1, 2, 3)]

    @pytest.mark.asyncio
    async def test_la_busqueda_inmediata_respeta_el_cupo_por_hora(self, entorno, fuentes, monkeypatch):
        otra = await sembrar_serie(entorno.banco, titulo="Otra")
        await sembrar_deseo(entorno.banco, otra, origen=WishlistOrigin.POLICY, numero=1,
                            last_searched_at=datetime.now(UTC) - timedelta(minutes=5))
        r = await lo_quiero(monkeypatch, "todos", total=5)
        await terminar_busquedas()
        assert fuentes.consultas == ["Saga 1"]
        assert "Pedidos 5 números. Se buscan ahora los 1 primeros" not in r.text
        assert "Pedidos 5 números. Se busca ahora el primero y el resto por turnos, unos 2 cada hora." in r.text

    @pytest.mark.asyncio
    async def test_como_mucho_dos_a_mano(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        r = await post("/ui/wishlist/pedir-numeros", series_id=str(sid), numeros=["1", "2", "3", "4"], buscar="true")
        await terminar_busquedas()
        assert sorted(fuentes.consultas) == ["Saga 1", "Saga 2"]
        assert "Pedidos 4 números. Se buscan ahora los 2 primeros y el resto por turnos." in r.text

    @pytest.mark.asyncio
    async def test_lo_dudoso_no_se_envia_al_pedirlo(self, entorno, fuentes, monkeypatch):
        fuentes.nombres = ["Saga 001 - Especial de verano (2012).cbz"]
        await lo_quiero(monkeypatch, "numero", "1")
        await terminar_busquedas()
        assert fuentes.consultas and fuentes.enviados == []
        (d,) = await deseos(entorno.banco)
        assert d.status == WishlistStatus.WANTED and d.last_error

    @pytest.mark.asyncio
    async def test_ciclo_y_busqueda_inmediata_no_envian_dos_veces(self, entorno, fuentes, monkeypatch):
        from zascarr.services import quiero

        sid = await sembrar_serie(entorno.banco)
        wid = await sembrar_deseo(entorno.banco, sid, numero=1)
        fuentes.nombres = ["Saga 001 (2012).cbz"]
        fuentes.puerta_envio = asyncio.Event()

        async def ciclo():
            async with entorno.banco.fabrica() as s:
                await Orchestrator(s).process_wishlist()
                await s.commit()
        tarea = asyncio.create_task(ciclo())
        for _ in range(200):
            if fuentes.enviados:
                break
            await asyncio.sleep(0.02)
        assert fuentes.enviados, "el ciclo no llegó a enviar"
        quiero.lanzar(sid, [wid])
        await asyncio.sleep(0.3)
        fuentes.puerta_envio.set()
        await tarea
        await terminar_busquedas()
        assert fuentes.enviados == ["Saga 001 (2012).cbz"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("alcance, total, por_hora, texto", [
        ("todos", 5, 2, "Pedidos 5 números. Se buscan ahora los 2 primeros y el resto por turnos, unos 2 cada hora."),
        ("todos", 5, 0, "Pedidos 5 números."),
        ("todos", 2, 2, "Pedidos 2 números. Se buscan ahora."),
        ("numero", 5, 2, "Pedido. Se está buscando ahora."),
        ("tomo", 5, 2, "Pedido. Se está buscando ahora."),
        ("nuevos", 5, 2, "Hecho. Se pedirá cada número nuevo cuando salga."),
    ])
    async def test_textos_de_la_respuesta(self, entorno, fuentes, monkeypatch, alcance, total, por_hora, texto):
        monkeypatch.setattr(get_settings(), "politica_busquedas_por_hora", por_hora)
        r = await lo_quiero(monkeypatch, alcance, "1", total=total)
        await terminar_busquedas()
        assert texto in r.text
        assert 'href="/ui/wishlist">Ver en Deseados</a>' in r.text and "Ver la ficha" in r.text
        assert "hx-trigger=\"every" not in r.text

    @pytest.mark.asyncio
    async def test_todos_sin_cupo_dice_que_va_por_turnos(self, entorno, fuentes, monkeypatch):
        otra = await sembrar_serie(entorno.banco, titulo="Otra")
        for n in (1, 2):
            await sembrar_deseo(entorno.banco, otra, origen=WishlistOrigin.POLICY, numero=n,
                                last_searched_at=datetime.now(UTC) - timedelta(minutes=5))
        r = await lo_quiero(monkeypatch, "todos", total=5)
        await terminar_busquedas()
        assert "Pedidos 5 números. Se buscarán por turnos, unos 2 cada hora." in r.text and fuentes.consultas == []


# ── R5 ───────────────────────────────────────────────────────────────────────────────────────────

async def encontrados(sid):
    r = await post("/ui/wishlist/numeros-encontrados", series_id=str(sid))
    assert r.status_code == 200, r.text
    return r.text


def casillas(html: str) -> list[int]:
    return [int(n) for n in re.findall(r'type="checkbox" name="numeros" value="(\d+)"', html)]


class TestElegirNumeros:
    @pytest.mark.asyncio
    async def test_al_confirmar_encontrados_la_tarjeta_busca(self, entorno, fuentes, monkeypatch):
        r = await lo_quiero(monkeypatch, "encontrados", total=None)
        assert 'hx-post="/ui/wishlist/numeros-encontrados"' in r.text and 'hx-trigger="load"' in r.text
        assert "Buscando…" in r.text and "Cancelar" in r.text
        assert fuentes.consultas == [] and await deseos(entorno.banco) == []
        assert (await la_serie(entorno.banco)).follow_new_issues is False

    @pytest.mark.asyncio
    async def test_numeros_encontrados_seguros_y_sin_repetir(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        fuentes.nombres = ["Saga 002 (2012).cbz", "Saga 001 (2012).cbz", "Saga 002 (2012) digital.cbr",
                           "Saga Deluxe 003.cbz", "Otra cosa 004.cbz"]
        html = await encontrados(sid)
        assert casillas(html) == [1, 2] and "checked" not in html
        assert "Pedir los marcados" in html and fuentes.consultas == ["Saga"]

    @pytest.mark.asyncio
    async def test_como_mucho_cien_y_se_dice(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        fuentes.nombres = [f"Saga {n:03d} (2012).cbz" for n in range(1, 106)]
        html = await encontrados(sid)
        assert casillas(html) == list(range(1, 101)) and "Hay más: aquí salen los primeros 100." in html

    @pytest.mark.asyncio
    async def test_no_ofrece_los_que_ya_tienes_o_pediste(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        await sembrar_numero(entorno.banco, sid, 1)
        await sembrar_deseo(entorno.banco, sid, numero=2)
        fuentes.nombres = [f"Saga {n:03d} (2012).cbz" for n in (1, 2, 3)]
        assert casillas(await encontrados(sid)) == [3]

    @pytest.mark.asyncio
    async def test_cuenta_paquetes_y_dudosos(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        fuentes.nombres = ["Saga 001 (2012).cbz", "Saga 001-012 (2012).cbz", "Saga TPB 02.cbz"]
        assert "También hay 2 paquetes, tomos o nombres dudosos que no se piden solos." in await encontrados(sid)

    @pytest.mark.asyncio
    async def test_sin_resultados_ofrece_alternativas(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        html = await encontrados(sid)
        assert "No hemos encontrado números sueltos ahora." in html
        assert "Pedir los que salgan" in html and "Pedir un número" in html

    @pytest.mark.asyncio
    async def test_espera_del_foro_no_dice_que_no_hay(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        fuentes.foro_espera = True
        html = await encontrados(sid)
        assert MOTIVO_FORO_ESPERA in html and "No hemos encontrado" not in html

    @pytest.mark.asyncio
    async def test_buscar_numeros_no_guarda_ni_envia(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        fuentes.nombres = ["Saga 001 (2012).cbz"]
        await encontrados(sid)
        assert await deseos(entorno.banco) == [] and fuentes.enviados == []

    @pytest.mark.asyncio
    async def test_lo_que_hay_ahora_usa_los_alias_activos(self, entorno, fuentes):
        sid = await sembrar_serie(entorno.banco, titulo="X-Men", total=None)
        async with entorno.banco.fabrica() as s:
            s.add(LocalAlias(id=uuid4(), series_id=sid, pattern_norm="patrulla x",
                             estado=EstadoAlias.ACTIVO))
            await s.commit()
        fuentes.nombres = ["La Patrulla-X 001.cbz"]

        html = await encontrados(sid)

        assert fuentes.consultas == ["X-Men", "patrulla x"]
        assert casillas(html) == [1]

    @pytest.mark.asyncio
    async def test_pedir_los_marcados(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        r = await post("/ui/wishlist/pedir-numeros", series_id=str(sid), numeros=["3", "5"], buscar="true")
        assert r.status_code == 200
        await terminar_busquedas()
        assert [(d.numero, d.origen) for d in await deseos(entorno.banco)] == [
            (3, WishlistOrigin.MANUAL), (5, WishlistOrigin.MANUAL)]
        assert (await la_serie(entorno.banco)).follow_new_issues is False
        r = await post("/ui/wishlist/pedir-numeros", series_id=str(sid), buscar="true")
        assert "No has marcado ningún número." in r.text

    @pytest.mark.asyncio
    async def test_ahora_y_salgan_no_enciende_el_seguimiento_hasta_marcar(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco, total=None)
        r = await pedir(sid, "ahora_y_salgan")
        assert 'hx-post="/ui/wishlist/numeros-encontrados"' in r.text
        assert '"seguir": "true"' in r.text
        assert await deseos(entorno.banco) == []
        assert (await la_serie(entorno.banco)).follow_new_issues is False

        fuentes.nombres = ["Saga 001 (2012).cbz"]
        html = (await post("/ui/wishlist/numeros-encontrados", series_id=str(sid),
                           seguir="true", buscar="false")).text
        assert casillas(html) == [1]
        assert 'name="seguir" value="true"' in html
        assert "También se seguirá la serie" in html

        r = await post("/ui/wishlist/pedir-numeros", series_id=str(sid),
                       numeros=["1"], seguir="true", buscar="false")
        assert "También se pedirá cada número nuevo cuando salga." in r.text
        serie = await la_serie(entorno.banco)
        assert serie.follow_new_issues is True and serie.follow_new_issues_since is not None
        assert serie.wishlist_policy == WishlistPolicy.NONE and serie.total_issues is None
        assert [(d.numero, d.origen) for d in await deseos(entorno.banco)] == [
            (1, WishlistOrigin.MANUAL)]


# ── R6 ───────────────────────────────────────────────────────────────────────────────────────────

class TestAnadirADeseados:
    @pytest.mark.asyncio
    async def test_anadir_a_deseados_pregunta_y_no_busca(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco)
        lista = (await get("/ui/wishlist/buscar-serie", q="Saga")).text
        assert f'hx-get="/ui/wishlist/pedir?series_id={sid}"' in lista and "/ui/wishlist/anadir" not in lista
        pregunta = (await get("/ui/wishlist/pedir", series_id=str(sid))).text
        assert "¿Qué quieres?" in pregunta and ">Añadir a deseados</button>" in pregunta
        assert "Se buscará en los próximos turnos." in pregunta and "Sí, lo quiero" not in pregunta
        assert await deseos(entorno.banco) == []
        r = await pedir(sid, "numero", "1")
        await terminar_busquedas()
        assert "Pedido. Se buscará en los próximos turnos." in r.text and fuentes.consultas == []
        assert len(await deseos(entorno.banco)) == 1

    @pytest.mark.asyncio
    async def test_tras_solo_anadir_pregunta_lo_mismo(self, entorno, fuentes, monkeypatch):
        html = await buscar(monkeypatch, resultado())
        v = await post("/ui/descubrir/revisar", candidata=valor(html, "candidata"), tradition="american")
        r = await post("/ui/descubrir/crear", token=valor(v.text, "token"))
        sid = (await serie_en_bd(entorno.banco))[0].id
        assert f'hx-get="/ui/wishlist/pedir?series_id={sid}"' in r.text and "/ui/wishlist/anadir" not in r.text

    @pytest.mark.asyncio
    async def test_la_api_json_no_cambia(self, entorno, fuentes, monkeypatch):
        sid = await sembrar_serie(entorno.banco)

        async def _get_db_que_confirma():                  # como el `get_db` real
            async with entorno.banco.fabrica() as s:
                yield s
                await s.commit()
        app.dependency_overrides[get_db] = _get_db_que_confirma
        async with cliente() as c:
            r = await c.post("/api/wishlist", json={"series_id": str(sid)})
        assert r.status_code in (200, 201), r.text
        await terminar_busquedas()
        (d,) = await deseos(entorno.banco)
        assert (d.numero, d.issue_id) == (None, None) and fuentes.consultas == []
        serie = await la_serie(entorno.banco)
        assert serie.wishlist_policy == WishlistPolicy.NONE and serie.follow_new_issues is False


# ── R7 ───────────────────────────────────────────────────────────────────────────────────────────

def formulario_deshacer(html: str) -> dict:
    assert 'name="con_deseos" value="1"' in html, html
    return {"series_id": valor(html, "series_id"), "operacion_id": valor(html, "operacion_id"), "con_deseos": "1"}


class TestDeshacer:
    @pytest.mark.asyncio
    async def test_deshacer_borra_serie_y_deseos(self, entorno, fuentes, monkeypatch):
        r = await lo_quiero(monkeypatch, "todos", total=3)
        await terminar_busquedas()
        d = await post("/ui/descubrir/deshacer", **formulario_deshacer(r.text))
        assert "ya no está en tu biblioteca" in d.text, d.text
        assert await serie_en_bd(entorno.banco) == [] and await deseos(entorno.banco) == []

    @pytest.mark.asyncio
    async def test_no_hay_deshacer_si_la_serie_ya_existia(self, entorno, fuentes, monkeypatch):
        await sembrar_serie(entorno.banco, total=54, comic_vine_id=796)
        r = await lo_quiero(monkeypatch, "nuevos")
        assert "Deshacer" not in r.text and "Ver la ficha" in r.text

    @pytest.mark.asyncio
    @pytest.mark.parametrize("estado", [WishlistStatus.SEARCHING, WishlistStatus.DOWNLOADING,
                                        WishlistStatus.DOWNLOADED, WishlistStatus.IMPORTED, "en_marcha"])
    async def test_deshacer_se_niega_si_ya_se_busca_o_descarga(self, entorno, fuentes, monkeypatch, estado):
        if estado == "en_marcha":                  # la búsqueda inmediata no confirma «buscando» en la BD
            fuentes.puerta = asyncio.Event()
        r = await lo_quiero(monkeypatch, "numero", "1")
        datos = formulario_deshacer(r.text)
        if estado != "en_marcha":
            await terminar_busquedas()
            async with entorno.banco.motor.begin() as c:
                await c.execute(text("UPDATE wishlist SET status = :s"), {"s": estado.value})
        d = await asyncio.wait_for(post("/ui/descubrir/deshacer", **datos), 5)
        assert "Ya se está buscando o descargando: quítalo desde Deseados." in d.text
        assert len(await serie_en_bd(entorno.banco)) == 1 and len(await deseos(entorno.banco)) == 1

    @pytest.mark.asyncio
    async def test_deshacer_del_alta_normal_no_cambia(self, entorno, fuentes, monkeypatch):
        r = await lo_quiero(monkeypatch, "numero", "1")
        await terminar_busquedas()
        datos = formulario_deshacer(r.text)
        datos.pop("con_deseos")
        d = await post("/ui/descubrir/deshacer", **datos)
        assert "La serie ya tiene deseados o una política de búsqueda" in d.text
        assert len(await serie_en_bd(entorno.banco)) == 1


# ── Contrato ─────────────────────────────────────────────────────────────────────────────────────

class TestContrato:
    @pytest.mark.asyncio
    async def test_alcance_desconocido_no_escribe(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch)
        r = await post("/ui/descubrir/lo-quiero", token=valor(html, "token"), alcance="todo")
        assert r.status_code == 422
        assert await serie_en_bd(entorno.banco) == [] and await deseos(entorno.banco) == []

    @pytest.mark.asyncio
    async def test_todos_sin_total_fiable_se_rechaza(self, entorno, fuentes, monkeypatch):
        html = await confirmacion(monkeypatch, total=None)
        r = await post("/ui/descubrir/lo-quiero", token=valor(html, "token"), alcance="todos")
        assert r.status_code == 200 and "No sabemos cuántos números tiene esta serie." in r.text
        assert await serie_en_bd(entorno.banco) == [] and await deseos(entorno.banco) == []
        sid = await sembrar_serie(entorno.banco, titulo="Sin total", total=None)
        r = await post("/ui/wishlist/pedir", series_id=str(sid), alcance="todos")
        assert "No sabemos cuántos números tiene esta serie." in r.text
        assert (await la_serie(entorno.banco, "Sin total")).wishlist_policy == WishlistPolicy.NONE
