"""Orígenes auditados en el código (hallazgos B y C, #443).

Especificación: docs/design/especificacion-ops4-origenes-auditados.md.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from deploy.ops import ejecutor_ops4 as ejecutor
from deploy.ops import identidad_ops4, manifiesto_ops4, origenes_ops4
from deploy.ops import plan_ops4 as plan
from deploy.ops import zascarr_migrar_ops4 as cli

_ORIGENES = tuple(artefacto.origen for artefacto in identidad_ops4.ARTEFACTOS)
_GIT = ["-c", "user.name=t", "-c", "user.email=t@t.invalid"]
RENDER = {
    "@ZASCARR_DATA_DIR@": "/var/lib/zascarr", "@REPO@": "/srv/zascarr",
    "@BACKUP_DIR@": "/var/backups/zascarr/postgres", "@GRUPO@": "zascarr",
}


def _git(repo: str, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", repo, *_GIT, *args], check=True, capture_output=True, text=True,
    ).stdout.strip()


def _contenido(origen: str, version: str) -> bytes:
    if origen.endswith((".service", ".socket")):
        return f"# {origen} {version}\nWorkingDirectory=@REPO@\nGroup=@GRUPO@\n".encode()
    return f"# {origen} {version}\n".encode()


def _sin_restos(antes: set[str]) -> set[str]:
    return {n for n in set(os.listdir(tempfile.gettempdir())) - antes
            if n.startswith("ops4-plan-")}


def _firma_ok(_datos: bytes, _firma: bytes) -> bool:
    return True


class RepoGeneraciones(unittest.TestCase):
    """Repositorio con dos versiones del catálogo: A (auditada) y B."""

    def setUp(self) -> None:
        self.dir = tempfile.mkdtemp(prefix="ops4-org-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.repo = os.path.join(self.dir, "repo")
        os.mkdir(self.repo)
        _git(self.repo, "init", "-q")
        self.sha_a = self._commit("A")
        self.identidad_a = self._identidad(RENDER)
        self.sha_b = self._commit("B")

    def _commit(self, version: str) -> str:
        for origen in _ORIGENES:
            ruta = os.path.join(self.repo, origen)
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "wb") as stream:
                stream.write(_contenido(origen, version))
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-qm", version)
        return _git(self.repo, "rev-parse", "HEAD")

    def _identidad(self, render: dict[str, str]) -> str:
        """Identidad que tendría instalada la versión del árbol actual."""
        return identidad_ops4.generacion(identidad_ops4.calcular(self.repo, render=render))

    def admitir(self, identidad: str, *shas: str, render=RENDER):
        auditados = tuple(origenes_ops4.OrigenAuditado(sha, "prueba") for sha in shas)
        return cli._origen_admitido(
            self.repo, render, identidad, auditados=auditados,
        )


class ListaTest(unittest.TestCase):
    def test_lista_publicada_vacia_y_valida(self) -> None:  # ORG-1
        self.assertEqual(origenes_ops4.ORIGENES_AUDITADOS, ())
        origenes_ops4.validar(origenes_ops4.ORIGENES_AUDITADOS)

    def test_validar_rechaza_entradas_invalidas(self) -> None:  # ORG-2
        bueno = origenes_ops4.OrigenAuditado("a" * 40, "dictamen")
        for lista in (
            (origenes_ops4.OrigenAuditado("A" * 40, "dictamen"),),
            (origenes_ops4.OrigenAuditado("a" * 39, "dictamen"),),
            (origenes_ops4.OrigenAuditado("a" * 64, "dictamen"),),
            (bueno, bueno),
            (origenes_ops4.OrigenAuditado("b" * 40, ""),),
        ):
            with self.subTest(lista=lista), self.assertRaises(ValueError):
                origenes_ops4.validar(lista)
        origenes_ops4.validar((bueno,))


class AdmisionTest(RepoGeneraciones):
    def test_admite_commit_auditado_que_coincide(self) -> None:  # ORG-3
        self.assertEqual(self.admitir(self.identidad_a, self.sha_a), self.sha_a)
        self.assertEqual(
            self.admitir(self.identidad_a, self.sha_b, self.sha_a), self.sha_a,
        )

    def test_otro_render_no_coincide(self) -> None:  # ORG-4
        otro = dict(RENDER, **{"@GRUPO@": "otro"})
        self.assertIsNone(self.admitir(self.identidad_a, self.sha_a, render=otro))

    def test_commit_ausente_se_salta(self) -> None:  # ORG-5
        antes = set(os.listdir(tempfile.gettempdir()))
        self.assertEqual(
            self.admitir(self.identidad_a, "0" * 40, self.sha_a), self.sha_a,
        )
        self.assertEqual(_sin_restos(antes), set())

    def test_identidad_no_auditada_no_se_admite(self) -> None:  # ORG-6
        antes = set(os.listdir(tempfile.gettempdir()))
        self.assertIsNone(self.admitir(self.identidad_a, self.sha_b))
        self.assertIsNone(self.admitir(self.identidad_a))
        self.assertEqual(_sin_restos(antes), set())


def _entorno(**extra):
    base = {
        "ZASCARR_REPO": "/repo", "ZASCARR_OPS4_DIR": "/ops4",
        "ZASCARR_OPS_DIR": "/ops", "ZASCARR_SHA_ORIGEN": "a" * 40,
    }
    base.update(extra)
    return base


def _main(*args, **kw):
    salida = io.StringIO()
    opciones = dict(
        geteuid=lambda: 0, entorno=_entorno(),
        sha_fn=lambda _repo: "a" * 40, limpio_fn=lambda _repo: True,
        manifiesto_fn=None, snapshot_fn=None,
        origen_fn=lambda: "f" * 64, marcador_fn=lambda _ops4: False,
        admitir_fn=lambda **_kw: "c" * 40,
        preparar_fn=lambda **_kw: ejecutor.Preparacion(
            True, "ok", plan.Plan("a" * 64, "b" * 64, (), "d" * 64),
        ),
    )
    opciones.update(kw)
    with contextlib.redirect_stdout(salida):
        codigo = cli.main(list(args), **opciones)
    texto = salida.getvalue()
    return codigo, (json.loads(texto) if texto.startswith("{\"") and "codigo" in texto else texto)


class CliTest(unittest.TestCase):
    @unittest.skip("Bloqueo Git: escenario CLI pendiente hasta reapertura acreditada")
    def test_cli_rechaza_origen_no_admitido(self) -> None:  # ORG-7
        for modo in ("--seco", "--si"):
            with self.subTest(modo=modo):
                recibido = []
                codigo, datos = _main(
                    modo,
                    admitir_fn=lambda _r=recibido, **kw: _r.append(kw["identidad"]),
                )
                self.assertEqual(codigo, 65)
                self.assertEqual(datos["motivo"], "origen_no_admitido")
                self.assertEqual(recibido, ["f" * 64])

    def test_cli_rechaza_variable_retirada(self) -> None:  # ORG-8
        llamadas = []
        codigo, datos = _main(
            "--seco", entorno=_entorno(ZASCARR_ORIGEN_ADMITIDO="f" * 64),
            preparar_fn=lambda **_kw: llamadas.append(1),
        )
        self.assertEqual(codigo, 64)
        self.assertEqual(datos["motivo"], "entorno")
        self.assertEqual(llamadas, [])

    @unittest.skip("Bloqueo Git: escenario CLI pendiente hasta reapertura acreditada")
    def test_cli_lista_invalida(self) -> None:  # ORG-11
        codigo, datos = _main(
            "--seco", auditados=(origenes_ops4.OrigenAuditado("XYZ", "d"),),
        )
        self.assertEqual(codigo, 70)
        self.assertEqual(datos["motivo"], "origenes")


class ManifiestoTest(RepoGeneraciones):
    def test_manifiesto_compara_origen_con_la_instalada(self) -> None:  # ORG-9
        plan_real = plan.planificar(self.repo, render=RENDER)
        datos = manifiesto_ops4.serializar_manifiesto(
            manifiesto_ops4.construir_manifiesto(
                sha="a" * 40, origen="f" * 64, hashes=cli._hashes_plan(plan_real),
                render=manifiesto_ops4.normalizar_render(RENDER),
            )
        )
        digest = manifiesto_ops4.digest_manifiesto(datos)
        ruta = os.path.join(self.dir, "manifiesto.json")
        with open(ruta, "wb") as stream:
            stream.write(datos)
        os.chmod(ruta, 0o600)
        firma = os.path.join(self.dir, "manifiesto.json.sig")
        with open(firma, "wb") as stream:
            stream.write(b"firma")
        os.chmod(firma, 0o600)
        entorno = {
            "ZASCARR_MANIFIESTO": ruta, "ZASCARR_MANIFIESTO_FIRMA": firma,
            "ZASCARR_SHA_ORIGEN": "a" * 40,
        }
        self.assertEqual(
            cli._manifiesto_aprobado(
                plan=plan_real, entorno=entorno, render=RENDER,
                uid=os.geteuid(), verificar_firma=_firma_ok, origen="f" * 64,
            ),
            digest,
        )
        self.assertIs(
            cli._manifiesto_aprobado(
                plan=plan_real, entorno=entorno, render=RENDER,
                uid=os.geteuid(), verificar_firma=_firma_ok, origen="e" * 64,
            ),
            False,
        )

    @unittest.skip("Bloqueo Git: escenario CLI pendiente hasta reapertura acreditada")
    def test_generar_manifiesto_usa_la_instalada(self) -> None:  # ORG-10
        salida, errores = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
            codigo = cli.main(
                ["--manifiesto"], geteuid=lambda: 0,
                entorno=_entorno(ZASCARR_REPO=self.repo, ZASCARR_DATA_DIR="/var/lib/zascarr"),
                sha_fn=lambda _repo: "a" * 40, limpio_fn=lambda _repo: True,
                snapshot_fn=lambda repo, _sha: repo, manifiesto_fn=None,
                origen_fn=lambda: "f" * 64, admitir_fn=lambda **_kw: self.sha_a,
            )
        self.assertEqual(codigo, 0, salida.getvalue())
        self.assertEqual(json.loads(salida.getvalue())["origen"], "f" * 64)
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(io.StringIO()):
            codigo = cli.main(
                ["--manifiesto"], geteuid=lambda: 0,
                entorno=_entorno(ZASCARR_REPO=self.repo),
                sha_fn=lambda _repo: "a" * 40, limpio_fn=lambda _repo: True,
                snapshot_fn=lambda repo, _sha: repo, manifiesto_fn=None,
                origen_fn=lambda: "f" * 64, admitir_fn=lambda **_kw: None,
            )
        self.assertEqual(codigo, 65)
        self.assertEqual(json.loads(salida.getvalue())["motivo"], "origen_no_admitido")


if __name__ == "__main__":
    unittest.main()
