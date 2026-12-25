# ruff: noqa: E501
"""BL-UX1: arreglos de la revisión UX del coleccionista. Contrato: `docs/design/especificacion-BL-UX1.md`."""
from __future__ import annotations

import re
from pathlib import Path
from uuid import uuid4

import pytest

from tests.test_web_u205_glosario import (
    _async,
    _con_carpetas,
    _get,
    _pagina_pendientes,
    _respuesta,
    visible,
)
from zascarr.models import ComicTradition, File, FileFormat
from zascarr.services import anilist, discovery
from zascarr.services import orchestrator as o
from zascarr.services.causa_deseo import causa_de_motivo
from zascarr.web import pendientes as modulo_pendientes

PLANTILLAS = Path(__file__).resolve().parents[1] / "src" / "zascarr" / "web" / "templates"

MOTIVO_ANTIGUO = ("Se encontraron resultados, pero ninguno coincide con este número de esta serie. "
                  "Si el release usa otro nombre para la serie, importa un fichero y asígnalo una vez "
                  "en Pendientes: ZascArr aprenderá ese nombre para la próxima búsqueda")
MOTIVO_NUEVO = "Se encontraron resultados, pero ninguno coincide con este número de esta serie."


def _capturar_peticiones(monkeypatch) -> list[tuple[str, dict]]:
    peticiones: list[tuple[str, dict]] = []

    async def _post(_self, query, variables):
        peticiones.append((query, variables))
        return {"data": {"Page": {"media": []}}}

    monkeypatch.setattr(anilist.AniListClient, "_post", _post)
    return peticiones


@pytest.mark.asyncio
async def test_la_busqueda_de_anilist_excluye_adultos(monkeypatch):
    peticiones = _capturar_peticiones(monkeypatch)
    await discovery.DiscoveryService.__new__(discovery.DiscoveryService)._search_anilist("naruto", 5)
    (consulta, variables), = peticiones
    assert "isAdult: $isAdult" in consulta and variables["isAdult"] is False


@pytest.mark.asyncio
async def test_el_enriquecimiento_de_anilist_no_filtra(monkeypatch):
    peticiones = _capturar_peticiones(monkeypatch)
    async with anilist.AniListClient() as cliente:
        await cliente.search_manga("naruto", limit=10)          # así la llama el enriquecedor
    (_consulta, variables), = peticiones
    assert "isAdult" not in variables


def test_el_detalle_por_id_no_filtra():
    assert "isAdult" not in anilist._DETAIL_QUERY


def test_el_tomo_unico_ofrece_todas_las_tradiciones(monkeypatch):
    archivo = File(id=uuid4(), file_path="/lib/_Unsorted/x.cbz", file_name="x.cbz",
                   file_format=FileFormat.CBZ, metadata_={"match_status": "unsorted"})
    monkeypatch.setattr(modulo_pendientes.ReviewService, "pagina_de_pendientes",
                        lambda _self, **_kw: _async(_pagina_pendientes([archivo])))
    monkeypatch.setattr(modulo_pendientes, "sugerencias_por_carpeta", lambda _db, _archivos: _async({}))
    html = _get("/ui/pendientes")
    select = html[html.index('<select name="tradicion">'):]
    select = select[:select.index("</select>")]
    opciones = dict(re.findall(r'<option value="([a-z_]+)"[^>]*>([^<]+)</option>', select))
    assert set(opciones) == {t.value for t in ComicTradition}
    assert opciones["tebeo"] == "Tebeo español" and opciones["american"] == "Grapa americana"
    assert re.search(r'<option value="american" selected>', select)


def _carpetas(monkeypatch, *, sin_serie, en_carpetas, carpetas, sueltos, sugerida=0) -> str:
    respuesta = _respuesta()
    t = respuesta.totales
    t.sin_serie, t.sin_serie_en_carpetas, t.sin_serie_sueltos = sin_serie, en_carpetas, sueltos
    t.carpetas_utiles = t.carpetas_utiles_sin_serie = carpetas
    t.serie_sugerida = t.serie_sugerida_en_carpetas = sugerida
    _con_carpetas(monkeypatch, respuesta)
    return _get("/ui/pendientes/carpetas")


def test_carpetas_resume_en_una_frase(monkeypatch):
    t = visible(_carpetas(monkeypatch, sin_serie=9, en_carpetas=7, carpetas=2, sueltos=2))
    assert "9 pendientes sin serie: 7 en 2 carpetas y 2 sueltos ." in t.replace("sueltos.", "sueltos .")
    assert "serie sugerida, aparte" not in t and "pendientes visibles" not in t
    assert "ya tienen una serie sugerida" not in t
    t = visible(_carpetas(monkeypatch, sin_serie=1, en_carpetas=1, carpetas=1, sueltos=0, sugerida=4))
    assert "1 pendiente sin serie: 1 en 1 carpeta y 0 sueltos" in t
    assert "Otros 4 ya tienen una serie sugerida." in t


def test_carpetas_tiene_un_solo_camino_de_vuelta(monkeypatch):
    html = _carpetas(monkeypatch, sin_serie=9, en_carpetas=7, carpetas=2, sueltos=2)
    assert "Volver a «Por revisar»" not in visible(html)
    assert '<a href="/ui/pendientes">Por revisar</a>' in html
    explicacion = html[html.index('class="carpeta-explicacion"'):]
    explicacion = explicacion[:explicacion.index("</details>")]
    assert 'href="/ui/pendientes/carpetas/contexto"' in explicacion
    assert html.count('href="/ui/pendientes/carpetas/contexto"') == 1


def test_duplicados_no_habla_del_catalogo():
    plantilla = (PLANTILLAS / "auditoria.html").read_text("utf-8")
    entrada = plantilla[plantilla.index('<p class="subtitle">'):]
    t = visible(entrada[:entrada.index("</p>")])
    assert t == ("ZascArr mira qué hay en el disco y te enseña lo repetido o lo que parece incompleto. "
                 "La revisión no borra, no mueve y no renombra nada; apartar copias sí las mueve a "
                 "la cuarentena y se confirma aparte.")


def test_el_motivo_antiguo_se_muestra_con_el_texto_nuevo():
    from zascarr.services.causa_deseo import motivo_visible

    assert o.MOTIVO_NUMERO_DISTINTO == MOTIVO_NUEVO
    assert motivo_visible(MOTIVO_ANTIGUO) == MOTIVO_NUEVO
    assert motivo_visible("otra cosa") == "otra cosa" and motivo_visible(None) is None
    causa = causa_de_motivo(MOTIVO_ANTIGUO)
    assert causa == causa_de_motivo(MOTIVO_NUEVO) and causa.destino == "/ui/pendientes"
    assert causa.accion == ("Si en las descargas la serie se llama de otra forma, asigna un archivo suyo una vez "
                            "en «Por revisar» y ZascArr aprenderá el nombre.")


def test_sin_resultados_dice_que_es_la_ultima_busqueda():
    for motivo in (o.MOTIVO_SIN_RESULTADOS, o.MOTIVO_NUMERO_DISTINTO):
        assert causa_de_motivo(motivo).etiqueta == "Última búsqueda: sin resultados"
