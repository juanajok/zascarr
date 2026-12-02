#!/usr/bin/python3 -I
"""Diagnóstico del cierre de admisión OPS4; reapertura con efectos desactivada.

Comando de operador, solo root y nunca automático. `--seco` toma los cerrojos
existentes o los crea y valida el marcador sin retirarlo. `--si` se rechaza
mientras no haya una recuperación de migración aprobada.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import stat
import sys

try:  # importado como paquete (pruebas, `python -m`)
    from .admision_ops4 import (
        AdmisionCerradaError,
        ResultadoCierre,
        leer_cierre_durable,
        liberar_admision,
        retirar_cierre_durable,
        tomar_admision,
    )
except ImportError:  # instalado como script suelto en /usr/local/lib/zascarr
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from admision_ops4 import (  # noqa: E402
        AdmisionCerradaError,
        ResultadoCierre,
        leer_cierre_durable,
        liberar_admision,
        retirar_cierre_durable,
        tomar_admision,
    )

RUTA_CERROJO = "/run/zascarr-ops.lock"
OPS4_POR_DEFECTO = "/var/lib/zascarr/ops4"
_ID = re.compile(r"[0-9a-f]{32}\Z")


class _UsoInvalidoError(Exception):
    """Argumentos inválidos sin imprimir texto de argparse."""


class _CerrojoNoDisponibleError(Exception):
    """El cerrojo de operaciones no se puede abrir o acreditar."""


class _Parser(argparse.ArgumentParser):
    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(**kwargs)

    def error(self, message: str) -> None:  # noqa: N802 — API de argparse
        raise _UsoInvalidoError(message)


def _emitir(codigo: int, resultado: str, motivo: str, id_: str | None) -> int:
    print(
        json.dumps(
            {"version": 1, "codigo": codigo, "resultado": resultado,
             "motivo": motivo, "id": id_},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
    )
    return codigo


def _parser() -> _Parser:
    cli = _Parser(prog="zascarr-reabrir-admision-ops4")
    cli.add_argument("--id", required=True)
    grupo = cli.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--seco", action="store_true")
    grupo.add_argument("--si", action="store_true")
    return cli


def _normalizar(argumentos: list[str]) -> list[str]:
    salida: list[str] = []
    for argumento in argumentos:
        if argumento.startswith("--id="):
            salida.extend(("--id", argumento[len("--id="):]))
        else:
            salida.append(argumento)
    return salida


def _tomar_cerrojo(ruta: str) -> int | None:
    """Devuelve el descriptor, `None` si está ocupado; eleva si no se acredita."""
    try:
        fd = os.open(
            ruta, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
        )
    except OSError as exc:
        raise _CerrojoNoDisponibleError from exc
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise _CerrojoNoDisponibleError
        os.fchmod(fd, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return None
    except BaseException:
        os.close(fd)
        raise
    return fd


def _rutas(entorno: dict[str, str]) -> tuple[str, str] | None:
    ops4 = entorno.get("ZASCARR_OPS4_DIR") or OPS4_POR_DEFECTO
    if not os.path.isabs(ops4):
        return None
    if entorno.get("ZASCARR_PRUEBAS") == "1" and entorno.get("OPS_LOCK_FILE"):
        cerrojo = entorno["OPS_LOCK_FILE"]
        if not os.path.isabs(cerrojo):
            return None
    else:
        cerrojo = RUTA_CERROJO
    return ops4, cerrojo


def _ejecutar(args, rutas: tuple[str, str], uid: int, gid: int) -> int:
    ops4, ruta_cerrojo = rutas
    ruta_admision = os.path.join(ops4, "admision.lock")
    try:
        fd_operaciones = _tomar_cerrojo(ruta_cerrojo)
    except _CerrojoNoDisponibleError:
        return _emitir(69, "rechazado", "cerrojo", args.id)
    if fd_operaciones is None:
        return _emitir(75, "rechazado", "cerrojo", args.id)
    try:
        try:
            fd_admision = tomar_admision(
                ruta_admision, permitir_cierre=True,
                uid_esperado=uid, gid_esperado=gid,
            )
        except (AdmisionCerradaError, OSError, ValueError):
            return _emitir(69, "rechazado", "admision", args.id)
        if fd_admision is None:
            return _emitir(75, "rechazado", "admision", args.id)
        try:
            try:
                dir_fd = os.open(
                    ops4,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                )
            except OSError:
                return _emitir(69, "rechazado", "directorio", args.id)
            try:
                try:
                    cierre = leer_cierre_durable(dir_fd, uid, gid)
                except (OSError, ValueError):
                    return _emitir(65, "rechazado", "marcador", args.id)
                if cierre is None:
                    return _emitir(65, "rechazado", "ausente", args.id)
                if cierre["id"] != args.id:
                    return _emitir(65, "rechazado", "ajeno", args.id)
                if args.seco:
                    return _emitir(0, "seco", "ok", args.id)
                try:
                    resultado = retirar_cierre_durable(
                        dir_fd, args.id, uid_esperado=uid, gid_esperado=gid
                    )
                except (OSError, ValueError):
                    return _emitir(65, "rechazado", "marcador", args.id)
                if resultado is ResultadoCierre.OK:
                    return _emitir(0, "hecho", "ok", args.id)
                if resultado is ResultadoCierre.INCIERTO:
                    return _emitir(70, "incierto", "publicacion", args.id)
                return _emitir(65, "rechazado", "datos", args.id)
            finally:
                os.close(dir_fd)
        finally:
            liberar_admision(fd_admision)
    finally:
        os.close(fd_operaciones)


def main(
    argv: list[str] | None = None,
    *,
    geteuid=os.geteuid,
    entorno: dict[str, str] | None = None,
    uid_esperado: int = 0,
    gid_esperado: int = 0,
) -> int:
    """Punto de entrada; devuelve el código de salida cerrado."""
    argumentos = _normalizar(list(sys.argv[1:] if argv is None else argv))
    datos_entorno = dict(os.environ if entorno is None else entorno)
    if "-h" in argumentos or "--help" in argumentos:
        print(_parser().format_help(), end="")
        return 0
    try:
        if argumentos.count("--id") != 1:
            raise _UsoInvalidoError("--id debe aparecer una sola vez")
        args = _parser().parse_args(argumentos)
    except (_UsoInvalidoError, SystemExit):
        return _emitir(64, "rechazado", "uso", None)
    if geteuid() != 0:
        return _emitir(77, "rechazado", "root", None)
    if _ID.fullmatch(args.id) is None:
        return _emitir(64, "rechazado", "uso", None)
    if args.si:
        # Una instalación interrumpida puede estar mezclada: no retirar D3
        # hasta disponer de una recuperación acreditada y revisada.
        return _emitir(70, "rechazado", "reapertura_no_disponible", args.id)
    rutas = _rutas(datos_entorno)
    if rutas is None:
        return _emitir(64, "rechazado", "uso", None)
    try:
        return _ejecutar(args, rutas, uid_esperado, gid_esperado)
    except Exception:  # noqa: BLE001 — nunca se presenta una duda como éxito
        return _emitir(70, "incierto", "interno", args.id)


if __name__ == "__main__":
    sys.exit(main())
