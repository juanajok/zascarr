# ruff: noqa: E501
"""BL-UX32: Estado enseña primero lo que falla y no dice nada que no sea verdad.

Especificación: docs/design/especificacion-BL-UX32.md, contrato 1 a 7. El punto 3 (lo que no cambia no
se repinta) ejecuta el script real de la página en Node: `test_estado_ux32.cjs`.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tests import test_web_estado_actualizacion_intento as base
from zascarr.api import health
from zascarr.config import get_settings
from zascarr.services import ops_host
from zascarr.services.cobertura import Cobertura
from zascarr.services.estado_actualizacion import EstadoActualizacion
from zascarr.web import estado as web_estado
from zascarr.web.progreso_actualizacion import texto_actualizacion

RAIZ = Path(__file__).resolve().parents[1]
PLANTILLAS = RAIZ / "src" / "zascarr" / "web" / "templates"
PLANTILLA = (PLANTILLAS / "estado.html").read_text(encoding="utf-8")
CSS = (RAIZ / "src" / "zascarr" / "static" / "web.css").read_text(encoding="utf-8")
cliente = base.cliente

HORA = 3600
AHORA = 1_800_000_000
TODAS_APAGADAS = {
    "comicvine_enabled": False, "comicvine_api_key": "", "anilist_enabled": False,
    "tebeosfera_enabled": False, "gcd_enabled": False, "metron_enabled": False, "metron_token": "",
    "open_library_enabled": False, "fandom_dc_enabled": False, "fandom_marvel_enabled": False,
    "reading_orders_enabled": False, "continuity_guide_enabled": False,
    "comic_book_herald_enabled": False,
}
CON_HUECOS = Cobertura(series_total=290, series_sinopsis=119, numeros_total=4605, numeros_sinopsis=1480)
COMPLETA = Cobertura(series_total=2, series_sinopsis=2, numeros_total=9, numeros_sinopsis=9)


def _ajustes(**encendidas):
    return SimpleNamespace(**{**TODAS_APAGADAS, **encendidas})


def _visible(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _pagina(cliente, monkeypatch, tmp_path, *, cobertura=None, **ajustes) -> str:
    base._parchear(monkeypatch, habilitada=False, ruta=str(tmp_path / "estado.json"))
    actuales = web_estado.get_settings().model_copy(update={**TODAS_APAGADAS, **ajustes})
    monkeypatch.setattr(web_estado, "get_settings", lambda: actuales)
    monkeypatch.setattr(web_estado.cobertura, "calcular", AsyncMock(return_value=cobertura))
    respuesta = cliente.get("/estado")
    assert respuesta.status_code == 200
    # Lo que ve la persona, sin los scripts: sus literales repiten nombres y textos.
    return re.sub(r"<script>.*?</script>", "", respuesta.text, flags=re.S)


def _seccion(html: str, ident: str) -> str:
    m = re.search(rf'<section id="{ident}".*?</section>', html, re.S)
    assert m, f"falta la sección {ident}"
    return m.group(0)


# ── 1 y 2: orden y filas ya pintadas ─────────────────────────────────────────────────────────────────


def test_las_piezas_y_los_avisos_van_tras_el_resumen(cliente, monkeypatch, tmp_path):
    html = _pagina(cliente, monkeypatch, tmp_path)
    orden = ['estado-summary"', 'id="piezas"', 'id="warnings"', 'class="bloque-version"',
             'id="cobertura"', 'id="cortesia"', 'id="disponibilidad"', 'id="diagnostico"']
    posiciones = [html.index(marca) for marca in orden]
    assert posiciones == sorted(posiciones)
    assert 'id="checks"' in _seccion(html, "piezas")
    assert 'id="warnings-list"' in _seccion(html, "warnings")


def test_las_filas_llegan_pintadas_con_los_nombres_del_sondeo(cliente, monkeypatch, tmp_path):
    bloque = re.search(r"const CHECK_LABELS = \{(.*?)\};", PLANTILLA, re.S).group(1)
    del_sondeo = re.findall(r'(\w+): "([^"]+)"', bloque)
    assert len(del_sondeo) == 7
    piezas = _seccion(_pagina(cliente, monkeypatch, tmp_path), "piezas")
    pintadas = re.findall(
        r'<div id="check-(\w+)" class="estado-check-row">.*?estado-neutral.*?'
        r'<div class="estado-check-name">([^<]+)</div>\s*'
        r'<div class="estado-check-status">Comprobando…</div>', piezas, re.S)
    assert pintadas == del_sondeo


# ── 3: lo que no cambia no se repinta (E10) ──────────────────────────────────────────────────────────


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el script de la página")
def test_lo_que_no_cambia_no_se_repinta():
    r = subprocess.run(["node", "--test", "tests/test_estado_ux32.cjs"], cwd=RAIZ,
                       capture_output=True, text=True, timeout=60, check=False)
    assert r.returncode == 0, r.stdout + r.stderr


# ── 4: la frase de los 10 segundos ───────────────────────────────────────────────────────────────────


def test_solo_las_piezas_dicen_que_se_comprueban_cada_10_segundos(cliente, monkeypatch, tmp_path):
    html = _pagina(cliente, monkeypatch, tmp_path)
    assert html.count("cada 10 segundos") == 1
    assert "cada 10 segundos" in _seccion(html, "piezas")
    assert "Cómo están las piezas de las que depende ZascArr." in html


# ── 5: los datos que faltan (E2) ─────────────────────────────────────────────────────────────────────

ELEGIR = ("Elegir fuentes", "/ui/ajustes#ajustes-metadatos")
NINGUNA = ("Ninguna fuente de datos está encendida. Puedes leer la información de tus archivos o "
           "encender una fuente.")
SIN_SINOPSIS = ("Las fuentes que tienes encendidas no traen sinopsis. Puedes leer la información de tus "
                "archivos o encender otra fuente.")
FALTA_CLAVE = "Comic Vine está encendida, pero le falta la clave gratuita."


def _completando(nombres: str) -> str:
    return f"ZascArr va completando estos datos con {nombres}, unas pocas series en cada ciclo."


@pytest.mark.parametrize("encendidas,texto,enlace", [
    ({}, NINGUNA, ELEGIR),
    ({"gcd_enabled": True}, SIN_SINOPSIS, ELEGIR),
    ({"tebeosfera_enabled": True}, SIN_SINOPSIS, ELEGIR),
    ({"reading_orders_enabled": True}, SIN_SINOPSIS, ELEGIR),
    ({"comicvine_enabled": True}, FALTA_CLAVE, ("Añadir la clave", "/ui/ajustes#ajustes-comic-vine")),
    ({"comicvine_enabled": True, "comicvine_api_key": "  "}, FALTA_CLAVE,
     ("Añadir la clave", "/ui/ajustes#ajustes-comic-vine")),
    ({"metron_enabled": True}, "Metron está encendido, pero le falta el token.",
     ("Añadir el token", "/ui/ajustes#ajustes-metron")),
    ({"comicvine_enabled": True, "comicvine_api_key": "k"}, _completando("Comic Vine"), None),
    ({"anilist_enabled": True}, _completando("AniList"), None),
    ({"metron_enabled": True, "metron_token": "t"}, _completando("Metron"), None),
    ({"open_library_enabled": True}, _completando("Open Library"), None),
    ({"fandom_dc_enabled": True}, _completando("DC Database"), None),
    ({"fandom_marvel_enabled": True}, _completando("Marvel Database"), None),
    ({"comicvine_enabled": True, "comicvine_api_key": "k", "anilist_enabled": True, "gcd_enabled": True},
     _completando("Comic Vine y AniList"), None),
    ({"comicvine_enabled": True, "anilist_enabled": True}, _completando("AniList"), None),
])
def test_texto_de_los_datos_que_faltan(encendidas, texto, enlace):
    aviso = web_estado.datos_que_faltan(CON_HUECOS, _ajustes(**encendidas))
    assert aviso.texto == texto
    assert (None if enlace is None else (aviso.accion, aviso.enlace)) == enlace
    if enlace is None:
        assert not aviso.accion and not aviso.enlace


def test_si_no_falta_ninguna_sinopsis_no_se_dice_nada():
    assert web_estado.datos_que_faltan(COMPLETA, _ajustes()) is None
    assert web_estado.datos_que_faltan(None, _ajustes()) is None


def test_no_es_un_aviso_rojo(cliente, monkeypatch, tmp_path):
    html = _pagina(cliente, monkeypatch, tmp_path, cobertura=CON_HUECOS)
    bloque = _seccion(html, "cobertura")
    assert NINGUNA in _visible(bloque)
    assert '<a href="/ui/ajustes#ajustes-metadatos">Elegir fuentes</a>' in bloque
    assert 'role="alert"' not in bloque and "aviso" not in bloque
    assert "por su cuenta" not in html
    encendida = _seccion(_pagina(cliente, monkeypatch, tmp_path, cobertura=CON_HUECOS,
                                 anilist_enabled=True), "cobertura")
    assert _completando("AniList") in _visible(encendida)
    assert "Elegir fuentes" not in encendida


# ── 6: los éxitos antiguos (E6) ──────────────────────────────────────────────────────────────────────


def _restauracion(tmp_path, monkeypatch, *, hace: int, resultado: str = "hecha"):
    fichero = tmp_path / "ops-restaurar.json"
    fichero.write_text(json.dumps({
        "schema": 1, "copia": "backup-20260101_120000", "copia_epoch": AHORA - 40 * 24 * HORA,
        "inicio_epoch": AHORA - hace - 60, "actualizado_epoch": AHORA - hace, "fase": "arrancando",
        "resultado": resultado, "error": "cambio_fallido" if resultado == "fallida" else None,
        "base_en_su_sitio": True, "recuentos": {"series": 290, "issues": 4605, "files": 6200},
    }), encoding="utf-8")
    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "ops_restaurar_status_file", str(fichero))
    monkeypatch.setattr(ajustes, "ops_status_file", str(tmp_path / "no-ops.json"))
    monkeypatch.setattr(ajustes, "omitida_file", str(tmp_path / "no-omitida.json"))
    return ops_host.resolver_restauracion(ajustes, AHORA)


@pytest.mark.parametrize("cambio", [True, False])
def test_un_exito_de_mas_de_24_horas_no_va_en_verde(cambio):
    hecho = AHORA
    intento = base._intento(actualizado_epoch=hecho, sha_actual="b" * 40 if cambio else "a" * 40)
    reciente, clase = texto_actualizacion(intento, hecho + 23 * HORA)
    assert clase == "ok"
    assert ("se ha actualizado" if cambio else "Ya tenías") in reciente
    antiguo, clase = texto_actualizacion(intento, hecho + 25 * HORA)
    assert clase == ""
    cuando = time.strftime("el %d/%m/%Y a las %H:%M", time.localtime(hecho))
    assert antiguo == (f"Última actualización desde esta página: {cuando}." if cambio else
                       f"Última revisión desde esta página: {cuando}. No había nada nuevo.")


def test_una_restauracion_de_mas_de_24_horas_no_va_en_verde(tmp_path, monkeypatch):
    reciente = _restauracion(tmp_path, monkeypatch, hace=23 * HORA)
    assert reciente.nivel == "ok" and "restaurada: 290 series" in reciente.mensaje
    antigua = _restauracion(tmp_path, monkeypatch, hace=20 * 24 * HORA)
    assert antigua.nivel == "" and antigua.estado == ops_host.EstadoRestaurar.HECHA
    assert antigua.mensaje == f"Última restauración: {ops_host.hora_llana(AHORA - 20 * 24 * HORA, AHORA)}."
    assert antigua.recuentos == {"series": 290, "issues": 4605, "files": 6200}  # el resumen los usa


def test_la_actualizacion_antigua_se_pinta_como_texto(cliente, tmp_path, monkeypatch):
    ruta = tmp_path / "estado.json"
    inicial = base.estado_inicial("c" * 32, 1_700_000_000)
    base.escribir_estado(ruta, base.calcular_transicion(
        inicial, "hecha", ahora=1_700_000_060, fase="fin", codigo="success:exited:0",
        head0="a" * 40, sha_actual="b" * 40))
    base._parchear(monkeypatch, habilitada=True, ruta=str(ruta))
    bloque = _seccion(cliente.get("/estado").text, "actualizacion")
    assert "<p>Última actualización desde esta página: el " in bloque
    assert "a la versión más reciente" not in bloque


@pytest.mark.parametrize("estado,codigo", [
    (EstadoActualizacion.FALLIDA, "exit-code:exited:1"), (EstadoActualizacion.INCIERTA, "otro")])
def test_un_fallo_antiguo_sigue_en_rojo(tmp_path, monkeypatch, estado, codigo):
    intento = base._intento(estado, codigo=codigo, resultado=estado.value, actualizado_epoch=AHORA)
    assert texto_actualizacion(intento, AHORA + 60 * 24 * HORA)[1] == "warn"
    assert _restauracion(tmp_path, monkeypatch, hace=60 * 24 * HORA, resultado="fallida").nivel == "warn"


def test_la_copia_atrasada_no_va_en_verde(tmp_path, monkeypatch):
    """Usa el límite de la fila «Copias de seguridad», no otro."""
    ajustes = get_settings()
    fichero = tmp_path / "status.json"
    for campo in ("ops_status_file", "omitida_file"):
        monkeypatch.setattr(ajustes, campo, str(tmp_path / f"no-{campo}.json"))
    monkeypatch.setattr(ajustes, "backup_status_file", str(fichero))

    def nivel(hace: int) -> str:
        epoch = AHORA - hace
        fichero.write_text(json.dumps({"status": "ok", "error": None, "last_attempt_at_epoch": epoch,
                                       "last_success_at_epoch": epoch}), encoding="utf-8")
        vista = ops_host.resolver_estado(ajustes, AHORA, disponible=True)
        assert vista.mensaje.startswith("Copia hecha ")
        return vista.nivel

    assert nivel(health.BACKUP_WARN_AFTER_S - 60) == "ok"
    assert nivel(health.BACKUP_WARN_AFTER_S + 60) == ""
    assert health.BACKUP_WARN_AFTER_S is ops_host.BACKUP_WARN_AFTER_S


# ── 7: una letra y un ancho (E7) ─────────────────────────────────────────────────────────────────────


def test_los_titulos_de_estado_son_todos_iguales():
    copias = (PLANTILLAS / "_copias_bloque.html").read_text(encoding="utf-8")
    titulos = re.findall(r"<h2\b[^>]*>", PLANTILLA + copias)
    assert len(titulos) == 8
    assert [t for t in titulos if 'class="seccion titulo-frase"' not in t] == []


def test_ningun_bloque_de_estado_va_en_caja_estrecha():
    html = re.sub(r"<script>.*?</script>", "", PLANTILLA, flags=re.S)
    cajas = re.findall(r'class="(caption[^"]*)"', html)
    assert cajas and all("estado-ancho" in c for c in cajas), cajas
    assert re.search(r"\.caption\.estado-ancho\s*\{[^}]*max-width:\s*none", CSS)
