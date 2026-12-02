"""CLI del ejecutor OPS4: argumentos, root y modos, con funciones falsas."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from deploy.ops import archivar_ops4 as archivar
from deploy.ops import catalogo_ops4 as catalogo
from deploy.ops import ejecutor_ops4 as ejecutor
from deploy.ops import plan_ops4 as plan
from deploy.ops import zascarr_migrar_ops4 as cli


def plan_falso() -> plan.Plan:
    return plan.Plan("a" * 64, "b" * 64, (), "d" * 64)


def env(**extra):
    base = {
        "ZASCARR_REPO": "/repo",
        "ZASCARR_OPS4_DIR": "/ops4",
        "ZASCARR_OPS_DIR": "/ops",
        "ZASCARR_SHA_ORIGEN": "a" * 40,
    }
    base.update(extra)
    return base


class CliTest(unittest.TestCase):
    def test_arbol_limpio_usa_safe_directory(self) -> None:
        with patch(
            "deploy.ops.zascarr_migrar_ops4.subprocess.run",
            return_value=SimpleNamespace(returncode=0, stdout=""),
        ) as ejecutar:
            self.assertTrue(cli._arbol_limpio("/srv/zascarr"))
        argumentos = ejecutar.call_args.args[0]
        self.assertIn("safe.directory=/srv/zascarr", argumentos)
        self.assertIn("--untracked-files=no", argumentos)

    def test_sha_git_acota_safe_directory(self) -> None:
        with patch(
            "deploy.ops.zascarr_migrar_ops4.subprocess.run",
            return_value=SimpleNamespace(returncode=0, stdout="a" * 40 + "\n"),
        ) as ejecutar:
            self.assertEqual(cli._sha_git("/srv/zascarr"), "a" * 40)
        argumentos = ejecutar.call_args.args[0]
        self.assertIn("-c", argumentos)
        self.assertIn("safe.directory=/srv/zascarr", argumentos)

    def ejecutar(self, *args, **kw):
        salida = io.StringIO()
        opciones = dict(
            geteuid=lambda: 0, entorno=env(),
            sha_fn=lambda _repo: "a" * 40,
            limpio_fn=lambda _repo: True,
            tomar_ops_fn=lambda _ruta: 1,
            liberar_ops_fn=lambda _fd: None,
        )
        opciones.update(kw)
        with contextlib.redirect_stdout(salida):
            codigo = cli.main(list(args), **opciones)
        return codigo, json.loads(salida.getvalue()) if salida.getvalue() else {}

    def preparar_ok(self, **_kw):
        return ejecutor.Preparacion(True, "ok", plan_falso())

    def test_help(self) -> None:
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            self.assertEqual(cli.main(["--help"], geteuid=lambda: 0), 0)
        self.assertIn("--seco", salida.getvalue())
        self.assertIn("--si", salida.getvalue())

    def test_uso_invalido(self) -> None:
        for args in ([], ["--seco", "--si"], ["--otra"]):
            with self.subTest(args=args):
                codigo, datos = self.ejecutar(*args)
                self.assertEqual(codigo, 64)
                self.assertEqual(datos["motivo"], "uso")

    def test_sin_root(self) -> None:
        codigo, datos = self.ejecutar("--seco", geteuid=lambda: 1000)
        self.assertEqual(codigo, 77)
        self.assertEqual(datos["motivo"], "root")

    def test_rutas_invalidas(self) -> None:
        codigo, datos = self.ejecutar(
            "--seco", entorno={"ZASCARR_REPO": "relativo"}
        )
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "rutas")

    def test_si_sin_sha(self) -> None:
        codigo, datos = self.ejecutar(
            "--si", entorno=env(ZASCARR_SHA_ORIGEN="")
        )
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "sha")

    def test_si_con_sha_que_no_coincide(self) -> None:
        llamado = []
        codigo, datos = self.ejecutar(
            "--si",
            entorno=env(ZASCARR_SHA_ORIGEN="b" * 40),
            preparar_fn=lambda **_kw: llamado.append(1),
        )
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "sha")
        self.assertEqual(llamado, [])

    def test_si_rechaza_arbol_sucio(self) -> None:
        llamado = []
        codigo, datos = self.ejecutar(
            "--si",
            limpio_fn=lambda _repo: False,
            preparar_fn=lambda **_kw: llamado.append(1),
        )
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "arbol")
        self.assertEqual(llamado, [])

    def test_seco_no_ejecuta(self) -> None:
        llamado = []
        codigo, datos = self.ejecutar(
            "--seco",
            preparar_fn=self.preparar_ok,
            ejecutar_fn=lambda **_kw: llamado.append(1),
        )
        self.assertEqual(codigo, 0)
        self.assertEqual(datos["resultado"], "seco")
        self.assertEqual(llamado, [])

    def test_migrada_sin_verificar_no_declara_exito(self) -> None:
        for modo in ("--seco", "--si"):
            with self.subTest(modo=modo):
                llamadas = []
                codigo, datos = self.ejecutar(
                    modo,
                    preparar_fn=lambda **_kw: ejecutor.Preparacion(
                        True, "migrada", plan_falso()
                    ),
                    ejecutar_fn=lambda _llamadas=llamadas, **_kw: _llamadas.append(True),
                )
                self.assertEqual(codigo, 70)
                self.assertEqual(datos["motivo"], "reentrada")
                self.assertEqual(llamadas, [])

    def test_migrada_verificada_es_noop(self) -> None:
        identidad = "b" * 64
        llamado = []
        for modo, resultado in (("--seco", "seco"), ("--si", "hecho")):
            with self.subTest(modo=modo):
                codigo, datos = self.ejecutar(
                    modo,
                    preparar_fn=lambda **_kw: ejecutor.Preparacion(
                        True, "migrada", plan_falso()
                    ),
                    reentrada_fn=lambda **_kw: (0, "sin_cambios", "a" * 32, identidad),
                    ejecutar_fn=lambda **_kw: llamado.append(True),
                )
                self.assertEqual(codigo, 0)
                self.assertEqual(datos["resultado"], resultado)
                self.assertEqual(datos["identidad"], identidad)
                self.assertEqual(datos["id"], "a" * 32)
        self.assertEqual(llamado, [])

    def test_migrada_con_destino_distinto_no_declara_exito(self) -> None:
        codigo, datos = self.ejecutar(
            "--si",
            preparar_fn=lambda **_kw: ejecutor.Preparacion(
                True, "migrada", plan_falso()
            ),
            reentrada_fn=lambda **_kw: (65, "generacion_distinta", None, None),
        )
        self.assertEqual(codigo, 65)
        self.assertEqual(datos["motivo"], "generacion_distinta")

    def test_composicion_real_abre_destinos_y_detecta_deriva(self) -> None:
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as directorio:
            catalogue = tuple(
                catalogo.DestinoAcreditado(
                    f"artefacto{i}", f"{directorio}/artefacto{i}", 0o644,
                )
                for i in range(2)
            )
            for destino in catalogue:
                with open(destino.ruta, "wb") as stream:
                    stream.write(destino.identificador.encode())
                os.chmod(destino.ruta, destino.modo)
            plan_falso = plan.Plan(
                "a" * 64, "b" * 64,
                tuple(
                    plan.Sustitucion(
                        "origen", destino.ruta, destino.modo, "c" * 64,
                        destino.identificador.encode(),
                    )
                    for destino in catalogue
                ),
                "d" * 64,
            )

            def ejecutar(args):
                if args[0] == "show":
                    return 0, (
                        f"Id=zascarr-actualizar.service\n"
                        f"FragmentPath={catalogue[0].ruta}\nLoadState=loaded\n"
                        "ActiveState=inactive\nDropInPaths=\nNeedDaemonReload=no\n"
                    )
                if args[0] == "is-active":
                    return 3, ""
                if args[0] == "is-enabled":
                    return 0, "static"
                return 0, ""

            verificar, descriptores = cli._construir_verificacion(
                plan_falso, catalogue[0].ruta, catalogo=catalogue,
                ejecutar=ejecutar, owner=os.geteuid(),
            )
            try:
                identidad, ok = verificar()
                self.assertIsNotNone(identidad)
                self.assertTrue(ok)
                with open(catalogue[0].ruta, "wb") as stream:
                    stream.write(b"alterado")
                self.assertEqual(verificar(), (None, False))
            finally:
                for descriptor in descriptores.values():
                    os.close(descriptor)

    def test_b1_y_reentrada(self) -> None:
        for motivo, esperado in (("b1", 75), ("reentrada", 70), ("plan", 65)):
            with self.subTest(motivo=motivo):
                codigo, datos = self.ejecutar(
                    "--seco",
                    preparar_fn=lambda _m=motivo, **_kw: ejecutor.Preparacion(
                        False, _m, None
                    ),
                )
                self.assertEqual(codigo, esperado)
                self.assertEqual(datos["motivo"], motivo)

    def test_archivar_exige_id_y_no_usa_sha(self) -> None:
        codigo, datos = self.ejecutar("--archivar")
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "id")
        codigo, datos = self.ejecutar(
            "--archivar", "--id", "a" * 32,
            archivar_fn=lambda **_kw: archivar.Informe(True, "ok"),
        )
        self.assertEqual(codigo, 0)
        self.assertEqual(datos["fase"], "archivada")
        self.assertEqual(datos["id"], "a" * 32)

    def test_archivar_sin_repo(self) -> None:
        codigo, datos = self.ejecutar(
            "--archivar", "--id", "a" * 32,
            entorno={
                "ZASCARR_OPS4_DIR": "/ops4",
                "ZASCARR_OPS_DIR": "/ops",
            },
            archivar_fn=lambda **_kw: archivar.Informe(True, "ok"),
        )
        self.assertEqual(codigo, 0)
        self.assertEqual(datos["fase"], "archivada")

    def test_archivar_rechaza_marcador(self) -> None:
        codigo, datos = self.ejecutar(
            "--archivar", "--id", "a" * 32,
            archivar_fn=lambda **_kw: archivar.Informe(False, "marcador"),
        )
        self.assertEqual(codigo, 65)
        self.assertEqual(datos["motivo"], "marcador")

    def test_archivar_con_cerrojo_ocupado(self) -> None:
        casos = (
            (lambda _r: None, 75),
            (lambda _r: (_ for _ in ()).throw(OSError()), 69),
        )
        for tomar, esperado in casos:
            with self.subTest(esperado=esperado):
                codigo, datos = self.ejecutar(
                    "--archivar", "--id", "a" * 32,
                    tomar_ops_fn=tomar,
                    archivar_fn=lambda **_kw: self.fail("no debe archivar"),
                )
                self.assertEqual(codigo, esperado)
                self.assertEqual(datos["motivo"], "cerrojo")

    def test_id_solo_es_para_archivar(self) -> None:
        codigo, datos = self.ejecutar("--seco", "--id", "a" * 32)
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "id")

    def test_excepcion_no_prevista_devuelve_incierto(self) -> None:
        def rompe(**_kw):
            raise RuntimeError("fallo inesperado")

        codigo, datos = self.ejecutar("--seco", preparar_fn=rompe)
        self.assertEqual(codigo, 70)
        self.assertEqual(datos["motivo"], "interno")
        codigo, datos = self.ejecutar(
            "--si",
            preparar_fn=self.preparar_ok,
            ejecutar_fn=rompe,
            servicios_fn=lambda **_kw: None,
        )
        self.assertEqual(codigo, 70)
        self.assertEqual(datos["motivo"], "interno")

    def test_si_ejecuta_con_plan_y_sha(self) -> None:
        recibido = {}

        def ejecutar_falso(**kw):
            recibido.update(kw)
            return ejecutor.Salida(0, "hecho", "ok", "migrada")

        codigo, datos = self.ejecutar(
            "--si",
            preparar_fn=self.preparar_ok,
            ejecutar_fn=ejecutar_falso,
            servicios_fn=lambda **_kw: None,
        )
        self.assertEqual(codigo, 0)
        self.assertEqual(datos["fase"], "migrada")
        self.assertEqual(recibido["sha_origen"], "a" * 40)
        self.assertEqual(recibido["plan"], plan_falso())
        self.assertTrue(recibido["permitir_efectos"])
        self.assertRegex(recibido["id_"], r"^[0-9a-f]{32}$")
        self.assertEqual(datos["id"], recibido["id_"])
        self.assertEqual(datos["identidad"], plan_falso().identidad_generacion)


if __name__ == "__main__":
    unittest.main()
