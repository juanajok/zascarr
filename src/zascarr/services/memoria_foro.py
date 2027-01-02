"""Lo leído en el foro, en memoria, para no pedirlo otra vez (BL-FORO5).

Solo vive en el proceso: listas de temas y enlaces de cada tema, con su hora. Nunca contiene
contraseñas, cookies ni sesiones.
"""
from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

#: Cuánto vale lo leído: en el ciclo, lo que tarda en volver a tocarle a un deseo reciente; en
#: «Buscar ahora», lo justo para no repetir una búsqueda recién hecha.
EDAD_CICLO_S = 6 * 3600.0
EDAD_MANUAL_S = 600.0


class MemoriaDelForo:
    def __init__(self, *, max_listas: int = 200, max_temas: int = 500,
                 reloj: Callable[[], float] = time.monotonic):
        self._max_listas, self._max_temas, self._reloj = max_listas, max_temas, reloj
        self._listas: OrderedDict[Any, tuple[float, Any]] = OrderedDict()
        self._temas: OrderedDict[Any, tuple[float, Any]] = OrderedDict()

    def lista(self, foro: str, consulta: str, edad_max_s: float) -> list[tuple[str, str]] | None:
        return self._leer(self._listas, (foro, consulta), edad_max_s)

    def guardar_lista(self, foro: str, consulta: str, temas: list[tuple[str, str]]) -> None:
        self._guardar(self._listas, (foro, consulta), list(temas), self._max_listas)

    def tema(self, url: str, edad_max_s: float) -> Any | None:
        return self._leer(self._temas, url, edad_max_s)

    def guardar_tema(self, url: str, resultado: Any) -> None:
        self._guardar(self._temas, url, resultado, self._max_temas)

    def olvidar(self) -> None:
        self._listas.clear()
        self._temas.clear()

    def _leer(self, donde: OrderedDict, clave: Any, edad_max_s: float) -> Any | None:
        hora, valor = donde.get(clave, (None, None))
        return valor if hora is not None and self._reloj() - hora <= edad_max_s else None

    def _guardar(self, donde: OrderedDict, clave: Any, valor: Any, tope: int) -> None:
        donde.pop(clave, None)
        donde[clave] = (self._reloj(), valor)
        while len(donde) > tope:
            donde.popitem(last=False)


#: La del proceso. La usa el orquestador; las pruebas la vacían.
MEMORIA_DEL_FORO = MemoriaDelForo()
