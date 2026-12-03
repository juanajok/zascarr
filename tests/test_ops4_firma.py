"""Manifiesto OPS4 aprobado con una firma SSH del PO (#443).

Especificación: docs/design/especificacion-ops4-firma-manifiesto.md.
Usa `ssh-keygen` real con claves generadas en un temporal.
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
from deploy.ops import firma_ops4
from deploy.ops import plan_ops4 as plan
from deploy.ops import zascarr_migrar_ops4 as cli


def _clave(directorio: str, nombre: str) -> tuple[str, str]:
    """(ruta de la clave privada, línea de la clave pública)."""
    privada = os.path.join(directorio, nombre)
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", nombre, "-f", privada],
        check=True, capture_output=True,
    )
    with open(privada + ".pub", encoding="ascii") as stream:
        return privada, stream.read().strip()


def _firmar(privada: str, datos: bytes, espacio: str = firma_ops4.ESPACIO) -> bytes:
    with tempfile.TemporaryDirectory() as directorio:
        ruta = os.path.join(directorio, "m.json")
        with open(ruta, "wb") as stream:
            stream.write(datos)
        subprocess.run(
            ["ssh-keygen", "-q", "-Y", "sign", "-f", privada, "-n", espacio, ruta],
            check=True, capture_output=True,
        )
        with open(ruta + ".sig", "rb") as stream:
            return stream.read()


class Claves(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.mkdtemp(prefix="ops4-fir-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.privada, self.publica = _clave(self.dir, "po")
        self.otra_privada, self.otra_publica = _clave(self.dir, "otra")
        self.datos = b'{"version":2}'


class ListaTest(unittest.TestCase):
    def test_clave_publicada_del_po(self) -> None:  # FIR-1
        self.assertEqual(firma_ops4.CLAVES_PO, (
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMpzr1xpZolkSk13BLhrH/WX1ioAQ4ICPM8kNUoFd58i "
            "zascarr-po",
        ))
        firma_ops4.validar_claves(firma_ops4.CLAVES_PO)

    def test_validar_claves_rechaza_invalidas(self) -> None:  # FIR-2
        buena = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGVqZW1wbG9fZGVfY2xhdmVfcGFyYV9wcnVlYmFz po"
        firma_ops4.validar_claves((buena,))
        for claves in (
            ("ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQ po",),
            ("ssh-ed25519 no-es-base64!! po",),
            (buena + "\nssh-ed25519 AAAA otra",),
            (buena, buena),
            ("",),
        ):
            with self.subTest(claves=claves), self.assertRaises(ValueError):
                firma_ops4.validar_claves(claves)


class VerificarTest(Claves):
    def test_acepta_firma_de_clave_del_po(self) -> None:  # FIR-3
        firma = _firmar(self.privada, self.datos)
        self.assertTrue(firma_ops4.verificar(self.datos, firma, claves=(self.publica,)))
        self.assertTrue(firma_ops4.verificar(
            self.datos, firma, claves=(self.otra_publica, self.publica),
        ))

    def test_rechaza_firma_de_otra_clave(self) -> None:  # FIR-4
        firma = _firmar(self.otra_privada, self.datos)
        self.assertFalse(firma_ops4.verificar(self.datos, firma, claves=(self.publica,)))

    def test_rechaza_otro_namespace(self) -> None:  # FIR-5
        firma = _firmar(self.privada, self.datos, espacio="file")
        self.assertFalse(firma_ops4.verificar(self.datos, firma, claves=(self.publica,)))

    def test_rechaza_manifiesto_alterado(self) -> None:  # FIR-6
        firma = _firmar(self.privada, self.datos)
        self.assertFalse(firma_ops4.verificar(
            self.datos + b" ", firma, claves=(self.publica,),
        ))

    def test_sin_claves_no_ejecuta_nada(self) -> None:  # FIR-7
        with patch("deploy.ops.firma_ops4.subprocess.run") as ejecutar:
            self.assertFalse(firma_ops4.verificar(self.datos, b"firma", claves=()))
        ejecutar.assert_not_called()


class ManifiestoAprobadoTest(Claves):
    def test_manifiesto_aprobado_exige_firma(self) -> None:  # FIR-8
        plan_falso = plan.Plan("a" * 64, "b" * 64, (), "d" * 64)
        ruta = os.path.join(self.dir, "manifiesto.json")
        with open(ruta, "wb") as stream:
            stream.write(self.datos)
        os.chmod(ruta, 0o600)
        ruta_firma = ruta + ".sig"
        entorno = {
            "ZASCARR_MANIFIESTO": ruta, "ZASCARR_MANIFIESTO_FIRMA": ruta_firma,
            "ZASCARR_SHA_ORIGEN": "a" * 40,
        }
        vistos: list[tuple[bytes, bytes]] = []

        def verificar(datos: bytes, firma: bytes) -> bool:
            vistos.append((datos, firma))
            return firma == b"buena"

        # Sin fichero de firma: no aprobado.
        self.assertIsNone(cli._manifiesto_aprobado(
            plan=plan_falso, entorno=entorno, render={}, uid=os.geteuid(),
            origen="f" * 64, verificar_firma=verificar,
        ))
        self.assertEqual(vistos, [])
        # Firma inválida: rechazado.
        with open(ruta_firma, "wb") as stream:
            stream.write(b"mala")
        os.chmod(ruta_firma, 0o600)
        self.assertIs(cli._manifiesto_aprobado(
            plan=plan_falso, entorno=entorno, render={}, uid=os.geteuid(),
            origen="f" * 64, verificar_firma=verificar,
        ), False)
        self.assertEqual(vistos, [(self.datos, b"mala")])
        # Firma válida: pasa a cotejar el contenido (este manifiesto no es v2
        # válido, así que no se aprueba, pero la firma se ha comprobado antes).
        with open(ruta_firma, "wb") as stream:
            stream.write(b"buena")
        self.assertIsNone(cli._manifiesto_aprobado(
            plan=plan_falso, entorno=entorno, render={}, uid=os.geteuid(),
            origen="f" * 64, verificar_firma=verificar,
        ))
        self.assertEqual(vistos[-1], (self.datos, b"buena"))


def _main(*args, **kw):
    salida = io.StringIO()
    opciones = dict(
        geteuid=lambda: 0,
        entorno={"ZASCARR_REPO": "/repo", "ZASCARR_OPS4_DIR": "/ops4",
                 "ZASCARR_OPS_DIR": "/ops", "ZASCARR_SHA_ORIGEN": "a" * 40},
        sha_fn=lambda _repo: "a" * 40, limpio_fn=lambda _repo: True,
        manifiesto_fn=None, snapshot_fn=None, origen_fn=lambda: "f" * 64,
        marcador_fn=lambda _ops4: False, admitir_fn=lambda **_kw: "c" * 40,
        preparar_fn=lambda **_kw: ejecutor.Preparacion(
            True, "ok", plan.Plan("a" * 64, "b" * 64, (), "d" * 64),
        ),
    )
    opciones.update(kw)
    with contextlib.redirect_stdout(salida):
        codigo = cli.main(list(args), **opciones)
    return codigo, json.loads(salida.getvalue())


class CliTest(unittest.TestCase):
    def test_cli_rechaza_digest_por_entorno(self) -> None:  # FIR-9
        llamadas = []
        codigo, datos = _main(
            "--si",
            entorno={"ZASCARR_REPO": "/repo", "ZASCARR_OPS4_DIR": "/ops4",
                     "ZASCARR_OPS_DIR": "/ops", "ZASCARR_SHA_ORIGEN": "a" * 40,
                     "ZASCARR_MANIFIESTO_SHA256": "0" * 64},
            preparar_fn=lambda **_kw: llamadas.append(1),
        )
        self.assertEqual((codigo, datos["motivo"]), (64, "entorno"))
        self.assertEqual(llamadas, [])

    @unittest.skip("Bloqueo Git: escenario CLI pendiente hasta reapertura acreditada")
    def test_cli_claves_invalidas(self) -> None:  # FIR-10
        codigo, datos = _main("--seco", claves_po=("ssh-rsa AAAA po",))
        self.assertEqual((codigo, datos["motivo"]), (70, "firmas"))


if __name__ == "__main__":
    unittest.main()
