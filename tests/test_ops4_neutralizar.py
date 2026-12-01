"""M4: neutralización de la unidad fija y el socket (ejecutor falso)."""

from __future__ import annotations

import unittest

from deploy.ops import neutralizar_ops4 as neutralizar

UNIDAD = neutralizar.UNIDAD_FIJA
SOCKET = neutralizar.UNIDAD_SOCKET


def base(extra=None):
    respuestas = {
        ("stop", SOCKET): (0, ""),
        ("stop", UNIDAD): (0, ""),
        ("mask", UNIDAD): (0, ""),
        ("daemon-reload",): (0, ""),
        ("is-active", "--quiet", UNIDAD): (3, ""),
        ("is-enabled", UNIDAD): (1, "masked\n"),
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
    def test_secuencia_correcta(self) -> None:
        falso = Falso(base())
        self.assertEqual(neutralizar.neutralizar(ejecutar=falso), neutralizar.Informe(True, "ok"))
        self.assertEqual(
            falso.llamadas,
            [
                ["stop", SOCKET],
                ["stop", UNIDAD],
                ["mask", UNIDAD],
                ["daemon-reload"],
                ["is-active", "--quiet", UNIDAD],
                ["is-enabled", UNIDAD],
                ["is-active", "--quiet", SOCKET],
            ],
        )

    def test_mask_falla_detiene(self) -> None:
        falso = Falso(base({("mask", UNIDAD): (1, "")}))
        self.assertEqual(
            neutralizar.neutralizar(ejecutar=falso), neutralizar.Informe(False, "mask")
        )
        self.assertEqual(len(falso.llamadas), 3)

    def test_reload_falla(self) -> None:
        falso = Falso(base({("daemon-reload",): (1, "")}))
        self.assertEqual(
            neutralizar.neutralizar(ejecutar=falso),
            neutralizar.Informe(False, "reload"),
        )

    def test_unidad_activa_bloquea(self) -> None:
        falso = Falso(base({("is-active", "--quiet", UNIDAD): (0, "")}))
        self.assertEqual(
            neutralizar.neutralizar(ejecutar=falso),
            neutralizar.Informe(False, "unidad_activa"),
        )

    def test_no_enmascarada_bloquea(self) -> None:
        falso = Falso(base({("is-enabled", UNIDAD): (1, "disabled\n")}))
        self.assertEqual(
            neutralizar.neutralizar(ejecutar=falso),
            neutralizar.Informe(False, "no_enmascarada"),
        )

    def test_socket_activo_bloquea(self) -> None:
        falso = Falso(base({("is-active", "--quiet", SOCKET): (0, "")}))
        self.assertEqual(
            neutralizar.neutralizar(ejecutar=falso),
            neutralizar.Informe(False, "socket_activo"),
        )

    def test_stop_no_cargada_se_acepta(self) -> None:
        falso = Falso(
            base({
                ("stop", SOCKET): (5, ""),
                ("stop", UNIDAD): (5, ""),
            })
        )
        self.assertTrue(neutralizar.neutralizar(ejecutar=falso).ok)

    def test_ejecutor_roto_o_salida_malformada(self) -> None:
        class Rompe:
            def __call__(self, _argumentos):
                raise OSError("sin systemd")

        self.assertEqual(
            neutralizar.neutralizar(ejecutar=Rompe()),
            neutralizar.Informe(False, "socket_stop"),
        )
        self.assertEqual(
            neutralizar.neutralizar(ejecutar=lambda _a: "no-tupla"),
            neutralizar.Informe(False, "socket_stop"),
        )

    def test_sin_shell(self) -> None:
        falso = Falso(base())
        neutralizar.neutralizar(ejecutar=falso)
        for argumentos in falso.llamadas:
            self.assertIsInstance(argumentos, list)
            self.assertTrue(all(isinstance(a, str) for a in argumentos))
            self.assertNotIn("systemctl", argumentos)
            self.assertFalse(any(";" in a or "|" in a for a in argumentos))


if __name__ == "__main__":
    unittest.main()
