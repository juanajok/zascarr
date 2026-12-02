"""Plan de sustitución OPS4: identidad, shim y artefactos (árbol temporal)."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from deploy.ops import identidad_ops4 as identidad
from deploy.ops import plan_ops4 as plan


class PlanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.raiz = Path(self.temp.name)
        for indice, artefacto in enumerate(identidad.ARTEFACTOS):
            ruta = self.raiz / artefacto.origen
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(f"contenido-{indice}\n".encode())

    def test_plan_excluye_el_shim(self) -> None:
        resultado = plan.planificar(self.raiz)
        self.assertEqual(len(resultado.sustituciones), len(identidad.ARTEFACTOS) - 1)
        destinos = {s.destino for s in resultado.sustituciones}
        self.assertNotIn(plan.SHIM_DESTINO, destinos)
        self.assertRegex(resultado.identidad, r"^[0-9a-f]{64}$")
        self.assertRegex(resultado.shim, r"^[0-9a-f]{64}$")

    def test_identidad_de_generacion_deriva_del_catalogo(self) -> None:
        resultado = plan.planificar(self.raiz)
        hashes = identidad.calcular(self.raiz)
        self.assertEqual(resultado.identidad_generacion, identidad.generacion(hashes))
        self.assertRegex(resultado.identidad_generacion, r"^[0-9a-f]{64}$")
        self.assertNotEqual(resultado.identidad, resultado.identidad_generacion)

    def test_generacion_cambia_si_cambia_un_artefacto(self) -> None:
        primera = plan.planificar(self.raiz).identidad_generacion
        artefacto = identidad.ARTEFACTOS[1]
        (self.raiz / artefacto.origen).write_bytes(b"distinto")
        self.assertNotEqual(primera, plan.planificar(self.raiz).identidad_generacion)

    def test_shim_es_el_hash_del_origen(self) -> None:
        shim = next(a for a in identidad.ARTEFACTOS if a.destino == plan.SHIM_DESTINO)
        esperado = hashlib.sha256((self.raiz / shim.origen).read_bytes()).hexdigest()
        self.assertEqual(plan.planificar(self.raiz).shim, esperado)

    def test_identidad_es_determinista(self) -> None:
        primera = plan.planificar(self.raiz)
        segunda = plan.planificar(self.raiz)
        self.assertEqual(primera, segunda)

    def test_modos_y_hashes_de_cada_sustitucion(self) -> None:
        resultado = plan.planificar(self.raiz)
        por_destino = {a.destino: a for a in identidad.ARTEFACTOS}
        for sustitucion in resultado.sustituciones:
            artefacto = por_destino[sustitucion.destino]
            self.assertEqual(sustitucion.modo, artefacto.modo)
            self.assertEqual(
                sustitucion.sha256,
                hashlib.sha256((self.raiz / artefacto.origen).read_bytes()).hexdigest(),
            )

    def test_renderiza_unidades_antes_de_hashear(self) -> None:
        shim = next(a for a in identidad.ARTEFACTOS if a.destino == plan.SHIM_DESTINO)
        (self.raiz / shim.origen).write_bytes(b"ExecStart=@REPO@/entrada\n")
        render = {
            "@ZASCARR_DATA_DIR@": str(self.raiz),
            "@REPO@": str(self.raiz),
            "@BACKUP_DIR@": str(self.raiz),
            "@GRUPO@": "zascarr",
        }
        resultado = plan.planificar(self.raiz, render=render)
        esperado = hashlib.sha256(
            f"ExecStart={self.raiz}/entrada\n".encode()
        ).hexdigest()
        self.assertEqual(resultado.shim, esperado)
        sustitucion = next(
            s for s in resultado.sustituciones if s.origen.endswith(".socket")
        )
        self.assertNotIn(b"@", sustitucion.contenido)

    def test_falta_el_shim_falla(self) -> None:
        shim = next(a for a in identidad.ARTEFACTOS if a.destino == plan.SHIM_DESTINO)
        (self.raiz / shim.origen).unlink()
        with self.assertRaises(OSError):
            plan.planificar(self.raiz)


if __name__ == "__main__":
    unittest.main()
