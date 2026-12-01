"""D3: cierre durable de la admisión OPS4 (pruebas con unittest, sin pytest)."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from deploy.ops import admision_ops4 as admision


def escribir_crudo(directorio: Path, contenido: bytes, *, modo: int = 0o600) -> None:
    ruta = directorio / admision.NOMBRE_MARCADOR
    ruta.write_bytes(contenido)
    os.chmod(ruta, modo)


class CierreDurableTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.lock = self.dir / "admision.lock"
        self.uid = os.geteuid()
        self.gid = os.getegid()
        self.fd_dir = os.open(self.dir, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd_dir)

    def escribir(self, id_: str = "a" * 32, epoch: int = 1000, **kw):
        return admision.escribir_cierre_durable(
            self.fd_dir,
            id_,
            epoch,
            uid=self.uid,
            gid=self.gid,
            **kw,
        )

    def tomar(self, **kw):
        return admision.tomar_admision(
            self.lock,
            uid_esperado=self.uid,
            gid_esperado=self.gid,
            **kw,
        )

    def test_sin_marcador_admite_como_hoy(self) -> None:
        fd = self.tomar()
        self.assertIsInstance(fd, int)
        admision.liberar_admision(fd)
        self.assertTrue(self.lock.exists())
        self.assertEqual(stat.S_IMODE(self.lock.stat().st_mode), 0o600)

    def test_marcador_valido_con_flock_tomado_impide_admitir(self) -> None:
        self.assertEqual(self.escribir(), admision.ResultadoCierre.OK)
        with self.assertRaises(admision.AdmisionCerradaError):
            self.tomar()
        # El flock se libera al rechazar: un operador puede inspeccionar.
        fd = self.tomar(permitir_cierre=True)
        self.assertIsInstance(fd, int)
        admision.liberar_admision(fd)
        datos = admision.leer_cierre_durable(self.fd_dir, self.uid, self.gid)
        self.assertEqual(datos["id"], "a" * 32)

    def test_marcador_malformado_claves_extra_duplicadas_o_tipos_bloquea(self) -> None:
        casos = [
            b'{',
            b'{"version":1,"id":"' + b"a" * 32 + b'","fase":"cerrada","epoch":1,'
            b'"motivo":"migracion","extra":1}',
            b'{"version":1,"version":1,"id":"' + b"a" * 32 + b'","fase":"cerrada",'
            b'"epoch":1,"motivo":"migracion"}',
            b'{"version":1,"id":"' + b"A" * 32 + b'","fase":"cerrada","epoch":1,'
            b'"motivo":"migracion"}',
            b'{"version":1,"id":"' + b"a" * 32 + b'","fase":"cerrada","epoch":true,'
            b'"motivo":"migracion"}',
        ]
        for contenido in casos:
            with self.subTest(contenido=contenido[:20]):
                escribir_crudo(self.dir, contenido)
                with self.assertRaises(ValueError):
                    admision.leer_cierre_durable(self.fd_dir, self.uid, self.gid)

    def test_marcador_enlace_fifo_modo_o_dueno_incorrecto_bloquea(self) -> None:
        real = self.dir / "otro.json"
        real.write_bytes(b"{}")
        (self.dir / admision.NOMBRE_MARCADOR).symlink_to(real)
        with self.assertRaises(OSError):
            admision.leer_cierre_durable(self.fd_dir, self.uid, self.gid)
        (self.dir / admision.NOMBRE_MARCADOR).unlink()
        os.mkfifo(self.dir / admision.NOMBRE_MARCADOR)
        with self.assertRaises((OSError, ValueError)):
            admision.leer_cierre_durable(self.fd_dir, self.uid, self.gid)
        os.unlink(self.dir / admision.NOMBRE_MARCADOR)
        self.escribir()
        with self.assertRaises(ValueError):
            admision.leer_cierre_durable(self.fd_dir, self.uid, self.gid + 1)
        with self.assertRaises(ValueError):
            admision.leer_cierre_durable(self.fd_dir, self.uid + 1, self.gid)
        with self.assertRaises(ValueError):
            admision.leer_cierre_durable(self.fd_dir, self.uid, self.gid, 0o644)

    def test_marcador_demasiado_grande_bloquea(self) -> None:
        escribir_crudo(self.dir, b"{" + b" " * admision.MAX_MARCADOR + b"}")
        with self.assertRaisesRegex(ValueError, "demasiado grande"):
            admision.leer_cierre_durable(self.fd_dir, self.uid, self.gid)

    def test_tomar_admision_con_marcador_invalido_eleva_sin_ebadf(self) -> None:
        escribir_crudo(self.dir, b"{")
        with self.assertRaises(ValueError) as error:
            self.tomar()
        self.assertNotIn("Bad file descriptor", str(error.exception))

    def test_tomar_admision_exige_nombre_admision_lock(self) -> None:
        with self.assertRaises(ValueError):
            admision.tomar_admision(self.dir / "otro.lock")

    def test_escritura_con_replace_fallido_limpia_el_temporal(self) -> None:
        def replace_falla(*_args, **_kwargs):
            raise OSError("fallo inyectado")

        self.assertEqual(
            self.escribir(replace=replace_falla), admision.ResultadoCierre.INVALIDO
        )
        self.assertFalse((self.dir / admision.NOMBRE_MARCADOR).exists())
        self.assertEqual(
            [p.name for p in self.dir.iterdir() if p.name.startswith(".admision-cerrada.")],
            [],
        )

    def test_escritura_no_sobrescribe_ni_publica_json_parcial(self) -> None:
        self.assertEqual(self.escribir("a" * 32), admision.ResultadoCierre.OK)
        self.assertEqual(self.escribir("b" * 32), admision.ResultadoCierre.INVALIDO)
        datos = admision.leer_cierre_durable(self.fd_dir, self.uid, self.gid)
        self.assertEqual(datos["id"], "a" * 32)

    def test_escritura_devuelve_invalido_antes_del_rename_e_incierto_despues(self) -> None:
        llamadas = {"n": 0}

        def fsync_falla(_fd: int) -> None:
            llamadas["n"] += 1
            if llamadas["n"] == 1:
                raise OSError("fallo inyectado")

        self.assertEqual(
            self.escribir(fsync=fsync_falla), admision.ResultadoCierre.INVALIDO
        )
        self.assertFalse((self.dir / admision.NOMBRE_MARCADOR).exists())

        llamadas["n"] = 0

        def fsync_directorio_falla(_fd: int) -> None:
            llamadas["n"] += 1
            if llamadas["n"] == 2:
                raise OSError("fallo de directorio")

        self.assertEqual(
            self.escribir(fsync=fsync_directorio_falla),
            admision.ResultadoCierre.INCIERTO,
        )
        self.assertTrue((self.dir / admision.NOMBRE_MARCADOR).exists())

    def test_retirada_exige_id_y_fsync_del_directorio(self) -> None:
        self.escribir("a" * 32)
        self.assertEqual(
            admision.retirar_cierre_durable(
                self.fd_dir, "b" * 32,
                uid_esperado=self.uid, gid_esperado=self.gid,
            ),
            admision.ResultadoCierre.INVALIDO,
        )
        self.assertTrue((self.dir / admision.NOMBRE_MARCADOR).exists())
        llamadas = {"n": 0}

        def fsync_falla(_fd: int) -> None:
            llamadas["n"] += 1
            raise OSError("fallo de directorio")

        self.assertEqual(
            admision.retirar_cierre_durable(
                self.fd_dir, "a" * 32,
                uid_esperado=self.uid, gid_esperado=self.gid,
                fsync=fsync_falla,
            ),
            admision.ResultadoCierre.INCIERTO,
        )
        self.assertFalse((self.dir / admision.NOMBRE_MARCADOR).exists())

    def test_reapertura_tras_caida_simulada(self) -> None:
        self.escribir("c" * 32)
        with self.assertRaises(admision.AdmisionCerradaError):
            self.tomar()
        self.assertEqual(
            admision.retirar_cierre_durable(
                self.fd_dir, "c" * 32,
                uid_esperado=self.uid, gid_esperado=self.gid,
            ),
            admision.ResultadoCierre.OK,
        )
        fd = self.tomar()
        admision.liberar_admision(fd)

    def test_auxiliar_con_marcador_real_rechaza_sin_subproceso(self) -> None:
        from unittest.mock import patch

        from deploy.ops import zascarr_actualizar_aux as aux

        self.escribir("e" * 32)
        with patch.object(aux, "parsear", return_value={"id": "e" * 32, "creada": 1000}), \
             patch.object(aux, "verificar_firma", return_value=True):
            respuesta = aux._procesar_b2(
                b"x", clave=b"k" * 32, ahora=1000,
                iniciar=None, cerrojo_ocupado=None, escribir=None,
                transicionar=None, admitir=lambda: self.tomar(), liberar=None,
                leer_estado=None, crear_intento=None, borrar_intento=None,
                reclamar_consumo=None, esperar=None, existe_intento=None,
            )
        self.assertEqual(respuesta.codigo, "operacion_en_curso")
        self.assertEqual(respuesta.id, "e" * 32)

    def test_reconciliador_mapea_cierre_a_75(self) -> None:
        from deploy.ops import reconciliador_reserva_ops4 as reconciliador

        def cerrar(_ruta):
            raise admision.AdmisionCerradaError({})

        informe = reconciliador.reconciliar(
            id_="a" * 32, ahora=1000, ruta_estado="x", ruta_admision="y",
            dir_ops4="z", ruta_del_cerrojo="w", seco=True, admitir=cerrar,
        )
        self.assertEqual(informe.codigo, reconciliador.CodigoSalida.OCUPADO)

    def test_restauracion_de_imagen_con_marcador_queda_cerrada(self) -> None:
        """Simula una restauración de imagen: el marcador revive en otro directorio."""
        import shutil

        self.escribir("f" * 32)
        restaurado = Path(self.temp.name) / "restaurado"
        restaurado.mkdir()
        shutil.copy2(self.dir / admision.NOMBRE_MARCADOR, restaurado / admision.NOMBRE_MARCADOR)
        with self.assertRaises(admision.AdmisionCerradaError):
            admision.tomar_admision(
                restaurado / "admision.lock",
                uid_esperado=self.uid,
                gid_esperado=self.gid,
            )
        fd_dir = os.open(restaurado, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.assertEqual(
                admision.retirar_cierre_durable(
                    fd_dir, "f" * 32,
                    uid_esperado=self.uid, gid_esperado=self.gid,
                ),
                admision.ResultadoCierre.OK,
            )
        finally:
            os.close(fd_dir)
        fd = admision.tomar_admision(
            restaurado / "admision.lock",
            uid_esperado=self.uid,
            gid_esperado=self.gid,
        )
        self.assertIsInstance(fd, int)
        admision.liberar_admision(fd)

    def test_sin_secretos_y_claves_cerradas(self) -> None:
        self.escribir("d" * 32, 1234)
        datos = json.loads((self.dir / admision.NOMBRE_MARCADOR).read_text())
        self.assertEqual(
            set(datos), {"version", "id", "fase", "epoch", "motivo"}
        )
        self.assertEqual(datos["fase"], "cerrada")
        self.assertEqual(datos["motivo"], "migracion")


if __name__ == "__main__":
    unittest.main()
