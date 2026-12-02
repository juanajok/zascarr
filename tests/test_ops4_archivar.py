"""Archivo seguro del registro de migración (D5)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from deploy.ops import admision_ops4 as admision
from deploy.ops import archivar_ops4 as archivar
from deploy.ops import migracion_ops4 as migracion
from deploy.ops import verificacion_ops4 as verificacion

ID = "a" * 32


class ArchivarTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ops4 = Path(self.temp.name) / "ops4"
        self.ops4.mkdir(mode=0o700)
        self.uid = os.geteuid()
        self.gid = os.getegid()

    def registro(self, **cambios):
        datos = {
            "version": 1, "id": ID, "fase": "sustituyendo", "epoch": 1000,
            "sha_origen": "b" * 40, "identidad": "c" * 64, "motivo": "ok",
        }
        datos.update(cambios)
        return datos

    def escribir(self, **cambios) -> None:
        self.assertEqual(
            migracion.escribir(
                self.ops4, self.registro(**cambios), uid=self.uid, gid=self.gid
            ).value,
            "ok",
        )

    def archivar(self, id_=ID, estado=True, **kw):
        return archivar.archivar(
            ops4_dir=str(self.ops4), id_esperado=id_, uid=self.uid, gid=self.gid,
            verificar_estado=lambda: verificacion.Informe(
                estado, "ok" if estado else "unidad_activa"
            ),
            **kw,
        )

    def test_archiva_sin_borrar(self) -> None:
        self.escribir()
        self.assertEqual(self.archivar(), archivar.Informe(True, "ok"))
        self.assertFalse((self.ops4 / migracion.NOMBRE).exists())
        self.assertTrue((self.ops4 / f"migracion-{ID}.json").exists())

    def test_archiva_registro_v2(self) -> None:
        generacion = migracion.construir_v2(
            identificador=ID, fase="sustituyendo", epoch=1000,
            sha_origen="b" * 40, identidad="c" * 64,
            sha256_manifiesto="d" * 64,
        )
        self.assertEqual(
            migracion.escribir(self.ops4, generacion, uid=self.uid, gid=self.gid).value,
            "ok",
        )
        self.assertEqual(self.archivar(), archivar.Informe(True, "ok"))
        self.assertFalse((self.ops4 / migracion.NOMBRE).exists())
        self.assertTrue((self.ops4 / f"migracion-{ID}.json").exists())

    def test_id_distinto_no_archiva(self) -> None:
        self.escribir()
        self.assertEqual(self.archivar(id_="b" * 32), archivar.Informe(False, "id"))
        self.assertTrue((self.ops4 / migracion.NOMBRE).exists())

    def test_marcador_presente_no_archiva(self) -> None:
        self.escribir()
        fd_dir = os.open(self.ops4, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.assertEqual(
                admision.escribir_cierre_durable(
                    fd_dir, ID, 1000, uid=self.uid, gid=self.gid
                ).value,
                "ok",
            )
        finally:
            os.close(fd_dir)
        self.assertEqual(
            self.archivar(), archivar.Informe(False, "marcador")
        )
        self.assertTrue((self.ops4 / migracion.NOMBRE).exists())

    def test_migrada_v1_se_archiva_y_v2_no(self) -> None:
        self.escribir(fase="migrada")
        self.assertEqual(self.archivar(), archivar.Informe(True, "ok"))
        generacion = migracion.construir_v2(
            identificador=ID, fase="migrada", epoch=1000,
            sha_origen="b" * 40, identidad="c" * 64,
            sha256_manifiesto="d" * 64,
        )
        self.assertEqual(
            migracion.escribir(self.ops4, generacion, uid=self.uid, gid=self.gid).value,
            "ok",
        )
        self.assertEqual(self.archivar(), archivar.Informe(False, "fase"))
        (self.ops4 / migracion.NOMBRE).unlink()
        self.assertEqual(self.archivar(), archivar.Informe(False, "ausente"))

    def test_unidades_activas_no_archiva(self) -> None:
        self.escribir()
        self.assertEqual(
            self.archivar(estado=False), archivar.Informe(False, "estado")
        )
        self.assertTrue((self.ops4 / migracion.NOMBRE).exists())

    def test_archivo_previo_no_se_sobrescribe(self) -> None:
        self.escribir()
        (self.ops4 / f"migracion-{ID}.json").write_text("previo")
        os.chmod(self.ops4 / f"migracion-{ID}.json", 0o600)
        self.assertEqual(
            self.archivar(), archivar.Informe(False, "existe")
        )
        self.assertTrue((self.ops4 / migracion.NOMBRE).exists())

    def test_directorio_no_acreditado(self) -> None:
        os.chmod(self.ops4, 0o755)
        self.assertEqual(
            self.archivar(), archivar.Informe(False, "directorio")
        )


if __name__ == "__main__":
    unittest.main()
