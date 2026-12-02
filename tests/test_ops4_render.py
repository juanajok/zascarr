"""Renderizado de unidades OPS4."""

from __future__ import annotations

import unittest

from deploy.ops import render_ops4 as render

VALORES = {
    "@ZASCARR_DATA_DIR@": "/var/lib/zascarr",
    "@REPO@": "/srv/zascarr",
    "@BACKUP_DIR@": "/var/backups/zascarr/postgres",
    "@GRUPO@": "zascarr",
}


class RenderTest(unittest.TestCase):
    def test_sustituye_los_cuatro_marcadores(self) -> None:
        salida = render.renderizar(
            b"a=@REPO@ b=@ZASCARR_DATA_DIR@ c=@BACKUP_DIR@ d=@GRUPO@", VALORES
        )
        self.assertEqual(
            salida,
            b"a=/srv/zascarr b=/var/lib/zascarr "
            b"c=/var/backups/zascarr/postgres d=zascarr",
        )

    def test_marcador_sobrante_falla(self) -> None:
        with self.assertRaises(ValueError):
            render.renderizar(b"@OTRO@", VALORES)

    def test_faltan_valores(self) -> None:
        with self.assertRaises(ValueError):
            render.renderizar(b"x", {"@REPO@": "/srv/zascarr"})

    def test_ruta_relativa_o_con_salto_falla(self) -> None:
        for clave in ("@REPO@", "@ZASCARR_DATA_DIR@", "@BACKUP_DIR@"):
            valores = dict(VALORES)
            valores[clave] = "relativa"
            with self.subTest(clave=clave), self.assertRaises(ValueError):
                render.renderizar(b"x", valores)
            valores[clave] = "/a\nb"
            with self.subTest(clave=clave), self.assertRaises(ValueError):
                render.renderizar(b"x", valores)

    def test_rutas_con_sintaxis_de_systemd_o_ambiguas_se_rechazan(self) -> None:
        for clave in ("@REPO@", "@ZASCARR_DATA_DIR@", "@BACKUP_DIR@"):
            for ruta in ("/tmp/%n", "/tmp/a b", "/tmp/a\\rb", "/tmp/../b", "//tmp/b"):
                with self.subTest(clave=clave, ruta=ruta), self.assertRaises(ValueError):
                    render.renderizar(b"x", {**VALORES, clave: ruta})

    def test_grupo_invalido_o_no_utf8(self) -> None:
        valores = dict(VALORES)
        valores["@GRUPO@"] = "dos palabras"
        with self.assertRaises(ValueError):
            render.renderizar(b"x", valores)
        with self.assertRaises(ValueError):
            render.renderizar(b"\xff", VALORES)


if __name__ == "__main__":
    unittest.main()
