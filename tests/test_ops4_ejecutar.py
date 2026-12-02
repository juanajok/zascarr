"""Ejecutor M1–M8 con servicios falsos; no toca systemd ni el host."""

from __future__ import annotations

import os
import tempfile
import unittest
from dataclasses import replace

from deploy.ops import ejecutor_ops4 as ejecutor
from deploy.ops import plan_ops4 as plan
from deploy.ops import verificacion_ops4 as verificacion


def plan_falso() -> plan.Plan:
    return plan.Plan(
        "a" * 64,
        "b" * 64,
        (plan.Sustitucion("origen", "/destino/x", 0o644, "c" * 64),),
        "d" * 64,
    )


class Falso:
    def __init__(self, **fallos):
        self.fallos = fallos
        self.llamadas: list[str] = []
        self.registros: list[str] = []
        self.cierres: list[str] = []
        self.liberados: list[str] = []
        self.sustituciones = 0
        self.base_fd = os.open(tempfile.mkdtemp(), os.O_RDONLY | os.O_DIRECTORY)

    def planificar(self, _repo):
        self.llamadas.append("planificar")
        return plan_falso()

    def verificar_estado(self):
        self.llamadas.append("estado")
        if self.fallos.get("estado"):
            return verificacion.Informe(False, "unidad_activa")
        return verificacion.Informe(True, "ok")

    def tomar_ops(self, _ruta):
        self.llamadas.append("ops")
        return None if self.fallos.get("ops") else 1

    def liberar_ops(self, _fd):
        self.liberados.append("ops")

    def tomar_admision(self, _ruta, **_kw):
        self.llamadas.append("admision")
        return None if self.fallos.get("admision") else 2

    def liberar_admision(self, _fd):
        self.liberados.append("admision")

    def abrir_dir(self, _ruta):
        self.llamadas.append("abrir")
        return os.dup(self.base_fd)

    def escribir_cierre(self, _fd, _id, _epoch):
        self.cierres.append("escribir")
        return "invalido" if self.fallos.get("cierre") else "ok"

    def retirar_cierre(self, _fd, _id):
        self.cierres.append("retirar")
        return "inc" if self.fallos.get("retirar") else "ok"

    def escribir_registro(self, _dir, datos, **_kw):
        self.registros.append(datos["fase"])
        return "ok"

    def neutralizar(self, **_kw):
        self.llamadas.append("neutralizar")
        if self.fallos.get("neutralizar"):
            return verificacion.Informe(False, "identidad")
        return verificacion.Informe(True, "ok")

    def leer_origen(self, _repo, _origen):
        return b"contenido"

    def sustituir(self, _dir, _nombre, _contenido, **_kw):
        self.sustituciones += 1
        self.llamadas.append("sustituir")
        if self.fallos.get("sustituir_excepcion"):
            raise OSError("disco lleno")
        return "invalido" if self.fallos.get("sustituir") else "ok"

    def daemon_reload(self):
        self.llamadas.append("reload")
        return (1, "") if self.fallos.get("reload") else (0, "")

    def verificar(self, **_kw):
        self.llamadas.append("verificar")
        if self.fallos.get("verificar"):
            return verificacion.Informe(False, "hash")
        return verificacion.Informe(True, "ok")

    def ahora(self):
        return 1000


def servicios(falso: Falso, b1=None, revalidar=None) -> ejecutor.Servicios:
    return ejecutor.Servicios(
        planificar=falso.planificar,
        verificar_estado=falso.verificar_estado,
        tomar_ops=falso.tomar_ops,
        liberar_ops=falso.liberar_ops,
        tomar_admision=falso.tomar_admision,
        liberar_admision=falso.liberar_admision,
        abrir_dir=falso.abrir_dir,
        escribir_cierre=falso.escribir_cierre,
        retirar_cierre=falso.retirar_cierre,
        escribir_registro=falso.escribir_registro,
        neutralizar=falso.neutralizar,
        sustituir=falso.sustituir,
        verificar=falso.verificar,
        daemon_reload=falso.daemon_reload,
        leer_origen=falso.leer_origen,
        ahora=falso.ahora,
        leer_estado_b1=b1 if b1 is not None else lambda: None,
        revalidar_cerrojos=revalidar if revalidar is not None else lambda: None,
        leer_registro=lambda _fd: None,
        instalar_guarda=lambda: type("G", (), {"ok": True})(),
        verificar_guarda=lambda: True,
        verificar_origen=lambda: True,
    )


def ejecutar(falso: Falso, **kw):
    opciones = dict(
        repo="/repo", ops4_dir="/ops4", ruta_cerrojo="/run/x",
        plan=plan_falso(), sha_origen="d" * 40, permitir_efectos=True,
        svc=servicios(falso), id_="e" * 32, epoch=1000, uid=1000, gid=1000,
        sha256_manifiesto="f" * 64,
    )
    opciones.update(kw)
    return ejecutor.ejecutar(**opciones)


class EjecutarTest(unittest.TestCase):
    def test_seco_no_hace_nada(self) -> None:
        falso = Falso()
        salida = ejecutar(falso, permitir_efectos=False)
        self.assertEqual(salida, ejecutor.Salida(0, "seco", "ok", "preparada"))
        self.assertEqual(falso.llamadas, [])
        self.assertEqual(falso.registros, [])
        self.assertEqual(falso.cierres, [])

    def test_rechaza_controles_ausentes_antes_de_cualquier_efecto(self) -> None:
        for nombre in (
            "leer_estado_b1", "revalidar_cerrojos", "leer_registro",
            "instalar_guarda", "verificar_guarda", "verificar_origen",
        ):
            for valor in (None, True, "control"):
                with self.subTest(control=nombre, valor=valor):
                    falso = Falso()
                    svc = replace(servicios(falso), **{nombre: valor})
                    salida = ejecutar(falso, svc=svc)
                    self.assertEqual(
                        salida, ejecutor.Salida(70, "rechazado", "controles", "preparada"),
                    )
                    self.assertEqual(falso.llamadas, [])
                    self.assertEqual(falso.cierres, [])
                    self.assertEqual(falso.registros, [])
                    seco = ejecutar(falso, svc=svc, permitir_efectos=False)
                    self.assertEqual(seco, ejecutor.Salida(0, "seco", "ok", "preparada"))
                    self.assertEqual(falso.llamadas, [])
                    self.assertEqual(falso.cierres, [])
                    self.assertEqual(falso.registros, [])

    def test_exito_completo(self) -> None:
        falso = Falso()
        salida = ejecutar(falso)
        self.assertEqual(salida, ejecutor.Salida(0, "hecho", "ok", "migrada"))
        self.assertEqual(
            falso.registros,
            ["cerrando", "neutralizando", "sustituyendo", "verificando", "migrada"],
        )
        self.assertEqual(falso.cierres, ["escribir", "retirar"])
        self.assertEqual(falso.liberados, ["admision", "ops"])
        self.assertEqual(falso.sustituciones, 1)
        self.assertEqual(falso.llamadas[-2:], ["reload", "verificar"])

    def test_fallo_publicacion_final_no_afirma_fase_persistida(self) -> None:
        falso = Falso()

        def escribir(_dir, datos, **_kw):
            if datos["fase"] == "migrada":
                raise OSError("resultado durable desconocido")
            return falso.escribir_registro(_dir, datos, **_kw)

        salida = ejecutar(falso, svc=replace(servicios(falso), escribir_registro=escribir))
        self.assertEqual(salida, ejecutor.Salida(70, "incierta", "registro", None))
        self.assertEqual(falso.registros[-1], "verificando")
        self.assertEqual(falso.cierres, ["escribir", "retirar"])
        self.assertEqual(falso.liberados, ["admision", "ops"])

    def test_fallo_al_anotar_incierta_no_afirma_fase_persistida(self) -> None:
        for modo in ("error", "excepcion"):
            with self.subTest(modo=modo):
                falso = Falso(neutralizar=True)

                def escribir(_dir, datos, modo=modo, falso=falso, **_kw):
                    if datos["fase"] == "incierta":
                        if modo == "excepcion":
                            raise OSError("resultado durable desconocido")
                        return "invalido"
                    return falso.escribir_registro(_dir, datos, **_kw)

                svc = replace(servicios(falso), escribir_registro=escribir)
                salida = ejecutar(falso, svc=svc)
                self.assertEqual(salida, ejecutor.Salida(70, "incierta", "identidad", None))
                self.assertEqual(falso.registros[-1], "neutralizando")
                self.assertEqual(falso.cierres, ["escribir"])
                self.assertEqual(falso.liberados, ["admision", "ops"])

    def test_ops_ocupado(self) -> None:
        falso = Falso(ops=True)
        salida = ejecutar(falso)
        self.assertEqual(salida.codigo, 75)
        self.assertEqual(falso.cierres, [])
        self.assertEqual(falso.registros, [])

    def test_admision_ocupada(self) -> None:
        falso = Falso(admision=True)
        salida = ejecutar(falso)
        self.assertEqual(salida.codigo, 75)
        self.assertEqual(falso.liberados, ["ops"])

    def test_guarda_se_instala_y_verifica_antes_de_sustituir(self) -> None:
        falso = Falso()
        orden = []
        svc = replace(
            servicios(falso),
            instalar_guarda=lambda: (
                orden.append("instalar") or type("G", (), {"ok": True})()
            ),
            verificar_guarda=lambda: orden.append("verificar") or True,
        )
        salida = ejecutar(falso, svc=svc)
        self.assertEqual(salida.codigo, 0)
        self.assertEqual(orden, ["instalar", "verificar", "verificar"])
        self.assertGreaterEqual(falso.sustituciones, 1)

    def test_reload_fallido_antes_de_d3_no_publica_cierre(self) -> None:
        falso = Falso(reload=True)
        verificaciones = []
        svc = replace(
            servicios(falso),
            instalar_guarda=lambda: type("G", (), {"ok": True})(),
            verificar_guarda=lambda: verificaciones.append(True) or True,
        )
        salida = ejecutar(falso, svc=svc)
        self.assertEqual(salida, ejecutor.Salida(70, "incierta", "guarda", "preparada"))
        self.assertEqual(falso.cierres, [])
        self.assertEqual(falso.registros, [])
        self.assertEqual(falso.sustituciones, 0)
        self.assertEqual(verificaciones, [])
        self.assertEqual(falso.liberados, ["admision", "ops"])

    def test_guarda_falla_tras_reload_conserva_cierre(self) -> None:
        for falla_con_excepcion in (False, True):
            with self.subTest(excepcion=falla_con_excepcion):
                falso = Falso()
                llamadas = iter((True, False))

                def verificar(llamadas=llamadas, falla_con_excepcion=falla_con_excepcion):
                    resultado = next(llamadas)
                    if not resultado and falla_con_excepcion:
                        raise OSError("guarda ilegible")
                    return resultado

                svc = replace(
                    servicios(falso),
                    instalar_guarda=lambda: type("G", (), {"ok": True})(),
                    verificar_guarda=verificar,
                )
                salida = ejecutar(falso, svc=svc)
                self.assertEqual(salida.codigo, 70)
                self.assertEqual(salida.motivo, "guarda")
                self.assertEqual(falso.cierres, ["escribir"])
                self.assertEqual(falso.registros[-1], "incierta")
                self.assertIn("reload", falso.llamadas)
                self.assertNotIn("verificar", falso.llamadas)

    def test_fallo_de_guarda_deja_incierta_sin_sustituir(self) -> None:
        falso = Falso()
        svc = replace(
            servicios(falso),
            instalar_guarda=lambda: type("G", (), {"ok": False})(),
            verificar_guarda=lambda: True,
        )
        salida = ejecutar(falso, svc=svc)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "guarda")
        self.assertEqual(falso.sustituciones, 0)
        self.assertEqual(falso.registros, [])

    def test_origen_cambia_tras_cierre_deja_incierta(self) -> None:
        falso = Falso()
        llamadas = iter((True, False))
        svc = replace(servicios(falso), verificar_origen=lambda: next(llamadas))
        salida = ejecutar(falso, svc=svc)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "origen")
        self.assertEqual(falso.cierres, ["escribir"])
        self.assertEqual(falso.registros[-1], "incierta")
        self.assertEqual(falso.sustituciones, 0)

    def test_origen_no_admitido_bajo_cerrojos_no_migra(self) -> None:
        falso = Falso()
        svc = replace(servicios(falso), verificar_origen=lambda: False)
        salida = ejecutar(falso, svc=svc)
        self.assertEqual(salida.codigo, 65)
        self.assertEqual(salida.motivo, "origen_no_admitido")
        self.assertEqual(falso.cierres, [])
        self.assertEqual(falso.registros, [])

    def test_rechazos_tempranos_cierran_descriptor_de_directorio(self) -> None:
        for caso in ("origen", "registro", "guarda"):
            with self.subTest(caso=caso):
                falso = Falso()
                descriptores = []

                def abrir(ruta, falso=falso, descriptores=descriptores):
                    descriptor = falso.abrir_dir(ruta)
                    descriptores.append(descriptor)
                    return descriptor

                svc = replace(servicios(falso), abrir_dir=abrir)
                if caso == "origen":
                    svc = replace(svc, verificar_origen=lambda: False)
                elif caso == "registro":
                    svc = replace(svc, leer_registro=lambda _fd: {"fase": "migrada"})
                else:
                    svc = replace(svc, instalar_guarda=lambda: None)
                self.assertNotEqual(ejecutar(falso, svc=svc).codigo, 0)
                self.assertEqual(len(descriptores), 1)
                with self.assertRaises(OSError):
                    os.fstat(descriptores[0])
                self.assertEqual(falso.liberados, ["admision", "ops"])

    def test_registro_aparece_bajo_cerrojos_no_migra(self) -> None:
        falso = Falso()
        svc = replace(
            servicios(falso), leer_registro=lambda _fd: {"fase": "migrada"},
        )
        salida = ejecutar(falso, svc=svc)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "reentrada")
        self.assertEqual(falso.cierres, [])
        self.assertEqual(falso.registros, [])

    def test_fallo_cierre_no_anota(self) -> None:
        falso = Falso(cierre=True)
        salida = ejecutar(falso)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(falso.registros, [])
        self.assertEqual(falso.liberados, ["admision", "ops"])

    def test_fallo_neutralizar_deja_incierta(self) -> None:
        falso = Falso(neutralizar=True)
        salida = ejecutar(falso)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "identidad")
        self.assertEqual(falso.registros[-1], "incierta")
        self.assertEqual(falso.sustituciones, 0)
        self.assertEqual(falso.cierres, ["escribir"])

    def test_fallo_sustituir_detiene(self) -> None:
        falso = Falso(sustituir=True)
        salida = ejecutar(falso)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(falso.sustituciones, 1)
        self.assertEqual(falso.registros[-1], "incierta")
        self.assertEqual(falso.llamadas.count("reload"), 1)

    def test_sustituir_lanza_deja_incierta(self) -> None:
        falso = Falso(sustituir_excepcion=True)
        salida = ejecutar(falso)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "sustitucion")
        self.assertEqual(falso.registros[-1], "incierta")
        self.assertEqual(falso.llamadas.count("reload"), 1)

    def test_cerrojo_reemplazado_aborta(self) -> None:
        falso = Falso()

        def falla():
            raise OSError("inodo cambiado")

        svc = servicios(falso, revalidar=falla)
        salida = ejecutar(falso, svc=svc)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "cerrojo")
        self.assertEqual(falso.registros[-1], "incierta")
        self.assertEqual(falso.sustituciones, 0)

    def test_b1_activo_bajo_los_cerrojos(self) -> None:
        falso = Falso()
        svc = servicios(falso, b1=lambda: {"estado": "en_curso"})
        salida = ejecutar(falso, svc=svc)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "b1")
        self.assertEqual(falso.registros[-1], "incierta")
        self.assertEqual(falso.sustituciones, 0)

    def test_contenido_no_coincide_con_su_hash(self) -> None:
        malo = plan.Plan(
            "a" * 64, "b" * 64,
            (plan.Sustitucion("origen", "/destino/x", 0o644, "c" * 64, b"x"),),
            "d" * 64,
        )
        falso = Falso()
        falso.planificar = lambda _repo, **_kw: malo
        salida = ejecutar(falso, plan=malo, svc=servicios(falso))
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "origen")
        self.assertEqual(falso.sustituciones, 0)

    def test_verificacion_falla(self) -> None:
        falso = Falso(verificar=True)
        salida = ejecutar(falso)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "hash")
        self.assertEqual(falso.registros[-1], "incierta")

    def test_reapertura_falla_tras_verificar(self) -> None:
        falso = Falso(retirar=True)
        salida = ejecutar(falso)
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(salida.motivo, "reapertura")
        self.assertEqual(falso.registros[-2:], ["verificando", "incierta"])
        self.assertIn("retirar", falso.cierres)

    def test_sha_o_id_invalidos_no_tocan_nada(self) -> None:
        falso = Falso()
        for kw in ({"sha_origen": "x"}, {"id_": "Z" * 32}):
            with self.subTest(kw=kw):
                salida = ejecutar(falso, **kw)
                self.assertEqual(salida.codigo, 64)
                self.assertEqual(falso.llamadas, [])
                self.assertEqual(falso.registros, [])

    def test_plan_cambia_en_revalidacion(self) -> None:
        falso = Falso()
        otro = plan.Plan("f" * 64, "b" * 64, (), "d" * 64)
        falso.planificar = lambda _repo: otro
        salida = ejecutar(falso, svc=servicios(falso))
        self.assertEqual(salida.codigo, 70)
        self.assertEqual(falso.registros[-1], "incierta")


if __name__ == "__main__":
    unittest.main()
