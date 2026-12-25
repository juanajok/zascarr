"""Hallazgo 5 de OPS4: E/S fuera del bucle y sin «host» en superficie (#443).

Especificación: docs/design/especificacion-ops4-estado-ui.md.
"""
from __future__ import annotations

import ast
import asyncio
import re
import time
from pathlib import Path

from deploy.ops.escritor_estado_actualizar_ops4 import (
    ResultadoEscritura,
    escribir_estado,
    estado_inicial,
)
from tests import test_web_estado_actualizacion_intento as base
from zascarr.services.estado_actualizacion import EstadoActualizacion
from zascarr.web import estado as web_estado

_HOST = re.compile(r"\bhost\b", re.IGNORECASE)
_RAIZ = Path(__file__).resolve().parents[1]
_intento = base._intento
_parchear = base._parchear
cliente = base.cliente


def _visible(html: str) -> str:
    """Texto visible aproximado: sin etiquetas ni atributos."""
    return re.sub(r"<[^>]+>", " ", html)


def test_estado_no_toca_el_disco_en_el_bucle(cliente, tmp_path, monkeypatch) -> None:  # UI5-1
    llamadas_en_bucle: list[str] = []

    class RutaVigilada(type(Path())):
        def exists(self, *a, **k):
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                pass
            else:
                llamadas_en_bucle.append(str(self))
            return super().exists(*a, **k)

    # La lectura vive en web/progreso_actualizacion.py desde especificacion-ops4-progreso.md.
    from zascarr.web import progreso_actualizacion
    monkeypatch.setattr(progreso_actualizacion, "Path", RutaVigilada)
    _parchear(monkeypatch, habilitada=True, ruta=str(tmp_path / "no-existe.json"))
    respuesta = cliente.get("/estado")
    assert respuesta.status_code == 200
    assert "Todavía no hay ninguna actualización" in respuesta.text
    assert llamadas_en_bucle == []


def _literales(ruta: Path) -> list[str]:
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    docstrings = {
        id(nodo.body[0].value)
        for nodo in ast.walk(arbol)
        if isinstance(nodo, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and nodo.body and isinstance(nodo.body[0], ast.Expr)
        and isinstance(nodo.body[0].value, ast.Constant)
    }
    return [
        nodo.value for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str)
        and id(nodo) not in docstrings
    ]


def test_textos_de_actualizacion_sin_host() -> None:  # UI5-2
    for modulo in ("src/zascarr/web/estado.py", "src/zascarr/web/actualizacion.py"):
        for texto in _literales(_RAIZ / modulo):
            assert not _HOST.search(texto), (modulo, texto)
    for estado, extra in (
        (EstadoActualizacion.FALLIDA, {"codigo": "exit-code:exited:75", "resultado": "fallida"}),
        (EstadoActualizacion.INCIERTA,
         {"resultado": "incierta", "codigo": "otro", "sin_noticias": True}),
        (EstadoActualizacion.EN_CURSO, {"fase": "aceptada", "resultado": None, "codigo": None}),
        (EstadoActualizacion.HECHA, {"codigo": "otro"}),
    ):
        texto = web_estado._texto_actualizacion(_intento(estado, **extra))[0]
        assert not _HOST.search(texto), texto


def test_pagina_estado_sin_host(cliente, tmp_path, monkeypatch) -> None:  # UI5-3
    ruta = tmp_path / "estado.json"
    inicial = estado_inicial("c" * 32, int(time.time()))
    assert escribir_estado(ruta, inicial) is ResultadoEscritura.OK
    _parchear(monkeypatch, habilitada=True, ruta=str(ruta))
    respuesta = cliente.get("/estado")
    assert respuesta.status_code == 200
    assert "paso-actual" in respuesta.text and "Preparando" in respuesta.text  # PR-2
    assert not _HOST.search(_visible(respuesta.text))


def test_restaurar_confirmar_sin_host() -> None:  # UI5-4
    plantilla = (_RAIZ / "src/zascarr/web/templates/_restaurar_confirmar.html").read_text(
        encoding="utf-8",
    )
    assert not _HOST.search(_visible(plantilla))
