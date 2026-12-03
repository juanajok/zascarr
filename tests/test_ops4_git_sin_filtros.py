"""H3-bis: root lee los artefactos OPS4 sin aplicar filtros de Git (#443).

Especificación: docs/design/especificacion-ops4-h3-lectura-sin-filtros.md.
Usan un repositorio Git real en un temporal; no necesitan root.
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
from unittest.mock import patch

from deploy.ops import ejecutor_ops4 as ejecutor
from deploy.ops import identidad_ops4
from deploy.ops import plan_ops4 as plan
from deploy.ops import zascarr_migrar_ops4 as cli

_ORIGENES = tuple(artefacto.origen for artefacto in identidad_ops4.ARTEFACTOS)
_GIT_FIXTURE = ["-c", "user.name=t", "-c", "user.email=t@t.invalid"]


def _git(repo: str, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", repo, *_GIT_FIXTURE, *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


class RepoFiltros(unittest.TestCase):
    """Repositorio con los 14 artefactos y filtros `smudge`/`clean` hostiles."""

    def setUp(self) -> None:
        self.dir = tempfile.mkdtemp(prefix="ops4-h3b-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.repo = os.path.join(self.dir, "repo")
        self.testigo_smudge = os.path.join(self.dir, "SMUDGE")
        self.testigo_clean = os.path.join(self.dir, "CLEAN")
        os.mkdir(self.repo)
        _git(self.repo, "init", "-q")
        for origen in _ORIGENES:
            ruta = os.path.join(self.repo, origen)
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "wb") as stream:
                stream.write(f"del commit: {origen}\n".encode())
        with open(os.path.join(self.repo, ".gitattributes"), "w", encoding="utf-8") as stream:
            stream.write("deploy/** filter=x\n")
        with open(os.path.join(self.repo, "otro.txt"), "w", encoding="utf-8") as stream:
            stream.write("fuera del catálogo\n")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-qm", "fixture")
        self.sha = _git(self.repo, "rev-parse", "HEAD")
        # Los filtros se configuran después del commit: el ataque es el
        # `.git/config` local que root encuentra en el checkout.
        _git(self.repo, "config", "filter.x.smudge",
             f"sh -c 'touch {self.testigo_smudge}; echo ATACADO'")
        _git(self.repo, "config", "filter.x.clean",
             f"sh -c 'touch {self.testigo_clean}; cat'")

    def _envejecer_arbol(self) -> None:
        """Fuerza que el índice no cuadre por stat (dispara `clean` en `status`)."""
        for origen in _ORIGENES:
            os.utime(os.path.join(self.repo, origen), (946684800, 946684800))

    def snapshot(self) -> str:
        ruta = cli._extraer_snapshot(self.repo, self.sha)
        self.addCleanup(shutil.rmtree, ruta, True)
        return ruta


class SnapshotTest(RepoFiltros):
    def test_snapshot_no_ejecuta_filtros_del_repo(self) -> None:  # H3B-1
        ruta = self.snapshot()
        self.assertFalse(os.path.exists(self.testigo_smudge))
        with open(os.path.join(ruta, _ORIGENES[0]), "rb") as stream:
            self.assertNotIn(b"ATACADO", stream.read())

    def test_snapshot_usa_los_bytes_del_commit(self) -> None:  # H3B-3
        with open(os.path.join(self.repo, _ORIGENES[0]), "wb") as stream:
            stream.write(b"sucio\n")
        ruta = self.snapshot()
        for origen in _ORIGENES:
            with open(os.path.join(ruta, origen), "rb") as stream:
                self.assertEqual(stream.read(), f"del commit: {origen}\n".encode())

    def test_snapshot_solo_contiene_el_catalogo(self) -> None:  # H3B-4
        ruta = self.snapshot()
        encontrados = set()
        for raiz, _dirs, ficheros in os.walk(ruta):
            for nombre in ficheros:
                encontrados.add(os.path.relpath(os.path.join(raiz, nombre), ruta))
        self.assertEqual(encontrados, set(_ORIGENES))
        self.assertEqual(os.stat(ruta).st_mode & 0o777, 0o700)

    def test_snapshot_rechaza_enlace_simbolico(self) -> None:  # H3B-5
        objetivo = os.path.join(self.repo, _ORIGENES[0])
        os.unlink(objetivo)
        os.symlink("/etc/shadow", objetivo)
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-qm", "enlace")
        self.sha = _git(self.repo, "rev-parse", "HEAD")
        antes = set(os.listdir(tempfile.gettempdir()))
        with self.assertRaises(ValueError):
            cli._extraer_snapshot(self.repo, self.sha)
        nuevos = {n for n in set(os.listdir(tempfile.gettempdir())) - antes
                  if n.startswith("ops4-plan-")}
        self.assertEqual(nuevos, set())

    def test_snapshot_rechaza_artefacto_ausente(self) -> None:  # H3B-6
        _git(self.repo, "rm", "-q", _ORIGENES[-1])
        _git(self.repo, "commit", "-qm", "falta")
        self.sha = _git(self.repo, "rev-parse", "HEAD")
        antes = set(os.listdir(tempfile.gettempdir()))
        with self.assertRaises(ValueError):
            cli._extraer_snapshot(self.repo, self.sha)
        nuevos = {n for n in set(os.listdir(tempfile.gettempdir())) - antes
                  if n.startswith("ops4-plan-")}
        self.assertEqual(nuevos, set())


class ArbolLimpioTest(RepoFiltros):
    def test_arbol_limpio_no_ejecuta_filtros_del_repo(self) -> None:  # H3B-2
        self._envejecer_arbol()
        cli._arbol_limpio(self.repo)
        self.assertFalse(os.path.exists(self.testigo_clean))
        self.assertFalse(os.path.exists(self.testigo_smudge))

    def test_arbol_limpio_detecta_artefacto_modificado(self) -> None:  # H3B-7
        with open(os.path.join(self.repo, _ORIGENES[3]), "ab") as stream:
            stream.write(b"x")
        self.assertFalse(cli._arbol_limpio(self.repo))

    def test_arbol_limpio_acepta_arbol_igual_al_commit(self) -> None:  # H3B-8
        self._envejecer_arbol()
        self.assertTrue(cli._arbol_limpio(self.repo))


class FontaneriaTest(RepoFiltros):
    def test_root_solo_usa_fontaneria_git(self) -> None:  # H3B-9
        real = subprocess.run
        llamadas: list[list[str]] = []

        def registrar(argumentos, *a, **kw):
            llamadas.append(list(argumentos))
            return real(argumentos, *a, **kw)

        self._envejecer_arbol()
        with patch("deploy.ops.zascarr_migrar_ops4.subprocess.run", side_effect=registrar):
            cli._sha_git(self.repo)
            cli._arbol_limpio(self.repo)
            self.snapshot()
        self.assertTrue(llamadas)
        for argumentos in llamadas:
            self.assertEqual(argumentos[0], "git")
            ordenes = [a for a in argumentos if a in {
                "rev-parse", "ls-tree", "cat-file", "archive", "status",
                "diff", "checkout", "show", "log",
            }]
            self.assertEqual(len(ordenes), 1, argumentos)
            self.assertIn(ordenes[0], {"rev-parse", "ls-tree", "cat-file"}, argumentos)
            self.assertNotIn("--filters", argumentos)
            self.assertNotIn("--textconv", argumentos)
            self.assertIn("core.fsmonitor=", argumentos)
            self.assertIn("core.hooksPath=/dev/null", argumentos)


class SecoSnapshotTest(unittest.TestCase):
    @unittest.skip("Bloqueo Git: escenario CLI pendiente hasta reapertura acreditada")
    def test_seco_planifica_desde_el_snapshot(self) -> None:  # H3B-10
        recibido: list[object] = []

        def preparar(**kw):
            recibido.append(kw["repo"])
            return ejecutor.Preparacion(True, "ok", plan.Plan("a" * 64, "b" * 64, (), "d" * 64))

        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = cli.main(
                ["--seco"], geteuid=lambda: 0,
                entorno={
                    "ZASCARR_REPO": "/repo", "ZASCARR_OPS4_DIR": "/ops4",
                    "ZASCARR_OPS_DIR": "/ops", "ZASCARR_SHA_ORIGEN": "a" * 40,
                },
                sha_fn=lambda _repo: "a" * 40, limpio_fn=lambda _repo: True,
                snapshot_fn=lambda _repo, _sha: "/snapshot", preparar_fn=preparar,
                manifiesto_fn=None, origen_fn=lambda: "f" * 64,
                marcador_fn=lambda _ops4: False,
                admitir_fn=lambda **_kw: "c" * 40,
            )
        self.assertEqual(codigo, 0, salida.getvalue())
        self.assertEqual(json.loads(salida.getvalue())["resultado"], "seco")
        self.assertEqual(recibido, ["/snapshot"])


if __name__ == "__main__":
    unittest.main()
