"""BL-PORT9: huella perceptual de una portada y umbral de coincidencia acreditado.

El dHash de 64 bits se calculó con la medición de `docs/design/medicion-BL-PORT9-2026-12-28.md`.
Solo se usa para la pista positiva: una distancia mayor que el umbral no afirma que las portadas
no se parezcan.
"""
from __future__ import annotations

import io

from PIL import Image

#: Menor umbral con 0 falsos positivos que alcanzó el máximo de aciertos (muestra 2026-12-28).
UMBRAL_COINCIDENCIA = 11


def huella_perceptual(datos: bytes) -> int | None:
    """dHash de 64 bits (gris, 9×8) de una imagen, o `None` si no se puede leer."""
    try:
        with Image.open(io.BytesIO(datos)) as img:
            gris = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
            pixeles = gris.tobytes()
    except Exception:  # noqa: BLE001 — una imagen ilegible no es una medida
        return None
    bits = 0
    for fila in range(8):
        base = fila * 9
        for columna in range(8):
            bits = (bits << 1) | (pixeles[base + columna] < pixeles[base + columna + 1])
    return bits


def distancia(a: int, b: int) -> int:
    """Distancia de Hamming entre dos huellas."""
    return (a ^ b).bit_count()


def coinciden_las_portadas(local: bytes, fuente: bytes,
                           umbral: int = UMBRAL_COINCIDENCIA) -> bool | None:
    """`True` si las dos imágenes se leen y su distancia es ≤ `umbral`; `None` si falta una."""
    huella_local = huella_perceptual(local)
    huella_fuente = huella_perceptual(fuente)
    if huella_local is None or huella_fuente is None:
        return None
    return distancia(huella_local, huella_fuente) <= umbral
