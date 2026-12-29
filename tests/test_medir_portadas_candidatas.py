"""BL-PORT9: funciones puras de `scripts/medicion/medir_portadas_candidatas.py`."""
from __future__ import annotations

import importlib.util
import io
import sys
from pathlib import Path

from PIL import Image, ImageOps

RAIZ = Path(__file__).resolve().parents[1]


def _cargar():
    ruta = RAIZ / "scripts" / "medicion" / "medir_portadas_candidatas.py"
    spec = importlib.util.spec_from_file_location("medir_portadas_candidatas", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["medir_portadas_candidatas"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


g = _cargar()


def _jpeg(ancho=120, alto=180, invertir=False) -> bytes:
    gradiente = Image.linear_gradient("L").rotate(90, expand=True).resize((ancho, alto))
    if invertir:
        gradiente = ImageOps.invert(gradiente)
    imagen = Image.merge("RGB", (gradiente, gradiente, gradiente))
    buf = io.BytesIO()
    imagen.save(buf, "JPEG")
    return buf.getvalue()


def test_huella_aguanta_redimensionar_y_recomprimir():
    original = _jpeg()
    reducida = _jpeg(ancho=40, alto=60)
    assert g.huella_perceptual(original) is not None
    assert g.huella_perceptual(original) == g.huella_perceptual(reducida)


def test_huella_distingue_imagenes_distintas():
    a = _jpeg()
    b = _jpeg(invertir=True)
    assert g.distancia(g.huella_perceptual(a), g.huella_perceptual(b)) > 0


def test_huella_de_bytes_ilegibles_es_none():
    assert g.huella_perceptual(b"no es una imagen") is None


def test_umbral_elige_el_mayor_sin_falsos_positivos():
    correctas = [0, 1, 4, 20]
    incorrectas = [8, 9, 10, 30]

    resultado = g.umbral_sin_falsos(correctas, incorrectas)

    assert resultado == {"k": 4, "correctas": 3, "falsos_positivos": 0}


def test_umbral_es_none_si_no_hay_pares_incorrectos():
    assert g.umbral_sin_falsos([0, 1], []) is None


def test_la_muestra_es_reproducible_y_respeta_el_orden():
    ids = [f"id-{i}" for i in range(20)]
    assert g.muestra_aleatoria(ids, 5, 7) == g.muestra_aleatoria(ids, 5, 7)
    assert g.muestra_aleatoria(ids, 5, 7) == g.muestra_aleatoria(list(reversed(ids)), 5, 7)
