"""BL-UX21: las insignias del menú cuentan lo que exige acción.

Especificación: docs/design/especificacion-BL-UX21.md. Cada prueba lleva el criterio que cubre.
"""
from __future__ import annotations

import re

import pytest
from sqlalchemy.dialects import postgresql

from tests.test_web_navegacion import FRAGMENTO, FabricaFalsa, _sin_seguridad, con_fabrica  # noqa: F401
from zascarr.models import WishlistStatus
from zascarr.services.wishlist import WishlistService


def _texto(html: str, ident: str) -> str:
    return re.search(rf'id="{ident}"[^>]*>(.*?)</span>(?:</span>)?', html, re.S).group(1)


def test_ux21_por_revisar_enseña_la_cifra_real(con_fabrica, monkeypatch):  # R1
    _sin_seguridad(monkeypatch)
    with con_fabrica(FabricaFalsa([1303, 0])) as client:
        r = client.get(FRAGMENTO)
    assert re.search(r'id="cnt-pendientes"[^>]*>1303<span class="sr"> por revisar</span>', r.text)
    assert "999+" not in r.text


@pytest.mark.parametrize("n, visto", [(9999, "9999"), (10000, "9999+"), (52000, "9999+")])
def test_ux21_el_tope_es_9999_y_no_999(con_fabrica, monkeypatch, n, visto):  # R1
    _sin_seguridad(monkeypatch)
    with con_fabrica(FabricaFalsa([n, 0])) as client:
        r = client.get(FRAGMENTO)
    assert re.search(rf'id="cnt-pendientes"[^>]*>{re.escape(visto)}<span', r.text)
    assert "999+" not in r.text.replace("9999+", "")


@pytest.mark.asyncio
async def test_ux21_count_sin_resultados_solo_cuenta_los_fallidos():  # R2
    class Sesion:
        consulta = None

        async def execute(self, stmt):
            self.consulta = stmt
            return type("R", (), {"scalar_one": lambda _s: 3})()

    sesion = Sesion()
    assert await WishlistService(db=sesion).count_sin_resultados() == 3
    sql = str(sesion.consulta.compile(dialect=postgresql.dialect(),
                                      compile_kwargs={"literal_binds": True}))
    assert "wishlist.status = 'failed'" in sql and WishlistStatus.FAILED.value == "failed"
    assert "retirado" not in sql


def test_ux21_deseados_sin_fallos_no_enseña_insignia(con_fabrica, monkeypatch):  # R2
    """82 deseos activos pero 0 sin resultados: la insignia queda oculta."""
    _sin_seguridad(monkeypatch)
    with con_fabrica(FabricaFalsa([5, 0])) as client:
        r = client.get(FRAGMENTO)
    deseados = re.search(r'<span id="cnt-deseados"[^>]*>', r.text).group(0)
    assert " hidden" in deseados and "deseados" not in _texto(r.text, "cnt-deseados")


def test_ux21_el_texto_para_lector_dice_que_cuenta(con_fabrica, monkeypatch):  # R2 / decisión C
    _sin_seguridad(monkeypatch)
    with con_fabrica(FabricaFalsa([7, 3])) as client:
        r = client.get(FRAGMENTO)
    assert re.search(r'id="cnt-deseados"[^>]*>3<span class="sr"> deseados sin resultados</span>', r.text)


def test_ux21_el_texto_para_lector_dice_que_cuenta_si_hay_uno(con_fabrica, monkeypatch):
    _sin_seguridad(monkeypatch)
    with con_fabrica(FabricaFalsa([7, 1])) as client:
        r = client.get(FRAGMENTO)
    assert re.search(
        r'id="cnt-deseados"[^>]*>1<span class="sr"> deseo sin resultados</span>', r.text)


def test_ux21_el_fragmento_pide_los_sin_resultados(monkeypatch):  # R2
    import inspect

    from zascarr.services import navegacion

    fuente = inspect.getsource(navegacion.contadores)
    assert "count_sin_resultados" in fuente and "count_active" not in fuente


def test_ux21_la_insignia_del_movil_cabe_con_cuatro_cifras():  # R3 (estática; la medida real va en la PR)
    from pathlib import Path

    css = (Path(__file__).resolve().parent.parent / "src/zascarr/static/web.css").read_text(encoding="utf-8")
    movil = css.split(".nav .badge {", 1)[1].split("}", 1)[0]
    assert "white-space: nowrap" in movil and "max-width" not in movil
    assert "BL-UX21" in css
