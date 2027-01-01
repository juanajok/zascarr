"""U55, U56-C03 y U58: lo que se comprueba leyendo plantillas, estilos y los pasos del Inicio."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_primeros_pasos import INFORME, estado, paso
from tests.test_tareas_chip_movil_ux14 import MOVIL, _regla
from zascarr.services.library_adopter import EstadoAdopcion
from zascarr.services.primeros_pasos import ClavePaso, calcular_primeros_pasos

PLANTILLAS = Path(__file__).resolve().parent.parent / "src/zascarr/web/templates"


def test_u55_c01_con_mas_abierto_la_pastilla_no_se_ve():
    assert "visibility: hidden" in _regla(MOVIL, "body:has(.nav-mas[open]) .tareas-fuera")


def test_u55_c02_el_final_de_la_pagina_deja_sitio_a_la_pastilla():
    regla = _regla(MOVIL, ".contenido:has(#tareas-hay:not([hidden])):not(:has(.lector)) > main.content")
    hueco = int(re.search(r"padding-bottom:\s*(\d+)px", regla).group(1))
    assert hueco >= 60 + 3 + 8 + 44 + 8          # barra, borde, separación, pastilla y aire


def test_u56_c03_buscar_seleccionados_es_un_boton_neutro():
    html = (PLANTILLAS / "wishlist.html").read_text(encoding="utf-8")
    assert '<button type="submit" class="btn" id="boton-buscar-lote">' in html


@pytest.mark.parametrize("cambios", [
    {"adopcion": EstadoAdopcion.PENDIENTE},
    {"adopcion": EstadoAdopcion.PENDIENTE, "informe": INFORME},
])
def test_u58_c01_el_inicio_lleva_al_registro(cambios):
    p = paso(calcular_primeros_pasos(estado(**cambios)), ClavePaso.BIBLIOTECA)
    assert p.enlace == "/ui/auditoria#registro"


def test_u58_c02_cada_etiqueta_va_sobre_su_campo():
    html = (PLANTILLAS / "coleccion_detalle.html").read_text(encoding="utf-8")
    assert re.search(r'/editar" class="formulario formulario-listas"', html)
