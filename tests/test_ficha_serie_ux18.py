"""BL-UX18 (lote 15): ficha de serie, cifras y cabecera en el móvil.

Especificación: docs/design/especificacion-BL-UX18.md. Cada prueba lleva el criterio que cubre.
"""
from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import AsyncMock

from tests.test_web_series import (
    FakeExecResult,
    FakeSession,
    acuse,
    make_series,
    retirados,
    use_fake_session,
)
from zascarr.services.ficha_numero import FichaSerie, NumeroEnlace
from zascarr.web import series as web_series

RAIZ = Path(__file__).resolve().parent.parent
CSS = (RAIZ / "src/zascarr/static/web.css").read_text(encoding="utf-8")


def _pagina(total: int, presentes: int, monkeypatch=None) -> str:
    """Ficha de una serie con `total` números, de los que se tienen del 1 al `presentes`."""
    serie = make_series(total_issues=total)
    filas = [(str(i), "single_issue", True) for i in range(1, presentes + 1)]
    sesion = FakeSession([FakeExecResult([serie]), FakeExecResult(filas), acuse(), retirados(),
                          FakeExecResult([])])
    if monkeypatch is not None:
        numeros = [NumeroEnlace(id=f"n{i}", numero=str(i), tiene_archivos=True)
                   for i in range(1, presentes + 1)]
        ficha = FichaSerie(serie=serie, sinopsis="", numeros=numeros,
                           numeros_por_id={n.id: n for n in numeros})
        monkeypatch.setattr(web_series, "cargar_ficha_serie", AsyncMock(return_value=ficha))
    with use_fake_session(sesion) as client:
        respuesta = client.get(f"/ui/series/{serie.id}")
    assert respuesta.status_code == 200
    return respuesta.text


def _numeros(html: str) -> str:
    return re.search(r'<section id="numeros-serie".*?</section>', html, re.S).group(0)


def test_ux18_los_titulos_llevan_el_total_y_cuadran_con_la_cabecera():  # R1
    html = _pagina(250, 100)
    assert "100 en tu biblioteca" in html and "150 te faltan" in html
    assert "<h2>Te faltan (150)</h2>" in html
    assert "<h2>En tu biblioteca (100)</h2>" in html


def test_ux18_los_desplegables_dicen_restantes():  # R1
    html = _pagina(250, 100)
    assert "Ver los 120 números restantes" in _numeros(html)  # 150 que faltan − 30 a la vista


def test_ux18_ningun_desplegable_llama_total_a_lo_que_queda():  # R1
    html = _numeros(_pagina(250, 100))
    assert not re.search(r"Ver los \d+ números que faltan", html)
    cifras = re.findall(r"Ver los (\d+) números que tienes", html)
    assert cifras in ([], ["100"]), cifras  # solo el total, nunca total − 30


def test_ux18_los_totales_no_pisan_el_boton_principal():  # R2
    regla = re.search(r"(?m)^\.series-leer \+ \.subtitle\s*\{([^}]*)\}", CSS)
    assert regla and "margin-top: var(--space-2);" in regla.group(1)
    assert re.search(r"(?m)^\.subtitle \{[^}]*margin-top: -6px;", CSS)  # la global no cambia


def test_ux18_en_tu_biblioteca_va_plegado_si_hay_mas_de_treinta():  # R3
    html = _numeros(_pagina(250, 100))
    resto = html.split("<h2>En tu biblioteca (100)</h2>", 1)[1]
    assert resto.lstrip().startswith('<details class="ficha-mas">')
    assert "open" not in resto.lstrip().split(">", 1)[0]
    assert "Ver los 100 números que tienes" in resto
    assert "#1" in resto and "#100" in resto  # el contenido sigue en el HTML, plegado


def test_ux18_con_treinta_o_menos_se_enseña_entero():  # R3
    html = _numeros(_pagina(20, 20))
    resto = html.split("<h2>En tu biblioteca (20)</h2>", 1)[1]
    assert "<details" not in resto
    assert "#1" in resto and "#20" in resto


def test_ux18_te_faltan_sigue_a_la_vista():  # R3
    html = _numeros(_pagina(250, 100))
    visibles = html.split("<h2>Te faltan (150)</h2>", 1)[1].split("<details", 1)[0]
    assert visibles.count("chip-falta") == 30


def test_ux18_completitud_singular():
    html = _pagina(3, 2)
    assert "Te falta 1" in html and "Te faltan 1" not in html


def test_ux18_chips_de_numero_44px_solo_en_estrecho_o_tactil():  # R4
    assert not re.search(r"(?m)^\.chip-enlace\s*\{[^}]*min-height", CSS)
    bloque = re.search(
        r"@media \(max-width: 640px\), \(pointer: coarse\) \{(.*?)\n\}", CSS, re.S)
    assert bloque, "falta el bloque de pantalla estrecha o táctil"
    regla = re.search(r"\.chip-enlace\s*\{([^}]*)\}", bloque.group(1))
    assert regla and "min-height: 44px;" in regla.group(1) and "min-width: 44px;" in regla.group(1)
    assert "display: inline-flex;" in regla.group(1) and "align-items: center;" in regla.group(1)


def test_ux18_los_chips_conservan_la_previa_y_el_estado_de_lectura(monkeypatch):  # sin regresión
    serie_html = _pagina(250, 40, monkeypatch)
    assert serie_html.count('class="chip-enlace"') == 40
    assert 'hx-get="/ui/series/' in serie_html and "/previa" in serie_html
    assert 'class="chip-previa"' in serie_html
