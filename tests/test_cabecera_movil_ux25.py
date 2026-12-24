"""BL-UX25: en el móvil, «Cerrar sesión» va al final de «Más» y la cabecera cabe en una línea."""
from __future__ import annotations

import re

from fastapi.testclient import TestClient

from tests.test_web_navegacion import CSS, SesionFalsa, arbol, clases
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.services.auth import COOKIE_NAME, crear_cookie_sesion, hash_password

SALIR_POST = {"method": "post", "action": "/logout"}


def _pagina(monkeypatch, modo: str) -> str:
    """Una pantalla cualquiera con el menú, con la autenticación pedida."""
    ajustes = get_settings().model_copy(update={
        "auth_mode": modo, "auth_password_hash": hash_password("x"), "secret_key": "s"})
    monkeypatch.setattr("zascarr.web.routes.get_settings", lambda: ajustes)
    monkeypatch.setattr("zascarr.services.auth.get_settings", lambda: ajustes)
    sesion = SesionFalsa()

    async def _get_db():
        yield sesion

    monkeypatch.setitem(app.dependency_overrides, get_db, _get_db)
    cliente = TestClient(app, follow_redirects=False)
    if modo != "none":
        cliente.cookies.set(COOKIE_NAME, crear_cookie_sesion("s"))
    r = cliente.get("/ui/descubrir")
    assert r.status_code == 200
    return r.text


def _formularios(html: str) -> list[tuple[dict, list]]:
    return [(at, padres) for t, at, padres in arbol(html).elementos
            if t == "form" and at.get("action") == "/logout"]


def _dentro_de(padres, clase: str) -> bool:
    return any(clase in clases(p[1]) for p in padres)


def _panel(html: str) -> str:
    inicio = html.index('class="nav-mas-panel"')
    return html[inicio:html.index("</details>", inicio)]


def _bloque_movil() -> str:
    """El cuerpo del corte de 860 px del menú, sin comentarios, hasta su llave de cierre."""
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    inicio = css.index("{", css.index("@media (max-width: 860px)"))
    nivel = 0
    for i in range(inicio, len(css)):
        nivel += {"{": 1, "}": -1}.get(css[i], 0)
        if nivel == 0:
            return css[inicio + 1:i]
    raise AssertionError("el corte de 860 px no se cierra")


# ── R1 y R3: qué se ve en cada ancho ──────────────────────────────────────────────────────
def test_en_movil_el_pie_de_la_barra_lateral_no_se_pinta():
    regla = re.search(r"\.side-foot\s*\{([^}]*)\}", _bloque_movil()).group(1)
    assert "display: none" in regla


def test_en_escritorio_cerrar_sesion_sigue_al_pie_de_la_barra(monkeypatch):
    formularios = _formularios(_pagina(monkeypatch, "password"))
    assert any(_dentro_de(padres, "side-foot") for _, padres in formularios)
    fuera = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S).replace(_bloque_movil(), "")
    for cuerpo in re.findall(r"\.side-foot\s*\{([^}]*)\}", fuera):
        assert "display: none" not in cuerpo


# ── R2: el final de «Más» ─────────────────────────────────────────────────────────────────
def test_mas_termina_con_cerrar_sesion_por_post(monkeypatch):
    html = _pagina(monkeypatch, "password")
    en_mas = [at for at, padres in _formularios(html) if _dentro_de(padres, "nav-mas-panel")]
    assert len(en_mas) == 1
    assert {k: en_mas[0].get(k) for k in SALIR_POST} == SALIR_POST
    final = r'<button type="submit"[^>]*>([^<]*)</button>\s*</form>\s*</div>\s*</div>\s*$'
    boton = re.search(final, _panel(html))
    assert boton and boton.group(1).strip() == "Cerrar sesión"


def test_cerrar_sesion_va_tras_todas_las_entradas(monkeypatch):
    panel = _panel(_pagina(monkeypatch, "password"))
    assert panel.index('action="/logout"') > panel.rindex('class="nav-enlace')


def test_cerrar_sesion_en_mas_mide_como_las_demas_entradas_y_va_separado():
    bloque = _bloque_movil()
    # Tres clases: con dos gana la regla táctil general (`button:not([hidden])…`), que da 44 px.
    boton = re.search(r"\.nav-mas-panel \.nav-mas-salir \.btn-logout\s*\{([^}]*)\}",
                      bloque).group(1)
    assert "min-height: 48px" in boton and "font-size" not in boton
    assert "border-top" in re.search(r"\.nav-mas-salir\s*\{([^}]*)\}", bloque).group(1)


# ── R4 y R5: uno por ancho; ninguno sin contraseña ────────────────────────────────────────
def test_hay_dos_formularios_y_solo_uno_por_ancho(monkeypatch):
    formularios = _formularios(_pagina(monkeypatch, "password"))
    sitios = [("side-foot" if _dentro_de(p, "side-foot") else "")
              + ("nav-mas" if _dentro_de(p, "nav-mas") else "") for _, p in formularios]
    assert sorted(sitios) == ["nav-mas", "side-foot"]
    # Fuera del móvil «Más» entero no se pinta; dentro, no se pinta el pie (R1).
    assert re.search(r"\.nav-mas, \.nav-corto \{ display: none; \}", CSS)


def test_sin_autenticacion_no_hay_cerrar_sesion(monkeypatch):
    html = _pagina(monkeypatch, "none")
    assert _formularios(html) == [] and "Cerrar sesión" not in html
    assert "nav-mas-salir" not in html


# ── R6: sin JavaScript ────────────────────────────────────────────────────────────────────
def test_cerrar_sesion_no_depende_de_javascript(monkeypatch):
    panel = _panel(_pagina(monkeypatch, "password"))
    trozo = panel[panel.index('class="nav-mas-salir"'):]
    assert not re.search(r"\s(hx-[\w:-]+|on\w+)=", trozo)


# ── R7 y R8: pantallas bajas ──────────────────────────────────────────────────────────────
def test_el_anillo_de_foco_de_cerrar_sesion_va_por_dentro():
    """El panel recorta lo que sobresale: por fuera solo se veía el canto superior del anillo."""
    regla = re.search(r"\.nav-mas-panel \.nav-mas-salir \.btn-logout:focus-visible\s*\{([^}]*)\}",
                      _bloque_movil()).group(1)
    assert re.search(r"outline-offset:\s*-\d+px", regla)


def test_las_entradas_de_mas_no_se_encogen():
    """Columna flexible con alto máximo: sin esto encogían y los textos se montaban."""
    assert re.search(r"\.nav-mas-panel > \*\s*\{[^}]*flex:\s*none", _bloque_movil())
