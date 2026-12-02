"""Cableado real de servicios OPS4 con directorios temporales y systemctl falso."""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path

from deploy.ops import admision_ops4 as admision
from deploy.ops import migracion_ops4 as migracion
from deploy.ops import servicios_ops4 as servicios


def systemctl_falso(argumentos, **_kw):
    if argumentos[0] in {"stop", "daemon-reload"}:
        return 0, ""
    if argumentos[0] == "is-active":
        return 3, ""
    if argumentos[0] == "is-enabled":
        return 0, "static\n"
    if argumentos[0] == "list-jobs":
        return 0, "No jobs running.\n"
    if argumentos[0] == "list-units":
        return 0, ""
    return -1, ""


class ServiciosTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.ops4 = self.base / "ops4"
        self.ops4.mkdir(mode=0o700)
        self.unidad = self.base / "zascarr-actualizar.service"
        self.unidad.write_bytes(b"[Service]\nExecStart=/entrada\n")
        self.uid = os.geteuid()
        self.gid = os.getegid()
        self.svc = servicios.crear(
            repo=str(self.repo),
            ops4_dir=str(self.ops4),
            ruta_unidad=str(self.unidad),
            uid=self.uid,
            gid=self.gid,
            ejecutar=systemctl_falso,
            ahora=lambda: 1000,
        )

    def test_directorio_ops4_no_acreditado(self) -> None:
        os.chmod(self.ops4, 0o755)
        with self.assertRaises(OSError):
            self.svc.abrir_dir(str(self.ops4))

    def test_cerrojo_operaciones(self) -> None:
        ruta = str(self.base / "ops.lock")
        fd = self.svc.tomar_ops(ruta)
        self.assertIsInstance(fd, int)
        self.assertIsNone(self.svc.tomar_ops(ruta))
        self.svc.liberar_ops(fd)
        fd2 = self.svc.tomar_ops(ruta)
        self.assertIsNotNone(fd2)
        self.svc.liberar_ops(fd2)

    def test_cierre_retencion_y_registro(self) -> None:
        ruta = str(self.ops4 / "admision.lock")
        fd = self.svc.tomar_admision(ruta, uid_esperado=self.uid, gid_esperado=self.gid)
        dir_fd = self.svc.abrir_dir(str(self.ops4))
        try:
            self.assertEqual(self.svc.escribir_cierre(dir_fd, "a" * 32, 1000).value, "ok")
            self.assertEqual(
                admision.leer_cierre_durable(dir_fd, self.uid, self.gid)["id"],
                "a" * 32,
            )
            self.assertEqual(
                self.svc.escribir_registro(
                    str(self.ops4),
                    {
                        "version": 1, "id": "a" * 32, "fase": "preparada",
                        "epoch": 1000, "sha_origen": "b" * 40,
                        "identidad": "c" * 64, "motivo": "ok",
                    },
                    uid=self.uid, gid=self.gid,
                ).value,
                "ok",
            )
            self.assertEqual(
                migracion.leer(self.ops4, self.uid, self.gid)["fase"], "preparada"
            )
            self.assertEqual(self.svc.retirar_cierre(dir_fd, "a" * 32).value, "ok")
            self.assertIsNone(admision.leer_cierre_durable(dir_fd, self.uid, self.gid))
        finally:
            os.close(dir_fd)
            self.svc.liberar_admision(fd)

    def test_revalidar_cerrojos_detecta_reemplazo(self) -> None:
        ruta_ops = str(self.base / "ops.lock")
        ruta_adm = str(self.ops4 / "admision.lock")
        fd_ops = self.svc.tomar_ops(ruta_ops)
        fd_adm = self.svc.tomar_admision(
            ruta_adm, uid_esperado=self.uid, gid_esperado=self.gid
        )
        try:
            self.svc.revalidar_cerrojos()
            os.unlink(ruta_ops)
            os.close(os.open(ruta_ops, os.O_RDWR | os.O_CREAT, 0o600))
            with self.assertRaises(OSError):
                self.svc.revalidar_cerrojos()
        finally:
            self.svc.liberar_ops(fd_ops)
            self.svc.liberar_admision(fd_adm)

    def test_neutralizar_y_verificar(self) -> None:
        sha = hashlib.sha256(self.unidad.read_bytes()).hexdigest()
        self.assertTrue(self.svc.neutralizar(hash_esperado=sha).ok)
        self.assertTrue(self.svc.verificar_estado().ok)
        self.assertTrue(self.svc.verificar(hashes={str(self.unidad): sha}).ok)

    def test_sustituir_y_leer_origen(self) -> None:
        origen = self.repo / "pieza.txt"
        origen.write_bytes(b"contenido")
        self.assertEqual(self.svc.leer_origen(str(self.repo), "pieza.txt"), b"contenido")
        destino = self.base / "destino"
        destino.mkdir()
        self.assertEqual(
            self.svc.sustituir(
                str(destino), "pieza.txt", b"nuevo",
                modo=0o600, uid=self.uid, gid=self.gid,
            ).value,
            "ok",
        )
        self.assertEqual((destino / "pieza.txt").read_bytes(), b"nuevo")

    def test_leer_origen_enlace_falla(self) -> None:
        real = self.repo / "real.txt"
        real.write_bytes(b"x")
        (self.repo / "enlace.txt").symlink_to(real)
        with self.assertRaises(OSError):
            self.svc.leer_origen(str(self.repo), "enlace.txt")

    def test_daemon_reload(self) -> None:
        self.assertEqual(self.svc.daemon_reload(), (0, ""))


if __name__ == "__main__":
    unittest.main()
