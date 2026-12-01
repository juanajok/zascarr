"""M5: sustitución atómica de un archivo (pruebas con directorios temporales)."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path

from deploy.ops import sustitucion_ops4 as sustitucion


class SustitucionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.destino = self.dir / "label.txt"
        self.uid = os.geteuid()
        self.gid = os.getegid()

    def sustituir(self, contenido=b"nuevo\n", **kw):
        kw.setdefault("uid", self.uid)
        kw.setdefault("gid", self.gid)
        kw.setdefault("modo", 0o600)
        return sustitucion.sustituir_fichero(self.dir, "label.txt", contenido, **kw)

    def temporales(self) -> list[str]:
        return [p.name for p in self.dir.iterdir() if p.name.startswith(".label.txt.")]

    def test_sustitucion_correcta_y_verificada(self) -> None:
        self.assertEqual(self.sustituir(), sustitucion.Resultado.OK)
        self.assertEqual(self.destino.read_bytes(), b"nuevo\n")
        self.assertEqual(stat.S_IMODE(self.destino.stat().st_mode), 0o600)
        self.assertEqual(self.temporales(), [])

    def test_fsync_del_fichero_falla_deja_el_anterior(self) -> None:
        self.destino.write_bytes(b"viejo\n")
        before = self.destino.stat().st_mtime_ns

        def fsync_falla(_fd: int) -> None:
            raise OSError("fallo inyectado")

        self.assertEqual(
            self.sustituir(fsync=fsync_falla), sustitucion.Resultado.INVALIDO
        )
        self.assertEqual(self.destino.read_bytes(), b"viejo\n")
        self.assertEqual(self.destino.stat().st_mtime_ns, before)
        self.assertEqual(self.temporales(), [])

    def test_replace_falla_deja_el_anterior(self) -> None:
        self.destino.write_bytes(b"viejo\n")

        def replace_falla(*_args, **_kwargs):
            raise OSError("fallo inyectado")

        self.assertEqual(
            self.sustituir(replace=replace_falla), sustitucion.Resultado.INVALIDO
        )
        self.assertEqual(self.destino.read_bytes(), b"viejo\n")
        self.assertEqual(self.temporales(), [])

    def test_fsync_del_directorio_falla_es_incierto(self) -> None:
        llamadas = {"n": 0}

        def fsync_falla_dir(_fd: int) -> None:
            llamadas["n"] += 1
            if llamadas["n"] == 2:
                raise OSError("fallo de directorio")

        self.assertEqual(
            self.sustituir(fsync=fsync_falla_dir), sustitucion.Resultado.INCIERTO
        )
        self.assertEqual(self.destino.read_bytes(), b"nuevo\n")

    def test_verificacion_con_otro_contenido_es_incierto(self) -> None:
        def replace_tramposo(temporal, nombre, **_kwargs):
            (self.dir / nombre).write_bytes(b"malo\n")
            os.unlink(self.dir / temporal)

        self.assertEqual(
            self.sustituir(replace=replace_tramposo), sustitucion.Resultado.INCIERTO
        )

    def test_nombre_o_contenido_invalidos(self) -> None:
        for nombre in ("", ".", "..", "a/b", "a\0b"):
            with self.subTest(nombre=nombre), self.assertRaises(ValueError):
                sustitucion.sustituir_fichero(self.dir, nombre, b"x")
        with self.assertRaises(ValueError):
            sustitucion.sustituir_fichero(self.dir, "label.txt", "texto")

    def test_directorio_con_enlace_no_escribe_fuera(self) -> None:
        real = self.dir / "real"
        real.mkdir()
        enlace = self.dir / "enlace"
        enlace.symlink_to(real, target_is_directory=True)
        with self.assertRaises(OSError):
            sustitucion.sustituir_fichero(enlace, "label.txt", b"x")
        self.assertFalse((real / "label.txt").exists())

    def test_destino_enlace_no_se_sustituye(self) -> None:
        real = self.dir / "real.txt"
        real.write_bytes(b"real\n")
        self.destino.symlink_to(real)
        self.assertEqual(self.sustituir(), sustitucion.Resultado.INVALIDO)
        self.assertTrue(self.destino.is_symlink())
        self.assertEqual(real.read_bytes(), b"real\n")

    def test_modo_esperado(self) -> None:
        self.assertEqual(self.sustituir(modo=0o644), sustitucion.Resultado.OK)
        self.assertEqual(stat.S_IMODE(self.destino.stat().st_mode), 0o644)


if __name__ == "__main__":
    unittest.main()
