#!/usr/bin/python3 -I
"""Reconcilia a mano una reserva OPS4 activa que quedó huérfana.

Prototipo de operador, **no automático**: no lo llama la app, ni el socket, ni
un temporizador. Solo un root que lo ejecute a propósito puede cerrar una
reserva activa. Se exige `--si` para escribir o `--seco` para simular; nunca se
emite `hecha`.

Antes de escribir se toman el cerrojo de admisión y el cerrojo de operaciones
(el segundo se mantiene hasta publicar), se consulta systemd dos veces sin
shell (unidades OPS4 y trabajos OPS4; el socket activo no bloquea), se lee el
estado estricto y se comprueban las marcas durables: `intentos/<id>` vacía,
`0600`, de root; en `en_curso`, además una marca `inv-...` con el mismo id; y
el consumo `consumidos/autorizacion-<id>`, que se crea antes del terminal. La
publicación es un CAS exacto bajo el cerrojo de publicación del estado.

Clasificación cerrada y deliberadamente pobre:

- `aceptada` con más de 300 s y marcas coherentes -> `fallida`/`reconciliada`.
- `en_curso` con marcas coherentes -> `incierta`/`reconciliada`.

No decide si hubo efectos ni sustituye al reconciliador completo de B1.5. La
comprobación es una foto: el socket y el cerrojo de operaciones tomado por este
proceso no impiden que, después de soltarlo, empiece otra operación. La salida
es un JSON cerrado; los códigos son los documentados en
`docs/design/ops4-n3-reconciliador-reserva.md`.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum, StrEnum

try:  # importado como paquete (pruebas, `python -m`): una identidad de módulo
    from .admision_ops4 import AdmisionCerradaError, liberar_admision, tomar_admision  # noqa: E402
    from .escritor_estado_actualizar_ops4 import (  # noqa: E402
        CODIGO_RECONCILIADA,
        ESTADOS_RECONCILIADOS,
        ResultadoEscritura,
        ResultadoLectura,
        leer_estado_estricto,
        propietario_servicio,
        publicar_terminal_condicional,
    )
    from .registro_repeticiones_ops4 import (  # noqa: E402
        PREFIJO_AUTORIZACION,
        abrir_directorio_autorizaciones,
        abrir_directorio_intentos,
        reclamar_autorizacion,
    )
except ImportError:  # instalado como script suelto en /usr/local/lib/zascarr
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from admision_ops4 import AdmisionCerradaError, liberar_admision, tomar_admision  # noqa: E402
    from escritor_estado_actualizar_ops4 import (  # noqa: E402
        CODIGO_RECONCILIADA,
        ESTADOS_RECONCILIADOS,
        ResultadoEscritura,
        ResultadoLectura,
        leer_estado_estricto,
        propietario_servicio,
        publicar_terminal_condicional,
    )
    from registro_repeticiones_ops4 import (  # noqa: E402
        PREFIJO_AUTORIZACION,
        abrir_directorio_autorizaciones,
        abrir_directorio_intentos,
        reclamar_autorizacion,
    )

#: Cerrojo único de operaciones; solo cambia en pruebas, como en `_cerrojo.sh`.
RUTA_CERROJO = "/run/zascarr-ops.lock"
#: Rutas de confianza para localizar systemctl sin heredar el PATH del operador.
PATH_FIJO = "/usr/sbin:/usr/bin:/sbin:/bin"
TIEMPO_SYSTEMCTL_S = 5
MAX_SALIDA_SYSTEMCTL = 64 * 1024
PATRON_OPS4 = "zascarr-actualizar*"
#: Estados de systemd que todavía pueden ejecutar o arrancar el trabajo.
ESTADOS_VIVOS = "active,activating,deactivating,reloading"
#: El socket puede seguir activo: la admisión impide que entre una reserva nueva.
UNIDAD_SOCKET = "zascarr-actualizar.socket"
#: Una reserva `aceptada` más joven puede ser una admisión en curso.
EDAD_MINIMA_ACEPTADA_S = 300
#: En producción las marcas son de root; las pruebas lo sustituyen por su uid.
UID_ESPERADO = 0
_PREFIJO_INVOCACION = "inv-"
_ID = re.compile(r"[0-9a-f]{32}\Z")
_INVOCACION = re.compile(r"inv-[0-9a-f]{32}\Z")
_TRABAJO = re.compile(r"\s*(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s*\Z")
_PIES_JOBS = frozenset({"No jobs running.", "No jobs queued."})
_PIE_UNIDADES = "0 loaded units listed."


class CodigoSalida(IntEnum):
    """Códigos estables; ver el documento del prototipo."""

    OK = 0
    USO = 64
    DATOS = 65
    NO_DISPONIBLE = 69
    ERROR = 70
    OCUPADO = 75
    SIN_PERMISO = 77


class Motivo(StrEnum):
    """Motivo cerrado que viaja en el JSON; nunca texto del host."""

    OK = "ok"
    ROOT = "root"
    CONFIRMACION = "confirmacion"
    USO = "uso"
    ADMISION = "admision"
    CERROJO = "cerrojo"
    UNIDAD = "unidad"
    PLANTILLA = "plantilla"
    TRABAJOS = "trabajos"
    FOTO = "foto"
    SYSTEMCTL = "systemctl"
    ESTADO_AUSENTE = "estado_ausente"
    ESTADO_INVALIDO = "estado_invalido"
    ESTADO_TERMINAL = "estado_terminal"
    ID_AJENO = "id_ajeno"
    RELOJ = "reloj"
    EDAD = "edad"
    INTENTO = "intento"
    INVOCACION = "invocacion"
    CONSUMO = "consumo"
    CAS = "cas"
    PUBLICACION = "publicacion"
    INTERNO = "interno"


class Resultado(StrEnum):
    """Resultado de la invocación, cerrado para el JSON."""

    HECHO = "hecho"
    SECO = "seco"
    RECHAZADO = "rechazado"
    INCIERTO = "incierto"


class Quiescencia(StrEnum):
    """Resultado cerrado de una foto de systemd."""

    LIBRE = "libre"
    UNIDAD = "unidad"
    PLANTILLA = "plantilla"
    TRABAJOS = "trabajos"
    ERROR = "error"


@dataclass(frozen=True)
class SalidaSystemctl:
    """Salida mínima de una consulta a systemctl, sin texto libre del host."""

    codigo: int
    salida: str


@dataclass(frozen=True)
class FotoSystemd:
    """Evidencia normalizada de una foto; el socket queda fuera."""

    unidades: tuple[str, ...] = ()
    trabajos: tuple[str, ...] = ()


@dataclass(frozen=True)
class Informe:
    """Resultado cerrado de la reconciliación, sin rutas ni estado libre."""

    codigo: CodigoSalida
    motivo: Motivo
    resultado: Resultado = Resultado.RECHAZADO
    estado: str | None = None


Ejecutor = Callable[[list[str]], SalidaSystemctl]


def ejecutar_systemctl(argumentos: list[str]) -> SalidaSystemctl:
    """Ejecuta `systemctl` con argv fijo, sin shell y con un PATH de confianza.

    Cualquier error de arranque, plazo o decodificación devuelve un código
    distinto de cero para que el llamador falle cerrado. No se propaga la
    salida de error ni se interpreta texto libre.
    """
    try:
        proceso = subprocess.run(
            ["systemctl", *argumentos],
            env={"PATH": PATH_FIJO, "LC_ALL": "C", "LANG": "C", "SYSTEMD_COLORS": "0"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=TIEMPO_SYSTEMCTL_S,
            check=False,
            close_fds=True,
            text=True,
            encoding="utf-8",
            errors="strict",
        )
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
        return SalidaSystemctl(-1, "")
    return SalidaSystemctl(proceso.returncode, proceso.stdout or "")


def _consultar(ejecutar: Ejecutor, argumentos: list[str]) -> tuple[bool, str]:
    """Devuelve `(consulta_ok, salida)`; cualquier anomalía es `False`."""
    try:
        salida = ejecutar(argumentos)
    except Exception:  # noqa: BLE001 — un doble roto también es duda
        return False, ""
    if not isinstance(salida, SalidaSystemctl):
        return False, ""
    if salida.codigo != 0:
        return False, ""
    if len(salida.salida) > MAX_SALIDA_SYSTEMCTL:
        return False, ""
    return True, salida.salida


def _unidad_de_fila(texto: str) -> str | None:
    """Nombre de unidad de una fila de `list-units`, o `None` si no encaja.

    Se busca el primer token que sea una unidad OPS4: systemctl puede anteponer
    un marcador (`●`, `*`) como token separado. Cualquier fila sin unidad OPS4
    es evidencia inválida.
    """
    campos = texto.split()
    posicion = 0
    while posicion < len(campos) and campos[posicion] in ("●", "*"):
        posicion += 1
    if posicion >= len(campos):
        return None
    unidad = campos[posicion].lstrip("●*")
    if not unidad.startswith("zascarr-actualizar"):
        return None
    if not any(unidad.endswith(sufijo) for sufijo in (
        ".service", ".socket", ".timer", ".target", ".mount", ".path",
    )):
        return None
    return unidad


def tomar_foto(
    *, ejecutar: Ejecutor = ejecutar_systemctl,
) -> tuple[Quiescencia, FotoSystemd | None]:
    """Consulta unidades y trabajos OPS4 y devuelve una foto normalizada.

    El socket activo se ignora a propósito: la admisión ya impide que entre una
    petición nueva. Cualquier línea que no se pueda interpretar, cualquier
    unidad OPS4 no-socket viva, cualquier trabajo OPS4 (salvo el del socket) o
    cualquier job malformado devuelve una categoría cerrada. No crea ni para
    nada.
    """
    ok, salida = _consultar(ejecutar, [
        "list-units", "--all", "--plain", f"--state={ESTADOS_VIVOS}",
        "--no-legend", "--no-pager", PATRON_OPS4,
    ])
    if not ok:
        return Quiescencia.ERROR, None
    unidades: list[str] = []
    for linea in salida.splitlines():
        texto = linea.strip()
        if not texto or texto.startswith(_PIE_UNIDADES):
            continue
        unidad = _unidad_de_fila(texto)
        if unidad is None:
            return Quiescencia.ERROR, None
        if unidad == UNIDAD_SOCKET:
            continue
        unidades.append(unidad)
    ok, salida = _consultar(ejecutar, [
        "list-jobs", "--no-legend", "--no-pager",
    ])
    if not ok:
        return Quiescencia.ERROR, None
    trabajos: list[str] = []
    for linea in salida.splitlines():
        texto = linea.strip()
        if not texto or texto in _PIES_JOBS:
            continue
        coincidencia = _TRABAJO.fullmatch(texto)
        if coincidencia is None:
            return Quiescencia.ERROR, None
        unidad = coincidencia.group(2)
        if unidad == UNIDAD_SOCKET:
            continue
        if unidad.startswith("zascarr-actualizar"):
            trabajos.append(unidad)
    foto = FotoSystemd(tuple(unidades), tuple(trabajos))
    if trabajos:
        return Quiescencia.TRABAJOS, foto
    if unidades:
        if any("zascarr-actualizar-trabajo@" in unidad for unidad in unidades):
            return Quiescencia.PLANTILLA, foto
        return Quiescencia.UNIDAD, foto
    return Quiescencia.LIBRE, foto


def verificar_quiescencia(
    *, ejecutar: Ejecutor = ejecutar_systemctl,
) -> Quiescencia:
    """Atajo de `tomar_foto` para quien solo necesita la categoría."""
    return tomar_foto(ejecutar=ejecutar)[0]


def tomar_cerrojo_operaciones(ruta: object) -> int | None:
    """Toma el `flock` exclusivo no bloqueante del cerrojo de operaciones.

    Lo crea `0600` sin seguir enlaces si falta, igual que `_cerrojo.sh`. El
    descriptor se conserva hasta publicar el terminal; `None` significa que ya
    lo tiene otra operación. Cualquier otro error se eleva para fallar cerrado.
    """
    fd = os.open(
        os.fspath(ruta),
        os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        0o600,
    )
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise OSError("el cerrojo de operaciones no es un fichero regular")
        os.fchmod(fd, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return None
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(fd)
        raise
    return fd


def liberar_cerrojo(fd: int) -> None:
    """Cierra el descriptor; el `flock` se libera con él."""
    with contextlib.suppress(OSError):
        os.close(fd)


def ruta_cerrojo() -> str:
    """Ruta de producción salvo el override explícito de pruebas."""
    if os.environ.get("ZASCARR_PRUEBAS") == "1":
        alternativa = os.environ.get("OPS_LOCK_FILE")
        if alternativa:
            return alternativa
    return RUTA_CERROJO


def rutas_estado() -> tuple[str, str, str] | None:
    """Rutas fijas derivadas de los mismos directorios que usa el auxiliar.

    Devuelve estado, cerrojo de admisión y directorio `ops4`. Solo se aceptan
    rutas absolutas; una ruta relativa o vacía hace que no se escriba.
    """
    dir_ops = os.environ.get("ZASCARR_OPS_DIR", "/var/lib/zascarr/ops")
    dir_ops4 = os.environ.get("ZASCARR_OPS4_DIR", "/var/lib/zascarr/ops4")
    if not (os.path.isabs(dir_ops) and os.path.isabs(dir_ops4)):
        return None
    return (
        os.path.join(dir_ops, "actualizar-status.json"),
        os.path.join(dir_ops4, "admision.lock"),
        dir_ops4,
    )


def _validar_fichero(
    fd_dir: int, nombre: str, uid_esperado: int,
    contenido: bytes | None,
) -> bool:
    """Valida una marca regular, `0600`, del uid esperado y con contenido fijo.

    `contenido=None` exige fichero vacío. No sigue enlaces, no abre FIFO y no
    acepta tamaños distintos. Cualquier error es `False` (fallo cerrado).
    """
    try:
        fd = os.open(
            nombre,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=fd_dir,
        )
    except OSError:
        return False
    try:
        try:
            info = os.fstat(fd)
        except OSError:
            return False
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != uid_esperado
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            return False
        if contenido is None:
            return info.st_size == 0 and os.read(fd, 1) == b""
        if info.st_size != len(contenido):
            return False
        datos = b""
        while len(datos) < len(contenido):
            bloque = os.read(fd, len(contenido) - len(datos))
            if not bloque:
                return False
            datos += bloque
        return datos == contenido
    except OSError:
        return False
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)


def _validar_intento(fd_dir: int, id_: str, uid_esperado: int) -> bool:
    """La marca `<id>` debe ser regular, `0600`, del uid esperado y vacía."""
    return _validar_fichero(fd_dir, id_, uid_esperado, None)


def _validar_invocacion(fd_dir: int, id_: str, uid_esperado: int) -> bool:
    """Busca una marca `inv-...` con el id de la reserva.

    Las marcas históricas de otras reservas se ignoran si su contenido es otro
    id válido; una marca `inv-` malformada, un enlace o un contenido extraño es
    duda y no se reconcilia. Al menos una debe contener `"<id>\\n"`.
    """
    try:
        nombres = os.listdir(fd_dir)
    except OSError:
        return False
    encontrada = False
    for nombre in nombres:
        if not nombre.startswith(_PREFIJO_INVOCACION):
            continue
        if _INVOCACION.fullmatch(nombre) is None:
            return False
        try:
            fd = os.open(
                nombre,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                dir_fd=fd_dir,
            )
        except OSError:
            return False
        try:
            try:
                info = os.fstat(fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_uid != uid_esperado
                    or stat.S_IMODE(info.st_mode) != 0o600
                ):
                    return False
                if info.st_size != 33:
                    return False
                datos = b""
                while len(datos) < 33:
                    bloque = os.read(fd, 33 - len(datos))
                    if not bloque:
                        return False
                    datos += bloque
            except OSError:
                return False
        finally:
            with contextlib.suppress(OSError):
                os.close(fd)
        if datos == (id_ + "\n").encode("ascii"):
            encontrada = True
        elif (
            len(datos) == 33
            and datos.endswith(b"\n")
            and _ID.fullmatch(datos[:-1].decode("ascii", "ignore"))
        ):
            continue
        else:
            return False
    return encontrada


def _abrir_intentos(dir_ops4: str, uid_esperado: int) -> int | None:
    try:
        return abrir_directorio_intentos(
            os.path.join(dir_ops4, "intentos"),
            uid_esperado=uid_esperado,
            modo_esperado=0o700,
        )
    except Exception:  # noqa: BLE001 — directorio no acreditado
        return None


def _abrir_consumidos(dir_ops4: str, uid_esperado: int) -> int | None:
    try:
        return abrir_directorio_autorizaciones(
            os.path.join(dir_ops4, "consumidos"),
            uid_esperado=uid_esperado,
            modo_esperado=0o700,
        )
    except Exception:  # noqa: BLE001 — directorio no acreditado
        return None


def _consumir(dir_ops4: str, id_: str, uid_esperado: int) -> bool:
    """Crea (o valida, si ya existe) el consumo durable antes del terminal."""
    fd = _abrir_consumidos(dir_ops4, uid_esperado)
    if fd is None:
        return False
    try:
        try:
            reclamar_autorizacion(id_, directorio_fd=fd)
        except Exception:  # noqa: BLE001 — no se acredita el consumo
            return False
        # Vale tanto una marca recién creada como una idempotente ya existente,
        # pero en ambos casos debe ser regular, 0600, del uid esperado y vacía.
        return _validar_fichero(
            fd, f"{PREFIJO_AUTORIZACION}{id_}", uid_esperado, None,
        )
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)


def _comprobar_consumo_seco(dir_ops4: str, id_: str, uid_esperado: int) -> bool:
    """Comprueba el directorio de consumo sin crear la marca (modo seco).

    Si la marca ya existe, la valida; si no existe, el consumo se podría crear
    (el modo seco no lo demuestra, solo comprueba que el directorio es
    acreditable). No crea nada.
    """
    fd = _abrir_consumidos(dir_ops4, uid_esperado)
    if fd is None:
        return False
    try:
        try:
            nombres = os.listdir(fd)
        except OSError:
            return False
        nombre = f"{PREFIJO_AUTORIZACION}{id_}"
        if nombre not in nombres:
            return True
        return _validar_fichero(fd, nombre, uid_esperado, None)
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)


def _leer_reserva(
    ruta_estado: str, id_: str, ahora: int,
) -> tuple[Informe | None, dict[str, object] | None]:
    """Lee el estado estricto y exige una reserva activa del `id` indicado."""
    try:
        lectura, datos = leer_estado_estricto(ruta_estado)
    except Exception:  # noqa: BLE001 — el lector estricto no debe lanzar
        return Informe(CodigoSalida.DATOS, Motivo.ESTADO_INVALIDO), None
    if lectura is ResultadoLectura.AUSENTE:
        return Informe(CodigoSalida.DATOS, Motivo.ESTADO_AUSENTE), None
    if lectura is not ResultadoLectura.OK or datos is None:
        return Informe(CodigoSalida.DATOS, Motivo.ESTADO_INVALIDO), None
    estado = datos.get("estado")
    if estado in ("hecha", "fallida", "incierta"):
        return Informe(CodigoSalida.DATOS, Motivo.ESTADO_TERMINAL), None
    if estado not in ("aceptada", "en_curso"):
        return Informe(CodigoSalida.DATOS, Motivo.ESTADO_INVALIDO), None
    if datos.get("id") != id_:
        return Informe(CodigoSalida.DATOS, Motivo.ID_AJENO), None
    inicio = datos.get("inicio_epoch")
    actualizado = datos.get("actualizado_epoch")
    if type(inicio) is not int or type(actualizado) is not int:
        return Informe(CodigoSalida.DATOS, Motivo.ESTADO_INVALIDO), None
    if ahora < actualizado or ahora < inicio:
        return Informe(CodigoSalida.DATOS, Motivo.RELOJ), None
    return None, datos


def _validar_marcas(
    dir_ops4: str, id_: str, estado: str, uid_esperado: int,
) -> Informe | None:
    """Comprueba la marca de intento y, si procede, la de invocación."""
    fd = _abrir_intentos(dir_ops4, uid_esperado)
    if fd is None:
        return Informe(CodigoSalida.NO_DISPONIBLE, Motivo.INTENTO)
    try:
        if not _validar_intento(fd, id_, uid_esperado):
            return Informe(CodigoSalida.DATOS, Motivo.INTENTO)
        if estado == "en_curso" and not _validar_invocacion(fd, id_, uid_esperado):
            return Informe(CodigoSalida.DATOS, Motivo.INVOCACION)
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)
    return None


def _validar_foto(
    ejecutar: Ejecutor, foto_anterior: FotoSystemd,
) -> Informe | None:
    """Toma la segunda foto y exige que sea libre e idéntica a la primera."""
    quiescencia, foto = tomar_foto(ejecutar=ejecutar)
    if quiescencia is Quiescencia.ERROR or foto is None:
        return Informe(CodigoSalida.NO_DISPONIBLE, Motivo.SYSTEMCTL)
    if quiescencia is not Quiescencia.LIBRE:
        return Informe(
            CodigoSalida.OCUPADO, Motivo(quiescencia.value),
        )
    if foto != foto_anterior:
        return Informe(CodigoSalida.OCUPADO, Motivo.FOTO)
    return None


def _flujo(
    *,
    id_: str,
    ahora: int,
    ruta_estado: str,
    dir_ops4: str,
    seco: bool,
    uid_esperado: int,
    ejecutar: Ejecutor,
    propietario: tuple[int, int] | None,
    consumir: Callable[[str, str, int], bool],
    comprobar_consumo: Callable[[str, str, int], bool],
    publicar: Callable[..., ResultadoEscritura],
) -> Informe:
    quiescencia, foto = tomar_foto(ejecutar=ejecutar)
    if quiescencia is Quiescencia.ERROR or foto is None:
        return Informe(CodigoSalida.NO_DISPONIBLE, Motivo.SYSTEMCTL)
    if quiescencia is not Quiescencia.LIBRE:
        return Informe(CodigoSalida.OCUPADO, Motivo(quiescencia.value))
    lectura, datos = _leer_reserva(ruta_estado, id_, ahora)
    if lectura is not None or datos is None:
        return lectura or Informe(CodigoSalida.DATOS, Motivo.ESTADO_INVALIDO)
    estado = datos["estado"]
    if estado == "aceptada":
        inicio = datos["inicio_epoch"]
        if type(inicio) is not int or ahora - inicio <= EDAD_MINIMA_ACEPTADA_S:
            return Informe(CodigoSalida.DATOS, Motivo.EDAD)
        objetivo = "fallida"
    elif estado == "en_curso":
        objetivo = "incierta"
    else:
        return Informe(CodigoSalida.DATOS, Motivo.ESTADO_INVALIDO)
    if objetivo not in ESTADOS_RECONCILIADOS:
        return Informe(CodigoSalida.ERROR, Motivo.INTERNO)
    marcas = _validar_marcas(dir_ops4, id_, estado, uid_esperado)
    if marcas is not None:
        return marcas
    if seco:
        if not comprobar_consumo(dir_ops4, id_, uid_esperado):
            return Informe(CodigoSalida.NO_DISPONIBLE, Motivo.CONSUMO)
    else:
        if not consumir(dir_ops4, id_, uid_esperado):
            return Informe(CodigoSalida.NO_DISPONIBLE, Motivo.CONSUMO)
    segunda = _validar_foto(ejecutar, foto)
    if segunda is not None:
        return segunda
    if seco:
        return Informe(
            CodigoSalida.OK, Motivo.OK, Resultado.SECO, estado=objetivo,
        )
    try:
        resultado = publicar(
            ruta_estado, datos, ahora=ahora, id_=id_,
            inicio_epoch=datos["inicio_epoch"], estado=objetivo,
            codigo=CODIGO_RECONCILIADA, propietario=propietario,
        )
    except Exception:  # noqa: BLE001 — pudo escribirse o no; no se afirma éxito
        return Informe(
            CodigoSalida.ERROR, Motivo.PUBLICACION, Resultado.INCIERTO,
        )
    if resultado is ResultadoEscritura.OK:
        return Informe(
            CodigoSalida.OK, Motivo.OK, Resultado.HECHO, estado=objetivo,
        )
    if resultado is ResultadoEscritura.INCIERTO:
        return Informe(
            CodigoSalida.ERROR, Motivo.PUBLICACION, Resultado.INCIERTO,
        )
    if resultado is ResultadoEscritura.INVALIDO:
        return Informe(CodigoSalida.DATOS, Motivo.CAS)
    return Informe(CodigoSalida.ERROR, Motivo.INTERNO)


def reconciliar(
    *,
    id_: str,
    ahora: int,
    ruta_estado: str,
    ruta_admision: str,
    dir_ops4: str,
    ruta_del_cerrojo: str,
    seco: bool,
    uid_esperado: int = 0,
    ejecutar: Ejecutor = ejecutar_systemctl,
    admitir: Callable[[object], int | None] = tomar_admision,
    liberar: Callable[[int], None] = liberar_admision,
    propietario: tuple[int, int] | None = None,
    consumir: Callable[[str, str, int], bool] = _consumir,
    comprobar_consumo: Callable[[str, str, int], bool] = _comprobar_consumo_seco,
    publicar: Callable[..., ResultadoEscritura] = publicar_terminal_condicional,
) -> Informe:
    """Cierra una reserva activa si todas las comprobaciones son concluyentes.

    Toma el cerrojo de admisión y el de operaciones (y los conserva hasta el
    final), hace la primera foto de systemd, valida estado y marcas, consume la
    autorización antes del terminal y repite la foto justo antes del CAS. En
    modo `seco` no crea consumo ni escribe estado. Cualquier duda devuelve un
    código distinto de 0 sin terminal.
    """
    if type(id_) is not str or _ID.fullmatch(id_) is None:
        return Informe(CodigoSalida.USO, Motivo.USO)
    if type(ahora) is not int or not 0 <= ahora < 2**63:
        return Informe(CodigoSalida.ERROR, Motivo.RELOJ)
    try:
        admision = admitir(ruta_admision)
    except AdmisionCerradaError:
        return Informe(CodigoSalida.OCUPADO, Motivo.ADMISION)
    except Exception:  # noqa: BLE001 — no se puede admitir con seguridad
        return Informe(CodigoSalida.NO_DISPONIBLE, Motivo.ADMISION)
    if admision is None:
        return Informe(CodigoSalida.OCUPADO, Motivo.ADMISION)
    try:
        try:
            fd_operaciones = tomar_cerrojo_operaciones(ruta_del_cerrojo)
        except Exception:  # noqa: BLE001 — cerrojo no acreditable
            return Informe(CodigoSalida.NO_DISPONIBLE, Motivo.CERROJO)
        if fd_operaciones is None:
            return Informe(CodigoSalida.OCUPADO, Motivo.CERROJO)
        try:
            return _flujo(
                id_=id_, ahora=ahora, ruta_estado=ruta_estado,
                dir_ops4=dir_ops4, seco=seco, uid_esperado=uid_esperado,
                ejecutar=ejecutar, propietario=propietario,
                consumir=consumir, comprobar_consumo=comprobar_consumo,
                publicar=publicar,
            )
        finally:
            liberar_cerrojo(fd_operaciones)
    finally:
        # El descriptor se cierra al salir igualmente; el cerrojo no queda tomado.
        with contextlib.suppress(Exception):
            liberar(admision)


class _UsoInvalidoError(Exception):
    """Argumentos inválidos sin imprimir texto de argparse."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # noqa: N802 — API de argparse
        raise _UsoInvalidoError(message)


def _emitir(informe: Informe, id_: str | None) -> int:
    """Publica el JSON cerrado y devuelve el código de salida."""
    print(json.dumps(
        {
            "version": 1,
            "codigo": int(informe.codigo),
            "resultado": informe.resultado.value,
            "motivo": informe.motivo.value,
            "id": id_,
            "estado": informe.estado,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ))
    return int(informe.codigo)


def main(
    argv: list[str] | None = None,
    *,
    ejecutar: Ejecutor = ejecutar_systemctl,
) -> int:
    """Entrada del comando fijo; no se ejecuta sola ni desde la app."""
    parser = _Parser(
        prog="zascarr-reconciliar-reserva-ops4",
        description=(
            "Cierra a mano una reserva OPS4 activa huérfana. Exige root y "
            "--id con el intento exacto; --seco simula y --si escribe. "
            "No actualiza ni arranca nada."
        ),
    )
    parser.add_argument(
        "--id", action="append", metavar="ID",
        help="id de 32 hexadecimales minúsculas del intento que se quiere cerrar",
    )
    parser.add_argument(
        "--seco", action="store_true",
        help="comprueba y muestra lo que haría, sin consumir ni escribir",
    )
    parser.add_argument(
        "--si", action="store_true",
        help="confirma el consumo y la escritura del terminal",
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(CodigoSalida.OK if exc.code == 0 else CodigoSalida.USO)
    except _UsoInvalidoError:
        return _emitir(Informe(CodigoSalida.USO, Motivo.USO), None)
    id_: str | None = None
    if args.id is not None and len(args.id) == 1 and _ID.fullmatch(args.id[0]):
        id_ = args.id[0]
    if os.geteuid() != 0:
        return _emitir(Informe(CodigoSalida.SIN_PERMISO, Motivo.ROOT), id_)
    if args.id is None or len(args.id) != 1 or id_ is None:
        return _emitir(Informe(CodigoSalida.USO, Motivo.USO), None)
    if args.seco == args.si:
        return _emitir(Informe(CodigoSalida.USO, Motivo.CONFIRMACION), id_)
    try:
        rutas = rutas_estado()
        if rutas is None:
            return _emitir(Informe(CodigoSalida.USO, Motivo.USO), id_)
        ruta_estado, ruta_admision, dir_ops4 = rutas
        propietario = propietario_servicio(ruta_estado)
        informe = reconciliar(
            id_=id_, ahora=int(time.time()),
            ruta_estado=ruta_estado, ruta_admision=ruta_admision,
            dir_ops4=dir_ops4, ruta_del_cerrojo=ruta_cerrojo(),
            seco=args.seco, uid_esperado=UID_ESPERADO,
            ejecutar=ejecutar, propietario=propietario,
            admitir=lambda ruta: tomar_admision(ruta, permitir_cierre=True),
        )
    except Exception:  # noqa: BLE001 — nunca se presenta una duda como éxito
        informe = Informe(CodigoSalida.ERROR, Motivo.INTERNO)
    return _emitir(informe, id_)


if __name__ == "__main__":
    sys.exit(main())
