"""M0 read-only del ejecutor OPS4: plan, registro, B1 y estado.

No escribe, no toma cerrojos y no para unidades. Es la preparación que un
`--seco` puede ejecutar y que el ejecutor con efectos repetirá bajo cerrojos.
"""
from __future__ import annotations

import contextlib
import os
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .ficheros_ops4 import sha256_bytes
    from .migracion_ops4 import construir_v2
    from .migracion_ops4 import leer as leer_registro
    from .plan_ops4 import SHIM_DESTINO, Plan, planificar
    from .verificacion_ops4 import verificar_estado
except ImportError:  # instalado como script suelto
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from ficheros_ops4 import sha256_bytes
    from migracion_ops4 import construir_v2
    from migracion_ops4 import leer as leer_registro
    from plan_ops4 import SHIM_DESTINO, Plan, planificar
    from verificacion_ops4 import verificar_estado


@dataclass(frozen=True)
class Preparacion:
    ok: bool
    motivo: str
    plan: Plan | None = None


def preparar(
    *,
    repo: object,
    ops4_dir: object,
    leer_estado_b1: Callable[[], dict | None],
    planificar: Callable[[object], Plan] = planificar,
    leer_registro: Callable[..., dict | None] = leer_registro,
    verificar_estado: Callable[..., object] = verificar_estado,
    uid: int = 0,
    gid: int = 0,
    permitir_registro: bool = False,
    render: dict[str, str] | None = None,
) -> Preparacion:
    """Valida plan, registro, B1 y estado sin ningún efecto."""
    try:
        plan = planificar(repo, render=render)
    except (OSError, ValueError):
        return Preparacion(False, "plan")
    try:
        registro = leer_registro(ops4_dir, uid, gid)
    except (OSError, ValueError):
        return Preparacion(False, "registro")
    if registro is not None:
        fase = registro.get("fase")
        if fase == "migrada":
            return Preparacion(True, "migrada", plan)
        if not permitir_registro or fase not in {
            "cerrando", "neutralizando", "sustituyendo", "verificando",
        }:
            return Preparacion(False, "reentrada")
    try:
        estado_b1 = leer_estado_b1()
    except Exception:  # noqa: BLE001 — no se migra sin evidencia fiable
        return Preparacion(False, "b1")
    if estado_b1 is not None and estado_b1.get("estado") in {"aceptada", "en_curso"}:
        return Preparacion(False, "b1")
    estado = verificar_estado()
    if not getattr(estado, "ok", False):
        return Preparacion(False, getattr(estado, "motivo", "estado"))
    return Preparacion(True, "ok", plan)


@dataclass(frozen=True)
class Salida:
    codigo: int
    resultado: str
    motivo: str
    fase: str | None


@dataclass
class Servicios:
    planificar: Callable
    verificar_estado: Callable
    tomar_ops: Callable
    liberar_ops: Callable
    tomar_admision: Callable
    liberar_admision: Callable
    abrir_dir: Callable
    escribir_cierre: Callable
    retirar_cierre: Callable
    escribir_registro: Callable
    neutralizar: Callable
    sustituir: Callable
    verificar: Callable
    daemon_reload: Callable
    leer_origen: Callable
    ahora: Callable
    leer_estado_b1: Callable | None = None
    revalidar_cerrojos: Callable | None = None
    leer_registro: Callable | None = None
    instalar_guarda: Callable | None = None
    verificar_guarda: Callable | None = None
    verificar_origen: Callable | None = None


def _ok(resultado: object) -> bool:
    return getattr(resultado, "value", resultado) == "ok"


def _registro(
    id_: str, fase: str, epoch: int, sha_origen: str, plan: Plan, motivo: str,
    sha256_manifiesto: str | None = None,
) -> dict:
    """Construye un registro v2 ligado al digest del manifiesto aprobado."""
    return construir_v2(
        identificador=id_,
        fase=fase,
        epoch=epoch,
        sha_origen=sha_origen,
        identidad=plan.identidad_generacion,
        sha256_manifiesto=sha256_manifiesto,
        motivo=motivo,
    )


def ejecutar(
    *,
    repo: object,
    ops4_dir: str,
    ruta_cerrojo: str,
    plan: Plan,
    sha_origen: str,
    permitir_efectos: bool,
    svc: Servicios,
    id_: str | None = None,
    epoch: int | None = None,
    uid: int = 0,
    gid: int = 0,
    sha256_manifiesto: str | None = None,
) -> Salida:
    """Ejecuta M1–M8 con los servicios inyectados; `permitir_efectos=False` no escribe."""
    if not permitir_efectos:
        return Salida(0, "seco", "ok", "preparada")
    controles = (
        svc.leer_estado_b1, svc.revalidar_cerrojos, svc.leer_registro,
        svc.instalar_guarda, svc.verificar_guarda, svc.verificar_origen,
    )
    if not all(callable(control) for control in controles):
        return Salida(70, "rechazado", "controles", "preparada")
    if re.fullmatch(r"[0-9a-f]{64}", sha256_manifiesto or "") is None:
        return Salida(70, "incierto", "manifiesto", "preparada")
    if not re.fullmatch(r"[0-9a-f]{40}", sha_origen):
        return Salida(64, "rechazado", "sha", "preparada")
    identificador = id_ or secrets.token_hex(16)
    if not re.fullmatch(r"[0-9a-f]{32}", identificador):
        return Salida(64, "rechazado", "id", "preparada")
    ahora = epoch if epoch is not None else svc.ahora()
    ruta_admision = os.path.join(ops4_dir, "admision.lock")
    def anotar(nueva: str, motivo: str) -> bool:
        try:
            return _ok(
                svc.escribir_registro(
                    ops4_dir,
                    _registro(
                        identificador, nueva, ahora, sha_origen, plan, motivo,
                        sha256_manifiesto,
                    ),
                    uid=uid,
                    gid=gid,
                )
            )
        except Exception:  # noqa: BLE001 — no se publica una fase sin registro
            return False

    def incierta(motivo: str) -> Salida:
        registrada = anotar("incierta", motivo)
        return Salida(70, "incierta", motivo, "incierta" if registrada else None)

    try:
        fd_ops = svc.tomar_ops(ruta_cerrojo)
    except Exception:  # noqa: BLE001
        return Salida(69, "rechazado", "cerrojo", "preparada")
    if fd_ops is None:
        return Salida(75, "rechazado", "cerrojo", "preparada")
    try:
        try:
            fd_adm = svc.tomar_admision(
                ruta_admision, uid_esperado=uid, gid_esperado=gid
            )
        except Exception:  # noqa: BLE001 — no se admite sin evidencia
            return Salida(69, "rechazado", "admision", "preparada")
        if fd_adm is None:
            return Salida(75, "rechazado", "admision", "preparada")
        try:
            try:
                dir_fd = svc.abrir_dir(ops4_dir)
            except Exception:  # noqa: BLE001
                return Salida(69, "rechazado", "directorio", "preparada")
            comprobaciones_ok = False
            try:
                if svc.verificar_origen is not None:
                    try:
                        origen_ok = svc.verificar_origen()
                    except Exception:  # noqa: BLE001
                        return Salida(65, "rechazado", "origen", "preparada")
                    if origen_ok is not True:
                        return Salida(
                            65, "rechazado", "origen_no_admitido", "preparada",
                        )
                if svc.leer_registro is not None:
                    try:
                        previo = svc.leer_registro(dir_fd)
                    except Exception:  # noqa: BLE001 — no se migra sin evidencia
                        return Salida(70, "incierto", "registro", "preparada")
                    if previo is not None:
                        return Salida(70, "incierto", "reentrada", "preparada")
                if svc.instalar_guarda is not None:
                    try:
                        guarda = svc.instalar_guarda()
                    except Exception:  # noqa: BLE001
                        return Salida(70, "incierta", "guarda", "preparada")
                    if not getattr(guarda, "ok", False):
                        return Salida(70, "incierta", "guarda", "preparada")
                    try:
                        codigo, _ = svc.daemon_reload()
                    except Exception:  # noqa: BLE001
                        return Salida(70, "incierta", "guarda", "preparada")
                    if codigo != 0:
                        return Salida(70, "incierta", "guarda", "preparada")
                    try:
                        cargada = svc.verificar_guarda()
                    except Exception:  # noqa: BLE001
                        cargada = False
                    if cargada is not True:
                        return Salida(70, "incierta", "guarda", "preparada")
                comprobaciones_ok = True
            finally:
                if not comprobaciones_ok:
                    with contextlib.suppress(OSError):
                        os.close(dir_fd)
            try:
                try:
                    cierre = svc.escribir_cierre(dir_fd, identificador, ahora)
                except Exception:  # noqa: BLE001
                    return Salida(70, "incierta", "cierre", "preparada")
                if not _ok(cierre):
                    return Salida(70, "incierta", "cierre", "preparada")
                if not anotar("cerrando", "ok"):
                    return incierta("registro")
                if svc.verificar_origen is not None:
                    try:
                        origen_tardio = svc.verificar_origen()
                    except Exception:  # noqa: BLE001
                        return incierta("origen")
                    if origen_tardio is not True:
                        return incierta("origen")
                try:
                    plan_actual = svc.planificar(repo)
                except Exception:  # noqa: BLE001
                    return incierta("identidad")
                if plan_actual != plan:
                    return incierta("identidad")
                try:
                    estado = svc.verificar_estado()
                except Exception:  # noqa: BLE001
                    return incierta("estado")
                if not getattr(estado, "ok", False):
                    return incierta(getattr(estado, "motivo", "estado"))
                if svc.leer_estado_b1 is not None:
                    try:
                        b1 = svc.leer_estado_b1()
                    except Exception:  # noqa: BLE001
                        return incierta("b1")
                    if b1 is not None and b1.get("estado") in {"aceptada", "en_curso"}:
                        return incierta("b1")
                if svc.revalidar_cerrojos is not None:
                    try:
                        svc.revalidar_cerrojos()
                    except Exception:  # noqa: BLE001
                        return incierta("cerrojo")
                if not anotar("neutralizando", "ok"):
                    return incierta("registro")
                try:
                    neutralizado = svc.neutralizar()
                except Exception:  # noqa: BLE001
                    return incierta("neutralizar")
                if not getattr(neutralizado, "ok", False):
                    return incierta(getattr(neutralizado, "motivo", "neutralizar"))
                if not anotar("sustituyendo", "ok"):
                    return incierta("registro")
                for sustitucion in plan.sustituciones:
                    if sustitucion.contenido:
                        contenido = sustitucion.contenido
                        if sha256_bytes(contenido) != sustitucion.sha256:
                            return incierta("origen")
                    else:
                        try:
                            contenido = svc.leer_origen(repo, sustitucion.origen)
                        except Exception:  # noqa: BLE001
                            return incierta("origen")
                    try:
                        resultado = svc.sustituir(
                            os.path.dirname(sustitucion.destino),
                            os.path.basename(sustitucion.destino),
                            contenido,
                            modo=sustitucion.modo,
                            uid=uid,
                            gid=gid,
                        )
                    except Exception:  # noqa: BLE001 — disco lleno, permisos, etc.
                        return incierta("sustitucion")
                    if not _ok(resultado):
                        return incierta("sustitucion")
                if not anotar("verificando", "ok"):
                    return incierta("registro")
                try:
                    codigo, _ = svc.daemon_reload()
                except Exception:  # noqa: BLE001
                    return incierta("reload")
                if codigo != 0:
                    return incierta("reload")
                if svc.verificar_guarda is not None:
                    try:
                        guarda_cargada = svc.verificar_guarda()
                    except Exception:  # noqa: BLE001
                        return incierta("guarda")
                    if guarda_cargada is not True:
                        return incierta("guarda")
                hashes = {SHIM_DESTINO: plan.shim}
                hashes.update({s.destino: s.sha256 for s in plan.sustituciones})
                try:
                    verificacion = svc.verificar(hashes=hashes)
                except Exception:  # noqa: BLE001
                    return incierta("verificacion")
                if not getattr(verificacion, "ok", False):
                    return incierta(getattr(verificacion, "motivo", "verificacion"))
                if svc.revalidar_cerrojos is not None:
                    try:
                        svc.revalidar_cerrojos()
                    except Exception:  # noqa: BLE001
                        return incierta("cerrojo")
                try:
                    retirado = svc.retirar_cierre(dir_fd, identificador)
                except Exception:  # noqa: BLE001
                    return incierta("reapertura")
                if not _ok(retirado):
                    return incierta("reapertura")
                if not anotar("migrada", "ok"):
                    # La escritura pudo fallar antes o después de publicar: no
                    # afirmamos qué fase quedó persistida en el disco.
                    return Salida(70, "incierta", "registro", None)
                return Salida(0, "hecho", "ok", "migrada")
            finally:
                with contextlib.suppress(OSError):
                    os.close(dir_fd)
        finally:
            svc.liberar_admision(fd_adm)
    finally:
        svc.liberar_ops(fd_ops)
