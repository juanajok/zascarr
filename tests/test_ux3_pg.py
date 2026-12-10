# ruff: noqa: E501, F811
"""BL-UX3: añadir y vincular un tomo en tres pasos. Contrato: `docs/design/especificacion-BL-UX3.md`.
Postgres real, fuentes SIMULADAS, biblioteca real en un directorio temporal. Se saltan sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import os
import re
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import text

from tests.test_alta_desde_archivo_pg import enlaces
from tests.test_asistente_carpetas_pg import CARPETA, RUTA, tokens_de, visible
from tests.test_descubrimiento_grupo_pg import SECRETO, FuentesFalsas, res, url_bd  # noqa: F401
from tests.test_revision_carpetas_pg import Banco
from tests.test_vinculacion_previa_pg import archivos, cliente, huella_disco
from zascarr.api import revision as api_revision
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import MetadataSource
from zascarr.services import revision_carpetas, vinculacion_previa
from zascarr.services.discovery import DiscoveryService, ProcedenciaTradicion
from zascarr.services.vinculacion import VinculacionDeArchivos, VinculacionError
from zascarr.web import asistente_carpetas, discovery

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]

BOTON_VINCULAR = "Crear la serie y vincular el archivo"
GARANTIA = "El archivo se queda en su sitio y conserva su nombre."


@pytest.fixture
async def entorno(url_bd, monkeypatch, tmp_path):
    b = Banco(url_bd)
    await b.limpiar()
    lib = tmp_path / "biblioteca"
    lib.mkdir()
    for modulo in (revision_carpetas, vinculacion_previa):
        monkeypatch.setattr(modulo, "get_settings", lambda: SimpleNamespace(library_path=lib))
    monkeypatch.setattr(api_revision, "get_settings", lambda: SimpleNamespace(secret_key=SECRETO))
    monkeypatch.setattr(api_revision, "MIN_INTERVALO_S", 0.0)
    api_revision.reiniciar_ritmo_para_pruebas()
    ajustes = SimpleNamespace(secret_key=SECRETO, anilist_enabled=True, library_path=lib)
    monkeypatch.setattr(asistente_carpetas, "get_settings", lambda: ajustes)
    monkeypatch.setattr(discovery, "get_settings", lambda: ajustes)
    fuentes = FuentesFalsas()
    monkeypatch.setattr(DiscoveryService, "search_detallada", fuentes.buscar)

    async def _get_db():
        async with b.fabrica() as s:
            yield s
    app.dependency_overrides[get_db] = _get_db
    yield SimpleNamespace(banco=b, lib=lib, fuentes=fuentes, ajustes=ajustes)
    app.dependency_overrides.pop(get_db, None)
    await b.cerrar()


def _busca_sola(t: str) -> bool:
    """¿El formulario de buscar en las fuentes se envía solo al cargar la página?"""
    return re.search(r'asistente/buscar"[^>]*hx-trigger="load', t) is not None


async def abrir(archivo_id: str | None, **extra) -> httpx.Response:
    params = {"clave": CARPETA, **({"archivo": archivo_id} if archivo_id else {}), **extra}
    async with cliente() as c:
        return await c.get(RUTA, params=params)


async def buscar(archivo_id: str, consulta: str = "") -> httpx.Response:
    async with cliente() as c:
        return await c.post(f"{RUTA}/buscar", data={"clave": CARPETA, "archivo": archivo_id, "consulta": consulta})


async def elegir(archivo_id: str, candidata: str, **datos) -> httpx.Response:
    async with cliente() as c:
        return await c.post(f"{RUTA}/elegir", data={"clave": CARPETA, "archivo": archivo_id, "candidata": candidata, **datos})


async def preparar(entorno, nombre="Flash 01 (1987).cbz", resultado=None):
    ids = await archivos(entorno, nombre, "Flash 02 (1987).cbz")
    entorno.fuentes.resultados = [resultado or res(MetadataSource.COMIC_VINE, "9", "Flash", 1987)]
    id_ = str(ids[nombre])
    cand = tokens_de((await buscar(id_)).text)[0]
    return id_, str(ids["Flash 02 (1987).cbz"]), cand


async def _vincular(token: str, **extra) -> httpx.Response:
    async with cliente() as c:
        return await c.post("/ui/descubrir/crear-y-vincular", data={"token": token, **extra}, headers={"HX-Request": "true"})


async def _cuenta(banco, tabla: str, donde: str = "true") -> int:
    async with banco.fabrica() as s:
        return (await s.execute(text(f"SELECT count(*) FROM {tabla} WHERE {donde}"))).scalar_one()


# ── R1. El botón busca ──────────────────────────────────────────────────────────────────────────

class TestR1:

    async def test_el_boton_busca_al_pulsar(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        id_ = str(ids["Flash 01 (1987).cbz"])
        async with cliente() as c:
            lista = await c.get("/ui/pendientes")
        destinos = [q for p, q in enlaces(lista.text) if p == RUTA and q.get("archivo") == [id_]]
        assert destinos and destinos[0].get("buscar") == ["1"]
        r = await abrir(id_, buscar="1")
        assert _busca_sola(r.text) and "Buscando «Flash» en las fuentes" in visible(r.text)

    async def test_abrir_sigue_sin_consultar_en_el_servidor(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        r = await abrir(str(ids["Flash 01 (1987).cbz"]), buscar="1")
        assert r.status_code == 200 and entorno.fuentes.llamadas == []

    async def test_sin_buscar_no_hay_busqueda_automatica(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        r = await abrir(str(ids["Flash 01 (1987).cbz"]))
        assert not _busca_sola(r.text)

    async def test_sin_fuentes_o_sin_titulo_no_busca_solo(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz", "01.cbz")
        entorno.ajustes.anilist_enabled = False
        assert not _busca_sola((await abrir(str(ids["Flash 01 (1987).cbz"]), buscar="1")).text)
        entorno.ajustes.anilist_enabled = True
        assert not _busca_sola((await abrir(str(ids["01.cbz"]), buscar="1")).text)

    async def test_el_asistente_de_carpeta_no_busca_solo(self, entorno):
        await archivos(entorno, "Flash 01 (1987).cbz")
        assert not _busca_sola((await abrir(None, buscar="1")).text)


# ── R2. Tradición clara ─────────────────────────────────────────────────────────────────────────

class TestR2:

    async def test_tradicion_clara_se_aplica_y_dice_por_que(self, entorno):
        # carpeta «Comics» (americana o británica) + la fuente lo dice explícito: clara por la fuente.
        id_, _, cand = await preparar(entorno)
        r = await elegir(id_, cand)                                  # SIN tradición
        t = visible(r.text)
        assert "Elige la tradición" not in t and "Grapa americana" in t
        assert "La fuente la clasifica como Grapa americana" in t
        assert 'name="tradition"' in r.text                            # y se puede cambiar

    async def test_tradicion_no_clara_se_sigue_eligiendo(self, entorno):
        id_, _, cand = await preparar(entorno, resultado=res(MetadataSource.COMIC_VINE, "9", "Flash", 1987, procedencia=ProcedenciaTradicion.POR_DEFECTO))
        t = visible((await elegir(id_, cand)).text)
        assert "Elige la tradición" in t and "selected" not in (await elegir(id_, cand)).text.split("<select")[1].split("</select>")[0].replace("selected disabled", "")


# ── R3. Crear y vincular ────────────────────────────────────────────────────────────────────────

class TestR3:

    async def test_la_vista_previa_dice_las_dos_cosas_y_la_garantia(self, entorno):
        id_, _, cand = await preparar(entorno)
        t = visible((await elegir(id_, cand, tradition="american")).text)
        assert "Se creará la serie «Flash» (1987) en «Grapa americana» y se vinculará el archivo «Flash 01 (1987).cbz» como número 1" in t
        assert GARANTIA in t and BOTON_VINCULAR in t and "Solo crear la serie" in t

    async def test_con_crear_y_vincular_no_se_dice_que_no_vincula(self, entorno):
        id_, _, cand = await preparar(entorno)
        t = visible((await elegir(id_, cand, tradition="american")).text)
        assert "Crear la serie no vincula ningún archivo" not in t and "Se creará una serie vacía" not in t
        assert "«Solo crear la serie» no vincula ningún archivo." in t and "Parte de la carpeta" in t

    async def test_la_tradicion_aplicada_sola_no_dice_que_la_elegiste(self, entorno):
        id_, _, cand = await preparar(entorno)
        sola = visible((await elegir(id_, cand)).text)
        elegida = visible((await elegir(id_, cand, tradition="american")).text)
        assert "Procedencia de la sugerencia" in sola and "la que elegiste" not in sola
        assert "La tradición aplicada es la que elegiste." in elegida

    async def test_otros_casos_siguen_con_la_pantalla_de_hoy(self, entorno):
        ids = await archivos(entorno, "Flash - La obra completa.cbz")        # sin número
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "9", "Flash", 1987)]
        id_ = str(ids["Flash - La obra completa.cbz"])
        cand = tokens_de((await buscar(id_)).text)[0]
        t = visible((await elegir(id_, cand, tradition="american")).text)
        assert BOTON_VINCULAR not in t and "Crear serie vacía" in t

    async def test_crear_y_vincular_deja_serie_y_vinculo_sin_mover(self, entorno):
        id_, _, cand = await preparar(entorno)
        token = re.search(r'name="token" value="([^"]+)"', (await elegir(id_, cand, tradition="american")).text).group(1)
        antes = huella_disco(entorno.lib)
        r = await _vincular(token)
        t = visible(r.text)
        assert r.status_code == 200 and "Se creó la serie «Flash» y se vinculó «Flash 01 (1987).cbz» como número 1" in t
        assert "No se ha movido ni renombrado nada" in t and "Desvincular" in t
        assert huella_disco(entorno.lib) == antes
        assert await _cuenta(entorno.banco, "series") == 1 and await _cuenta(entorno.banco, "files", f"id = '{id_}' AND issue_id IS NOT NULL") == 1

    async def test_solo_se_vincula_el_archivo_del_alta(self, entorno):
        id_, otro, cand = await preparar(entorno)
        token = re.search(r'name="token" value="([^"]+)"', (await elegir(id_, cand, tradition="american")).text).group(1)
        assert (await _vincular(token)).status_code == 200
        assert await _cuenta(entorno.banco, "files", f"id = '{id_}' AND issue_id IS NOT NULL") == 1
        assert await _cuenta(entorno.banco, "files", f"id = '{otro}' AND issue_id IS NOT NULL") == 0

    async def test_repetir_la_confirmacion_no_duplica(self, entorno):
        id_, _, cand = await preparar(entorno)
        token = re.search(r'name="token" value="([^"]+)"', (await elegir(id_, cand, tradition="american")).text).group(1)
        await _vincular(token)
        t = visible((await _vincular(token)).text)
        assert "Ya estaba vinculado" in t
        assert await _cuenta(entorno.banco, "series") == 1 and await _cuenta(entorno.banco, "issues") == 1

    async def test_si_la_vinculacion_falla_queda_la_serie_y_se_dice(self, entorno, monkeypatch):
        id_, _, cand = await preparar(entorno)
        token = re.search(r'name="token" value="([^"]+)"', (await elegir(id_, cand, tradition="american")).text).group(1)

        async def falla(self, token):
            raise VinculacionError("simulado")
        monkeypatch.setattr(VinculacionDeArchivos, "confirmar", falla)
        t = visible((await _vincular(token)).text)
        assert "Se creó la serie «Flash», pero el archivo no se ha vinculado" in t
        assert "Revisar el vínculo de este archivo" in t and "Deshacer la creación de la serie" in t
        assert await _cuenta(entorno.banco, "series") == 1 and await _cuenta(entorno.banco, "files", f"id = '{id_}' AND issue_id IS NOT NULL") == 0

    async def test_solo_crear_la_serie_no_vincula(self, entorno):
        id_, _, cand = await preparar(entorno)
        token = re.search(r'name="token" value="([^"]+)"', (await elegir(id_, cand, tradition="american")).text).group(1)
        async with cliente() as c:
            await c.post("/ui/descubrir/crear", data={"token": token}, headers={"HX-Request": "true"})
        assert await _cuenta(entorno.banco, "series") == 1 and await _cuenta(entorno.banco, "issues") == 0


# ── R4. Candidatas por parecido ─────────────────────────────────────────────────────────────────

def _varias(entorno, n_extra: int = 5):
    entorno.fuentes.resultados = [
        res(MetadataSource.GCD, "g1", "Alfa", 1991), res(MetadataSource.GCD, "g2", "Zeta", 1990),
        res(MetadataSource.ANILIST, "a1", "Flash", 2000), res(MetadataSource.COMIC_VINE, "c3", "Flash vol 2", 2011),
        res(MetadataSource.COMIC_VINE, "c2", "Flash", 1987), *[res(MetadataSource.GCD, f"x{i}", f"Otro {i}", 1980) for i in range(n_extra)],
    ]


def _titulos(t: str) -> list[str]:
    return re.findall(r'<div class="discovery-card-title">\s*([^<(]+?)\s*(?:\(|<)', t)


class TestR4:

    async def test_las_candidatas_salen_por_parecido(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        _varias(entorno)
        r = await buscar(str(ids["Flash 01 (1987).cbz"]))
        assert _titulos(r.text)[:3] == ["Flash", "Flash", "Flash vol 2"]

    async def test_se_ven_tres_y_el_resto_se_pliega(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        _varias(entorno)
        t = (await buscar(str(ids["Flash 01 (1987).cbz"]))).text
        visibles, plegadas = t.split("Ver las 7 restantes")[0], t.split("Ver las 7 restantes")[1]
        assert visibles.count('class="discovery-card"') == 3 and plegadas.count('class="discovery-card"') == 7
        assert "<details" in visibles.rsplit("<details", 1)[1][:30] or "<summary>Ver las 7 restantes" in t

    async def test_con_tres_o_menos_no_hay_desplegable(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        _varias(entorno, n_extra=0)
        entorno.fuentes.resultados = entorno.fuentes.resultados[:3]
        crudo = (await buscar(str(ids["Flash 01 (1987).cbz"]))).text
        assert "restantes" not in visible(crudo) and len(tokens_de(crudo)) == 3

    async def test_ninguna_candidata_se_descarta(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        _varias(entorno)
        t = (await buscar(str(ids["Flash 01 (1987).cbz"]))).text
        assert len(tokens_de(t)) == 10                                  # las plegadas siguen siendo elegibles

    async def test_cada_candidata_dice_por_que_sale_arriba(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        _varias(entorno)
        t = visible((await buscar(str(ids["Flash 01 (1987).cbz"]))).text)
        assert "Coincide el título y el año" in t and "Se parece al título" in t
        assert not re.search(r"\b(mejor|recomendad\w*)\b", t, re.I)

    async def test_el_empate_conserva_el_orden_fijo(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        entorno.fuentes.resultados = [res(MetadataSource.GCD, "g", "Flash", 1987), res(MetadataSource.COMIC_VINE, "c", "Flash", 1987)]
        t = (await buscar(str(ids["Flash 01 (1987).cbz"]))).text
        assert [m for m in re.findall(r'<span class="rotulo">([^<]+)</span>', t)][:2] == ["Comic Vine", "GCD"]

    async def test_sin_corroboracion_no_se_llama_conflicto(self, entorno):
        ids = await archivos(entorno, "Flash 01.cbz", carpeta="Comics/Flash")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "c", "Flash", 1987)]
        async with cliente() as c:
            t = visible((await c.post(f"{RUTA}/buscar", data={"clave": "Comics/Flash", "archivo": str(ids["Flash 01.cbz"])})).text)
        assert "hay un conflicto" not in t and "sin nada más que lo confirme" in t

    async def test_un_conflicto_real_sigue_diciendose(self, entorno):
        await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz", "Flash 03 (2011).cbz")
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "c", "Flash", 1987)]
        async with cliente() as c:
            t = visible((await c.post(f"{RUTA}/buscar", data={"clave": CARPETA, "consulta": ""})).text)
        assert "hay un conflicto" in t

    async def test_la_nota_de_tradicion_sale_una_vez(self, entorno):
        ids = await archivos(entorno, "Flash 01 (1987).cbz")
        _varias(entorno, n_extra=0)
        t = visible((await buscar(str(ids["Flash 01 (1987).cbz"]))).text)
        assert t.count("suele guardar") == 1
