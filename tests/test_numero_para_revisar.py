# ruff: noqa: E501
"""BL-INT7b-4: qué número se enseña en «Por revisar» y qué no decide por sí solo.

Contrato: `docs/design/especificacion-BL-INT7b-4.md` §3 y §7. Nombres sintéticos. Sin Postgres; el recorrido del
asistente está en `test_numero_recuperado_pg.py`.
"""
from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from zascarr.core.numero_para_revisar import MAX_NOMBRES, numero_para_revisar

from zascarr.core import numero_para_revisar as modulo
from zascarr.models import File, FileFormat
from zascarr.services.sugerencia_carpeta import sugerencias_por_carpeta
from zascarr.utils.naming import parse_comic_filename
from zascarr.web import pendientes

CARPETA = "/lib/Comics/Zorvak (1999)"
RECUPERABLE = "Zorvak #04 de 6.cbz"
ANIO = "Autor Inventado - Zorvak - Edición Original - 03 - Quendel - 2021.cbz"


@pytest.fixture(autouse=True)
def cache_limpia():
    modulo.resolver_en_cache.cache_clear()
    yield
    modulo.resolver_en_cache.cache_clear()


@pytest.fixture
def llamadas(monkeypatch) -> list[str]:
    """Cuenta las llamadas reales al resolutor, por detrás de la caché."""
    vistas: list[str] = []
    real = modulo.resolver_numeracion
    monkeypatch.setattr(modulo, "resolver_numeracion", lambda n: (vistas.append(n), real(n))[1])
    return vistas


def leer(nombre: str) -> tuple[str | None, str]:
    leido = numero_para_revisar(nombre, parse_comic_filename(nombre))
    return leido.numero, leido.procedencia


def _pendiente(nombre: str, candidata=None) -> File:
    meta: dict = {"match_status": "unsorted"}
    if candidata:
        meta["candidates"] = [{"series_id": str(candidata), "title": "Guardada", "start_year": 1999, "score": 0.9}]
    return File(id=uuid4(), file_path=f"{CARPETA}/{nombre}", file_name=nombre, file_format=FileFormat.CBZ,
                metadata_=meta)


def _db(serie) -> AsyncMock:
    db = AsyncMock()
    res = MagicMock()
    res.all = MagicMock(return_value=[SimpleNamespace(
        carpeta=CARPETA, series_id=serie, title="Zorvak", start_year=1999, hermanos=3)])
    db.execute = AsyncMock(return_value=res)
    return db


# ── N1…N5 ───────────────────────────────────────────────────────────────────────────────────────

def test_numero_actual_no_llama_al_modulo(llamadas):
    assert leer("Zorvak 12 (1999).cbz") == ("12", "nombre")
    assert llamadas == []


@pytest.mark.parametrize("nombre,numero", [
    (RECUPERABLE, "4"), ("Zorvak - Integral 1 de 2 (Quendel).cbz", "1"), ("Zorvak La Precuela 3 de 4 por Tavira.cbz", "3")])
def test_sin_numero_usa_la_lectura_unica(nombre, numero):
    assert not parse_comic_filename(nombre).issue_number
    assert leer(nombre) == (numero, "recuperado")


def test_anio_como_numero_se_corrige_con_lectura_unica():
    assert parse_comic_filename(ANIO).issue_number == "2021"
    assert leer(ANIO) == ("3", "recuperado")


@pytest.mark.parametrize("nombre", ["Zorvak 2000 - 03 - Quendel.cbz", "Zorvak - 03 - 2000.cbz"])
def test_indeterminada_conserva_lo_actual(nombre):
    assert leer(nombre) == ("2000", "nombre")


def test_preferida_conserva_lo_actual(monkeypatch):
    principal = SimpleNamespace(literal="03", detalle={}, funcion="numero_editorial")
    monkeypatch.setattr(modulo, "resolver_numeracion",
                        lambda _n: SimpleNamespace(resolucion="preferida", principal=principal))
    assert leer(ANIO) == ("2021", "nombre")
    assert leer(RECUPERABLE) == (None, "ninguno")


@pytest.mark.parametrize("nombre", ["Zorvak Annual 1999.cbz", "Zorvak Especial 03 - 2000.cbz", "Zorvak #1-6 2021.cbz"],
                         ids=["anual", "especial", "pack"])
def test_anual_especial_y_pack_no_cambian(nombre, llamadas):
    parsed = parse_comic_filename(nombre)
    assert parsed.is_annual or parsed.is_special or parsed.is_pack
    assert leer(nombre)[0] == (parsed.issue_number or None)
    assert llamadas == []


def test_fallo_del_modulo_conserva_lo_actual_y_no_registra_el_nombre(monkeypatch):
    def falla(nombre):
        raise ValueError(f"no puedo con {nombre}")
    registro = MagicMock()
    monkeypatch.setattr(modulo, "resolver_numeracion", falla)
    monkeypatch.setattr(modulo, "log", registro)
    assert leer(ANIO) == ("2021", "nombre")
    assert leer(RECUPERABLE) == (None, "ninguno")
    assert registro.warning.call_count == 2
    assert "Zorvak" not in str(registro.mock_calls) and "ValueError" in str(registro.mock_calls)


@pytest.mark.parametrize("nombre,numero", [
    ("Zorvak #1999.cbz", "1999"), ("Zorvak #2000.cbz", "2000"), ("Zorvak #2021 (2015).cbz", "2021"),
    ("Zorvak nº 2000.cbz", "2000"), ("Zorvak No. 1999 - 03.cbz", "1999"), ("Zorvak núm. 2000 - 02 de 04.cbz", "2000"),
    ("Zorvak num 2000 - 02 de 04.cbz", "2000"), ("Zorvak num. 2000 - 02 de 04.cbz", "2000"),
    ("Zorvak número 2000 - 02 de 04.cbz", "2000"), ("Zorvak issue 2000 - 02 de 04.cbz", "2000")])
def test_marcador_editorial_protege_un_numero_con_forma_de_anio(nombre, numero, llamadas):
    assert parse_comic_filename(nombre).issue_number == numero
    assert leer(nombre) == (numero, "nombre")
    assert llamadas == []


# ── E2: la serie sugerida ───────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_serie_guardada_prevalece_si_la_carpeta_discrepa():
    guardada, de_la_carpeta = uuid4(), uuid4()
    f = _pendiente(RECUPERABLE, guardada)
    sugeridas = await sugerencias_por_carpeta(_db(de_la_carpeta), [f])
    assert sugeridas == {}
    s = pendientes._suggestion(f, sugeridas.get(f.id))
    assert s["series_id"] == str(guardada) and s["issue_number"] == "4"


@pytest.mark.asyncio
async def test_si_la_carpeta_coincide_con_la_guardada_da_su_motivo():
    serie = uuid4()
    f = _pendiente(RECUPERABLE, serie)
    assert (await sugerencias_por_carpeta(_db(serie), [f]))[f.id].hermanos == 3


@pytest.mark.asyncio
async def test_sin_serie_guardada_la_carpeta_sugiere():
    serie = uuid4()
    f = _pendiente(RECUPERABLE)
    assert (await sugerencias_por_carpeta(_db(serie), [f]))[f.id].series_id == serie


@pytest.mark.asyncio
async def test_numero_no_recuperado_conserva_la_prioridad_de_la_carpeta():
    de_la_carpeta = uuid4()
    f = _pendiente("Zorvak 12.cbz", uuid4())
    assert (await sugerencias_por_carpeta(_db(de_la_carpeta), [f]))[f.id].series_id == de_la_carpeta


# ── Tarjeta, caché y alcance ────────────────────────────────────────────────────────────────────

def test_la_tarjeta_ensena_el_numero_recuperado_y_lo_avisa():
    con, sin = pendientes._card(_pendiente(RECUPERABLE, uuid4())), pendientes._card(_pendiente("Zorvak 12.cbz", uuid4()))
    assert con["detected"] == "Zorvak #4" and con["numero_recuperado"] is True
    assert sin["detected"] == "Zorvak #12" and sin["numero_recuperado"] is False
    plantilla = pendientes.templates.env.get_template("_tarjeta_pendiente.html")
    assert "Leído del nombre: compruébalo" in plantilla.render(c={**con, "abrir": False})
    assert "Leído del nombre" not in plantilla.render(c={**sin, "abrir": False})


@pytest.mark.asyncio
async def test_una_sola_llamada_por_nombre(llamadas):
    f = _pendiente(RECUPERABLE, uuid4())
    for _ in range(3):
        await sugerencias_por_carpeta(_db(uuid4()), [f])
        pendientes._card(f)
    assert llamadas == [RECUPERABLE]


def test_la_cache_solo_guarda_el_resultado_del_resolutor():
    """El resultado depende solo del nombre: ni lo que escribe la persona ni el catálogo entran en la clave."""
    info = modulo.resolver_en_cache.cache_parameters()
    assert info["maxsize"] == MAX_NOMBRES == 512
    assert modulo.resolver_en_cache(RECUPERABLE) == modulo.resolver_numeracion(RECUPERABLE)
    with pytest.raises(TypeError):
        modulo.resolver_en_cache(RECUPERABLE, "otra cosa")


def _importa(ruta: Path, nombre: str) -> bool:
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    return any(nombre in (getattr(n, "module", "") or "") or any(nombre in a.name for a in n.names)
               for n in ast.walk(arbol) if isinstance(n, (ast.Import, ast.ImportFrom)))


def test_matcher_e_importador_no_importan_la_lectura_nueva():
    raiz = Path(modulo.__file__).resolve().parents[1]
    usan = {str(p.relative_to(raiz)) for p in raiz.rglob("*.py") if _importa(p, "numero_para_revisar")}
    # BL-INT8 (E6): el diagnóstico en sombra solo cuenta lo que la pantalla ya enseña; no decide ni escribe.
    usan.remove("services/identificacion_sombra.py")
    assert usan == {"web/pendientes.py", "services/sugerencia_carpeta.py", "services/vinculacion_previa.py",
                    "services/tomo_sin_numero.py"}
