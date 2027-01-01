"""Guarda de la caché de `get_settings` entre pruebas (la usa `tests/conftest.py`)."""
from __future__ import annotations

from collections.abc import Iterator

from zascarr.config import get_settings


def vigilar_cache_de_settings() -> Iterator[None]:
    """Si la prueba reconstruyó los ajustes, vacía la caché al terminar.

    Una prueba que cambia el entorno (`monkeypatch.setenv`) y llama a
    `get_settings.cache_clear()` deja en el `lru_cache` unos ajustes construidos con
    ese entorno; `monkeypatch` restaura las variables, pero no la caché. Si la
    instancia cambió durante la prueba, se vacía y la siguiente la reconstruye con el
    entorno ya restaurado. Si no cambió, se conserva (un `Settings()` por prueba es
    caro en una suite de 13 000).
    """
    antes = get_settings()
    yield
    if get_settings() is not antes:
        get_settings.cache_clear()
