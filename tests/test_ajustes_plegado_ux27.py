"""BL-UX27: en Ajustes, el formulario de un servicio apagado va plegado."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app

RAIZ = Path(__file__).resolve().parents[1]
CSS = (RAIZ / "src/zascarr/static/web.css").read_text(encoding="utf-8")
# tarjeta: (interruptor, resumen, si la casilla está en la propia tarjeta)
SERVICIOS = {
    "ajustes-comic-vine": ("comicvine_enabled", "Configurar Comic Vine", False),
    "ajustes-metron": ("metron_enabled", "Configurar Metron", False),
    "ajustes-prowlarr": ("prowlarr_enabled", "Configurar Prowlarr", True),
    "ajustes-transmission": ("transmission_enabled", "Configurar Transmission", True),
    "ajustes-amule": ("amule_enabled", "Configurar aMule", True),
    "ajustes-foro": ("forum_enabled", "Configurar el foro", True),
    "blog-rss": ("blog_feed_enabled", "Configurar el blog o RSS", True),
    "ajustes-avisos": ("webhook_enabled", "Configurar los avisos", True),
}
PLEGADO = '<details class="ajustes-servicio">'


def _html(monkeypatch, encendidos: bool) -> str:
    for interruptor, _, _ in SERVICIOS.values():
        monkeypatch.setattr(get_settings(), interruptor, encendidos)

    async def _db():
        yield None   # sin BD: la tarjeta de discos sale vacía y la página sigue

    monkeypatch.setitem(app.dependency_overrides, get_db, _db)
    r = TestClient(app).get("/ui/ajustes")
    assert r.status_code == 200
    return r.text


def _tarjeta(html: str, ident: str) -> str:
    inicio = html.index(f'id="{ident}"')
    return html[inicio:html.index("</fieldset>", inicio)]


@pytest.mark.parametrize("ident", SERVICIOS)
def test_un_servicio_apagado_va_plegado_con_su_titulo_a_la_vista(monkeypatch, ident):
    tarjeta = _tarjeta(_html(monkeypatch, False), ident)
    antes, dentro = tarjeta.split(PLEGADO)
    assert "<legend>" in antes and 'class="ajustes-desc"' in antes and "<form" not in antes
    assert SERVICIOS[ident][1] in dentro[:dentro.index("</summary>")]
    assert "<form" in dentro and "Guardar" in dentro


@pytest.mark.parametrize("ident", SERVICIOS)
def test_un_servicio_encendido_se_pinta_abierto(monkeypatch, ident):
    tarjeta = _tarjeta(_html(monkeypatch, True), ident)
    assert "<form" in tarjeta
    assert PLEGADO not in tarjeta and SERVICIOS[ident][1] not in tarjeta


@pytest.mark.parametrize("ident", SERVICIOS)
def test_la_marca_desactivado_solo_donde_esta_su_casilla(monkeypatch, ident):
    interruptor, _, casilla_propia = SERVICIOS[ident]
    tarjeta = _tarjeta(_html(monkeypatch, False), ident)
    assert ("· desactivado" in tarjeta) is casilla_propia
    assert (f'name="{interruptor}"' in tarjeta) is casilla_propia


def test_la_marca_se_oculta_al_marcar_la_casilla():
    """Tras encenderlo y guardar, la página no se recarga: el resumen no puede seguir diciéndolo."""
    regla = ('.ajustes-servicio:has([name$="_enabled"]:checked) .ajustes-apagado '
             '{ display: none; }')
    assert regla in CSS


def test_el_reparto_por_discos_va_plegado_y_los_discos_no(monkeypatch):
    tarjeta = _tarjeta(_html(monkeypatch, False), "discos-biblioteca")
    antes, dentro = tarjeta.split(PLEGADO)
    assert "Repartir las tradiciones entre los discos" in dentro[:dentro.index("</summary>")]
    assert 'hx-post="/ui/ajustes/guardar/raices"' in dentro[:dentro.index("</details>")]
    assert 'id="resultado-discos"' in dentro[dentro.index("</details>"):]
    fuente = (RAIZ / "src/zascarr/web/templates/ajustes.html").read_text(encoding="utf-8")
    assert fuente.index('class="ajuste-raiz"') < fuente.index("Repartir las tradiciones")


def test_ninguna_ancla_de_tarjeta_queda_dentro_de_lo_plegado(monkeypatch):
    html = _html(monkeypatch, False)
    for trozo in html.split(PLEGADO)[1:]:
        hasta_el_final_de_la_tarjeta = trozo[:trozo.index("</fieldset>")]
        assert "<fieldset" not in hasta_el_final_de_la_tarjeta
    assert html.count(PLEGADO) == len(SERVICIOS) + 1


def test_plegado_o_no_estan_los_mismos_campos_y_acciones(monkeypatch):
    patron = r'(?:name|hx-post|hx-get|hx-target|id)="[^"]+"'
    for ident in SERVICIOS:
        apagado, encendido = (re.findall(patron, _tarjeta(_html(monkeypatch, e), ident))
                              for e in (False, True))
        assert apagado == encendido and apagado, ident


def test_los_resumenes_miden_44_px():
    regla = re.search(r"\.ajustes-servicio > summary \{([^}]*)\}", CSS)
    assert regla and "min-height: 44px" in regla.group(1)


def test_en_movil_la_cabecera_no_tapa_el_destino():
    """Regresión: el destino paraba a 16 px y la cabecera fija del móvil mide 71."""
    m = re.search(r"@media \(max-width: 860px\) \{\s*\.ajustes-pagina :is\(h2, fieldset\)\[id\] "
                  r"\{ scroll-margin-top: ([\d.]+)rem; \}", CSS)
    assert m and float(m.group(1)) * 16 >= 71 + 8
