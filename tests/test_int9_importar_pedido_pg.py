# ruff: noqa: E501
"""BL-INT9, parte A: el número que pediste entra en su serie.

Especificación: `docs/design/especificacion-BL-INT9.md` §4. Datos inventados y Postgres real.
Los cerrojos y las cancelaciones simultáneas, en `test_int9_concurrencia_pg.py`."""
from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, update

from tests._int9_pg import Taller, cbz
from tests.test_b23_flujo_pg import entorno, url_bd  # noqa: F401  (fixtures compartidas)
from zascarr.models import Issue, IssueFormat, Wishlist, WishlistStatus
from zascarr.services import importer as mod

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]


@pytest.fixture
def t(entorno) -> Taller:  # noqa: F811
    return Taller(entorno)


def al_preparar(monkeypatch, accion):
    """Ejecuta `accion` con el archivo ya preparado: entre la decisión y la creación del número."""
    original, bucle = mod.preparar_en_raiz, asyncio.get_running_loop()

    def preparar(*a, **k):
        preparado = original(*a, **k)
        asyncio.run_coroutine_threadsafe(accion(), bucle).result(15)
        return preparado

    monkeypatch.setattr(mod, "preparar_en_raiz", preparar)


# ── R1, R2, R7, R8 ──────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("ajuste", [False, True], ids=["ajuste-apagado", "ajuste-encendido"])
@pytest.mark.parametrize("numeros", [range(1, 11), ()], ids=["con-numeros", "sin-numeros"])
async def test_numero_pedido_entra_en_su_serie_y_cierra_el_deseo(t, ajuste, numeros):
    t.ajustes.import_create_missing_issue = ajuste
    sid = await t.serie(numeros=numeros)
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")

    informe = await t.ciclo()

    f = await t.ha_entrado(sid, wid)
    assert f.ruta.name == "Zorvak #011.cbz"
    assert len(informe.imported) == 1 and informe.unsorted == []


async def test_un_alias_confirmado_vale_como_titulo(t):
    sid = await t.serie(alias="mirdal")
    wid = await t.deseo(sid)
    cbz(t.transmission / "Mirdal 011.cbz")
    await t.ciclo()
    await t.ha_entrado(sid, wid)


async def test_titulo_parecido_no_crea_numero(t):
    sid = await t.serie("Zorvak el Navegante")
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak el Navegant 011.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)
    (candidata,) = (await t.unico()).metadata["candidates"]       # la serie se reconoció, por parecido
    assert candidata["series_id"] == str(sid) and candidata["score"] < 1


async def test_un_omnibus_11_no_vale_por_la_grapa_11(t):
    sid = await t.serie()
    async with t.fabrica() as s:
        s.add(Issue(series_id=sid, issue_number="11", format=IssueFormat.OMNIBUS))
        await s.commit()
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    assert (await t.unico()).por_revisar
    (unico,) = await t.numeros(sid)
    assert unico.format == IssueFormat.OMNIBUS
    assert await t.estado_de(wid) == "downloading"


async def test_un_numero_desmesurado_no_rompe_el_ciclo(t):
    """No cabe en `Wishlist.numero`: ni se busca un deseo con él."""
    sid = await t.serie()
    cbz(t.transmission / "Zorvak #99999999999.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, None, "99999999999")


async def test_sin_deseo_va_a_por_revisar(t):
    sid = await t.serie()
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid)


async def test_deseo_de_la_serie_entera_no_basta(t):
    sid = await t.serie()
    wid = await t.deseo(sid, None)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


async def test_deseo_de_otra_serie_o_numero_no_basta(t):
    sid, otra = await t.serie(), await t.serie("Mirdal")
    abiertos = [await t.deseo(otra, 11), await t.deseo(sid, 12)]
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid)
    assert [await t.estado_de(w) for w in abiertos] == ["downloading"] * 2


@pytest.mark.parametrize("estado", [e for e in WishlistStatus if e != WishlistStatus.DOWNLOADING],
                         ids=lambda e: e.value)
async def test_deseo_que_no_se_esta_descargando_no_basta(t, estado):
    sid = await t.serie()
    wid = await t.deseo(sid, estado=estado)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid)
    assert await t.estado_de(wid) == estado.value


# ── R19: por qué cliente llega ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(("carpeta", "cliente"),
                         [("amule", "transmission"), ("transmission", "amule")])
async def test_archivo_de_la_carpeta_de_otro_cliente_no_basta(t, carpeta, cliente):
    sid = await t.serie()
    wid = await t.deseo(sid, cliente=cliente)
    cbz(getattr(t, carpeta) / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


@pytest.mark.parametrize("cliente", ["transmission", "amule"])
async def test_subcarpeta_del_cliente_vale(t, cliente):
    sid = await t.serie()
    wid = await t.deseo(sid, cliente=cliente)
    cbz(getattr(t, cliente) / "lote" / "Zorvak" / "Zorvak #11.cbz")
    await t.ciclo()
    await t.ha_entrado(sid, wid)


async def test_carpeta_de_transmission_traducida_vale(t):
    """BL-CICLO2: la carpeta se configura con el nombre que tiene en la Pi."""
    t.ajustes.host_downloads_dir = "/mnt/inventada/descargas"
    t.ajustes.transmission_download_dir = "/mnt/inventada/descargas/comics"
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.general / "comics" / "Zorvak #11.cbz")
    await t.ciclo()
    await t.ha_entrado(sid, wid)


@pytest.mark.parametrize("cliente", ["transmission", "amule"])
async def test_carpeta_general_de_descargas_no_acredita(t, cliente):
    sid = await t.serie()
    wid = await t.deseo(sid, cliente=cliente)
    cbz(t.general / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


@pytest.mark.parametrize("cliente", ["transmission", "amule"])
@pytest.mark.parametrize("caso", ["la-misma", "enlace", "una-dentro-de-otra"])
async def test_carpetas_que_coinciden_o_se_contienen_no_acreditan(t, caso, cliente):
    dentro = t.transmission
    if caso == "la-misma":
        t.ajustes.amule_incoming_dir = str(t.transmission)
    elif caso == "enlace":
        t.transmission.mkdir()
        t.amule.symlink_to(t.transmission, target_is_directory=True)
    else:
        dentro = t.transmission / "amule"
        t.ajustes.amule_incoming_dir = str(dentro)
    sid = await t.serie()
    wid = await t.deseo(sid, cliente=cliente)
    cbz(dentro / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


async def test_una_carpeta_que_no_se_puede_leer_no_acredita_a_nadie(t, monkeypatch):
    """Podría ser la misma: sin leerla no se sabe."""
    from zascarr.services import numero_pedido

    def stat(ruta):
        if str(ruta) == str(t.amule):
            raise PermissionError(13, "inventado")
        return os.stat(ruta)

    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    monkeypatch.setattr(numero_pedido, "os", SimpleNamespace(stat=stat))     # solo ahí, no en todo el proceso
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


async def test_fuera_de_la_carpeta_interior_acredita_la_exterior(t):
    t.ajustes.amule_incoming_dir = str(t.transmission / "amule")
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.ha_entrado(sid, wid)


@pytest.mark.parametrize("cliente", [None, "", "otro"])
async def test_deseo_sin_cliente_no_basta(t, cliente):
    sid = await t.serie()
    wid = await t.deseo(sid, cliente=cliente)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


async def test_archivo_dejado_a_mano_en_la_carpeta_del_cliente_se_acepta(t):
    """Limitación aceptada (§3): no se distingue de la descarga. La verdadera, después, es otra copia."""
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.ha_entrado(sid, wid)

    cbz(t.transmission / "Zorvak 011 (2012) (Digital).cbz")
    await t.ciclo()
    assert [f.en for f in await t.archivos()] == [("Zorvak", 2011, "11")] * 2
    assert len(await t.numeros(sid)) == 1


# ── R3 y R4: qué dice el nombre ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre", [
    "Zorvak 011-012.cbz", "Zorvak Tomo 11.cbz", "Zorvak Integral 11.cbz", "Zorvak Especial 11.cbz",
    "Zorvak 11a.cbz", "Zorvak 11.5.cbz", "Zorvak - La Torre 011.cbz", "Zorvak Vol. 3 011.cbz",
])
async def test_nombre_dudoso_no_crea_numero(t, nombre):
    sid = await t.serie(volumen=2)
    wid = await t.deseo(sid)
    cbz(t.transmission / nombre)
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


@pytest.mark.parametrize(("titulo", "alias", "nombre", "numero"), [
    ("Zorvak Annual", None, "Zorvak Annual 003.cbz", 3), ("Zorvak", None, "Zorvak Annual 011.cbz", 11),
    # Con un alias, el nombre no basta para saberlo: cuentan también el título y lo que diga el archivo.
    ("Zorvak Annual", "mirdal", "Mirdal 011.cbz", 11), ("Zorvak", "zorvak annual", "Zorvak Annual 011.cbz", 11)])
async def test_anual_no_crea_numero_aunque_la_serie_sea_de_anuales(t, titulo, alias, nombre, numero):
    sid = await t.serie(titulo, numeros=(1, 2), alias=alias)
    wid = await t.deseo(sid, numero)
    cbz(t.transmission / nombre)
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid, str(numero))


@pytest.mark.parametrize("ruta", ["Zorvak Vol. 2 011.cbz", "Zorvak Vol. 2/Zorvak 011.cbz"])
async def test_volumen_declarado_y_serie_sin_volumen_no_crea(t, ruta):
    sid = await t.serie(volumen=None)
    wid = await t.deseo(sid)
    cbz(t.transmission / ruta)
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


@pytest.mark.parametrize("ruta", ["Zorvak Vol. 2 011.cbz", "Zorvak Vol. 2/Zorvak 011.cbz",
                                  "Zorvak v2011 011.cbz", "Zorvak v2012 011.cbz"])
async def test_volumen_declarado_que_cuadra_crea(t, ruta):
    sid = await t.serie(volumen=2)
    wid = await t.deseo(sid)
    cbz(t.transmission / ruta)
    await t.ciclo()
    await t.ha_entrado(sid, wid)


@pytest.mark.parametrize(("anio", "ruta"), [
    (2011, "Zorvak v1998 011.cbz"), (2011, "Zorvak v2018 011.cbz"),
    (2011, "Zorvak v1998/Zorvak 011.cbz"), (None, "Zorvak v2011 011.cbz")])
async def test_volumen_que_es_un_anio_y_no_cuadra_no_crea(t, anio, ruta):
    sid = await t.serie(anio=anio)
    wid = await t.deseo(sid)
    cbz(t.transmission / ruta)
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


@pytest.mark.parametrize(("nombre", "xml"), [
    ("Zorvak 011 (1998).cbz", None), ("Zorvak 011.cbz", "<Year>1998</Year>")])
async def test_anio_anterior_a_la_serie_no_crea_numero(t, nombre, xml):
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / nombre, xml)
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


# ── R5: la lista de la fuente ───────────────────────────────────────────────────────────────────

async def test_numero_que_no_figura_no_se_crea(t):
    sid = await t.serie(lista=list(range(1, 11)), con_archivo=True)
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


async def test_numero_que_figura_se_crea(t):
    sid = await t.serie(lista=list(range(1, 13)), con_archivo=True)
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.ha_entrado(sid, wid)


async def test_sin_lista_fiable_basta_el_resto(t):
    """La mayoría de los números están fuera de la lista: puede ser la de otra serie."""
    sid = await t.serie(lista=[1, 2, 3], con_archivo=True)
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.ha_entrado(sid, wid)


# ── R6: ComicInfo.xml ───────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("xml", [
    "<Series>Mirdal</Series><Number>11</Number>", "<Series>Mirdal</Series>",
    "<Series>Zorvak</Series><Number>12</Number>", "<Number>12</Number>",
    "<Series>Zorvak</Series><Number>11</Number><Volume>3</Volume>", "<Volume>3</Volume>",
    "<Series>Zorvak</Series><Number>11</Number><Volume>1998</Volume>", "<Volume>1998</Volume>",
])
async def test_comicinfo_que_contradice_no_crea(t, xml):
    sid = await t.serie(volumen=2)
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz", xml)
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


@pytest.mark.parametrize(("volumen", "xml"), [
    (2, "<Series>Zorvak</Series><Number>11</Number><Volume>2</Volume><Year>2012</Year>"),
    (2, "<Series>ZORVAK</Series><Number>011</Number><Volume>2011</Volume>"),
    (2, "<Series>Zorvak</Series>"), (2, "<Summary>Texto</Summary>"),
    (None, "<Series>Zorvak</Series><Number>11</Number><Volume>1</Volume>"),
])
async def test_comicinfo_coherente_o_incompleto_no_impide(t, volumen, xml):
    sid = await t.serie(volumen=volumen)
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz", xml)
    await t.ciclo()
    await t.ha_entrado(sid, wid)


# ── R9, R20 y R22: qué cambia entre la decisión y la creación ───────────────────────────────────

@pytest.mark.parametrize("como", ["quitado", "ya-lo-tengo"])
async def test_deseo_cancelado_antes_de_crear_va_a_por_revisar(t, monkeypatch, como):
    sid = await t.serie()
    wid = await t.deseo(sid)

    async def cancelar():
        async with t.fabrica() as s:
            await s.execute(delete(Wishlist).where(Wishlist.id == wid) if como == "quitado" else
                            update(Wishlist).where(Wishlist.id == wid).values(status="wanted"))
            await s.commit()

    al_preparar(monkeypatch, cancelar)
    cbz(t.transmission / "Zorvak 011 (2012) (Digital).cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)
    assert (await t.unico()).ruta.name == "Zorvak 011 (2012) (Digital).cbz"


@pytest.mark.parametrize("escrito", ["11", "011"])
async def test_se_usa_la_grapa_creada_mientras_tanto(t, monkeypatch, escrito):
    sid = await t.serie()
    wid = await t.deseo(sid)

    async def crear():
        async with t.fabrica() as s:
            s.add(Issue(series_id=sid, issue_number=escrito))
            await s.commit()

    al_preparar(monkeypatch, crear)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    assert (await t.unico()).en == ("Zorvak", 2011, escrito)
    assert len(await t.numeros(sid, "11")) + len(await t.numeros(sid, "011")) == 1
    assert await t.estado_de(wid) == "imported"


async def test_numero_creado_con_otro_formato_va_a_por_revisar(t, monkeypatch):
    sid = await t.serie()
    wid = await t.deseo(sid)

    async def crear():
        async with t.fabrica() as s:
            s.add(Issue(series_id=sid, issue_number="11", format=IssueFormat.OMNIBUS))
            await s.commit()

    al_preparar(monkeypatch, crear)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    assert (await t.unico()).por_revisar
    assert [i.format for i in await t.numeros(sid)] == [IssueFormat.OMNIBUS]
    assert await t.estado_de(wid) == "downloading"


async def test_si_al_crear_ya_seria_de_otra_serie_va_a_por_revisar(t, monkeypatch):
    """Otra edición con ese número aparece mientras se movía: no se cuela en ella."""
    sid = await t.serie()
    wid = await t.deseo(sid)

    async def otra_edicion():
        await t.serie(anio=2018, numeros=range(1, 21))

    al_preparar(monkeypatch, otra_edicion)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(sid, wid)


async def test_dos_archivos_para_el_mismo_deseo_crean_un_solo_numero(t):
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / "a" / "Zorvak #11.cbz")
    cbz(t.transmission / "b" / "Zorvak 011 (Digital).cbz")
    await t.ciclo()
    assert [f.en for f in await t.archivos()] == [("Zorvak", 2011, "11")] * 2
    assert len(await t.numeros(sid)) == 1
    assert await t.estado_de(wid) == "imported"


async def test_llegada_tardia_no_reabre_el_deseo(t):
    sid = await t.serie(numeros=range(1, 12))
    wid = await t.deseo(sid, estado=WishlistStatus.IMPORTED)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    assert (await t.unico()).en == ("Zorvak", 2011, "11")
    assert await t.estado_de(wid) == "imported"


# ── R21: ediciones con el mismo título ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("ediciones", [2, 3])
async def test_homonima_con_ese_numero_no_se_queda_lo_pedido(t, ediciones):
    pedida = await t.serie(anio=2011)
    con_el_11 = await t.serie(anio=2018, numeros=range(1, 21))
    if ediciones == 3:
        await t.serie(anio=2024, numeros=range(1, 4))
    wid = await t.deseo(pedida)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()

    f = await t.unico()
    assert f.por_revisar, f
    assert len(f.metadata["candidates"]) == ediciones          # todas, para que elija la persona
    assert f.metadata["review_motivo"] == (
        "Pediste el número 11 de otra edición de «Zorvak». Comprueba la serie antes de organizar.")
    assert await t.numeros(pedida) == []                       # el deseo no elige edición
    assert len(await t.numeros(con_el_11)) == 1
    assert await t.estado_de(wid) == "downloading"


@pytest.mark.parametrize("caso", ["sin-deseo", "deseo-de-la-que-lo-tiene", "otro-cliente", "otra-carpeta"])
async def test_homonima_sin_deseo_en_la_otra_sigue_como_hoy(t, caso):
    sin_el_11 = await t.serie(anio=2011)
    con_el_11 = await t.serie(anio=2018, numeros=range(1, 21))
    if caso == "deseo-de-la-que-lo-tiene":
        await t.deseo(con_el_11)
    elif caso == "otro-cliente":
        await t.deseo(sin_el_11, cliente="amule")
    elif caso == "otra-carpeta":
        await t.deseo(sin_el_11)
    cbz((t.general if caso == "otra-carpeta" else t.transmission) / "Zorvak #11.cbz")
    await t.ciclo()
    assert (await t.unico()).en == ("Zorvak", 2018, "11")


async def test_homonimas_sin_el_numero_van_a_por_revisar(t):
    pedida, otra = await t.serie(anio=2011), await t.serie(anio=2018)
    wid = await t.deseo(pedida)
    cbz(t.transmission / "Zorvak #11.cbz")
    await t.ciclo()
    await t.sigue_como_hoy(pedida, wid)
    assert await t.numeros(otra) == []


@pytest.mark.parametrize("ruta", ["Zorvak 011 (2018).cbz", "Zorvak (2018)/Zorvak 011.cbz"])
async def test_el_anio_del_nombre_manda_sobre_el_deseo(t, ruta):
    pedida = await t.serie(anio=2011)
    await t.serie(anio=2018, numeros=range(1, 21))
    wid = await t.deseo(pedida)
    cbz(t.transmission / ruta)
    await t.ciclo()
    assert (await t.unico()).en == ("Zorvak", 2018, "11")
    assert await t.estado_de(wid) == "downloading"
