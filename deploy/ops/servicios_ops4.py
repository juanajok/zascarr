"""Cableado real de los servicios del ejecutor OPS4.

Concentra las rutas y las funciones del host para que `ejecutor_ops4` siga
siendo orquestación pura. `ejecutar` se inyecta para las pruebas.
"""
from __future__ import annotations

import os
import stat
import sys
import time
from collections.abc import Callable

try:  # importado como paquete (pruebas, `python -m`)
    from . import (
        admision_ops4,
        cerrojo_ops4,
        guarda_ops4,
        migracion_ops4,
        neutralizar_ops4,
        plan_ops4,
        sustitucion_ops4,
        verificacion_ops4,
    )
    from .ejecutor_ops4 import Servicios
    from .ficheros_ops4 import MAX_FICHERO
    from .systemctl_ops4 import TIEMPO_DAEMON_RELOAD_S, ejecutar_systemctl
except ImportError:  # instalado como script suelto
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    import admision_ops4
    import cerrojo_ops4
    import guarda_ops4
    import migracion_ops4
    import neutralizar_ops4
    import plan_ops4
    import sustitucion_ops4
    import verificacion_ops4
    from ejecutor_ops4 import Servicios
    from ficheros_ops4 import MAX_FICHERO
    from systemctl_ops4 import TIEMPO_DAEMON_RELOAD_S, ejecutar_systemctl


def _leer_origen(repo: str, origen: str) -> bytes:
    ruta = os.path.join(repo, origen)
    fd = os.open(
        ruta, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FICHERO:
            raise ValueError("origen inválido")
        trozos: list[bytes] = []
        total = 0
        while True:
            trozo = os.read(fd, 65536)
            if not trozo:
                break
            total += len(trozo)
            if total > MAX_FICHERO:
                raise ValueError("origen demasiado grande")
            trozos.append(trozo)
        return b"".join(trozos)
    finally:
        os.close(fd)


def crear(
    *,
    repo: str,
    ops4_dir: str,
    ruta_unidad: str,
    uid: int = 0,
    gid: int = 0,
    ejecutar: Callable[[list[str]], tuple[int, str]] = ejecutar_systemctl,
    ahora: Callable[[], int] | None = None,
    render: dict[str, str] | None = None,
    leer_estado_b1: Callable[[], dict | None] | None = None,
    verificar_origen: Callable[[], bool] | None = None,
) -> Servicios:
    """Construye los servicios reales para un ejecutor con efectos."""
    reloj = ahora or (lambda: int(time.time()))
    cerrojos: dict[str, tuple[int, str] | None] = {"ops": None, "adm": None}

    def tomar_ops(ruta: str) -> int | None:
        fd = cerrojo_ops4.tomar(ruta)
        if fd is not None:
            cerrojos["ops"] = (fd, ruta)
        return fd

    def liberar_ops(fd: int) -> None:
        cerrojos["ops"] = None
        cerrojo_ops4.liberar(fd)

    def tomar_admision(ruta: str, **kw):
        fd = admision_ops4.tomar_admision(ruta, permitir_cierre=False, **kw)
        if fd is not None:
            cerrojos["adm"] = (fd, ruta)
        return fd

    def liberar_admision(fd: int) -> None:
        cerrojos["adm"] = None
        admision_ops4.liberar_admision(fd)

    def revalidar_cerrojos() -> None:
        for par in cerrojos.values():
            if par is not None:
                cerrojo_ops4.revalidar(par[0], par[1])

    def abrir_dir(ruta: str) -> int:
        fd = os.open(
            ruta,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        )
        info = os.fstat(fd)
        if info.st_uid != uid or stat.S_IMODE(info.st_mode) != 0o700:
            os.close(fd)
            raise OSError("directorio ops4 no acreditado")
        return fd

    def escribir_cierre(fd: int, id_: str, epoch: int):
        return admision_ops4.escribir_cierre_durable(
            fd, id_, epoch, uid=uid, gid=gid
        )

    def retirar_cierre(fd: int, id_: str):
        return admision_ops4.retirar_cierre_durable(
            fd, id_, uid_esperado=uid, gid_esperado=gid
        )

    marcador = os.path.join(ops4_dir, "admision-cerrada.json")

    def instalar_guarda():
        return guarda_ops4.instalar(uid=uid, gid=gid, marcador=marcador)

    def verificar_guarda():
        return guarda_ops4.verificar(ejecutar, marcador=marcador)

    def leer_registro(directorio):
        return migracion_ops4.leer_fd(directorio, uid=uid, gid=gid)

    def escribir_registro(directorio: str, datos: dict, **kw):
        return migracion_ops4.escribir(
            directorio, datos,
            uid=kw.get("uid", uid), gid=kw.get("gid", gid),
        )

    def neutralizar(**kw):
        return neutralizar_ops4.neutralizar(
            ejecutar=ejecutar, ruta_unidad=ruta_unidad, **kw
        )

    def verificar_estado():
        return verificacion_ops4.verificar_estado(ejecutar=ejecutar)

    def verificar(**kw):
        return verificacion_ops4.verificar(ejecutar=ejecutar, **kw)

    return Servicios(
        planificar=lambda repo: plan_ops4.planificar(repo, render=render),
        verificar_estado=verificar_estado,
        tomar_ops=tomar_ops,
        liberar_ops=liberar_ops,
        tomar_admision=tomar_admision,
        liberar_admision=liberar_admision,
        abrir_dir=abrir_dir,
        escribir_cierre=escribir_cierre,
        retirar_cierre=retirar_cierre,
        escribir_registro=escribir_registro,
        neutralizar=neutralizar,
        sustituir=sustitucion_ops4.sustituir_fichero,
        verificar=verificar,
        daemon_reload=lambda: ejecutar(
            ["daemon-reload"], tiempo=TIEMPO_DAEMON_RELOAD_S
        ),
        leer_origen=_leer_origen,
        ahora=reloj,
        leer_estado_b1=leer_estado_b1,
        revalidar_cerrojos=revalidar_cerrojos,
        leer_registro=leer_registro,
        instalar_guarda=instalar_guarda,
        verificar_guarda=verificar_guarda,
        verificar_origen=verificar_origen,
    )
