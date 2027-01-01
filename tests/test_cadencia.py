"""BL-CAD1: reglas puras de cadencia y próximo intento."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from zascarr.models import WishlistStatus
from zascarr.services.cadencia import (
    intervalo_de_cadencia,
    proximo_intento,
    texto_de_proximo,
)


def _item(**campos):
    base = dict(status=WishlistStatus.WANTED, added_at=None, last_searched_at=None,
                next_retry_at=None)
    base.update(campos)
    return SimpleNamespace(**base)


def test_los_tres_tramos_de_cadencia():
    ahora = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    assert intervalo_de_cadencia(ahora - timedelta(days=1), ahora) == timedelta(hours=6)
    assert intervalo_de_cadencia(ahora - timedelta(days=3), ahora) == timedelta(days=1)
    assert intervalo_de_cadencia(ahora - timedelta(days=20), ahora) == timedelta(days=7)


def test_un_deseo_nunca_buscado_esta_listo():
    ahora = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    assert proximo_intento(_item(), ahora) == ahora


def test_el_proximo_intento_es_la_ultima_busqueda_mas_la_cadencia():
    ahora = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    item = _item(added_at=ahora - timedelta(days=3),
                 last_searched_at=ahora - timedelta(hours=7))
    assert proximo_intento(item, ahora) == ahora + timedelta(hours=17)


def test_el_backoff_de_envio_manda_sobre_la_cadencia():
    ahora = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    item = _item(added_at=ahora - timedelta(days=3),
                 last_searched_at=ahora - timedelta(hours=7),
                 next_retry_at=ahora + timedelta(minutes=10))
    assert proximo_intento(item, ahora) == ahora + timedelta(minutes=10)


def test_un_estado_no_accionable_no_tiene_proximo_intento():
    ahora = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    assert proximo_intento(_item(status=WishlistStatus.DOWNLOADING), ahora) is None


def test_texto_de_proximo_para_hoy_y_sin_dato():
    ahora = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    assert texto_de_proximo(ahora, ahora) == "ahora"
    assert texto_de_proximo(ahora.replace(hour=13), ahora).startswith("hoy a las ")
    assert texto_de_proximo(None, ahora) is None
