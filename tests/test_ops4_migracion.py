"""D5: registro durable de la migración (pruebas con directorios temporales)."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from deploy.ops import migracion_ops4 as migracion
from deploy.ops.sustitucion_ops4 import Resultado


def registro(**over):
    base = {
        "version": 1,
        "id": "a" * 32,
        "fase": "preparada",
        "epoch": 1000,
        "sha_origen": "b" * 40,
        "identidad": "c" * 64,
        "motivo": "ok",
    }
    base.update(over)
    return base


class MigracionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.uid = os.geteuid()
        self.gid = os.getegid()

    def escribir(self, datos=None, **kw):
        kw.setdefault("uid", self.uid)
        kw.setdefault("gid", self.gid)
        return migracion.escribir(self.dir, datos or registro(), **kw)

    def test_ida_y_vuelta(self) -> None:
        self.assertEqual(self.escribir(), Resultado.OK)
        ruta = self.dir / migracion.NOMBRE
        self.assertEqual(stat.S_IMODE(ruta.stat().st_mode), 0o600)
        self.assertEqual(
            migracion.leer(self.dir, self.uid, self.gid), registro()
        )

    def test_ausente_devuelve_none(self) -> None:
        self.assertIsNone(migracion.leer(self.dir, self.uid, self.gid))

    def test_esquema_invalido_no_escribe(self) -> None:
        casos = [
            registro(fase="desconocida"),
            registro(fase=[]),
            registro(fase={}),
            registro(version=2),
            registro(id="A" * 32),
            registro(sha_origen="b" * 39),
            registro(identidad="c" * 63),
            registro(epoch=-1),
            registro(motivo=""),
            registro(extra=1),
        ]
        for datos in casos:
            with self.subTest(datos=datos):
                with self.assertRaises(ValueError):
                    self.escribir(datos)
                self.assertFalse((self.dir / migracion.NOMBRE).exists())

    def test_leer_rechaza_fase_no_textual(self) -> None:
        ruta = self.dir / migracion.NOMBRE
        for fase in ([], {}, 1, None):
            with self.subTest(fase=fase):
                contenido = json.dumps(registro(fase=fase)).encode()
                ruta.write_bytes(contenido)
                ruta.chmod(0o600)
                with self.assertRaisesRegex(ValueError, "fase del registro inválida"):
                    migracion.leer(self.dir, self.uid, self.gid)
                self.assertEqual(ruta.read_bytes(), contenido)

    def test_lector_distingue_v1_y_v2_con_el_mismo_digest(self) -> None:
        ruta = self.dir / migracion.NOMBRE
        historico = registro(fase="migrada")
        generacion = migracion.construir_v2(
            identificador=historico["id"], fase="migrada", epoch=1,
            sha_origen=historico["sha_origen"], identidad=historico["identidad"],
            sha256_manifiesto="d" * 64,
        )
        ruta.write_text(json.dumps(historico), encoding="utf-8")
        ruta.chmod(0o600)
        leido = migracion.leer(self.dir, self.uid, self.gid)
        self.assertEqual(leido, historico)
        self.assertNotIn("esquema_identidad", leido)
        self.assertEqual(self.escribir(generacion), Resultado.OK)
        leido = migracion.leer(self.dir, self.uid, self.gid)
        self.assertEqual(leido, generacion)
        self.assertEqual(leido["version"], 2)

    def test_v2_invalido_no_escribe(self) -> None:
        base = migracion.construir_v2(
            identificador="a" * 32, fase="preparada", epoch=1,
            sha_origen="b" * 40, identidad="c" * 64,
            sha256_manifiesto="d" * 64,
        )
        casos = [
            dict(base, version=3),
            dict(base, esquema_identidad="otro"),
            dict(base, extra=1),
            dict(base, motivo=[]),
            dict(base, fase="desconocida"),
            dict(base, sha256_manifiesto="d" * 63),
        ]
        for datos in casos:
            with self.subTest(datos=datos):
                with self.assertRaises(ValueError):
                    self.escribir(datos)
                self.assertFalse((self.dir / migracion.NOMBRE).exists())

    def test_duplicados_y_corrupto_fallan(self) -> None:
        ruta = self.dir / migracion.NOMBRE
        ruta.write_text(
            '{"version":1,"version":1,"id":"' + "a" * 32 + '","fase":"preparada",'
            '"epoch":1,"sha_origen":"' + "b" * 40 + '","identidad":"' + "c" * 64
            + '","motivo":"ok"}'
        )
        os.chmod(ruta, 0o600)
        with self.assertRaises(ValueError):
            migracion.leer(self.dir, self.uid, self.gid)
        ruta.write_bytes(b"{")
        with self.assertRaises(ValueError):
            migracion.leer(self.dir, self.uid, self.gid)

    def test_lee_registro_archivado_por_nombre(self) -> None:
        self.escribir()
        os.rename(
            self.dir / migracion.NOMBRE,
            self.dir / ("migracion-" + "a" * 32 + ".json"),
        )
        leido = migracion.leer_nombre(
            self.dir, "migracion-" + "a" * 32 + ".json", self.uid, self.gid,
        )
        self.assertEqual(leido["id"], "a" * 32)
        for nombre in ("", ".", "..", "a/b", "../x"):
            with self.subTest(nombre=nombre), self.assertRaises(ValueError):
                migracion.leer_nombre(self.dir, nombre, self.uid, self.gid)

    def test_metadatos_incorrectos_fallan(self) -> None:
        self.escribir()
        with self.assertRaises(ValueError):
            migracion.leer(self.dir, self.uid + 1, self.gid)
        with self.assertRaises(ValueError):
            migracion.leer(self.dir, self.uid, self.gid, 0o644)
        os.chmod(self.dir / migracion.NOMBRE, 0o644)
        with self.assertRaises(ValueError):
            migracion.leer(self.dir, self.uid, self.gid)

    def test_fallo_de_fsync_no_deja_registro(self) -> None:
        def fsync_falla(_fd: int) -> None:
            raise OSError("fallo inyectado")

        self.assertEqual(
            self.escribir(fsync=fsync_falla), Resultado.INVALIDO
        )
        self.assertFalse((self.dir / migracion.NOMBRE).exists())

    def test_registro_grande_falla(self) -> None:
        ruta = self.dir / migracion.NOMBRE
        ruta.write_bytes(b"{" + b" " * migracion.MAX_REGISTRO + b"}")
        os.chmod(ruta, 0o600)
        with self.assertRaises(ValueError):
            migracion.leer(self.dir, self.uid, self.gid)

    def test_cada_fase_es_valida(self) -> None:
        for fase in sorted(migracion.ESTADOS):
            with self.subTest(fase=fase):
                self.assertEqual(self.escribir(registro(fase=fase)), Resultado.OK)
                self.assertEqual(
                    migracion.leer(self.dir, self.uid, self.gid)["fase"], fase
                )


if __name__ == "__main__":
    unittest.main()
