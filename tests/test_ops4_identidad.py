"""D2: identidad de artefactos con árbol temporal."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from deploy.ops import identidad_ops4 as identidad


class IdentidadTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.raiz = Path(self.temp.name)
        for indice, artefacto in enumerate(identidad.ARTEFACTOS):
            ruta = self.raiz / artefacto.origen
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(f"contenido-{indice}\n".encode())

    def test_calcula_hashes_por_destino(self) -> None:
        hashes = identidad.calcular(self.raiz)
        self.assertEqual(len(hashes), len(identidad.ARTEFACTOS))
        for indice, artefacto in enumerate(identidad.ARTEFACTOS):
            esperado = hashlib.sha256(f"contenido-{indice}\n".encode()).hexdigest()
            self.assertEqual(hashes[artefacto.destino], esperado)

    def test_origen_ausente_falla(self) -> None:
        primera = self.raiz / identidad.ARTEFACTOS[0].origen
        primera.unlink()
        with self.assertRaises(OSError):
            identidad.calcular(self.raiz)

    def test_origen_enlace_falla(self) -> None:
        primera = self.raiz / identidad.ARTEFACTOS[0].origen
        real = self.raiz / "real.txt"
        primera.rename(real)
        primera.symlink_to(real)
        with self.assertRaises(OSError):
            identidad.calcular(self.raiz)

    def test_raiz_relativa_o_con_puntos_falla(self) -> None:
        with self.assertRaises(ValueError):
            identidad.calcular("relativa")
        with self.assertRaises(ValueError):
            identidad.calcular(str(self.raiz) + "/../" + self.raiz.name)

    def test_comparar_faltante_sobrante_y_distinto(self) -> None:
        hashes = identidad.calcular(self.raiz)
        esperado = dict(hashes)
        esperado.pop(identidad.ARTEFACTOS[0].destino)
        esperado["/sobrante"] = "0" * 64
        esperado[identidad.ARTEFACTOS[1].destino] = "0" * 64
        self.assertEqual(
            identidad.comparar(esperado, hashes),
            tuple(sorted([
                identidad.ARTEFACTOS[0].destino,
                identidad.ARTEFACTOS[1].destino,
                "/sobrante",
            ])),
        )
        self.assertEqual(identidad.comparar(hashes, hashes), ())

    def test_fichero_demasiado_grande_falla(self) -> None:
        primera = self.raiz / identidad.ARTEFACTOS[0].origen
        primera.write_bytes(b"x" * (1024 * 1024 + 1))
        with self.assertRaises(ValueError):
            identidad.calcular(self.raiz)


if __name__ == "__main__":
    unittest.main()
