"""El acceso a deshacer sobrevive a volver a abrir la ficha."""
from __future__ import annotations

from uuid import uuid4

import pytest

from tests.test_coleccion_mezclada import _fila, _numeros


@pytest.mark.parametrize(("formato", "meta", "esperado"), [
    ("cbz", {"conversion": {"estado": "convertida"}}, True),
    ("cbz", {"conversion": {"estado": "revertida"}}, False),
    ("cbz", {"conversion": "incorrecta"}, False),
    ("cbz", None, False),
    ("cbr", {"conversion": {"estado": "convertida"}}, False),
])
@pytest.mark.asyncio
async def test_ficha_ofrece_deshacer_solo_conversion_activa(formato, meta, esperado):
    fila = _fila("Ejemplo #01." + formato, uuid4())
    fila.file_format.value = formato
    fila.metadata_ = meta
    archivo = (await _numeros(fila))[0].archivos[0]
    assert archivo.puede_deshacer_conversion is esperado


def test_enlace_abre_vista_previa_en_la_ficha():
    from pathlib import Path
    from types import SimpleNamespace

    from jinja2 import Environment

    plantilla = (Path(__file__).resolve().parents[1]
                 / "src/zascarr/web/templates/series_detail.html").read_text()
    fragmento = plantilla.split('{% if a.formato == "cbz" %}', 1)[1].split(
        '{% include "_discrepancias_serie.html" %}', 1)[0].rsplit('{% endif %}', 1)[0]
    serie = SimpleNamespace(id=str(uuid4()))
    archivo = SimpleNamespace(id=str(uuid4()), nombre="Ejemplo.cbz", puede_deshacer_conversion=True)
    html = Environment(autoescape=True).from_string(fragmento).render(series=serie, a=archivo)
    ruta = f"/ui/series/{serie.id}/archivos/{archivo.id}/convertir/deshacer"
    assert f'href="{ruta}"' in html
    assert f'hx-get="{ruta}"' in html
    assert "Deshacer conversión" in html
    archivo.puede_deshacer_conversion = False
    html = Environment(autoescape=True).from_string(fragmento).render(series=serie, a=archivo)
    assert "Deshacer conversión" not in html
