#!/usr/bin/python3 -I
"""Ejecutor de migración OPS4 (M0–M8), solo root y nunca automático."""
from __future__ import annotations

import argparse
import atexit
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

try:  # importado como paquete (pruebas, `python -m`)
    from . import (
        archivar_ops4,
        catalogo_ops4,
        cerrojo_ops4,
        ejecutor_ops4,
        manifiesto_ops4,
        migracion_ops4,
        plan_ops4,
        reentrada_ops4,
        servicios_ops4,
        verificacion_ops4,
    )
    from .escritor_estado_actualizar_ops4 import (
        ResultadoLectura,
        leer_estado_estricto,
    )
    from .systemctl_ops4 import ejecutar_systemctl
except ImportError:  # instalado como script suelto
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    import archivar_ops4  # noqa: E402
    import catalogo_ops4  # noqa: E402
    import cerrojo_ops4  # noqa: E402
    import ejecutor_ops4  # noqa: E402
    import manifiesto_ops4  # noqa: E402
    import migracion_ops4  # noqa: E402
    import plan_ops4  # noqa: E402
    import reentrada_ops4  # noqa: E402
    import servicios_ops4  # noqa: E402
    import verificacion_ops4  # noqa: E402
    from escritor_estado_actualizar_ops4 import (  # noqa: E402
        ResultadoLectura,
        leer_estado_estricto,
    )
    from systemctl_ops4 import ejecutar_systemctl  # noqa: E402

OPS4_POR_DEFECTO = "/var/lib/zascarr/ops4"
OPS_POR_DEFECTO = "/var/lib/zascarr/ops"
RUTA_CERROJO = "/run/zascarr-ops.lock"
RUTA_UNIDAD = "/etc/systemd/system/zascarr-actualizar.service"
_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_ID32 = re.compile(r"[0-9a-f]{32}\Z")


class _UsoInvalidoError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(**kwargs)

    def error(self, message: str) -> None:  # noqa: N802
        raise _UsoInvalidoError(message)


def _parser() -> _Parser:
    cli = _Parser(prog="zascarr-migrar-ops4")
    grupo = cli.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--seco", action="store_true")
    grupo.add_argument("--si", action="store_true")
    grupo.add_argument("--archivar", action="store_true")
    grupo.add_argument("--origen", action="store_true")
    grupo.add_argument("--manifiesto", action="store_true")
    grupo.add_argument("--recuperar", metavar="ID")
    cli.add_argument("--id")
    return cli


def _emitir(
    codigo: int,
    resultado: str,
    motivo: str,
    fase: str | None,
    *,
    id_: str | None = None,
    identidad: str | None = None,
) -> int:
    print(
        json.dumps(
            {"version": 1, "codigo": codigo, "resultado": resultado,
             "motivo": motivo, "fase": fase, "id": id_,
             "identidad": identidad},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
    )
    return codigo


def _extraer_snapshot(repo: str, sha: str) -> str:
    """Extrae los bytes del commit a un directorio root 0700 y lo devuelve."""
    destino = tempfile.mkdtemp(prefix="ops4-plan-")
    try:
        proceso = subprocess.run(
            [
                "git", "-c", f"safe.directory={repo}",
                "-c", "core.fsmonitor=", "-c", "core.hooksPath=/dev/null",
                "-C", repo, "archive", "--format=tar", sha,
            ],
            env={
                "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0",
                "GIT_CONFIG_GLOBAL": "/dev/null", "HOME": "/nonexistent",
                "XDG_CONFIG_HOME": "/nonexistent",
            },
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=60, check=False,
        )
        if proceso.returncode != 0:
            raise OSError("git archive falló")
        with tarfile.open(fileobj=io.BytesIO(proceso.stdout), mode="r:") as archivo:
            archivo.extractall(destino, filter="data")
        return destino
    except BaseException:
        shutil.rmtree(destino, ignore_errors=True)
        raise


def _sha_git(repo: str) -> str | None:
    """HEAD del checkout; no usa shell ni red."""
    try:
        proceso = subprocess.run(
            [
                "git", "-c", f"safe.directory={repo}",
                "-c", "core.fsmonitor=", "-c", "core.hooksPath=/dev/null",
                "-C", repo, "rev-parse", "HEAD",
            ],
            env={
                "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0",
                "GIT_CONFIG_GLOBAL": "/dev/null", "HOME": "/nonexistent",
                "XDG_CONFIG_HOME": "/nonexistent",
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
            text=True,
            encoding="utf-8",
            errors="strict",
        )
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
        return None
    if proceso.returncode != 0:
        return None
    return proceso.stdout.strip()


def _leer_b1(ruta: str):
    lectura, datos = leer_estado_estricto(ruta)
    if lectura is ResultadoLectura.OK:
        return datos
    if lectura is ResultadoLectura.AUSENTE:
        return None
    raise ValueError("estado B1 inválido")


def _arbol_limpio(repo: str) -> bool:
    """Sin cambios tracked ni en el índice; los untracked no se usan."""
    try:
        proceso = subprocess.run(
            [
                "git", "-c", f"safe.directory={repo}",
                "-c", "core.fsmonitor=", "-c", "core.hooksPath=/dev/null",
                "-C", repo, "status", "--porcelain", "--untracked-files=no",
            ],
            env={
                "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0",
                "GIT_CONFIG_GLOBAL": "/dev/null", "HOME": "/nonexistent",
                "XDG_CONFIG_HOME": "/nonexistent",
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
            text=True,
            encoding="utf-8",
            errors="strict",
        )
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
        return False
    return proceso.returncode == 0 and proceso.stdout.strip() == ""


def _rutas(entorno: dict[str, str]) -> tuple[str, str, str] | None:
    repo = entorno.get("ZASCARR_REPO", "")
    ops4 = entorno.get("ZASCARR_OPS4_DIR") or OPS4_POR_DEFECTO
    ops = entorno.get("ZASCARR_OPS_DIR") or OPS_POR_DEFECTO
    if repo and not os.path.isabs(repo):
        return None
    if not all(os.path.isabs(ruta) for ruta in (ops4, ops)):
        return None
    if entorno.get("ZASCARR_PRUEBAS") == "1" and entorno.get("OPS_LOCK_FILE"):
        cerrojo = entorno["OPS_LOCK_FILE"]
        if not os.path.isabs(cerrojo):
            return None
    else:
        cerrojo = RUTA_CERROJO
    return repo, ops4, cerrojo


def _hashes_plan(plan) -> dict[str, str]:
    """Hashe s por identificador del catálogo a partir del plan."""
    contenidos = {s.destino: s.contenido for s in plan.sustituciones}
    contenidos[plan_ops4.SHIM_DESTINO] = plan.contenido_shim
    return {
        destino.identificador: hashlib.sha256(contenidos[destino.ruta]).hexdigest()
        for destino in catalogo_ops4.CATALOGO
    }


def _manifiesto_aprobado(
    *, plan, entorno: dict[str, str], render: dict[str, str], uid: int = 0,
    ignorar_origen: bool = False,
):
    """Lee el manifiesto y su digest aprobado; `None`/`False` si no cuadra."""
    ruta = entorno.get("ZASCARR_MANIFIESTO")
    digest = entorno.get("ZASCARR_MANIFIESTO_SHA256")
    if not ruta or not digest:
        return None
    try:
        fd = os.open(
            ruta, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        )
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode) or info.st_uid != uid
                or info.st_nlink != 1 or info.st_size > 64 * 1024
            ):
                return None
            datos = os.read(fd, 64 * 1024 + 1)
        finally:
            os.close(fd)
        if len(datos) > 64 * 1024:
            return None
        manifiesto = manifiesto_ops4.cargar_manifiesto_completo(datos, digest)
        entradas = manifiesto_ops4.cargar_manifiesto(datos, digest)
        if manifiesto["sha"] != entorno.get("ZASCARR_SHA_ORIGEN"):
            return False
        if (
            not ignorar_origen
            and manifiesto["origen"] != entorno.get("ZASCARR_ORIGEN_ADMITIDO")
        ):
            return False
        if manifiesto["render"] != manifiesto_ops4.normalizar_render(render):
            return False
    except (OSError, ValueError):
        return None
    hashes = _hashes_plan(plan)
    if any((clave, modo, hashes.get(clave)) != (clave, modo, sha)
           for clave, modo, sha in entradas):
        return False
    return digest


def _construir_verificacion(
    plan, ruta_unidad, *, catalogo=None, ejecutar=None, owner: int = 0,
):
    """Arma el verificador de la instalación efectiva desde el plan."""
    catalogo = catalogo_ops4.CATALOGO if catalogo is None else catalogo
    ejecutar = ejecutar_systemctl if ejecutar is None else ejecutar
    contenidos = {s.destino: s.contenido for s in plan.sustituciones}
    contenidos[plan_ops4.SHIM_DESTINO] = plan.contenido_shim
    verified = tuple(
        (destino.identificador, destino.modo, contenidos[destino.ruta])
        for destino in catalogo
    )
    directorios: dict[str, int] = {}
    destinos: dict[str, tuple[int, str]] = {}
    try:
        _abrir_destinos(catalogo, directorios, destinos)
    except BaseException:
        for descriptor in directorios.values():
            os.close(descriptor)
        raise

    def _verificar() -> tuple[str | None, bool]:
        return reentrada_ops4.verify_catalogue_installation(
            verified, destinos, ejecutar, catalogo=catalogo,
            fragment=ruta_unidad, owner=owner,
        )

    return _verificar, directorios


def _abrir_destinos(catalogo, directorios, destinos):
    for destino in catalogo:
        padre = os.path.dirname(destino.ruta)
        if padre not in directorios:
            directorios[padre] = os.open(
                padre, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            )
        destinos[destino.identificador] = (directorios[padre], os.path.basename(destino.ruta))


def _identidad_instalada(owner: int = 0) -> str:
    """Abre los destinos del catálogo y devuelve la identidad instalada."""
    directorios: dict[str, int] = {}
    destinos: dict[str, tuple[int, str]] = {}
    try:
        for destino in catalogo_ops4.CATALOGO:
            padre = os.path.dirname(destino.ruta)
            if padre not in directorios:
                directorios[padre] = os.open(
                    padre, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                )
            destinos[destino.identificador] = (
                directorios[padre], os.path.basename(destino.ruta),
            )
        return catalogo_ops4.identidad_instalada(destinos, owner=owner)
    finally:
        for descriptor in directorios.values():
            os.close(descriptor)


def _reentrada_real(
    *, plan, ops4: str, ruta_unidad: str, ruta_cerrojo: str, seco: bool,
):
    """Reentrada de solo lectura para una CLI; nunca escribe D3 ni D5."""
    directorios: dict[str, int] = {}
    try:
        verificar, directorios = _construir_verificacion(plan, ruta_unidad)
        if seco:
            observacion = reentrada_ops4.observe_terminal(ops4, verificar, uid=0, gid=0)
            codigo, motivo = reentrada_ops4.assess_reentry(
                requested_identity=plan.identidad_generacion,
                recorded_identity=observacion.recorded_identity,
                marker_absent=observacion.marker_absent,
                effective_identity=observacion.effective_identity,
                effective_verified=observacion.effective_verified,
            )
            return codigo, motivo, observacion.record_id, observacion.recorded_identity
        codigo, motivo, observacion = reentrada_ops4.check_existing_installation_detailed(
            ops4, ruta_cerrojo, os.path.join(ops4, "admision.lock"),
            plan.identidad_generacion, verificar, uid=0, gid=0,
        )
        if observacion is None:
            return codigo, motivo, None, None
        return (
            codigo, motivo, observacion.record_id, observacion.recorded_identity,
        )
    except Exception:  # noqa: BLE001 — sin evidencia fiable no se declara éxito
        return 70, "reentrada", None, None
    finally:
        for descriptor in directorios.values():
            os.close(descriptor)


def main(
    argv: list[str] | None = None,
    *,
    geteuid=os.geteuid,
    entorno: dict[str, str] | None = None,
    preparar_fn=ejecutor_ops4.preparar,
    ejecutar_fn=ejecutor_ops4.ejecutar,
    servicios_fn=servicios_ops4.crear,
    sha_fn=_sha_git,
    limpio_fn=_arbol_limpio,
    archivar_fn=archivar_ops4.archivar,
    verificar_estado_fn=verificacion_ops4.verificar_estado,
    tomar_ops_fn=cerrojo_ops4.tomar,
    liberar_ops_fn=cerrojo_ops4.liberar,
    reentrada_fn=None,
    manifiesto_fn=_manifiesto_aprobado,
    snapshot_fn=_extraer_snapshot,
    origen_fn=_identidad_instalada,
) -> int:
    argumentos = list(sys.argv[1:] if argv is None else argv)
    datos_entorno = dict(os.environ if entorno is None else entorno)
    if "-h" in argumentos or "--help" in argumentos:
        print(_parser().format_help(), end="")
        return 0
    try:
        args = _parser().parse_args(argumentos)
    except (_UsoInvalidoError, SystemExit):
        return _emitir(64, "rechazado", "uso", None)
    if geteuid() != 0:
        return _emitir(77, "rechazado", "root", None)
    rutas = _rutas(datos_entorno)
    if rutas is None:
        return _emitir(64, "rechazado", "rutas", None)
    repo, ops4, ruta_cerrojo = rutas
    if not args.archivar and not repo:
        return _emitir(64, "rechazado", "rutas", None)
    render = {
        "@ZASCARR_DATA_DIR@": datos_entorno.get("ZASCARR_DATA_DIR")
        or os.path.dirname(ops4),
        "@REPO@": repo,
        "@BACKUP_DIR@": datos_entorno.get("ZASCARR_BACKUP_DIR")
        or "/var/backups/zascarr/postgres",
        "@GRUPO@": datos_entorno.get("ZASCARR_GRUPO") or "zascarr",
    }
    sha = datos_entorno.get("ZASCARR_SHA_ORIGEN", "")
    if args.archivar:
        if args.id is None or _ID32.fullmatch(args.id) is None:
            return _emitir(64, "rechazado", "id", None)
        try:
            fd_ops = tomar_ops_fn(ruta_cerrojo)
        except Exception:  # noqa: BLE001
            return _emitir(69, "rechazado", "cerrojo", "archivada")
        if fd_ops is None:
            return _emitir(75, "rechazado", "cerrojo", "archivada")
        try:
            resultado = archivar_fn(
                ops4_dir=ops4, id_esperado=args.id, uid=0, gid=0,
                verificar_estado=verificar_estado_fn,
            )
        except Exception:  # noqa: BLE001
            return _emitir(70, "incierto", "interno", "archivada")
        finally:
            liberar_ops_fn(fd_ops)
        if not resultado.ok:
            return _emitir(65, "rechazado", resultado.motivo, "archivada")
        return _emitir(0, "hecho", "ok", "archivada", id_=args.id)
    if args.id is not None:
        return _emitir(64, "rechazado", "id", None)
    if getattr(args, "manifiesto", False):
        if _SHA40.fullmatch(sha) is None:
            return _emitir(64, "rechazado", "sha", None)
        if sha_fn is not None:
            try:
                if sha_fn(repo) != sha or not limpio_fn(repo):
                    return _emitir(64, "rechazado", "sha", None)
            except Exception:  # noqa: BLE001
                return _emitir(64, "rechazado", "sha", None)
        repo_plan = repo
        if snapshot_fn is not None:
            try:
                repo_plan = snapshot_fn(repo, sha)
            except Exception:  # noqa: BLE001
                return _emitir(69, "rechazado", "snapshot", None)
            atexit.register(shutil.rmtree, repo_plan, ignore_errors=True)
        try:
            plan = plan_ops4.planificar(repo_plan, render=render)
            hashes = _hashes_plan(plan)
            origen_manifiesto = datos_entorno.get("ZASCARR_ORIGEN_ADMITIDO") or ""
            manifiesto = manifiesto_ops4.construir_manifiesto(
                sha=sha, origen=origen_manifiesto, hashes=hashes,
                render=manifiesto_ops4.normalizar_render(render),
            )
            datos = manifiesto_ops4.serializar_manifiesto(manifiesto)
        except Exception:  # noqa: BLE001
            return _emitir(70, "incierto", "manifiesto", None)
        sys.stdout.write(datos.decode("ascii"))
        print(manifiesto_ops4.digest_manifiesto(datos), file=sys.stderr)
        return 0
    if getattr(args, "origen", False):
        try:
            identidad_origen = origen_fn()
        except Exception:  # noqa: BLE001
            return _emitir(65, "rechazado", "origen", None)
        return _emitir(0, "hecho", "origen", "preparada", identidad=identidad_origen)
    if (
        args.si or args.manifiesto or args.recuperar is not None
    ) and _SHA40.fullmatch(sha) is None:
        return _emitir(64, "rechazado", "sha", None)
    if (
        args.si or args.manifiesto or args.recuperar is not None
    ) and sha_fn is not None:
        try:
            real = sha_fn(repo)
        except Exception:  # noqa: BLE001
            return _emitir(64, "rechazado", "sha", None)
        if real != sha:
            return _emitir(64, "rechazado", "sha", None)
        try:
            limpio = limpio_fn(repo)
        except Exception:  # noqa: BLE001
            limpio = False
        if not limpio:
            return _emitir(64, "rechazado", "arbol", None)
    if args.recuperar is not None:
        if _ID32.fullmatch(args.recuperar) is None:
            return _emitir(64, "rechazado", "id", None)
        repo_plan = repo
        if snapshot_fn is not None:
            try:
                repo_plan = snapshot_fn(repo, sha)
            except Exception:  # noqa: BLE001
                return _emitir(69, "rechazado", "snapshot", None)
            atexit.register(shutil.rmtree, repo_plan, ignore_errors=True)
        try:
            plan = plan_ops4.planificar(repo_plan, render=render)
            archivo = migracion_ops4.leer_nombre(
                ops4, f"migracion-{args.recuperar}.json", 0, 0,
            )
        except Exception:  # noqa: BLE001
            return _emitir(65, "rechazado", "recuperar", None)
        if (
            archivo is None
            or archivo["fase"] not in {
                "cerrando", "neutralizando", "sustituyendo", "verificando",
                "incierta", "fallida",
            }
            or archivo["identidad"] != plan.identidad_generacion
        ):
            return _emitir(65, "rechazado", "recuperar", None)
        sha_manifiesto = None
        if manifiesto_fn is not None:
            try:
                sha_manifiesto = manifiesto_fn(
                    plan=plan, entorno=datos_entorno, render=render,
                    ignorar_origen=True,
                )
            except Exception:  # noqa: BLE001
                sha_manifiesto = None
        if sha_manifiesto is None:
            return _emitir(64, "rechazado", "manifiesto", None)
        if sha_manifiesto is False or sha_manifiesto != archivo["sha256_manifiesto"]:
            return _emitir(65, "rechazado", "manifiesto", None)
        identificador = secrets.token_hex(16)
        try:
            svc = servicios_fn(
                repo=repo_plan, ops4_dir=ops4, ruta_unidad=RUTA_UNIDAD,
                uid=0, gid=0, render=render, leer_estado_b1=lambda: None,
                verificar_origen=lambda: True,
            )
            salida = ejecutar_fn(
                repo=repo_plan, ops4_dir=ops4, ruta_cerrojo=ruta_cerrojo,
                plan=plan, sha_origen=sha, permitir_efectos=True,
                svc=svc, id_=identificador, sha256_manifiesto=sha_manifiesto,
            )
        except Exception:  # noqa: BLE001
            return _emitir(70, "incierto", "interno", "preparada")
        return _emitir(
            salida.codigo, salida.resultado, salida.motivo, salida.fase,
            id_=identificador, identidad=plan.identidad_generacion,
        )
    ruta_b1 = os.path.join(
        datos_entorno.get("ZASCARR_OPS_DIR") or OPS_POR_DEFECTO,
        "actualizar-status.json",
    )
    def leer_b1():
        return _leer_b1(ruta_b1)
    repo_plan = repo
    if args.si and snapshot_fn is not None:
        try:
            repo_plan = snapshot_fn(repo, sha)
        except Exception:  # noqa: BLE001
            return _emitir(69, "rechazado", "snapshot", None)
        atexit.register(shutil.rmtree, repo_plan, ignore_errors=True)
    try:
        preparacion = preparar_fn(
            repo=repo_plan, ops4_dir=ops4, leer_estado_b1=leer_b1,
            uid=0, gid=0, render=render,
        )
    except Exception:  # noqa: BLE001 — un comando root no vuelca traceback
        return _emitir(70, "incierto", "interno", "preparada")
    if not preparacion.ok:
        codigos = {"b1": 75, "reentrada": 70}
        return _emitir(
            codigos.get(preparacion.motivo, 65),
            "rechazado" if preparacion.motivo != "reentrada" else "incierto",
            preparacion.motivo,
            "preparada",
        )
    if preparacion.motivo == "migrada":
        decidir = reentrada_fn or _reentrada_real
        codigo, motivo, id_, identidad = decidir(
            plan=preparacion.plan, ops4=ops4, ruta_unidad=RUTA_UNIDAD,
            ruta_cerrojo=ruta_cerrojo, seco=args.seco,
        )
        if codigo == 0:
            return _emitir(
                0, "seco" if args.seco else "hecho", "sin_cambios", "migrada",
                identidad=identidad, id_=id_,
            )
        if codigo == 65:
            return _emitir(
                65, "rechazado", motivo, "migrada", identidad=identidad, id_=id_,
            )
        return _emitir(
            70, "incierto", motivo, "migrada", identidad=identidad, id_=id_,
        )
    if args.seco:
        try:
            identidad_seco = origen_fn()
        except Exception:  # noqa: BLE001
            return _emitir(65, "rechazado", "origen", None)
        admitidos_seco = {
            valor for valor in (
                datos_entorno.get("ZASCARR_ORIGEN_ADMITIDO") or ""
            ).split(",") if valor
        }
        if identidad_seco not in admitidos_seco:
            return _emitir(65, "rechazado", "origen_no_admitido", None)
        return _emitir(
            0, "seco", "ok", "preparada", identidad=preparacion.plan.identidad_generacion
        )
    if preparacion.plan is None:
        return _emitir(70, "incierto", "plan", "preparada")
    if args.si:
        try:
            identidad_actual = origen_fn()
        except Exception:  # noqa: BLE001
            return _emitir(65, "rechazado", "origen", None)
        admitidos = {
            valor for valor in (
                datos_entorno.get("ZASCARR_ORIGEN_ADMITIDO") or ""
            ).split(",") if valor
        }
        if identidad_actual not in admitidos:
            return _emitir(65, "rechazado", "origen_no_admitido", None)
    sha_manifiesto = None
    if args.si and manifiesto_fn is not None:
        try:
            resultado_m = manifiesto_fn(
                plan=preparacion.plan, entorno=datos_entorno, render=render,
            )
        except Exception:  # noqa: BLE001
            resultado_m = None
        if resultado_m is None:
            return _emitir(64, "rechazado", "manifiesto", "preparada")
        if resultado_m is False:
            return _emitir(65, "rechazado", "manifiesto", "preparada")
        sha_manifiesto = resultado_m
    identificador = secrets.token_hex(16)
    try:
        admitidos_svc = {
            valor for valor in (
                datos_entorno.get("ZASCARR_ORIGEN_ADMITIDO") or ""
            ).split(",") if valor
        }
        svc = servicios_fn(
            repo=repo_plan, ops4_dir=ops4, ruta_unidad=RUTA_UNIDAD, uid=0, gid=0,
            render=render, leer_estado_b1=leer_b1,
            verificar_origen=lambda: origen_fn() in admitidos_svc,
        )
        salida = ejecutar_fn(
            repo=repo_plan, ops4_dir=ops4, ruta_cerrojo=ruta_cerrojo,
            plan=preparacion.plan, sha_origen=sha, permitir_efectos=True,
            svc=svc, id_=identificador, sha256_manifiesto=sha_manifiesto,
        )
    except Exception:  # noqa: BLE001 — no se publica una duda como éxito
        return _emitir(70, "incierto", "interno", "preparada")
    return _emitir(
        salida.codigo, salida.resultado, salida.motivo, salida.fase,
        id_=identificador, identidad=preparacion.plan.identidad_generacion,
    )


if __name__ == "__main__":
    sys.exit(main())
