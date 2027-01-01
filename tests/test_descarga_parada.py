"""BL-DESC1: una descarga que lleva días sin terminar se señala en «Descargas en curso»."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from tests.test_web_wishlist import (
    FakeExecResult,
    FakeSession,
    make_wishlist_item,
    use_fake_session,
)
from zascarr.config import get_settings
from zascarr.models import ComicTradition, Series, WishlistStatus
from zascarr.services.estado_deseo import dias_sin_terminar

AHORA = datetime(2027, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("dias,esperado", [(0, None), (6.9, None), (7, 7), (39.5, 39)])
def test_dias_sin_terminar(dias, esperado):
    assert dias_sin_terminar(AHORA - timedelta(days=dias), AHORA) == esperado
    assert dias_sin_terminar(None, AHORA) is None


@pytest.fixture
def panel(monkeypatch):
    def pedir(*, dias, avance=0.0, torrents=None, fallo=None):
        serie = Series(id=uuid4(), title="Batman", tradition=ComicTradition.AMERICAN)
        item = make_wishlist_item(serie, status=WishlistStatus.DOWNLOADING)
        item.series, item.issue = serie, None
        item.download_backend, item.download_ref = "transmission", "abc"
        item.last_searched_at = datetime.now(UTC) - timedelta(days=dias)
        cliente = AsyncMock()
        cliente.list_torrents.side_effect = fallo
        cliente.list_torrents.return_value = (
            [{"hashString": "abc", "percentDone": avance}] if torrents is None else torrents)
        monkeypatch.setattr("zascarr.web.wishlist.TransmissionClient", lambda: cliente)
        ajustes = get_settings().model_copy(update={"transmission_enabled": True})
        monkeypatch.setattr("zascarr.web.wishlist.get_settings", lambda: ajustes)
        sesion = FakeSession(exec_queue=[FakeExecResult([item])])
        with use_fake_session(sesion) as client:
            return client.get("/ui/wishlist/progreso").text, item
    return pedir


def test_una_descarga_parada_dice_cuantos_dias_lleva(panel):
    html, _ = panel(dias=39)
    assert "Lleva 39 días sin terminar" in html
    assert "«Volver a buscar»" in html and "«Buscar ahora»" in html


@pytest.mark.parametrize("caso", [{"dias": 2}, {"dias": 39, "avance": 1.0}])
def test_una_reciente_o_completa_no_lleva_aviso(panel, caso):
    html, _ = panel(**caso)
    assert "Batman" in html and "sin terminar" not in html


@pytest.mark.parametrize("caso", [{"fallo": ConnectionError()}, {"torrents": []}])
def test_si_transmission_no_contesta_no_se_afirma_nada(panel, caso):
    html, _ = panel(dias=39, **caso)
    assert "Batman" in html and "sin terminar" not in html


def test_el_panel_no_cambia_el_deseo(panel):
    _, item = panel(dias=39)
    assert item.status is WishlistStatus.DOWNLOADING and item.download_ref == "abc"
