"""D3b: reapertura manual de la admisión OPS4."""

from __future__ import annotations

import contextlib
import fcntl
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from deploy.ops import admision_ops4 as admision
from deploy.ops import reabrir_admision_ops4 as reabrir


class ReabrirAdmisionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.ops4 = self.dir / "ops4"
        self.ops = self.dir / "ops"
        self.ops4.mkdir()
        self.ops.mkdir()
        self.lock = self.dir / "ops.lock"
        self.uid = os.geteuid()
        self.gid = os.getegid()
        self.id = "a" * 32
        self.env = {
            "ZASCARR_OPS4_DIR": str(self.ops4),
            "ZASCARR_OPS_DIR": str(self.ops),
            "OPS_LOCK_FILE": str(self.lock),
            "ZASCARR_PRUEBAS": "1",
        }

    def escribir(self, id_: str | None = None) -> None:
        dir_fd = os.open(self.ops4, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.assertEqual(
                admision.escribir_cierre_durable(
                    dir_fd, id_ or self.id, 1000, uid=self.uid, gid=self.gid
                ),
                admision.ResultadoCierre.OK,
            )
        finally:
            os.close(dir_fd)

    def ejecutar(self, *args: str) -> tuple[int, dict, str]:
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = reabrir.main(
                list(args), geteuid=lambda: 0, entorno=self.env,
                uid_esperado=self.uid, gid_esperado=self.gid,
            )
        return codigo, json.loads(salida.getvalue()), salida.getvalue()

    def marcador(self) -> Path:
        return self.ops4 / admision.NOMBRE_MARCADOR

    def test_si_bloqueado_no_retira_ni_toma_cerrojo(self) -> None:
        self.escribir()
        antes = self.marcador().read_bytes()
        codigo, datos, _ = self.ejecutar("--id", self.id, "--si")
        self.assertEqual(codigo, 70)
        self.assertEqual(datos["resultado"], "rechazado")
        self.assertEqual(datos["motivo"], "reapertura_no_disponible")
        self.assertEqual(self.marcador().read_bytes(), antes)
        self.assertFalse(self.lock.exists())
        codigo, datos, _ = self.ejecutar("--id", self.id, "--seco")
        self.assertEqual(codigo, 0)
        self.assertEqual(datos["resultado"], "seco")
        self.assertTrue(self.marcador().exists())

    def test_id_ajeno_no_retira(self) -> None:
        self.escribir()
        codigo, datos, _ = self.ejecutar("--id", "b" * 32, "--seco")
        self.assertEqual(codigo, 65)
        self.assertEqual(datos["resultado"], "rechazado")
        self.assertTrue(self.marcador().exists())
        self.assertEqual(datos["motivo"], "ajeno")

    def test_sin_marcador_rechaza(self) -> None:
        codigo, datos, _ = self.ejecutar("--id", self.id, "--seco")
        self.assertEqual(codigo, 65)
        self.assertEqual(datos["motivo"], "ausente")
        self.assertFalse(self.marcador().exists())

    def test_cerrojo_ocupado(self) -> None:
        fd = os.open(self.lock, os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        codigo, datos, _ = self.ejecutar("--id", self.id, "--seco")
        self.assertEqual(codigo, 75)
        self.assertEqual(datos["motivo"], "cerrojo")

    def test_sin_root_rechaza(self) -> None:
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = reabrir.main(
                ["--id", self.id, "--seco"], geteuid=lambda: 1000,
                entorno=self.env, uid_esperado=self.uid, gid_esperado=self.gid,
            )
        self.assertEqual(codigo, 77)

    def test_uso_invalido(self) -> None:
        for args in (
            ["--id", self.id],
            ["--id", self.id, "--seco", "--si"],
            ["--id", self.id, "--id", self.id, "--seco"],
            ["--id", "nohex", "--seco"],
        ):
            with self.subTest(args=args):
                codigo, datos, _ = self.ejecutar(*args)
                self.assertEqual(codigo, 64)
                self.assertEqual(datos["motivo"], "uso")

    def test_marcador_corrupto_no_se_retira(self) -> None:
        self.marcador().write_bytes(b"{")
        os.chmod(self.marcador(), 0o600)
        codigo, datos, _ = self.ejecutar("--id", self.id, "--seco")
        self.assertEqual(codigo, 65)
        self.assertEqual(datos["motivo"], "marcador")
        self.assertTrue(self.marcador().exists())

    def test_id_con_igual_y_rutas_por_defecto(self) -> None:
        self.escribir()
        codigo, datos, _ = self.ejecutar(f"--id={self.id}", "--seco")
        self.assertEqual(codigo, 0)
        self.assertEqual(datos["resultado"], "seco")
        self.assertEqual(
            reabrir._rutas({}), ("/var/lib/zascarr/ops4", "/run/zascarr-ops.lock")
        )
        self.assertIsNone(reabrir._rutas({"ZASCARR_OPS4_DIR": "relativo"}))

    def test_salida_sin_rutas_ni_secretos(self) -> None:
        self.escribir()
        _, datos, crudo = self.ejecutar("--id", self.id, "--seco")
        self.assertEqual(set(datos), {"version", "codigo", "resultado", "motivo", "id"})
        self.assertNotIn(str(self.dir), crudo)


if __name__ == "__main__":
    unittest.main()
