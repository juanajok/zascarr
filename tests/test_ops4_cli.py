"""CLI del ejecutor OPS4: argumentos, root y modos, con funciones falsas."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from deploy.ops import catalogo_ops4 as catalogo
from deploy.ops import ejecutor_ops4 as ejecutor
from deploy.ops import manifiesto_ops4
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
        "ZASCARR_ORIGEN_ADMITIDO": "f" * 64,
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
        self.assertIn("core.fsmonitor=", argumentos)
        self.assertIn("core.hooksPath=/dev/null", argumentos)
        self.assertEqual(
            ejecutar.call_args.kwargs["env"]["GIT_CONFIG_NOSYSTEM"], "1",
        )
        self.assertEqual(ejecutar.call_args.kwargs["env"]["HOME"], "/nonexistent")
        self.assertIn("core.fsmonitor=", argumentos)
        self.assertIn("core.hooksPath=/dev/null", argumentos)
        self.assertEqual(
            ejecutar.call_args.kwargs["env"]["GIT_CONFIG_NOSYSTEM"], "1",
        )
        self.assertEqual(ejecutar.call_args.kwargs["env"]["HOME"], "/nonexistent")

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
            manifiesto_fn=None,
            snapshot_fn=None,
            origen_fn=lambda: "f" * 64,
            marcador_fn=lambda _ops4: False,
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

    def test_seco_rechaza_sha_distinto_o_arbol_sucio_antes_de_preparar(self) -> None:
        for sha_actual, limpio, motivo in (
            ("b" * 40, True, "sha"),
            ("a" * 40, False, "arbol"),
        ):
            with self.subTest(motivo=motivo):
                llamadas = []
                codigo, datos = self.ejecutar(
                    "--seco", sha_fn=lambda _repo, valor=sha_actual: valor,
                    limpio_fn=lambda _repo, valor=limpio: valor,
                    preparar_fn=lambda llamadas=llamadas, **_kw: llamadas.append("preparar"),
                )
                self.assertEqual(codigo, 64)
                self.assertEqual(datos["motivo"], motivo)
                self.assertEqual(llamadas, [])

    def test_inspeccion_d3_detecta_archivo_y_enlace_roto(self) -> None:
        import os
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directorio:
            ruta = Path(directorio)
            marcador = ruta / "admision-cerrada.json"
            kw = dict(uid=os.geteuid(), gid=os.getegid())
            self.assertFalse(cli._marcador_presente(directorio, **kw))
            marcador.write_text("{}", encoding="utf-8")
            self.assertTrue(cli._marcador_presente(directorio, **kw))
            marcador.unlink()
            marcador.symlink_to("inexistente")
            self.assertTrue(cli._marcador_presente(directorio, **kw))
            ruta.chmod(0o755)
            with self.assertRaises(ValueError):
                cli._marcador_presente(directorio, **kw)

    def test_inspeccion_d3_rechaza_enlaces_antecesores_y_rutas_ambiguas(self) -> None:
        import os
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directorio:
            base = Path(directorio)
            real = base / "real"
            real.mkdir(mode=0o700)
            ops4 = real / "ops4"
            ops4.mkdir(mode=0o700)
            enlace = base / "enlace"
            enlace.symlink_to(real, target_is_directory=True)
            kw = dict(uid=os.geteuid(), gid=os.getegid())
            self.assertFalse(cli._marcador_presente(str(ops4), **kw))
            with self.assertRaises(OSError):
                cli._marcador_presente(str(enlace / "ops4"), **kw)
            with self.assertRaises(ValueError):
                cli._marcador_presente(f"{real}/../real/ops4", **kw)
            with self.assertRaises(ValueError):
                cli._marcador_presente(f"/{ops4}", **kw)

    def test_seco_con_marcador_o_error_no_declara_preparado(self) -> None:
        def fallo(_ops4):
            raise OSError("directorio ilegible")

        for lector, codigo_esperado, motivo in (
            (lambda _ops4: True, 65, "admision_cerrada"),
            (fallo, 70, "marcador"),
        ):
            with self.subTest(motivo=motivo):
                codigo, datos = self.ejecutar(
                    "--seco", preparar_fn=self.preparar_ok, marcador_fn=lector,
                )
                self.assertEqual(codigo, codigo_esperado)
                self.assertEqual(datos["motivo"], motivo)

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

    def test_seco_rechaza_origen_no_admitido(self) -> None:
        codigo, datos = self.ejecutar(
            "--seco", preparar_fn=self.preparar_ok, origen_fn=lambda: "e" * 64,
        )
        self.assertEqual(codigo, 65)
        self.assertEqual(datos["motivo"], "origen_no_admitido")

    def test_manifiesto_rechaza_arbol_sucio(self) -> None:
        codigo, datos = self.ejecutar(
            "--manifiesto", limpio_fn=lambda _repo: False,
        )
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "sha")

    def test_si_rechaza_origen_no_admitido(self) -> None:
        codigo, datos = self.ejecutar(
            "--si", preparar_fn=self.preparar_ok,
            origen_fn=lambda: "e" * 64,
        )
        self.assertEqual(codigo, 65)
        self.assertEqual(datos["motivo"], "origen_no_admitido")

    def test_manifiesto_se_genera_desde_el_snapshot(self) -> None:
        import contextlib
        import os
        import tempfile

        from deploy.ops import identidad_ops4

        with tempfile.TemporaryDirectory() as raiz:
            for artefacto in identidad_ops4.ARTEFACTOS:
                ruta = os.path.join(raiz, artefacto.origen)
                os.makedirs(os.path.dirname(ruta), exist_ok=True)
                with open(ruta, "wb") as stream:
                    stream.write(artefacto.destino.encode())
            salida, errores = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
                codigo = cli.main(
                    ["--manifiesto"], geteuid=lambda: 0,
                    entorno=env(ZASCARR_REPO=raiz, ZASCARR_DATA_DIR="/var/lib/zascarr"),
                    sha_fn=lambda _repo: "a" * 40,
                    limpio_fn=lambda _repo: True,
                    snapshot_fn=lambda repo, _sha: repo,
                    manifiesto_fn=None, origen_fn=lambda: "f" * 64,
                )
            self.assertEqual(codigo, 0)
            datos = salida.getvalue().encode()
            manifiesto = json.loads(datos)
            self.assertEqual(manifiesto["sha"], "a" * 40)
            self.assertEqual(len(manifiesto["artefactos"]), 14)
            self.assertEqual(errores.getvalue().strip(), manifiesto_ops4.digest_manifiesto(datos))

    def test_origen_muestra_la_identidad_instalada(self) -> None:
        codigo, datos = self.ejecutar(
            "--origen", origen_fn=lambda: "f" * 64,
        )
        self.assertEqual(codigo, 0)
        self.assertEqual(datos["identidad"], "f" * 64)

    def test_si_exige_manifiesto_aprobado(self) -> None:
        for resultado, esperado in ((None, 64), (False, 65)):
            with self.subTest(resultado=resultado):
                codigo, datos = self.ejecutar(
                    "--si", preparar_fn=self.preparar_ok,
                    manifiesto_fn=lambda _r=resultado, **_kw: _r,
                )
                self.assertEqual(codigo, esperado)
                self.assertEqual(datos["motivo"], "manifiesto")

    def test_si_con_manifiesto_aprobado_no_inicia_ejecutor(self) -> None:
        llamadas = []
        codigo, datos = self.ejecutar(
            "--si", preparar_fn=self.preparar_ok,
            manifiesto_fn=lambda **_kw: "e" * 64,
            servicios_fn=lambda **_kw: llamadas.append("servicios"),
            ejecutar_fn=lambda **_kw: llamadas.append("ejecutor"),
        )
        self.assertEqual(codigo, 70)
        self.assertEqual(datos["motivo"], "barrera_no_acreditada")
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

    def test_seco_con_sha_distinto_no_llega_a_reentrada(self) -> None:
        llamadas = []
        codigo, datos = self.ejecutar(
            "--seco", sha_fn=lambda _repo: "b" * 40,
            preparar_fn=lambda **_kw: llamadas.append("preparar"),
            reentrada_fn=lambda **_kw: llamadas.append("reentrada"),
        )
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "sha")
        self.assertEqual(llamadas, [])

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
                        "ActiveState=inactive\nDropInPaths=/etc/systemd/system/"
                        "zascarr-actualizar.service.d/zz-ops4-guarda.conf\n"
                        "NeedDaemonReload=no\n"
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

    def test_snapshot_usa_los_bytes_del_commit(self) -> None:
        import os
        import shutil
        import subprocess
        import tempfile

        with tempfile.TemporaryDirectory() as directorio:
            repo = os.path.join(directorio, "repo")
            os.mkdir(repo)
            subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
            archivo = os.path.join(repo, "a.txt")
            with open(archivo, "w", encoding="utf-8") as stream:
                stream.write("del commit\n")
            subprocess.run(["git", "-C", repo, "add", "a.txt"], check=True)
            subprocess.run(
                ["git", "-C", repo, "-c", "user.name=t",
                 "-c", "user.email=t@t.invalid", "commit", "-qm", "x"],
                check=True,
            )
            sha = subprocess.run(
                ["git", "-C", repo, "rev-parse", "HEAD"],
                capture_output=True, text=True, check=True,
            ).stdout.strip()
            with open(archivo, "w", encoding="utf-8") as stream:
                stream.write("sucio\n")
            snapshot = cli._extraer_snapshot(repo, sha)
            try:
                with open(os.path.join(snapshot, "a.txt"), encoding="utf-8") as stream:
                    self.assertEqual(stream.read(), "del commit\n")
            finally:
                shutil.rmtree(snapshot)

    def test_manifiesto_aprobado_se_coteja_con_el_plan(self) -> None:
        import hashlib
        import os
        import tempfile

        contenidos = {
            destino.identificador: destino.identificador.encode()
            for destino in catalogo.CATALOGO
        }
        plan_real = plan.Plan(
            "a" * 64, "b" * 64,
            tuple(
                plan.Sustitucion(
                    "", destino.ruta, destino.modo, "c" * 64,
                    contenidos[destino.identificador],
                )
                for destino in catalogo.CATALOGO
                if destino.ruta != plan.SHIM_DESTINO
            ),
            "d" * 64, contenidos[
                next(d.identificador for d in catalogo.CATALOGO
                     if d.ruta == plan.SHIM_DESTINO)
            ],
        )
        hashes = {
            destino.identificador: hashlib.sha256(
                contenidos[destino.identificador]
            ).hexdigest()
            for destino in catalogo.CATALOGO
        }
        render = {
            "@REPO@": "/srv/zascarr", "@ZASCARR_DATA_DIR@": "/var/lib/zascarr",
            "@BACKUP_DIR@": "/var/backups/zascarr/postgres", "@GRUPO@": "zascarr",
        }
        datos = manifiesto_ops4.serializar_manifiesto(
            manifiesto_ops4.construir_manifiesto(
                sha="a" * 40, origen="f" * 64, hashes=hashes,
                render=manifiesto_ops4.normalizar_render(render),
            )
        )
        digest = manifiesto_ops4.digest_manifiesto(datos)
        with tempfile.TemporaryDirectory() as directorio:
            ruta = os.path.join(directorio, "manifiesto.json")
            with open(ruta, "wb") as stream:
                stream.write(datos)
            os.chmod(ruta, 0o600)
            entorno = {
                "ZASCARR_MANIFIESTO": ruta,
                "ZASCARR_MANIFIESTO_SHA256": digest,
                "ZASCARR_SHA_ORIGEN": "a" * 40,
                "ZASCARR_ORIGEN_ADMITIDO": "f" * 64,
            }
            assert cli._manifiesto_aprobado(
                plan=plan_real, entorno=entorno, render=render,
                uid=os.geteuid(),
            ) == digest
            entorno["ZASCARR_MANIFIESTO_SHA256"] = "0" * 64
            assert cli._manifiesto_aprobado(
                plan=plan_real, entorno=entorno, render=render,
                uid=os.geteuid(),
            ) is None
            otro_sha = manifiesto_ops4.serializar_manifiesto(
                manifiesto_ops4.construir_manifiesto(
                    sha="b" * 40, origen="f" * 64, hashes=hashes,
                    render=manifiesto_ops4.normalizar_render(render),
                )
            )
            with open(ruta, "wb") as stream:
                stream.write(otro_sha)
            assert cli._manifiesto_aprobado(
                plan=plan_real,
                entorno={
                    "ZASCARR_MANIFIESTO": ruta,
                    "ZASCARR_MANIFIESTO_SHA256": manifiesto_ops4.digest_manifiesto(otro_sha),
                    "ZASCARR_SHA_ORIGEN": "a" * 40,
                    "ZASCARR_ORIGEN_ADMITIDO": "f" * 64,
                },
                render=render, uid=os.geteuid(),
            ) is False
            otro = dict(hashes)
            otro[catalogo.CATALOGO[0].identificador] = "e" * 64
            datos = manifiesto_ops4.serializar_manifiesto(
                manifiesto_ops4.construir_manifiesto(
                    sha="a" * 40, origen="f" * 64, hashes=otro,
                    render=manifiesto_ops4.normalizar_render(render),
                )
            )
            with open(ruta, "wb") as stream:
                stream.write(datos)
            assert cli._manifiesto_aprobado(
                plan=plan_real,
                entorno={
                    "ZASCARR_MANIFIESTO": ruta,
                    "ZASCARR_MANIFIESTO_SHA256": manifiesto_ops4.digest_manifiesto(datos),
                    "ZASCARR_SHA_ORIGEN": "a" * 40,
                    "ZASCARR_ORIGEN_ADMITIDO": "f" * 64,
                },
                render=render, uid=os.geteuid(),
            ) is False

    def test_recuperar_no_disponible_no_ejecuta_ni_prepara_servicios(self) -> None:
        llamadas = []
        codigo, datos = self.ejecutar(
            "--recuperar", "a" * 32,
            servicios_fn=lambda **_kw: llamadas.append("servicios"),
            ejecutar_fn=lambda **_kw: llamadas.append("ejecutar"),
            manifiesto_fn=lambda **_kw: llamadas.append("manifiesto"),
        )
        self.assertEqual(codigo, 65)
        self.assertEqual(datos["motivo"], "recuperacion_no_disponible")
        self.assertEqual(llamadas, [])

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

    def test_archivar_requiere_id_y_esta_bloqueado_sin_efectos(self) -> None:
        codigo, datos = self.ejecutar("--archivar")
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "id")
        llamadas = []
        codigo, datos = self.ejecutar(
            "--archivar", "--id", "a" * 32,
            entorno={"ZASCARR_OPS4_DIR": "/ops4", "ZASCARR_OPS_DIR": "/ops"},
            tomar_ops_fn=lambda _ruta: llamadas.append("cerrojo"),
            archivar_fn=lambda **_kw: llamadas.append("archivar"),
        )
        self.assertEqual(codigo, 70)
        self.assertEqual(datos["resultado"], "rechazado")
        self.assertEqual(datos["motivo"], "archivo_no_disponible")
        self.assertIsNone(datos["fase"])
        self.assertEqual(llamadas, [])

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

    def test_si_sin_manifiesto_inyectado_tampoco_inicia_ejecutor(self) -> None:
        llamadas = []
        codigo, datos = self.ejecutar(
            "--si", preparar_fn=self.preparar_ok,
            ejecutar_fn=lambda **_kw: llamadas.append("ejecutor"),
            servicios_fn=lambda **_kw: llamadas.append("servicios"),
        )
        self.assertEqual(codigo, 70)
        self.assertEqual(datos["motivo"], "barrera_no_acreditada")
        self.assertEqual(llamadas, [])


if __name__ == "__main__":
    unittest.main()
