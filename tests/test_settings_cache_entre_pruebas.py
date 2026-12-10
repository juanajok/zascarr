"""Regresión: la caché de `get_settings` no se filtra de una prueba a la siguiente.

Mecanismo del fallo: una prueba hacía `monkeypatch.setenv("LIBRARY_ROOTS", tmp)` +
`get_settings.cache_clear()`; al terminar, `monkeypatch` devolvía el entorno, pero el
`lru_cache` seguía guardando los ajustes construidos con el `tmp_path`. Las pruebas
siguientes (`test_raices.py::test_raiz_por_tradicion_consulta_la_raiz_habilitada`,
`test_web_contexto_declarado.py::test_raiz_de_biblioteca_tiene_su_mensaje`) veían una
allowlist de raíces ajena y fallaban solo con la suite completa en un proceso.
"""
from __future__ import annotations

import os

import pytest

from tests._settings_cache import vigilar_cache_de_settings
from zascarr.config import get_settings


def test_cache_clear_con_entorno_cambiado_no_sobrevive_a_la_prueba():
    original = os.environ.get("LIBRARY_ROOTS")
    vigilancia = vigilar_cache_de_settings()
    next(vigilancia)
    # La «prueba» contaminante: cambia el entorno y reconstruye los ajustes.
    mp = pytest.MonkeyPatch()
    mp.setenv("LIBRARY_ROOTS", "/contaminada/por/otra/prueba")
    get_settings.cache_clear()
    assert get_settings().library_roots == "/contaminada/por/otra/prueba"
    # Teardown en el orden real: la guarda va antes que monkeypatch, así que se cierra después.
    mp.undo()
    with pytest.raises(StopIteration):
        next(vigilancia)
    assert os.environ.get("LIBRARY_ROOTS") == original
    assert get_settings().library_roots != "/contaminada/por/otra/prueba"


def test_sin_cambio_de_ajustes_la_guarda_conserva_la_instancia():
    """Si la prueba no tocó la caché, la guarda no la vacía (y no reconstruye 13 000 veces)."""
    antes = get_settings()
    vigilancia = vigilar_cache_de_settings()
    next(vigilancia)
    with pytest.raises(StopIteration):
        next(vigilancia)
    assert get_settings() is antes
