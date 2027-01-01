"""U45: Deseados sin recuadros vacíos."""
from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from zascarr.web.routes import crear_templates


def _hueco(candidatos):
    iid = uuid4()
    fila = SimpleNamespace(
        item=SimpleNamespace(id=iid), puede_buscar_ahora=True, referencia="Batman #1",
        enlace_ficha="", puede_cambiar_idioma=False, candidatos_guardados=candidatos,
        aspecto="neutro", estado="En espera")
    plantilla = crear_templates().env.get_template("_fila_wishlist.html")
    html = plantilla.render(row=fila)
    return html.split(f'id="candidatos-{iid}">')[1].split("</div>")[0]


def test_u45_c01_sin_candidatos_el_hueco_no_tiene_ni_un_espacio():
    assert _hueco([]) == ""


def test_u45_c02_con_candidatos_se_pintan():
    c = SimpleNamespace(title="Batman 001", indexer="x", size_bytes=1, seeders=2)
    html = _hueco([SimpleNamespace(c=c, indice=0, formato="CBZ", idioma="", token="t")])
    assert "Batman 001" in html and "Enviar este" in html
