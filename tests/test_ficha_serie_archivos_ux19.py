"""BL-UX19: «Archivos por número» no se pinta hasta que se pide.

Especificación: docs/design/especificacion-BL-UX19.md. Cada prueba lleva el criterio que cubre.
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from tests.test_web_series import FakeExecResult, FakeSession, make_series, use_fake_session
from zascarr.services.archivos_por_numero import ArchivoDeNumero, NumeroConArchivos
from zascarr.web import series as web_series

RAIZ = Path(__file__).resolve().parent.parent
PLANTILLAS = RAIZ / "src/zascarr/web/templates"


def _numeros(n: int) -> list[NumeroConArchivos]:
    return [NumeroConArchivos(
        issue_id=str(uuid4()), numero=str(i),
        archivos=[ArchivoDeNumero(id=str(uuid4()), nombre=f"Thorgal {i:03d}.cbz", formato="cbz",
                                  falta_en_disco=False, bloqueo=None)])
        for i in range(1, n + 1)]


def _ficha(monkeypatch, n: int, consulta: str = ""):
    serie = make_series(total_issues=n)
    monkeypatch.setattr(web_series, "archivos_por_numero", AsyncMock(return_value=_numeros(n)))
    sesion = FakeSession([FakeExecResult([serie])] + [FakeExecResult([])] * 8)
    with use_fake_session(sesion) as client:
        respuesta = client.get(f"/ui/series/{serie.id}{consulta}")
    assert respuesta.status_code == 200
    return serie, respuesta.text


def _seccion(html: str) -> str:
    return re.search(r'<section class="archivos-serie.*?</section>', html, re.S).group(0)


def test_ux19_por_defecto_con_mas_de_treinta_solo_hay_resumen(monkeypatch):  # R1
    serie, html = _ficha(monkeypatch, 45)
    seccion = _seccion(html)
    assert 'id="archivos-por-numero"' in seccion and "Archivos por número (45)" in seccion
    enlace = re.search(r'<a[^>]*href="([^"]+)"[^>]*>Ver los archivos de cada número</a>', seccion)
    assert enlace and enlace.group(1) == f"/ui/series/{serie.id}?archivos=1#archivos-por-numero"
    assert "archivos-numeros" not in seccion and "archivo-fila" not in seccion
    assert "Desvincular" not in seccion and "previa-archivo-" not in seccion


def test_ux19_la_conversion_por_lotes_sigue_en_el_resumen(monkeypatch):  # R1 (decisión C)
    serie, html = _ficha(monkeypatch, 45)
    seccion = _seccion(html)
    assert f'hx-get="/ui/series/{serie.id}/convertir"' in seccion
    assert 'id="conversion-lote"' in seccion


def test_ux19_con_treinta_o_menos_se_enseña_entero(monkeypatch):  # R1
    _, html = _ficha(monkeypatch, 12)
    seccion = _seccion(html)
    assert "Archivos por número (12)" in seccion
    assert "Ver los archivos de cada número" not in seccion
    assert seccion.count('class="archivo-fila"') == 12


def test_ux19_archivos_uno_pinta_la_lista_y_ofrece_ocultarla(monkeypatch):  # R2
    serie, html = _ficha(monkeypatch, 45, "?archivos=1")
    seccion = _seccion(html)
    assert "Archivos por número (45)" in seccion and "Ver los archivos de cada número" not in seccion
    assert seccion.count('class="archivo-fila"') == 45  # los 30 primeros y los 15 plegados
    assert "Ver los 15 números restantes" in seccion
    ocultar = re.search(r'<a[^>]*href="([^"]+)"[^>]*>Ocultar los archivos</a>', seccion)
    assert ocultar and ocultar.group(1) == f"/ui/series/{serie.id}#archivos-por-numero"


@pytest.mark.parametrize("valor", ["si", "0", "true", "11", ""])
def test_ux19_un_valor_raro_de_archivos_cuenta_como_ausente(monkeypatch, valor):  # R2
    _, html = _ficha(monkeypatch, 45, f"?archivos={valor}")
    seccion = _seccion(html)
    assert "Ver los archivos de cada número" in seccion and "archivo-fila" not in seccion


def test_ux19_el_indice_archivos_abre_la_lista(monkeypatch):  # R3
    serie, html = _ficha(monkeypatch, 45)
    assert (f'<a class="btn ghost sm" href="/ui/series/{serie.id}?archivos=1#archivos-por-numero">'
            "Archivos</a>") in html


def test_ux19_las_vueltas_a_la_serie_abren_la_lista(monkeypatch):  # R3
    assert "?archivos=1#archivos-por-numero" in (
        PLANTILLAS / "conversion_pagina.html").read_text(encoding="utf-8")
    monkeypatch.setattr(web_series, "marcar", AsyncMock(return_value=SimpleNamespace()))
    serie_id, issue_id = uuid4(), uuid4()
    sesion = FakeSession([])
    with use_fake_session(sesion, ficha=False) as client:
        respuesta = client.post(f"/ui/series/{serie_id}/numero/{issue_id}/leido",
                                data={"estado": "completed"}, follow_redirects=False)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == f"/ui/series/{serie_id}?archivos=1#archivos-por-numero"
