"""Saneado de todo texto que sale (BL-IA10 §4). La función es la única de ADR 0031: `ia_saneado`."""
from __future__ import annotations

from zascarr.services import ia_saneado
from zascarr.tools.contrato import Avisos

MAX_TEXTO = 160
MAX_NUMERO = 20


class Saneador:
    """Los valores de la instalación se leen una vez por ejecución."""

    def __init__(self, avisos: Avisos):
        self._avisos = avisos
        self._valores = ia_saneado.valores_de_la_instalacion()

    def texto(self, valor: str | None, tope: int = MAX_TEXTO) -> str | None:
        """Falla cerrado: lo que no se puede sanear sale como `None`, con aviso."""
        if not valor:
            return None
        limpio = ia_saneado.sanear_campo(valor, tope, self._valores)
        if limpio is None:
            self._avisos.campo_omitido()
        return limpio

    def nombre(self, valor: str | None) -> str | None:
        """Solo el último componente, también tras «\\»."""
        if not valor:
            return None
        return self.texto(valor.replace("\\", "/").rsplit("/", 1)[-1])
