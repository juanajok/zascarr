# ruff: noqa: E501
"""BL-ASIS1: el formato elegido en el borrador de la revisión, sin base de datos."""
from __future__ import annotations

import json
from uuid import uuid4

from zascarr.services.borradores_revision import _limpio
from zascarr.web.asistente_vinculacion import leer_borradores

FID = str(uuid4())


def _pagina(**extra) -> dict:
    return {"marcados": [FID], "numeros": {}, "desde": 1, "hasta": 1, **extra}


def test_borrador_antiguo_sin_formato():
    assert leer_borradores(json.dumps({"inicio": _pagina()}))["inicio"].formato == ""
    *_, datos = _limpio("Comics/X", str(uuid4()), "inicio", {"inicio": _pagina()})
    assert "formato" not in datos["paginas"]["inicio"]


def test_el_borrador_conserva_un_formato_valido():
    assert leer_borradores(json.dumps({"inicio": _pagina(formato="trade_paperback")}))["inicio"].formato == "trade_paperback"
    *_, datos = _limpio("Comics/X", str(uuid4()), "inicio", {"inicio": _pagina(formato="trade_paperback")})
    assert datos["paginas"]["inicio"]["formato"] == "trade_paperback"


def test_el_borrador_descarta_un_formato_que_no_esta_en_la_lista():
    for malo in ("tomazo", 7, ["omnibus"]):
        b = leer_borradores(json.dumps({"inicio": _pagina(formato=malo)}))["inicio"]
        assert b.formato == "" and b.marcados == [FID]
        *_, datos = _limpio("Comics/X", str(uuid4()), "inicio", {"inicio": _pagina(formato=malo)})
        assert "formato" not in datos["paginas"]["inicio"]
