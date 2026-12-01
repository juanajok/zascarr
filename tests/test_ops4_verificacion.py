"""M6: verificación final con ejecutor falso y archivos temporales."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from deploy.ops import verificacion_ops4 as verificacion

UNIDAD = verificacion.UNIDAD_FIJA
SOCKET = verificacion.UNIDAD_SOCKET


def base(extra=None):
    respuestas = {
        ("is-active", "--quiet", UNIDAD): (3, ""),
        ("is-enabled", UNIDAD): (1, "masked\n"),
        ("is-active", "--quiet", SOCKET): (3, ""),
        ("list-jobs", "--no-legend", "--no-pager"): (0, "No jobs running.\n"),
    }
    respuestas.update(extra or {})
    return respuestas


class Falso:
    def __init__(self, respuestas):
        self.respuestas = respuestas

    def __call__(self, argumentos):
        return self.respuestas.get(tuple(argumentos), (-1, ""))


class VerificacionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def test_todo_correcto(self) -> None:
        ruta = self.dir / "unidad.service"
        ruta.write_bytes(b"contenido\n")
        hashes = {str(ruta): hashlib.sha256(b"contenido\n").hexdigest()}
        self.assertEqual(
            verificacion.verificar(ejecutar=Falso(base()), hashes=hashes),
            verificacion.Informe(True, "ok"),
        )

    def test_unidad_activa(self) -> None:
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base({("is-active", "--quiet", UNIDAD): (0, "")}))
            ),
            verificacion.Informe(False, "unidad_activa"),
        )

    def test_no_enmascarada(self) -> None:
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base({("is-enabled", UNIDAD): (1, "disabled\n")}))
            ),
            verificacion.Informe(False, "no_enmascarada"),
        )

    def test_socket_activo(self) -> None:
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base({("is-active", "--quiet", SOCKET): (0, "")}))
            ),
            verificacion.Informe(False, "socket_activo"),
        )

    def test_trabajo_ops4(self) -> None:
        salida = "123 zascarr-actualizar-trabajo@abc start running\n"
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(
                    base({("list-jobs", "--no-legend", "--no-pager"): (0, salida)})
                )
            ),
            verificacion.Informe(False, "trabajo_ops4"),
        )

    def test_hash_distinto_ausente_enlace_o_ruta_relativa(self) -> None:
        ruta = self.dir / "unidad.service"
        ruta.write_bytes(b"contenido\n")
        casos = [
            {str(ruta): "0" * 64},
            {str(self.dir / "no-existe"): "0" * 64},
            {"relativo.service": "0" * 64},
        ]
        enlace = self.dir / "enlace.service"
        enlace.symlink_to(ruta)
        casos.append({str(enlace): hashlib.sha256(b"contenido\n").hexdigest()})
        for hashes in casos:
            with self.subTest(hashes=hashes):
                self.assertEqual(
                    verificacion.verificar(ejecutar=Falso(base()), hashes=hashes),
                    verificacion.Informe(False, "hash"),
                )

    def test_fichero_demasiado_grande(self) -> None:
        ruta = self.dir / "grande.service"
        ruta.write_bytes(b"x" * (verificacion.MAX_FICHERO + 1))
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base()),
                hashes={str(ruta): hashlib.sha256(b"x").hexdigest()},
            ),
            verificacion.Informe(False, "hash"),
        )

    def test_systemctl_falla(self) -> None:
        self.assertEqual(
            verificacion.verificar(ejecutar=Falso({})),
            verificacion.Informe(False, "estado_unidad"),
        )
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base({("list-jobs", "--no-legend", "--no-pager"): (1, "")}))
            ),
            verificacion.Informe(False, "trabajos"),
        )

    def test_sin_hashes_no_escribe(self) -> None:
        antes = sorted(p.name for p in self.dir.iterdir())
        self.assertTrue(verificacion.verificar(ejecutar=Falso(base())).ok)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), antes)


if __name__ == "__main__":
    unittest.main()
