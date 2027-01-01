# ruff: noqa: E501, F401, F811
"""BL-ALTA1: buscar la edición en las fuentes desde «Por revisar» (alcance «un archivo» del asistente de carpetas).
Contrato: `docs/design/especificacion-BL-ALTA1.md`. Postgres real y fuentes SIMULADAS; se saltan sin `TEST_DATABASE_URL`.

Las pruebas de R7 (sin `archivo` nada cambia) son guardas de regresión: pasan antes y después. El resto fallan hasta que
exista el alcance «un archivo»."""
from __future__ import annotations

import dataclasses
import html
import os
import re
from types import SimpleNamespace
from urllib.parse import parse_qs, quote, urlsplit
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text

from tests.test_asistente_carpetas_pg import CARPETA, RUTA, estado_de_la_base, tokens_de, visible
from tests.test_descubrimiento_grupo_pg import (  # noqa: F401  (fixtures y ayudas compartidas)
    SECRETO,
    _serie,
    cliente,
    entorno,
    res,
    url_bd,
)
from tests.test_revision_carpetas_pg import archivo, candidatas
from zascarr.models import ComicTradition, Issue, IssueFormat, MetadataSource
from zascarr.services import tokens_revision as tokens
from zascarr.services.discovery import FUENTE_FALLO_TRANSITORIO, ProcedenciaTradicion
from zascarr.services.portada_fuente import EstadoPortadaNumero, ResultadoPortadaNumero
from zascarr.services.tokens_revision import verificar_token_alta, verificar_token_candidata
from zascarr.web import asistente_carpetas, discovery

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)"),
]

AVISO_NO_PENDIENTE = "Ese archivo ya no está pendiente."
AVISO_NUMERO_POR_CONFIRMAR = "La serie queda en tu biblioteca. El archivo sigue en «Por revisar»: falta confirmar su número."
BUSCAR = "Buscar edición en las fuentes"
AÑADIR = "Añadir esta serie a tu biblioteca"
REVISAR_VINCULO = "Revisar el vínculo de este archivo"


@pytest.fixture(autouse=True)
def _una_fuente_encendida(monkeypatch):
    ajustes = lambda: SimpleNamespace(secret_key=SECRETO, anilist_enabled=True)  # noqa: E731
    monkeypatch.setattr(asistente_carpetas, "get_settings", ajustes)
    monkeypatch.setattr(discovery, "get_settings", ajustes)


@pytest.fixture
def fuentes_con_portada(monkeypatch):
    """Ajustes con Comic Vine activo y clave: sus candidatas ofrecen comparar la portada del número."""
    ajustes = lambda: SimpleNamespace(  # noqa: E731
        secret_key=SECRETO, comicvine_enabled=True, comicvine_api_key="clave",
        fandom_dc_enabled=False, fandom_marvel_enabled=False, lector_rar_enabled=True)
    monkeypatch.setattr(asistente_carpetas, "get_settings", ajustes)
    return ajustes


async def sembrar(banco, *nombres: str, carpeta: str = CARPETA) -> dict[str, str]:
    """Archivos pendientes en `carpeta`. Devuelve nombre → id."""
    ficheros = {n: archivo(f"{carpeta}/{n}") for n in nombres}
    await banco.sembrar(*ficheros.values())
    return {n: str(f.id) for n, f in ficheros.items()}


async def abrir(archivo_id: str, clave: str = CARPETA) -> httpx.Response:
    async with cliente() as c:
        return await c.get(RUTA, params={"clave": clave, "archivo": archivo_id})


async def buscar(archivo_id: str, consulta: str = "", clave: str = CARPETA) -> httpx.Response:
    async with cliente() as c:
        return await c.post(f"{RUTA}/buscar", data={"clave": clave, "archivo": archivo_id, "consulta": consulta})


async def elegir(archivo_id: str, candidata: str, **datos) -> httpx.Response:
    async with cliente() as c:
        return await c.post(f"{RUTA}/elegir", data={"clave": CARPETA, "archivo": archivo_id, "candidata": candidata, **datos})


def enlaces(t: str) -> list[tuple[str, dict[str, list[str]]]]:
    """Cada `href` de la página, con su ruta y sus parámetros ya decodificados."""
    salida = []
    for h in re.findall(r'href="([^"]+)"', t):
        partes = urlsplit(html.unescape(h))
        salida.append((partes.path, parse_qs(partes.query)))
    return salida


# ── R1. El botón ────────────────────────────────────────────────────────────────────────────────

class TestR1Boton:

    async def test_la_tarjeta_ofrece_buscar_edicion_con_y_sin_sugerencia_local(self, entorno):
        sid = await entorno.banco.serie("Flash", 1987)
        con = archivo(f"{CARPETA}/Flash 01 (1987).cbz", cands=candidatas(sid, "Flash", 1987, 0.8))
        sin = archivo("Comics/Otra Cosa/Cosa 01.cbz")
        await entorno.banco.sembrar(con, sin)
        async with cliente() as c:
            r = await c.get("/ui/pendientes")
        assert r.status_code == 200 and "¿Es esta serie?" in r.text           # hay una tarjeta con sugerencia local…
        assert r.text.count(BUSCAR) >= 2                                      # …y el botón sale en las dos
        for f in (con, sin):                                                  # y está DENTRO de la tarjeta de cada archivo
            desde = r.text.index(f'id="card-{f.id}"') + 1
            hasta = r.text.find('id="card-', desde)
            assert BUSCAR in r.text[desde:hasta if hasta > 0 else None]

    async def test_el_boton_abre_el_asistente_con_clave_y_archivo(self, entorno):
        con = archivo(f"{CARPETA}/Flash 01 (1987).cbz")
        sin = archivo("Comics/Otra Cosa/Cosa 01.cbz")
        await entorno.banco.sembrar(con, sin)
        async with cliente() as c:
            r = await c.get("/ui/pendientes")
        destinos = [(p, q) for p, q in enlaces(r.text) if p == RUTA]
        # BL-UX3 R1: el botón lleva además `buscar=1` (la búsqueda empieza al abrir).
        assert ({"clave": [CARPETA], "archivo": [str(con.id)], "buscar": ["1"]}) in [q for _, q in destinos]
        assert ({"clave": ["Comics/Otra Cosa"], "archivo": [str(sin.id)], "buscar": ["1"]}) in [q for _, q in destinos]


# ── R2. Abrir con alcance «un archivo» ──────────────────────────────────────────────────────────

class TestR2Abrir:

    async def test_abrir_con_archivo_enseña_el_archivo_y_no_consulta_ninguna_fuente(self, entorno, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz", "Beta 02 (1987).cbz", "Flash 03 (1987).cbz")
        reales = []
        original = httpx.AsyncClient.send

        async def vigilado(self, request, **kw):
            if not isinstance(self._transport, httpx.ASGITransport):
                reales.append(request.url.host)
            return await original(self, request, **kw)
        monkeypatch.setattr(httpx.AsyncClient, "send", vigilado)
        antes = await estado_de_la_base(entorno.banco)
        r = await abrir(ids["Beta 02 (1987).cbz"])
        t = visible(r.text)
        assert r.status_code == 200 and "Beta 02 (1987).cbz" in t
        assert "1 archivo" in t and "pendientes en esta carpeta" not in t
        assert f'name="archivo" value="{ids["Beta 02 (1987).cbz"]}"' in r.text       # el alcance viaja con cada paso
        assert entorno.fuentes.llamadas == [] and reales == []
        assert await estado_de_la_base(entorno.banco) == antes

    async def test_la_consulta_propuesta_sale_del_titulo_del_archivo(self, entorno):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz", "Beta 02 (1987).cbz")
        campo = re.search(r'<input[^>]*name="consulta"[^>]*>', (await abrir(ids["Beta 02 (1987).cbz"])).text).group(0)
        assert 'value="Beta"' in campo          # no «Flash»: ni el título que domina el grupo ni el de la carpeta

    async def test_titulo_sin_letras_no_propone_consulta(self, entorno):
        ids = await sembrar(entorno.banco, "001.cbz", "Flash 02 (1987).cbz")
        campo = re.search(r'<input[^>]*name="consulta"[^>]*>', (await abrir(ids["001.cbz"])).text).group(0)
        assert 'value=""' in campo

    async def test_archivo_ya_vinculado_ignorado_o_inexistente_avisa(self, entorno):
        sid = await entorno.banco.serie("Flash", 1987)
        iid = uuid4()
        async with entorno.banco.fabrica() as s:
            s.add(Issue(id=iid, series_id=sid, issue_number="1", volume=1, format=IssueFormat.SINGLE_ISSUE))
            await s.commit()
        vinculado = archivo(f"{CARPETA}/Flash 01 (1987).cbz", issue_id=iid)
        ignorado = archivo(f"{CARPETA}/Flash 02 (1987).cbz", descartado=True)
        pendiente = archivo(f"{CARPETA}/Flash 03 (1987).cbz")            # que la carpeta siga existiendo
        await entorno.banco.sembrar(vinculado, ignorado, pendiente)
        for id_ in (str(vinculado.id), str(ignorado.id), str(uuid4())):
            r = await abrir(id_)
            assert r.status_code == 404 and AVISO_NO_PENDIENTE in visible(r.text)
            assert "/ui/pendientes" in {p for p, _ in enlaces(r.text)}
        assert entorno.fuentes.llamadas == []


# ── R3. Qué se enseña de cada candidata ─────────────────────────────────────────────────────────

class TestR3Candidatas:

    async def _buscar_flash(self, entorno, resultado, nombre="Flash 01 (1987).cbz"):
        ids = await sembrar(entorno.banco, nombre, "Flash 02 (1987).cbz")
        entorno.fuentes.resultados = [resultado]
        return ids[nombre], await buscar(ids[nombre])

    async def test_se_busca_con_el_titulo_del_archivo_y_las_candidatas_se_firman_para_ese_archivo(self, entorno):
        id_, r = await self._buscar_flash(entorno, res(MetadataSource.COMIC_VINE, "1", "Flash", 1987), "Beta 02 (1987).cbz")
        assert r.status_code == 200 and entorno.fuentes.llamadas == ["Beta"]
        firmadas = tokens_de(r.text)
        assert firmadas and f'name="archivo" value="{id_}"' in r.text
        for token in firmadas:
            assert verificar_token_candidata(token, tokens.contexto_de_alcance(CARPETA, id_), SECRETO) is not None
            assert verificar_token_candidata(token, CARPETA, SECRETO) is None

    async def test_la_candidata_muestra_ficha_editorial_anio_y_volumen_si_constan(self, entorno):
        resultado = dataclasses.replace(
            res(MetadataSource.COMIC_VINE, "1", "Flash Vol. 3", 1987, sitio="https://ejemplo.example/flash"),
            editorial="DC Comics")
        _, r = await self._buscar_flash(entorno, resultado)
        t = visible(r.text)
        assert "Flash Vol. 3 (1987)" in t and "Editorial: DC Comics" in t and "Volumen 3" in t
        assert "https://ejemplo.example/flash" in [html.unescape(x) for x in re.findall(r'href="([^"]+)"', r.text)]

    async def test_sin_editorial_ni_volumen_no_se_muestra_nada(self, entorno):
        _, r = await self._buscar_flash(entorno, res(MetadataSource.COMIC_VINE, "1", "Flash", 1987), "Beta 02 (1987).cbz")
        t = visible(r.text)
        assert entorno.fuentes.llamadas == ["Beta"]                      # buscado con el título del archivo (R2)
        assert "Editorial:" not in t and "Volumen" not in t and "desconocid" not in t.lower()

    async def test_candidata_con_el_mismo_id_ofrece_usar_y_no_crear(self, entorno):
        sid = await _serie(entorno.banco, "Flash (la mía)", 1987, comic_vine_id=2)
        id_, r = await self._buscar_flash(entorno, res(MetadataSource.COMIC_VINE, "2", "Flash", 1987))
        t = visible(r.text)
        assert "Ya tienes una serie con este identificador" in t and AÑADIR not in t
        usar = [q for p, q in enlaces(r.text) if p == f"{RUTA}/alta/resultado"]
        assert {"clave": [CARPETA], "series_id": [str(sid)], "archivo": [id_]} in usar
        assert "Usar esta serie" in t

    async def test_candidata_parecida_ofrece_usar_o_anadir(self, entorno):
        sid = await _serie(entorno.banco, "Flash", 1987)             # mismo título y año, sin ese identificador
        id_, r = await self._buscar_flash(entorno, res(MetadataSource.COMIC_VINE, "9", "Flash", 1987))
        t = visible(r.text)
        assert AÑADIR in t and "Series que ya tienes y se parecen" in t
        usar = [q for p, q in enlaces(r.text) if p == f"{RUTA}/alta/resultado"]
        assert {"clave": [CARPETA], "series_id": [str(sid)], "archivo": [id_]} in usar

    async def test_candidata_nueva_ofrece_anadir_a_la_biblioteca(self, entorno):
        _, r = await self._buscar_flash(entorno, res(MetadataSource.COMIC_VINE, "9", "Flash", 1987))
        t = visible(r.text)
        assert AÑADIR in t and "Ya tienes una serie" not in t and "Series que ya tienes y se parecen" not in t

    async def test_el_alta_desde_un_archivo_exige_elegir_la_tradicion(self, entorno):
        # BL-UX3 R2: solo se pregunta cuando la tradición no está clara (fuente sin tradición explícita)
        id_, r = await self._buscar_flash(entorno, res(MetadataSource.COMIC_VINE, "9", "Flash", 1987, procedencia=ProcedenciaTradicion.POR_DEFECTO))
        antes = await estado_de_la_base(entorno.banco)
        r2 = await elegir(id_, tokens_de(r.text)[0])                 # sin tradición
        assert r2.status_code == 200 and "<select" in r2.text and 'name="token"' not in r2.text     # se pide; no hay vista previa
        assert f'name="archivo" value="{id_}"' in r2.text
        assert await estado_de_la_base(entorno.banco) == antes


# ── R4 y R5. Alta desde un archivo y qué viene después ──────────────────────────────────────────

async def _vista_previa(entorno, nombre: str, *, resultado=None):
    ids = await sembrar(entorno.banco, nombre, "Otro 09 (1987).cbz")
    entorno.fuentes.resultados = [resultado or res(MetadataSource.COMIC_VINE, "9", "Flash", 1987)]
    id_ = ids[nombre]
    cand = tokens_de((await buscar(id_)).text)[0]
    r = await elegir(id_, cand, tradition="american")
    assert r.status_code == 200, r.text
    token = re.search(r'name="token" value="([^"]+)"', r.text)
    assert token, "no hay vista previa del alta"
    return id_, token.group(1)


async def _crear(token: str) -> httpx.Response:
    async with cliente() as c:
        return await c.post("/ui/descubrir/crear", data={"token": token}, headers={"HX-Request": "true"})


class TestR4R5Alta:

    async def test_el_token_del_alta_va_ligado_al_archivo(self, entorno):
        id_, token = await _vista_previa(entorno, "Flash 01 (1987).cbz")
        alta = verificar_token_alta(token, SECRETO)
        assert alta is not None and alta.clave == tokens.contexto_de_alcance(CARPETA, id_)

    async def test_confirmar_el_alta_desde_un_archivo_crea_solo_la_serie(self, entorno):
        id_, token = await _vista_previa(entorno, "Flash 01 (1987).cbz")
        antes = await estado_de_la_base(entorno.banco)
        r = await _crear(token)
        assert r.status_code == 200, r.text
        despues = await estado_de_la_base(entorno.banco)
        assert len(despues["series"]) == len(antes["series"]) + 1
        assert despues["issues"] == antes["issues"] and despues["files"] == antes["files"]
        async with entorno.banco.fabrica() as s:
            desde = (await s.execute(text("SELECT metadata->'alta'->>'desde_grupo' FROM series WHERE title = 'Flash'"))).scalar_one()
        assert desde == CARPETA            # la carpeta, nunca el alcance (lleva un NUL que JSONB no admite)

    async def test_numero_acreditado_ofrece_revisar_el_vinculo(self, entorno):
        id_, token = await _vista_previa(entorno, "Flash 01 (1987).cbz")
        r = await _crear(token)
        t = visible(r.text)
        assert REVISAR_VINCULO in t and AVISO_NUMERO_POR_CONFIRMAR not in t
        async with entorno.banco.fabrica() as s:
            sid = (await s.execute(text("SELECT id FROM series WHERE title = 'Flash'"))).scalar_one()
        destino = [q for p, q in enlaces(r.text) if p == f"{RUTA}/vinculacion"]
        assert {"clave": [CARPETA], "series_id": [str(sid)], "archivo": [id_]} in destino

    async def test_la_vista_previa_de_un_archivo_no_vuelve_a_las_carpetas(self, entorno):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "9", "Flash", 1987)]
        id_ = ids["Flash 01 (1987).cbz"]
        cand = tokens_de((await buscar(id_)).text)[0]
        r = await elegir(id_, cand, tradition="american")
        t = visible(r.text)
        assert "Volver a las carpetas" not in t and "Volver a «Por revisar»" in t

    @pytest.mark.parametrize("nombre", ["Flash 01-12 (1987).cbz"], ids=["paquete"])        # sin número: BL-UX2
    async def test_sin_numero_acreditado_la_serie_queda_y_el_archivo_sigue_pendiente(self, entorno, nombre):
        id_, token = await _vista_previa(entorno, nombre)
        r = await _crear(token)
        t = visible(r.text)
        assert AVISO_NUMERO_POR_CONFIRMAR in t and REVISAR_VINCULO not in t
        assert "/ui/pendientes" in {p for p, _ in enlaces(r.text)}
        assert not [p for p, _ in enlaces(r.text) if p == f"{RUTA}/vinculacion"]
        async with entorno.banco.fabrica() as s:
            vinculado = (await s.execute(text("SELECT issue_id FROM files WHERE id = :i"), {"i": id_})).scalar_one()
            n_series = (await s.execute(text("SELECT count(*) FROM series WHERE title = 'Flash'"))).scalar_one()
        assert vinculado is None and n_series == 1

    @pytest.mark.parametrize("nombre,esperado", [
        ("Flash 01 (1987).cbz", True), ("Flash 01-12 (1987).cbz", False)], ids=["acreditado", "paquete"])
    async def test_usar_una_serie_existente_sigue_la_misma_regla_de_numero(self, entorno, nombre, esperado):
        sid = await _serie(entorno.banco, "Flash", 1987)
        ids = await sembrar(entorno.banco, nombre, "Otro 09 (1987).cbz")
        async with cliente() as c:
            r = await c.get(f"{RUTA}/alta/resultado", params={"clave": CARPETA, "series_id": str(sid), "archivo": ids[nombre]})
        t = visible(r.text)
        assert r.status_code == 200
        assert (REVISAR_VINCULO in t) is esperado and (AVISO_NUMERO_POR_CONFIRMAR in t) is (not esperado)


# ── R7 y R8 ─────────────────────────────────────────────────────────────────────────────────────

class TestR7SinArchivoNadaCambia:

    async def test_sin_archivo_el_asistente_de_carpeta_no_cambia(self, entorno):
        await sembrar(entorno.banco, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz", "Flash 03 (1987).cbz")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "9", "Flash", 1987)]
        async with cliente() as c:
            abierta = await c.get(RUTA, params={"clave": CARPETA})
            buscada = await c.post(f"{RUTA}/buscar", data={"clave": CARPETA, "consulta": ""})
        assert "3 pendientes en esta carpeta" in visible(abierta.text) and 'name="archivo"' not in abierta.text
        assert entorno.fuentes.llamadas == ["Flash"]
        t = visible(buscada.text)
        assert "Usar esta serie" in t and AÑADIR not in t and 'name="archivo"' not in buscada.text
        for token in tokens_de(buscada.text):
            assert verificar_token_candidata(token, CARPETA, SECRETO) is not None


class TestR8Errores:

    async def test_archivo_de_otra_carpeta_o_id_no_valido_avisa_sin_consultar(self, entorno):
        await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        ajeno = (await sembrar(entorno.banco, "Cosa 01.cbz", carpeta="Comics/Otra Cosa"))["Cosa 01.cbz"]
        for id_ in (ajeno, "no-es-un-id"):
            r = await abrir(id_)
            assert r.status_code == 404 and AVISO_NO_PENDIENTE in visible(r.text)
            assert AVISO_NO_PENDIENTE in visible((await buscar(id_)).text)
        assert entorno.fuentes.llamadas == []

    async def test_un_fallo_de_fuente_no_se_presenta_como_sin_coincidencias(self, entorno):
        ids = await sembrar(entorno.banco, "Beta 02 (1987).cbz", "Flash 01 (1987).cbz")
        entorno.fuentes.fuentes = {n: FUENTE_FALLO_TRANSITORIO for n in entorno.fuentes.fuentes}
        r = await buscar(ids["Beta 02 (1987).cbz"])
        t = visible(r.text)
        assert entorno.fuentes.llamadas == ["Beta"]
        assert "No se ha podido consultar ninguna fuente" in t and "ha encontrado coincidencias" not in t


# ── BL-UX2 ──────────────────────────────────────────────────────────────────────────────────────

class TestSinNumeroTrasElAlta:

    async def test_sin_numero_se_ofrece_elegir_que_es(self, entorno):
        _, token = await _vista_previa(entorno, "Flash - La obra completa.cbz")
        r = await _crear(token)
        t = visible(r.text)
        assert "El nombre de este archivo no trae número. ¿Qué es?" in t
        assert "falta confirmar su número" not in t and REVISAR_VINCULO not in t



# ── BL-PORT9: portada del número en las candidatas ─────────────────────────────────────────────

class TestPortadaDelArchivoYCandidatas:

    async def test_la_busqueda_de_un_archivo_ensena_su_portada_local(self, entorno):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        id_ = ids["Flash 01 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "1", "Flash", 1987)]

        t = (await buscar(id_)).text

        assert f'src="/ui/pendientes/{id_}/portada"' in t
        assert "Número leído: 1" in visible(t)

    async def test_la_candidata_con_portada_de_numero_ofrece_comparar(self, entorno, fuentes_con_portada):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "1", "Flash", 1987)]

        t = (await buscar(ids["Flash 01 (1987).cbz"])).text

        assert 'name="candidata_comparar"' in t
        assert "Comparar con la portada del nº 1" in visible(t)
        assert "La portada coincide" not in visible(t)
        assert "La portada no se parece" not in visible(t)

    async def test_una_fuente_que_no_da_portada_no_ofrece_comparar(self, entorno, fuentes_con_portada):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        entorno.fuentes.resultados = [res(MetadataSource.ANILIST, "5", "Flash", 1987)]

        t = (await buscar(ids["Flash 01 (1987).cbz"])).text

        assert "candidata_comparar" not in t

    async def test_fuente_apagada_no_ofrece_comparar(self, entorno):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "1", "Flash", 1987)]

        t = (await buscar(ids["Flash 01 (1987).cbz"])).text

        assert "candidata_comparar" not in t

    async def test_sin_numero_no_ofrece_comparar(self, entorno, fuentes_con_portada):
        ids = await sembrar(entorno.banco, "Flash.cbz")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "1", "Flash", 1987)]

        t = (await buscar(ids["Flash.cbz"])).text

        assert "candidata_comparar" not in t

    async def test_archivo_sin_extractor_no_ofrece_comparar(self, entorno, fuentes_con_portada):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).pdf")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "1", "Flash", 1987)]

        t = (await buscar(ids["Flash 01 (1987).pdf"])).text

        assert "candidata_comparar" not in t

    async def test_numero_por_confirmar_se_indica_y_ofrece_comparar(self, entorno, fuentes_con_portada):
        ids = await sembrar(entorno.banco, "Zorvak #04 de 6.cbz")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "1", "Zorvak", 1987)]

        t = (await buscar(ids["Zorvak #04 de 6.cbz"])).text

        assert "por confirmar" in visible(t).lower()
        assert "Comparar con la portada del nº 4" in visible(t)

    async def test_comparar_portada_ensena_las_dos_portadas_sin_medir_parecido(
            self, entorno, fuentes_con_portada, tmp_path, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        id_ = ids["Flash 01 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "4050", "Flash", 1987)]
        token = tokens_de((await buscar(id_)).text)[0]
        local = tmp_path / "local.jpg"
        local.write_bytes(b"\xff\xd8\xff\xd9")
        llamadas = []

        async def _local(*_a, **_k):
            return local

        async def _fuente(fuente, id_externo, numero, **_k):
            llamadas.append((fuente, id_externo, numero))
            return ResultadoPortadaNumero(
                EstadoPortadaNumero.OK, "https://comicvine.gamespot.com/a.jpg")

        async def _comparar(*_a, **_k):
            return None

        monkeypatch.setattr(asistente_carpetas, "ruta_previa_de_archivo", _local)
        monkeypatch.setattr(asistente_carpetas, "portada_de_numero_en_fuente", _fuente)
        monkeypatch.setattr(asistente_carpetas, "comparar_portada_con_numero", _comparar)
        antes = await estado_de_la_base(entorno.banco)
        async with cliente() as c:
            r = await c.post(f"{RUTA}/comparar-portada", data={
                "clave": CARPETA, "archivo": id_, "candidata_comparar": token})

        assert r.status_code == 200
        assert f'src="/ui/pendientes/{id_}/portada"' in r.text
        assert "/ui/descubrir/portada?" in r.text and "source=comic_vine" in r.text
        assert llamadas == [("comic_vine", "4050", "1")]
        assert "La portada coincide" not in visible(r.text)
        assert "no se parece" not in visible(r.text).lower()
        assert await estado_de_la_base(entorno.banco) == antes

    async def test_comparar_portada_muestra_la_insignia_solo_cuando_coincide(
            self, entorno, fuentes_con_portada, tmp_path, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        id_ = ids["Flash 01 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "4050", "Flash", 1987)]
        token = tokens_de((await buscar(id_)).text)[0]
        local = tmp_path / "local.jpg"
        local.write_bytes(b"\xff\xd8\xff\xd9")
        comparadas = []

        async def _local(*_a, **_k):
            return local

        async def _fuente(*_a, **_k):
            return ResultadoPortadaNumero(
                EstadoPortadaNumero.OK, "https://comicvine.gamespot.com/a.jpg")

        async def _comparar(ruta_local, url, **_k):
            comparadas.append((ruta_local, url))
            return True

        monkeypatch.setattr(asistente_carpetas, "ruta_previa_de_archivo", _local)
        monkeypatch.setattr(asistente_carpetas, "portada_de_numero_en_fuente", _fuente)
        monkeypatch.setattr(asistente_carpetas, "comparar_portada_con_numero", _comparar)
        async with cliente() as c:
            r = await c.post(f"{RUTA}/comparar-portada", data={
                "clave": CARPETA, "archivo": id_, "candidata_comparar": token})

        assert r.status_code == 200
        assert "La portada coincide con la del nº 1." in visible(r.text)
        assert "no se parece" not in visible(r.text).lower()
        assert f'src="/ui/pendientes/{id_}/portada"' in r.text
        assert "/ui/descubrir/portada?" in r.text
        assert comparadas == [(local, "https://comicvine.gamespot.com/a.jpg")]

    async def test_comparar_portada_no_muestra_insignia_cuando_no_coincide(
            self, entorno, fuentes_con_portada, tmp_path, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        id_ = ids["Flash 01 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "4050", "Flash", 1987)]
        token = tokens_de((await buscar(id_)).text)[0]
        local = tmp_path / "local.jpg"
        local.write_bytes(b"\xff\xd8\xff\xd9")

        async def _local(*_a, **_k):
            return local

        async def _fuente(*_a, **_k):
            return ResultadoPortadaNumero(
                EstadoPortadaNumero.OK, "https://comicvine.gamespot.com/a.jpg")

        async def _comparar(*_a, **_k):
            return False

        monkeypatch.setattr(asistente_carpetas, "ruta_previa_de_archivo", _local)
        monkeypatch.setattr(asistente_carpetas, "portada_de_numero_en_fuente", _fuente)
        monkeypatch.setattr(asistente_carpetas, "comparar_portada_con_numero", _comparar)
        async with cliente() as c:
            r = await c.post(f"{RUTA}/comparar-portada", data={
                "clave": CARPETA, "archivo": id_, "candidata_comparar": token})

        assert r.status_code == 200
        assert "La portada coincide" not in visible(r.text)
        assert "no se parece" not in visible(r.text).lower()
        assert f'src="/ui/pendientes/{id_}/portada"' in r.text
        assert "/ui/descubrir/portada?" in r.text

    async def test_comparar_portada_sobrevive_al_rollback_de_la_previa(
            self, entorno, fuentes_con_portada, tmp_path, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        id_ = ids["Flash 01 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "4050", "Flash", 1987)]
        token = tokens_de((await buscar(id_)).text)[0]
        local = tmp_path / "local.jpg"
        local.write_bytes(b"no se lee en esta prueba")

        async def _local(db, *_a, **_k):
            await db.rollback()
            return local

        async def _fuente(*_a, **_k):
            return ResultadoPortadaNumero(
                EstadoPortadaNumero.OK, "https://comicvine.gamespot.com/a.jpg")

        async def _comparar(*_a, **_k):
            return True

        monkeypatch.setattr(asistente_carpetas, "ruta_previa_de_archivo", _local)
        monkeypatch.setattr(asistente_carpetas, "portada_de_numero_en_fuente", _fuente)
        monkeypatch.setattr(asistente_carpetas, "comparar_portada_con_numero", _comparar)
        async with cliente() as c:
            r = await c.post(f"{RUTA}/comparar-portada", data={
                "clave": CARPETA, "archivo": id_, "candidata_comparar": token})

        assert r.status_code == 200
        assert "La portada coincide con la del nº 1." in visible(r.text)

    async def test_sin_portada_local_tras_rollback_muestra_el_aviso(
            self, entorno, fuentes_con_portada, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        id_ = ids["Flash 01 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "4050", "Flash", 1987)]
        token = tokens_de((await buscar(id_)).text)[0]

        async def _local(db, *_a, **_k):
            await db.rollback()
            return None

        async def _fuente(*_a, **_k):
            raise AssertionError("sin portada local no se consulta la fuente")

        monkeypatch.setattr(asistente_carpetas, "ruta_previa_de_archivo", _local)
        monkeypatch.setattr(asistente_carpetas, "portada_de_numero_en_fuente", _fuente)
        async with cliente() as c:
            r = await c.post(f"{RUTA}/comparar-portada", data={
                "clave": CARPETA, "archivo": id_, "candidata_comparar": token})

        assert r.status_code == 200
        assert "Este archivo no tiene una portada que comparar." in visible(r.text)

    async def test_sin_portada_local_no_consulta_la_fuente(
            self, entorno, fuentes_con_portada, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        id_ = ids["Flash 01 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "4050", "Flash", 1987)]
        token = tokens_de((await buscar(id_)).text)[0]

        async def _local(*_a, **_k):
            return None

        async def _fuente(*_a, **_k):
            raise AssertionError("sin portada local no se consulta la fuente")

        monkeypatch.setattr(asistente_carpetas, "ruta_previa_de_archivo", _local)
        monkeypatch.setattr(asistente_carpetas, "portada_de_numero_en_fuente", _fuente)
        async with cliente() as c:
            r = await c.post(f"{RUTA}/comparar-portada", data={
                "clave": CARPETA, "archivo": id_, "candidata_comparar": token})

        assert r.status_code == 200
        assert "Este archivo no tiene una portada que comparar." in visible(r.text)

    async def test_token_de_otro_archivo_no_consulta_la_fuente(
            self, entorno, fuentes_con_portada, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
        primero = ids["Flash 01 (1987).cbz"]
        segundo = ids["Flash 02 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "4050", "Flash", 1987)]
        token = tokens_de((await buscar(primero)).text)[0]

        async def _fuente(*_a, **_k):
            raise AssertionError("un token de otro archivo no consulta la fuente")

        monkeypatch.setattr(asistente_carpetas, "portada_de_numero_en_fuente", _fuente)
        async with cliente() as c:
            r = await c.post(f"{RUTA}/comparar-portada", data={
                "clave": CARPETA, "archivo": segundo, "candidata_comparar": token})

        assert r.status_code == 200
        assert "Esa búsqueda ya no vale" in visible(r.text)

    async def test_fuente_sin_numero_da_mensaje_sin_afirmar_parecido(
            self, entorno, fuentes_con_portada, tmp_path, monkeypatch):
        ids = await sembrar(entorno.banco, "Flash 01 (1987).cbz")
        id_ = ids["Flash 01 (1987).cbz"]
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "4050", "Flash", 1987)]
        token = tokens_de((await buscar(id_)).text)[0]
        local = tmp_path / "local.jpg"
        local.write_bytes(b"\xff\xd8\xff\xd9")

        async def _local(*_a, **_k):
            return local

        async def _fuente(*_a, **_k):
            return ResultadoPortadaNumero(EstadoPortadaNumero.SIN_NUMERO)

        async def _comparar(*_a, **_k):
            raise AssertionError("sin portada de la fuente no se compara")

        monkeypatch.setattr(asistente_carpetas, "ruta_previa_de_archivo", _local)
        monkeypatch.setattr(asistente_carpetas, "portada_de_numero_en_fuente", _fuente)
        monkeypatch.setattr(asistente_carpetas, "comparar_portada_con_numero", _comparar)
        async with cliente() as c:
            r = await c.post(f"{RUTA}/comparar-portada", data={
                "clave": CARPETA, "archivo": id_, "candidata_comparar": token})

        assert r.status_code == 200
        assert "Esta fuente no tiene el nº 1." in visible(r.text)
        assert "La portada coincide" not in visible(r.text)
        assert "no se parece" not in visible(r.text).lower()
