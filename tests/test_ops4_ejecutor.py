"""M0 read-only del ejecutor: preparación sin efectos."""

from __future__ import annotations

import unittest

from deploy.ops import ejecutor_ops4 as ejecutor
from deploy.ops import plan_ops4 as plan
from deploy.ops import verificacion_ops4 as verificacion


class PrepararTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = plan.Plan("a" * 64, "b" * 64, (), "d" * 64)
        self.llamadas: list[str] = []

    def preparar(self, **kw):
        opciones = dict(
            repo="/repo",
            ops4_dir="/ops4",
            leer_estado_b1=lambda: None,
            planificar=lambda _repo, **_kw: self.plan,
            leer_registro=lambda _dir, _uid, _gid: None,
            verificar_estado=lambda: verificacion.Informe(True, "ok"),
            uid=1000,
            gid=1000,
        )
        opciones.update(kw)
        return ejecutor.preparar(**opciones)

    def test_todo_correcto(self) -> None:
        resultado = self.preparar()
        self.assertTrue(resultado.ok)
        self.assertEqual(resultado.motivo, "ok")
        self.assertIs(resultado.plan, self.plan)

    def test_registro_migrada_es_noop(self) -> None:
        resultado = self.preparar(
            leer_registro=lambda *_a: {"fase": "migrada"}
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(resultado.motivo, "migrada")

    def test_registro_intermedio_rechaza(self) -> None:
        for fase in ("preparada", "incierta", "fallida", "sustituyendo"):
            with self.subTest(fase=fase):
                resultado = self.preparar(
                    leer_registro=lambda *_a, f=fase: {"fase": f}
                )
                self.assertFalse(resultado.ok)
                self.assertEqual(resultado.motivo, "reentrada")

    def test_b1_activo_rechaza(self) -> None:
        for estado in ("aceptada", "en_curso"):
            with self.subTest(estado=estado):
                resultado = self.preparar(
                    leer_estado_b1=lambda e=estado: {"estado": e}
                )
                self.assertFalse(resultado.ok)
                self.assertEqual(resultado.motivo, "b1")

    def test_b1_terminal_o_ausente_permite(self) -> None:
        for estado in (None, {"estado": "hecha"}, {"estado": "fallida"}):
            with self.subTest(estado=estado):
                self.assertTrue(self.preparar(leer_estado_b1=lambda e=estado: e).ok)

    def test_plan_roto(self) -> None:
        def rompe(_repo, **_kw):
            raise OSError("sin fuente")

        resultado = self.preparar(planificar=rompe)
        self.assertEqual(resultado.motivo, "plan")

    def test_registro_roto(self) -> None:
        def rompe(*_a):
            raise ValueError("corrupto")

        resultado = self.preparar(leer_registro=rompe)
        self.assertEqual(resultado.motivo, "registro")

    def test_estado_no_ok(self) -> None:
        resultado = self.preparar(
            verificar_estado=lambda: verificacion.Informe(False, "unidad_activa")
        )
        self.assertFalse(resultado.ok)
        self.assertEqual(resultado.motivo, "unidad_activa")

    def test_no_escribe(self) -> None:
        self.preparar()
        self.assertEqual(self.llamadas, [])


if __name__ == "__main__":
    unittest.main()
