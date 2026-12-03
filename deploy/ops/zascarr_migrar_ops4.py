#!/usr/bin/python3 -I
"""Ejecutor de migración OPS4 (M0–M8), solo root y nunca automático."""
from __future__ import annotations

import argparse
import atexit
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

try:  # importado como paquete (pruebas, `python -m`)
    from . import (
        archivar_ops4,
        catalogo_ops4,
        cerrojo_ops4,
        ejecutor_ops4,
        firma_ops4,
        identidad_ops4,
        manifiesto_ops4,
        origenes_ops4,
        plan_ops4,
        reentrada_ops4,
        servicios_ops4,
        verificacion_ops4,
    )
    from .escritor_estado_actualizar_ops4 import (
        ResultadoLectura,
        leer_estado_estricto,
    )
    from .ficheros_ops4 import MAX_FICHERO, leer_fichero
    from .systemctl_ops4 import ejecutar_systemctl
except ImportError:  # instalado como script suelto
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    import archivar_ops4  # noqa: E402
    import catalogo_ops4  # noqa: E402
    import cerrojo_ops4  # noqa: E402
    import ejecutor_ops4  # noqa: E402
    import firma_ops4  # noqa: E402
    import identidad_ops4  # noqa: E402
    import manifiesto_ops4  # noqa: E402
    import origenes_ops4  # noqa: E402
    import plan_ops4  # noqa: E402
    import reentrada_ops4  # noqa: E402
    import servicios_ops4  # noqa: E402
    import verificacion_ops4  # noqa: E402
    from escritor_estado_actualizar_ops4 import (  # noqa: E402
        ResultadoLectura,
        leer_estado_estricto,
    )
    from ficheros_ops4 import MAX_FICHERO, leer_fichero  # noqa: E402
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


_GIT_ENTORNO = {
    "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
    "GIT_CONFIG_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0",
    "GIT_CONFIG_GLOBAL": "/dev/null", "HOME": "/nonexistent",
    "XDG_CONFIG_HOME": "/nonexistent",
}
_MODOS_BLOB = frozenset({"100644", "100755"})
_OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")


def _git(repo: str, *argumentos: str, tiempo: int = 10) -> bytes:
    """Ejecuta una orden de fontanería de Git como root; eleva si falla.

    Solo se llama con `rev-parse`, `ls-tree` y `cat-file blob`: ninguna aplica
    atributos ni filtros del checkout (`smudge`/`clean`), a diferencia de
    `archive` o `status` (especificacion-ops4-h3-lectura-sin-filtros.md).
    """
    proceso = subprocess.run(
        [
            "git", "-c", f"safe.directory={repo}",
            "-c", "core.fsmonitor=", "-c", "core.hooksPath=/dev/null",
            "-C", repo, *argumentos,
        ],
        env=dict(_GIT_ENTORNO),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, timeout=tiempo, check=False,
    )
    if proceso.returncode != 0:
        raise OSError("git falló")
    return proceso.stdout


def _origenes() -> tuple[str, ...]:
    return tuple(artefacto.origen for artefacto in identidad_ops4.ARTEFACTOS)


def _arbol_del_commit(repo: str, referencia: str) -> dict[str, str]:
    """`origen -> oid` de los artefactos del catálogo en `referencia`.

    Cada origen debe aparecer una sola vez, como blob regular (`100644` o
    `100755`); un enlace, un submódulo, un árbol, una ausencia o una entrada
    sobrante elevan `ValueError`.
    """
    origenes = _origenes()
    salida = _git(repo, "ls-tree", "-z", "--full-tree", referencia, "--", *origenes)
    entradas: dict[str, str] = {}
    for registro in salida.split(b"\0"):
        if not registro:
            continue
        cabecera, separador, ruta_bytes = registro.partition(b"\t")
        partes = cabecera.split(b" ")
        if not separador or len(partes) != 3:
            raise ValueError("salida de ls-tree inesperada")
        modo, tipo, oid = (parte.decode("ascii") for parte in partes)
        ruta = ruta_bytes.decode("utf-8")
        if ruta not in origenes or ruta in entradas:
            raise ValueError("entrada fuera del catálogo o repetida")
        if tipo != "blob" or modo not in _MODOS_BLOB or _OID.fullmatch(oid) is None:
            raise ValueError("el artefacto no es un fichero regular")
        entradas[ruta] = oid
    if set(entradas) != set(origenes):
        raise ValueError("faltan artefactos en el commit")
    return entradas


def _oid_de(datos: bytes, oid: str) -> str:
    """Identificador de objeto Git de `datos`, con el algoritmo del `oid` dado."""
    algoritmo = hashlib.sha1 if len(oid) == 40 else hashlib.sha256
    return algoritmo(b"blob %d\0" % len(datos) + datos).hexdigest()


def _escribir_en(raiz: str, relativa: str, datos: bytes) -> None:
    ruta = os.path.join(raiz, relativa)
    os.makedirs(os.path.dirname(ruta), mode=0o700, exist_ok=True)
    fd = os.open(
        ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600,
    )
    try:
        visto = 0
        while visto < len(datos):
            visto += os.write(fd, datos[visto:])
    finally:
        os.close(fd)


def _extraer_snapshot(repo: str, sha: str) -> str:
    """Copia los artefactos del catálogo en `sha` a un directorio root 0700.

    Lee los blobs con `cat-file blob` (sin filtros) y comprueba que los bytes
    corresponden a su `oid`. Solo existen los ficheros del catálogo.
    """
    destino = tempfile.mkdtemp(prefix="ops4-plan-")
    try:
        for origen, oid in _arbol_del_commit(repo, sha).items():
            datos = _git(repo, "cat-file", "blob", oid, tiempo=30)
            if len(datos) > MAX_FICHERO or _oid_de(datos, oid) != oid:
                raise ValueError("blob inválido")
            _escribir_en(destino, origen, datos)
        return destino
    except BaseException:
        shutil.rmtree(destino, ignore_errors=True)
        raise


def _sha_git(repo: str) -> str | None:
    """HEAD del checkout; no usa shell ni red."""
    try:
        return _git(repo, "rev-parse", "HEAD").decode("ascii").strip()
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
        return None


def _leer_b1(ruta: str):
    lectura, datos = leer_estado_estricto(ruta)
    if lectura is ResultadoLectura.OK:
        return datos
    if lectura is ResultadoLectura.AUSENTE:
        return None
    raise ValueError("estado B1 inválido")


def _arbol_limpio(repo: str) -> bool:
    """Los artefactos del árbol de trabajo son los de HEAD, byte a byte.

    No usa `git status` (aplicaría el filtro `clean` del checkout): compara en
    Python el identificador de objeto de cada fichero con el de HEAD. El resto
    del árbol no importa: lo que se instala sale del commit.
    """
    try:
        for origen, oid in _arbol_del_commit(repo, "HEAD").items():
            if _oid_de(leer_fichero(os.path.join(repo, origen)), oid) != oid:
                return False
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return True


def _origen_admitido(
    repo: str,
    render: dict[str, str],
    identidad: str,
    *,
    auditados=None,
    snapshot_fn=None,
) -> str | None:
    """SHA del commit auditado cuya generación, renderizada aquí, es `identidad`.

    Cada commit se reconstruye con `_extraer_snapshot` (sin filtros) y el perfil
    de renderizado del host; uno ausente o con otro catálogo se salta. No lee el
    entorno: la lista es `origenes_ops4.ORIGENES_AUDITADOS`.
    """
    lista = origenes_ops4.ORIGENES_AUDITADOS if auditados is None else auditados
    extraer = _extraer_snapshot if snapshot_fn is None else snapshot_fn
    for origen in lista:
        try:
            directorio = extraer(repo, origen.sha)
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        try:
            candidato = plan_ops4.planificar(directorio, render=render)
        except (OSError, ValueError):
            continue
        finally:
            shutil.rmtree(directorio, ignore_errors=True)
        if candidato.identidad_generacion == identidad:
            return origen.sha
    return None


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


_MAX_MANIFIESTO = 64 * 1024
_MAX_FIRMA = 4 * 1024


def _leer_de_root(ruta: str, uid: int, tope: int) -> bytes | None:
    """Bytes de un fichero regular de `uid`, sin enlaces y con tope; `None` si no."""
    fd = os.open(ruta, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode) or info.st_uid != uid
            or info.st_nlink != 1 or info.st_size > tope
        ):
            return None
        datos = os.read(fd, tope + 1)
    finally:
        os.close(fd)
    return None if len(datos) > tope else datos


def _manifiesto_aprobado(
    *, plan, entorno: dict[str, str], render: dict[str, str], uid: int = 0,
    origen: str | None = None, verificar_firma=None,
):
    """Manifiesto firmado por el PO y coherente con el plan.

    `None` si falta o no se puede leer (64); `False` si la firma no vale o el
    contenido no cuadra (65); si no, el digest de los bytes aceptados.
    """
    ruta = entorno.get("ZASCARR_MANIFIESTO")
    ruta_firma = entorno.get("ZASCARR_MANIFIESTO_FIRMA")
    if not ruta or not ruta_firma:
        return None
    if verificar_firma is None:
        verificar_firma = firma_ops4.verificar
    try:
        datos = _leer_de_root(ruta, uid, _MAX_MANIFIESTO)
        firma = _leer_de_root(ruta_firma, uid, _MAX_FIRMA)
    except OSError:
        return None
    if datos is None or firma is None:
        return None
    if verificar_firma(datos, firma) is not True:
        return False
    digest = manifiesto_ops4.digest_manifiesto(datos)
    try:
        manifiesto = manifiesto_ops4.cargar_manifiesto_completo(datos, digest)
        entradas = manifiesto_ops4.cargar_manifiesto(datos, digest)
        if manifiesto["sha"] != entorno.get("ZASCARR_SHA_ORIGEN"):
            return False
        if origen is None or manifiesto["origen"] != origen:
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


def _marcador_presente(ops4: str, *, uid: int = 0, gid: int = 0) -> bool:
    """Observa D3 sin seguir enlaces ni crear archivos o cerrojos."""
    if (
        not os.path.isabs(ops4) or ops4.startswith("//")
        or os.path.normpath(ops4) != ops4 or ops4 == "/"
    ):
        raise ValueError("ruta OPS4 no normalizada")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open("/", flags)
    try:
        for componente in ops4.split("/")[1:]:
            siguiente = os.open(componente, flags, dir_fd=fd)
            os.close(fd)
            fd = siguiente
        info = os.fstat(fd)
        if (
            not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_gid != gid
            or stat.S_IMODE(info.st_mode) != 0o700
        ):
            raise ValueError("directorio OPS4 no acreditado")
        try:
            os.stat("admision-cerrada.json", dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return False
        return True
    finally:
        os.close(fd)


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
    marcador_fn=_marcador_presente,
    admitir_fn=None,
    auditados=None,
    claves_po=None,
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
        # No alterar evidencia mientras la recuperación no esté aprobada.
        return _emitir(70, "rechazado", "archivo_no_disponible", None)
    if args.id is not None:
        return _emitir(64, "rechazado", "id", None)
    if (
        "ZASCARR_ORIGEN_ADMITIDO" in datos_entorno
        or "ZASCARR_MANIFIESTO_SHA256" in datos_entorno
    ):
        # Retiradas: los orígenes viven en `origenes_ops4` y la aprobación del
        # manifiesto es la firma del PO (`firma_ops4`).
        return _emitir(64, "rechazado", "entorno", None)
    if args.seco or args.si or args.manifiesto or args.recuperar is not None:
        # Ninguna lectura del checkout es segura hasta acreditar el diseño Git.
        return _emitir(70, "rechazado", "git_no_acreditado", None)
    lista_claves = firma_ops4.CLAVES_PO if claves_po is None else claves_po
    try:
        firma_ops4.validar_claves(lista_claves)
    except ValueError:
        return _emitir(70, "rechazado", "firmas", None)
    lista_origenes = (
        origenes_ops4.ORIGENES_AUDITADOS if auditados is None else auditados
    )
    try:
        origenes_ops4.validar(lista_origenes)
    except ValueError:
        return _emitir(70, "rechazado", "origenes", None)
    if admitir_fn is None:
        def admitir_fn(*, repo: str, render: dict[str, str], identidad: str):
            return _origen_admitido(repo, render, identidad, auditados=lista_origenes)

    def origen_admitido() -> tuple[str | None, str | None]:
        """(identidad instalada, motivo de rechazo o `None` si se admite)."""
        try:
            identidad = origen_fn()
        except Exception:  # noqa: BLE001
            return None, "origen"
        try:
            admitido = admitir_fn(repo=repo, render=render, identidad=identidad)
        except Exception:  # noqa: BLE001 — sin evidencia no se admite
            admitido = None
        if admitido is None:
            return identidad, "origen_no_admitido"
        return identidad, None
    if getattr(args, "manifiesto", False):
        if _SHA40.fullmatch(sha) is None:
            return _emitir(64, "rechazado", "sha", None)
        if sha_fn is not None:
            try:
                if sha_fn(repo) != sha or not limpio_fn(repo):
                    return _emitir(64, "rechazado", "sha", None)
            except Exception:  # noqa: BLE001
                return _emitir(64, "rechazado", "sha", None)
        origen_manifiesto, rechazo = origen_admitido()
        if rechazo is not None:
            return _emitir(65, "rechazado", rechazo, None)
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
        args.si or args.seco or args.manifiesto or args.recuperar is not None
    ) and _SHA40.fullmatch(sha) is None:
        return _emitir(64, "rechazado", "sha", None)
    if (
        args.si or args.seco or args.manifiesto or args.recuperar is not None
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
        # Prototipo retirado: no se ha acreditado la recuperación segura.
        return _emitir(65, "rechazado", "recuperacion_no_disponible", None)
    ruta_b1 = os.path.join(
        datos_entorno.get("ZASCARR_OPS_DIR") or OPS_POR_DEFECTO,
        "actualizar-status.json",
    )
    def leer_b1():
        return _leer_b1(ruta_b1)
    repo_plan = repo
    if (args.si or args.seco) and snapshot_fn is not None:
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
            marcador = marcador_fn(ops4)
        except Exception:  # noqa: BLE001 — no se declara preparado sin evidencia
            return _emitir(70, "incierto", "marcador", "preparada")
        if marcador is not False:
            return _emitir(65, "rechazado", "admision_cerrada", "preparada")
        _identidad, rechazo = origen_admitido()
        if rechazo is not None:
            return _emitir(65, "rechazado", rechazo, None)
        return _emitir(
            0, "seco", "ok", "preparada", identidad=preparacion.plan.identidad_generacion
        )
    if preparacion.plan is None:
        return _emitir(70, "incierto", "plan", "preparada")
    identidad_actual = None
    if args.si:
        identidad_actual, rechazo = origen_admitido()
        if rechazo is not None:
            return _emitir(65, "rechazado", rechazo, None)
    if args.si and manifiesto_fn is not None:
        try:
            resultado_m = manifiesto_fn(
                plan=preparacion.plan, entorno=datos_entorno, render=render,
                origen=identidad_actual,
                verificar_firma=lambda datos, firma: firma_ops4.verificar(
                    datos, firma, claves=tuple(lista_claves),
                ),
            )
        except Exception:  # noqa: BLE001
            resultado_m = None
        if resultado_m is None:
            return _emitir(64, "rechazado", "manifiesto", "preparada")
        if resultado_m is False:
            return _emitir(65, "rechazado", "manifiesto", "preparada")
    # No ejecutar la sustitución mientras systemd no acredite la condición
    # efectiva para todas las vías, instancias y drop-ins de la generación.
    return _emitir(70, "rechazado", "barrera_no_acreditada", "preparada")


if __name__ == "__main__":
    sys.exit(main())
