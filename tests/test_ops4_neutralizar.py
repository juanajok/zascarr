"""M4: neutralización por shim y socket (ejecutor falso)."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from deploy.ops import neutralizar_ops4 as neutralizar

UNIDAD = neutralizar.UNIDAD_FIJA
SOCKET = neutralizar.UNIDAD_SOCKET


def base(extra=None):
    respuestas = {
        ("stop", SOCKET): (0, ""),
        ("stop", UNIDAD): (0, ""),
        ("is-active", "--quiet", UNIDAD): (3, ""),
        ("is-active", "--quiet", SOCKET): (3, ""),
    }
    respuestas.update(extra or {})
    return respuestas


class Falso:
    def __init__(self, respuestas):
        self.respuestas = respuestas
        self.llamadas: list[list[str]] = []

    def __call__(self, argumentos):
        self.llamadas.append(list(argumentos))
        return self.respuestas.get(tuple(argumentos), (-1, ""))


class NeutralizarTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.unidad = Path(self.temp.name) / "zascarr-actualizar.service"
        self.unidad.write_bytes(b"[Service]\nExecStart=/entrada\n")
        self.hash = hashlib.sha256(self.unidad.read_bytes()).hexdigest()

    def neutralizar(self, falso, **kw):
        kw.setdefault("ruta_unidad", str(self.unidad))
        kw.setdefault("hash_esperado", self.hash)
        return neutralizar.neutralizar(ejecutar=falso, **kw)

    def test_secuencia_correcta(self) -> None:
        falso = Falso(base())
        self.assertEqual(self.neutralizar(falso), neutralizar.Informe(True, "ok"))
        self.assertEqual(
            falso.llamadas,
            [
                ["stop", SOCKET],
                ["stop", UNIDAD],
                ["is-active", "--quiet", UNIDAD],
                ["is-active", "--quiet", SOCKET],
            ],
        )

    def test_hash_distinto_detiene(self) -> None:
        falso = Falso(base())
        self.assertEqual(
            self.neutralizar(falso, hash_esperado="0" * 64),
            neutralizar.Informe(False, "identidad"),
        )
        self.assertEqual(len(falso.llamadas), 2)

    def test_unidad_ausente_detiene(self) -> None:
        falso = Falso(base())
        self.assertEqual(
            self.neutralizar(falso, ruta_unidad=str(self.unidad) + ".no"),
            neutralizar.Informe(False, "identidad"),
        )

    def test_unidad_activa_bloquea(self) -> None:
        falso = Falso(base({("is-active", "--quiet", UNIDAD): (0, "")}))
        self.assertEqual(
            self.neutralizar(falso), neutralizar.Informe(False, "unidad_activa")
        )

    def test_estado_desconocido_bloquea(self) -> None:
        falso = Falso(base({("is-active", "--quiet", UNIDAD): (1, "")}))
        self.assertEqual(
            self.neutralizar(falso), neutralizar.Informe(False, "estado_unidad")
        )

    def test_socket_activo_bloquea(self) -> None:
        falso = Falso(base({("is-active", "--quiet", SOCKET): (0, "")}))
        self.assertEqual(
            self.neutralizar(falso), neutralizar.Informe(False, "socket_activo")
        )

    def test_estado_socket_desconocido_bloquea(self) -> None:
        falso = Falso(base({("is-active", "--quiet", SOCKET): (1, "")}))
        self.assertEqual(
            self.neutralizar(falso), neutralizar.Informe(False, "estado_socket")
        )

    def test_stop_no_cargada_se_acepta(self) -> None:
        falso = Falso(
            base({("stop", SOCKET): (5, ""), ("stop", UNIDAD): (5, "")})
        )
        self.assertTrue(self.neutralizar(falso).ok)

    def test_ejecutor_roto_o_salida_malformada(self) -> None:
        class Rompe:
            def __call__(self, _argumentos):
                raise OSError("sin systemd")

        self.assertEqual(
            self.neutralizar(Rompe()), neutralizar.Informe(False, "socket_stop")
        )
        self.assertEqual(
            self.neutralizar(lambda _a: "no-tupla"),
            neutralizar.Informe(False, "socket_stop"),
        )

    def test_sin_shell(self) -> None:
        falso = Falso(base())
        self.neutralizar(falso)
        for argumentos in falso.llamadas:
            self.assertIsInstance(argumentos, list)
            self.assertTrue(all(isinstance(a, str) for a in argumentos))
            self.assertNotIn("systemctl", argumentos)
            self.assertFalse(any(";" in a or "|" in a for a in argumentos))


if __name__ == "__main__":
    unittest.main()
