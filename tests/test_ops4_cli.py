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
                    entorno=env(ZASCARR_REPO=raiz),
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

    def test_si_pasa_el_digest_aprobado_al_ejecutor(self) -> None:
        visto = {}
        codigo, _ = self.ejecutar(
            "--si", preparar_fn=self.preparar_ok,
            manifiesto_fn=lambda **_kw: "e" * 64,
            ejecutar_fn=lambda **kw: (
                visto.update(kw) or ejecutor.Salida(0, "hecho", "ok", "migrada")
            ),
        )
        self.assertEqual(codigo, 0)
        self.assertEqual(visto.get("sha256_manifiesto"), "e" * 64)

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

    def test_recuperar_repara_instalacion_mixta(self) -> None:
        archivo = {
            "version": 2, "id": "a" * 32, "fase": "incierta", "epoch": 1,
            "sha_origen": "a" * 40, "identidad": "d" * 64, "motivo": "identidad",
            "esquema_identidad": "ops4-generation-v1",
            "sha256_manifiesto": "e" * 64,
        }
        visto = {}
        with patch(
            "deploy.ops.plan_ops4.planificar", return_value=plan_falso(),
        ), patch(
            "deploy.ops.migracion_ops4.leer_nombre", return_value=archivo,
        ):
            codigo, datos = self.ejecutar(
                "--recuperar", "a" * 32,
                manifiesto_fn=lambda **_kw: "e" * 64,
                servicios_fn=lambda **kw: visto.update(kw) or None,
                ejecutar_fn=lambda **_kw: ejecutor.Salida(0, "hecho", "ok", "migrada"),
            )
        self.assertEqual(codigo, 0)
        self.assertEqual(datos["fase"], "migrada")
        self.assertTrue(visto["verificar_origen"]())

    def test_recuperar_rechaza_archivo_no_reparable(self) -> None:
        for archivo in (None, dict(
            version=2, id="a" * 32, fase="migrada", epoch=1,
            sha_origen="a" * 40, identidad="d" * 64, motivo="ok",
            esquema_identidad="ops4-generation-v1",
            sha256_manifiesto="e" * 64,
        )):
            with self.subTest(archivo=archivo), patch(
                "deploy.ops.plan_ops4.planificar", return_value=plan_falso(),
            ), patch(
                "deploy.ops.migracion_ops4.leer_nombre", return_value=archivo,
            ):
                codigo, datos = self.ejecutar(
                    "--recuperar", "a" * 32, manifiesto_fn=lambda **_kw: "e" * 64,
                )
                self.assertEqual(codigo, 65)
                self.assertEqual(datos["motivo"], "recuperar")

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
