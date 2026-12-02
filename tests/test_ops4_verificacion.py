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
        ("is-enabled", UNIDAD): (0, "static\n"),
        ("is-active", "--quiet", SOCKET): (3, ""),
        ("list-jobs", "--no-legend", "--no-pager"): (0, "No jobs running.\n"),
        ("list-units", "--all", "--no-legend", "--no-pager",
         "zascarr-actualizar*"): (0, ""),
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

    def test_estado_inesperado(self) -> None:
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base({("is-enabled", UNIDAD): (0, "enabled\n")}))
            ),
            verificacion.Informe(False, "estado_unidad"),
        )

    def test_socket_activo(self) -> None:
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base({("is-active", "--quiet", SOCKET): (0, "")}))
            ),
            verificacion.Informe(False, "socket_activo"),
        )

    def test_estado_permite_socket_activo(self) -> None:
        salida = "zascarr-actualizar.socket loaded active listening aux\n"
        falso = Falso(base({
            ("is-active", "--quiet", SOCKET): (0, ""),
            ("list-units", "--all", "--no-legend", "--no-pager",
             "zascarr-actualizar*"): (0, salida),
        }))
        self.assertTrue(verificacion.verificar_estado(ejecutar=falso).ok)

    def test_unidad_instanciada_activa(self) -> None:
        salida = "zascarr-actualizar@abc.service loaded active running aux\n"
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base({
                    ("list-units", "--all", "--no-legend", "--no-pager",
                     "zascarr-actualizar*"): (0, salida),
                }))
            ),
            verificacion.Informe(False, "unidad_ops4_activa"),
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
        contenido = b"x" * (1024 * 1024 + 1)
        ruta.write_bytes(contenido)
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(base()),
                hashes={str(ruta): hashlib.sha256(contenido).hexdigest()},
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

    def test_sin_hashes_falla(self) -> None:
        antes = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(
            verificacion.verificar(ejecutar=Falso(base())),
            verificacion.Informe(False, "sin_hashes"),
        )
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), antes)

    def test_trabajo_ajeno_se_acepta_y_salida_basura_no(self) -> None:
        ruta = self.dir / "unidad.service"
        ruta.write_bytes(b"x")
        hashes = {str(ruta): hashlib.sha256(b"x").hexdigest()}
        ok = "12 otro.timer start running\n"
        self.assertTrue(
            verificacion.verificar(
                ejecutar=Falso(base({("list-jobs", "--no-legend", "--no-pager"): (0, ok)})),
                hashes=hashes,
            ).ok
        )
        self.assertEqual(
            verificacion.verificar(
                ejecutar=Falso(
                    base({("list-jobs", "--no-legend", "--no-pager"): (0, "basura\n")})
                ),
                hashes=hashes,
            ),
            verificacion.Informe(False, "trabajos"),
        )


if __name__ == "__main__":
    unittest.main()
