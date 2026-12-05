# ruff: noqa: E501
"""
Lector de RAR por subproceso (`lsar` / `unar`) — #418 (BL-PORT3), compartido con #344.

Es un envoltorio SIN dominio de portadas: lista un archivo y lee UNA entrada ya verificada. Quién
elige la página, la recorta o recuerda un fallo es cosa de quien lo llama. Reglas (spec BL-PORT3
FR-02..FR-09 y evaluación de `unar` de #308):

- Sin shell: argumentos en lista, ruta absoluta del ejecutable, entorno mínimo con un `HOME` dentro
  del directorio temporal propio.
- Grupo de procesos propio, con tiempo máximo (se mata el grupo entero) y vigilancia del tamaño de lo
  escrito; tope de `stdout`/`stderr`. NO se usa `RLIMIT_AS` (mata a `unar`: SIGSEGV con 96 MiB).
- Un código de salida 0 no prueba nada (`lsar` lista un truncado y `unar` sale 0 sin escribir):
  la entrada extraída se verifica por tamaño y CRC32 contra el listado.
- Se extrae por ÍNDICE, nunca por nombre (los nombres llevan corchetes, que `unar` toma por
  comodines) y a un directorio temporal vacío que se borra siempre. El original no se toca.
- Un solo lector vivo en todo el proceso (`RAR_SIMULTANEOS`): 25,8 MiB por proceso en una Pi de
  512 MB compartida.
- Segundo lector (BL-LEC6, ADR 0028): si la EXTRACCIÓN de `unar` falla por `ilegible`, se repite con
  `bsdtar` (libarchive) bajo el mismo encierro y turno, en una carpeta nueva, y solo se acepta lo que
  cuadra entrada a entrada con el listado de `lsar`. Los demás motivos no dan segundo intento.
  Revisión 2 (dictamen de SecOps sobre `338b7d21`): apagado por defecto, solo se acepta lo que `bsdtar`
  identifica como RAR, y tras cada `bsdtar` se devuelven los permisos para poder borrar (`borrar_arbol`).
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
import time
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import structlog

from zascarr.config import get_settings
from zascarr.core.formato_contenedor import (
    IMAGE_EXTS,
    RUIDO,
    es_basura_de_sistema,
    natural_key,
)
from zascarr.models import MotivoRar

logger = structlog.get_logger()

#: Topes de lectura (spec §5.3). Los máximos observados en #308 fueron 324 entradas y 221 MiB.
RAR_MAX_ENTRADAS = 1000
RAR_MAX_BYTES_DECLARADOS = 500 * 1024 * 1024
RAR_MAX_SALIDA_LISTADO = 4 * 1024 * 1024
RAR_MAX_SALIDA_ERROR = 64 * 1024
RAR_TIMEOUT_LISTAR_S = 15.0
RAR_TIMEOUT_EXTRAER_S = 10.0
RAR_SIMULTANEOS = 1
#: #528: `lsar -j` repite el objeto interno del sólido (~29 KB) en CADA entrada; con ~140 páginas
#: la salida pasa de 4 MiB. `-json-skip-solid-information` lo omite y deja el JSON en lo que hace
#: falta (índice, nombre, tamaño y CRC). Requiere `unar` 1.10.8 (Debian trixie). En un binario
#: antiguo (1.10.1 de bookworm) el flag no existe: `listar` lo reintenta UNA vez sin él para no
#: romper ese runtime, y el sólido grande vuelve a quedar limitado por el tope de salida.
_FLAG_SIN_SOLIDOS = "-json-skip-solid-information"
#: Firma EXACTA que da el `lsar` 1.10.1 al no conocer el flag (`Unknown option …`, por stdout).
#: El reintento se limita a ella: no basta con que el mensaje diga «unknown».
_FIRMA_1_10_1_SIN_FLAG = b"unknown option -json-skip-solid-information"
#: Tope de memoria residente del lector (proceso y descendientes), vigilado en el bucle de 20 ms: sin
#: `RLIMIT_AS` (rompe `unar`), un diccionario hostil de RAR 5 podría dejar al OOM del contenedor elegir
#: víctima entre `unar` y la app. El máximo medido en #308 fue 25,8 MiB (dictamen SecOps M-1).
RAR_MAX_RSS = 128 * 1024 * 1024
#: Cuánto espera un hilo su turno de lector antes de rendirse (`OCUPADO`): sin tope, una rejilla fría
#: de portadas RAR dejaría los hilos del ejecutor esperando el semáforo (dictamen SecOps M-2).
RAR_ESPERA_TURNO_S = 2.5

#: Un listado vacío de un archivo mayor que esto no es «sin entradas» sino un archivo truncado.
_UMBRAL_LISTADO_VACIO = 1024 * 1024
_ENTORNO_PATH = "/usr/bin:/bin"
_SONDEO_S = 0.02

_SEMAFORO = threading.BoundedSemaphore(RAR_SIMULTANEOS)
#: El hilo que ya tiene el turno (ver `turno`): sus llamadas a `_ejecutar` no lo vuelven a pedir.
_TURNO = threading.local()
#: ¿El `lsar` de este proceso conoce `_FLAG_SIN_SOLIDOS`? Se decide UNA vez y se recuerda: `None`
#: = todavía no se sabe (se prueba con el flag), `True` = sí (1.10.8), `False` = no (1.10.1). Así
#: el reintento no repite la comprobación en cada listado y el aviso sale una sola vez.
_SOPORTA_EL_FLAG: bool | None = None
_CANDADO_SOPORTE = threading.Lock()
#: BL-LEC6 (R4): ¿ya se avisó una vez de que falta `bsdtar`? Un solo aviso por proceso, sin rutas.
_LIBARCHIVE_AVISADO = False
_CANDADO_AVISO_LIBARCHIVE = threading.Lock()
#: BL-LEC6 (R5): opciones fijas de `bsdtar`. Nunca `-P`, `--insecure` ni `-s`: libarchive quita la `/` inicial
#: y rechaza `..` por defecto, y no se restauran dueño, permisos, atributos extendidos, ACL ni flags.
#: `-vvv` (rev. 2, R14): es lo único que hace decir a `bsdtar` qué formato ha leído («Archive Format: …», por stdout).
_OPCIONES_BSDTAR = ("-vvv", "--no-same-owner", "--no-same-permissions", "--no-xattrs", "--no-acls", "--no-fflags")
#: Rev. 2 (R14, C3): la salida estándar EXACTA que se acepta de `bsdtar`. 3.7.4 no deja fijar el formato de
#: lectura y decide por su cuenta: un RAR con un ZIP pegado lo lee como ZIP. Los nombres de las entradas van por
#: stderr (escapados), así que no pueden fingir esta línea.
_SALIDAS_RAR = (b"Archive Format: RAR,  Compression: none\n", b"Archive Format: RAR5,  Compression: none\n")


def _decidir_soporte(soportado: bool) -> None:
    """Guarda el soporte del flag la PRIMERA vez que se sabe. Si no lo soporta, deja un único aviso
    de observabilidad, sin ruta ni nombre de archivo (`cover.lsar_sin_flag`)."""
    global _SOPORTA_EL_FLAG
    with _CANDADO_SOPORTE:
        if _SOPORTA_EL_FLAG is not None:
            return
        _SOPORTA_EL_FLAG = soportado
    if not soportado:
        logger.warning("cover.lsar_sin_flag")


class ErrorRar(Exception):  # noqa: N818
    """Un RAR no se pudo listar o leer. `motivo` es la causa, de dominio; el mensaje nunca lleva
    rutas ni nombres de archivo."""

    def __init__(self, motivo: MotivoRar) -> None:
        super().__init__(motivo.value)
        self.motivo = motivo


@dataclass(frozen=True)
class EntradaRar:
    indice: int
    nombre: str
    tamano: int
    crc32: int | None
    es_directorio: bool
    cifrada: bool
    es_enlace: bool = False


@dataclass(frozen=True)
class Listado:
    entradas: tuple[EntradaRar, ...]


def _localizar(nombre: str) -> str | None:
    ruta = shutil.which(nombre)
    return str(Path(ruta).resolve()) if ruta else None


def disponible() -> bool:
    """¿Están `lsar` y `unar` en el sistema? No lanza nada."""
    return _localizar("lsar") is not None and _localizar("unar") is not None


def libarchive_disponible() -> bool:
    """BL-LEC6: ¿está `bsdtar` (segundo lector)? Es opcional: sin él todo funciona como antes."""
    return _localizar("bsdtar") is not None


def _avisar_sin_libarchive() -> None:
    global _LIBARCHIVE_AVISADO
    with _CANDADO_AVISO_LIBARCHIVE:
        if _LIBARCHIVE_AVISADO:
            return
        _LIBARCHIVE_AVISADO = True
    logger.warning("lector_rar.libarchive_no_disponible")


def _segundo_lector(exc: ErrorRar) -> str | None:
    """Ruta de `bsdtar` si el fallo de `unar` admite segundo intento (R1, R2, R4); si no, `None`.

    Solo `ilegible` lo admite. El interruptor se lee en cada llamada (R1b): apagarlo surte efecto ya.
    """
    if exc.motivo is not MotivoRar.ILEGIBLE:
        return None
    if not get_settings().lector_rar_libarchive_enabled:
        return None
    bsdtar = _localizar("bsdtar")
    if bsdtar is None:
        _avisar_sin_libarchive()
    return bsdtar


@contextlib.contextmanager
def _anotar_segundo_intento(operacion: str):
    """R11: un evento por segundo intento, con operación, resultado y duración; sin rutas ni nombres."""
    inicio = time.monotonic()
    resultado = MotivoRar.INESPERADO.value
    try:
        yield
        resultado = "ok"
    except ErrorRar as exc:
        resultado = exc.motivo.value
        raise
    finally:
        logger.info("lector_rar.segundo_intento", operacion=operacion, resultado=resultado,
                    ms=int((time.monotonic() - inicio) * 1000))


def _devolver_permisos(raiz: Path) -> None:
    """Rev. 2 (R15, C1): `u+rwx` a los directorios y `u+rw` a los ficheros bajo `raiz`, sin seguir enlaces.

    libarchive aplica el modo de los directorios del archivo AL TERMINAR aunque se pida `--no-same-permissions`:
    un directorio en 000 no se puede recorrer ni borrar, y la cuota no lo ve. Solo se llama con el subproceso ya
    muerto (grupo matado), así que nadie puede cambiar un directorio por un enlace entre `lstat` y `chmod`.
    Nunca lanza."""
    pendientes = [str(raiz)]
    while pendientes:
        actual = pendientes.pop()
        try:
            estado = os.lstat(actual)
            if not stat.S_ISDIR(estado.st_mode):
                continue
            os.chmod(actual, stat.S_IMODE(estado.st_mode) | 0o700)
            with os.scandir(actual) as hijos:
                for hijo in hijos:
                    if hijo.is_dir(follow_symlinks=False):
                        pendientes.append(hijo.path)
                    elif hijo.is_file(follow_symlinks=False):
                        with contextlib.suppress(OSError):
                            modo = stat.S_IMODE(hijo.stat(follow_symlinks=False).st_mode)
                            if modo & 0o600 != 0o600:
                                os.chmod(hijo.path, modo | 0o600)
        except OSError:
            continue


def borrar_arbol(ruta: Path) -> None:
    """Borra un temporal del lector aunque traiga directorios sin permisos (R15). Nunca lanza ni sigue enlaces."""
    if not ruta.is_symlink():
        _devolver_permisos(ruta)
    shutil.rmtree(ruta, ignore_errors=True)


def _bsdtar(ejecutar, argv: list[str], carpeta: Path, **kw) -> None:
    """Lanza `bsdtar` con `ejecutar` (`_ejecutar` o `_ejecutar_con_turno`), devuelve SIEMPRE los permisos de
    `carpeta` (R15) y exige código 0 y que haya leído RAR (R14). Lo extraído lo verifica quien llama (R8)."""
    try:
        codigo, salida, _error = ejecutar(argv, **kw)
    finally:
        _devolver_permisos(carpeta)
    if codigo != 0 or salida not in _SALIDAS_RAR:
        raise ErrorRar(MotivoRar.ILEGIBLE)


def _patron_literal(nombre: str) -> str:
    """El nombre de una entrada como patrón de libarchive que solo casa consigo mismo (R7)."""
    return re.sub(r"([\\*?\[\]])", r"\\\1", nombre)


def _crc_de_fichero(ruta: Path) -> int:
    crc = 0
    with open(ruta, "rb") as f:
        while bloque := f.read(1024 * 1024):
            crc = zlib.crc32(bloque, crc)
    return crc


def _tamano_directorio(carpeta: Path) -> int:
    total = 0
    for raiz, _dirs, ficheros in os.walk(carpeta):
        for f in ficheros:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(raiz, f)).st_size
    return total


def _matar_grupo(proc: subprocess.Popen) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(Exception):
        proc.wait(timeout=5)


def _rss_del_grupo(pid: int) -> int:
    """Memoria residente (bytes) del proceso `pid` y sus descendientes, leída de `/proc`; lo que no se
    puede leer cuenta 0 (un `/proc` sin `children` degrada a solo el proceso). Acotado a 64 procesos."""
    pagina = os.sysconf("SC_PAGE_SIZE")
    total, visitados, pendientes = 0, set(), [pid]
    while pendientes and len(visitados) < 64:
        actual = pendientes.pop()
        if actual in visitados:
            continue
        visitados.add(actual)
        try:
            with open(f"/proc/{actual}/statm") as fh:
                total += int(fh.read().split()[1]) * pagina
        except (OSError, ValueError, IndexError):
            continue
        with contextlib.suppress(OSError, ValueError):
            for tid in os.listdir(f"/proc/{actual}/task"):
                with open(f"/proc/{actual}/task/{tid}/children") as fh:
                    pendientes.extend(int(x) for x in fh.read().split())
    return total


def _leer_acotado(flujo, tope: int, destino: bytearray, desbordado: threading.Event) -> None:
    """Lee `flujo` hasta el final guardando como mucho `tope` bytes; si lo pasa, avisa y sigue
    vaciando para que el proceso no se bloquee escribiendo."""
    while True:
        trozo = flujo.read(65536)
        if not trozo:
            return
        if len(destino) + len(trozo) > tope:
            desbordado.set()
            destino.extend(trozo[: max(0, tope - len(destino))])
            continue
        destino.extend(trozo)


@contextlib.contextmanager
def turno():
    """El turno del único lector del proceso, con espera acotada (`RAR_ESPERA_TURNO_S`, si no `OCUPADO`).
    Reentrante en el hilo: quien lo toma para varias llamadas seguidas (listar y luego leer una entrada)
    lo conserva entre ellas y no lo pierde a mitad (dictamen SecOps N-2 b)."""
    if getattr(_TURNO, "tomado", False):
        yield
        return
    if not _SEMAFORO.acquire(timeout=RAR_ESPERA_TURNO_S):
        raise ErrorRar(MotivoRar.OCUPADO)
    _TURNO.tomado = True
    try:
        yield
    finally:
        _TURNO.tomado = False
        _SEMAFORO.release()


def _ejecutar(argv: list[str], *, home: Path, timeout: float, tope_salida: int,
              vigilar: Path | None = None, tope_escrito: int | None = None,
              pass_fds: tuple[int, ...] = ()) -> tuple[int, bytes, bytes]:
    """Lanza `argv` sin shell, en grupo propio, y devuelve `(código, stdout, stderr)`. Un solo lector
    vivo en todo el proceso: el turno se espera como mucho `RAR_ESPERA_TURNO_S`, si no `OCUPADO`.

    Falla con `ErrorRar`: `TIEMPO` si vence (se mata el grupo), `DEMASIADO_GRANDE` si la salida, lo
    escrito en `vigilar` o la memoria pasan del tope (se mata el grupo), `HERRAMIENTA_AUSENTE` si no
    arranca, `OCUPADO` si no hubo turno."""
    with turno():
        return _ejecutar_con_turno(argv, home=home, timeout=timeout, tope_salida=tope_salida,
                                   vigilar=vigilar, tope_escrito=tope_escrito,
                                   pass_fds=pass_fds)


def _ejecutar_con_turno(argv: list[str], *, home: Path, timeout: float, tope_salida: int,
                        vigilar: Path | None, tope_escrito: int | None,
                        pass_fds: tuple[int, ...] = ()) -> tuple[int, bytes, bytes]:
    """Con el turno ya tomado: lanza, vigila y mata el grupo (ver `_ejecutar`)."""
    entorno = {"PATH": _ENTORNO_PATH, "HOME": str(home), "LANG": "C.UTF-8", "TMPDIR": str(home)}
    for descriptor in pass_fds:
        os.set_inheritable(descriptor, True)
    try:
        proc = subprocess.Popen(                      # noqa: S603 — sin shell, lista, ruta absoluta
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=entorno, cwd=home, start_new_session=True, close_fds=True,
            pass_fds=pass_fds)
    except OSError as exc:
        raise ErrorRar(MotivoRar.HERRAMIENTA_AUSENTE) from exc
    salida, error = bytearray(), bytearray()
    desbordado = threading.Event()
    hilos = [
        threading.Thread(target=_leer_acotado, args=(proc.stdout, tope_salida, salida, desbordado), daemon=True),
        threading.Thread(target=_leer_acotado, args=(proc.stderr, RAR_MAX_SALIDA_ERROR, error, threading.Event()), daemon=True),
    ]
    for h in hilos:
        h.start()
    limite = time.monotonic() + timeout
    motivo: MotivoRar | None = None
    try:
        while proc.poll() is None:
            if time.monotonic() >= limite:
                motivo = MotivoRar.TIEMPO
            elif (desbordado.is_set()
                    or (vigilar is not None and tope_escrito is not None
                        and _tamano_directorio(vigilar) > tope_escrito)
                    or _rss_del_grupo(proc.pid) > RAR_MAX_RSS):
                motivo = MotivoRar.DEMASIADO_GRANDE
            if motivo is not None:
                break
            time.sleep(_SONDEO_S)
    finally:
        # el grupo se mata siempre al salir: también si el hijo ya terminó pero dejó nietos
        _matar_grupo(proc)
        for h in hilos:
            h.join(timeout=2)
    if motivo is not None:
        raise ErrorRar(motivo)
    if desbordado.is_set():
        raise ErrorRar(MotivoRar.DEMASIADO_GRANDE)
    return proc.returncode, bytes(salida), bytes(error)


def _motivo_por_mensaje(texto: bytes) -> MotivoRar:
    """Lo que se puede deducir del mensaje de la herramienta; si no, `ilegible`. No se asume que
    haya mensaje: `unar -q` ocultaba errores en la primera prueba de #308."""
    t = texto.lower()
    if b"password" in t or b"encrypt" in t:
        return MotivoRar.CIFRADO
    if b"volume" in t or b"next part" in t or b"multi" in t:
        return MotivoRar.MULTIVOLUMEN
    return MotivoRar.ILEGIBLE


def _opcion_desconocida(codigo: int, salida: bytes, error: bytes) -> bool:
    """¿El fallo es EXACTAMENTE la firma de `lsar` 1.10.1 al no conocer el flag? (lo dice por stdout:
    «Unknown option -json-skip-solid-information.»). No se reintenta con cualquier «unknown»: un
    error real del archivo con esa palabra no debe disparar una segunda consulta."""
    texto = (error + salida[:4096]).lower()
    return codigo != 0 and _FIRMA_1_10_1_SIN_FLAG in texto


def _exigir_ruta_absoluta(ruta: Path) -> None:
    """Una ruta relativa que empezara por `-` sería una opción de `lsar`/`unar` (SecOps B-2). Las de la
    biblioteca son siempre absolutas."""
    if not ruta.is_absolute():
        raise ErrorRar(MotivoRar.ILEGIBLE)


def _entero(valor: object) -> int | None:
    if isinstance(valor, bool):
        return int(valor)
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str):
        with contextlib.suppress(ValueError):
            return int(valor, 0) if valor.lower().startswith("0x") else int(valor)
    return None


def _crc_de(bruto: dict) -> int | None:
    """CRC32 declarado de una entrada. La clave depende del formato (RAR4/RAR5): se acepta
    cualquiera que lleve «CRC» en el nombre, como entero o como 8 cifras hexadecimales."""
    for clave, valor in bruto.items():
        if "crc" not in str(clave).lower():
            continue
        if isinstance(valor, str) and len(valor) == 8:
            with contextlib.suppress(ValueError):
                return int(valor, 16)
        n = _entero(valor)
        if n is not None and 0 <= n <= 0xFFFFFFFF:
            return n
    return None


def _entrada_de(bruto: dict, posicion: int) -> EntradaRar:
    indice = _entero(bruto.get("XADIndex"))
    return EntradaRar(
        indice=posicion if indice is None else indice,
        nombre=str(bruto.get("XADFileName", "")),
        tamano=_entero(bruto.get("XADFileSize")) or 0,
        crc32=_crc_de(bruto),
        es_directorio=bool(_entero(bruto.get("XADIsDirectory"))),
        cifrada=bool(_entero(bruto.get("XADIsEncrypted"))),
        es_enlace=bool(_entero(bruto.get("XADIsLink"))),
    )


def listar(ruta: Path, *, temporal: Path, timeout: float = RAR_TIMEOUT_LISTAR_S,
           max_bytes_declarados: int = RAR_MAX_BYTES_DECLARADOS,
           pass_fds: tuple[int, ...] = ()) -> Listado:
    """Lista un RAR con `lsar -j -json-skip-solid-information` y comprueba los topes (nº de entradas,
    bytes declarados, salida).

    El flag #528 evita que un sólido grande repita el objeto interno del sólido en cada entrada
    (con ~140 páginas la salida superaba el tope de 4 MiB). Si el `lsar` instalado es anterior a
    1.10.8 y no conoce el flag, se reintenta **una sola vez** sin él: no se rompe ese runtime, pero
    el sólido grande sigue sujeto al tope de salida (comportamiento anterior). El soporte del flag
    se decide una vez por proceso (`_SOPORTA_EL_FLAG`) y, si falta, deja un único aviso
    `cover.lsar_sin_flag` sin ruta.

    `temporal` es una carpeta propia y vacía (se usa de `HOME`). Falla con `ErrorRar`."""
    lsar = _localizar("lsar")
    if lsar is None:
        raise ErrorRar(MotivoRar.HERRAMIENTA_AUSENTE)
    _exigir_ruta_absoluta(ruta)
    con_flag = _SOPORTA_EL_FLAG is not False
    argv = ([lsar, "-j", _FLAG_SIN_SOLIDOS, str(ruta)] if con_flag
            else [lsar, "-j", str(ruta)])
    codigo, salida, error = _ejecutar(
        argv, home=temporal, timeout=timeout, tope_salida=RAR_MAX_SALIDA_LISTADO,
        pass_fds=pass_fds)
    if con_flag and _opcion_desconocida(codigo, salida, error):
        _decidir_soporte(False)
        codigo, salida, error = _ejecutar(
            [lsar, "-j", str(ruta)],
            home=temporal, timeout=timeout, tope_salida=RAR_MAX_SALIDA_LISTADO,
            pass_fds=pass_fds)
    elif con_flag and codigo == 0:
        _decidir_soporte(True)
    if codigo != 0:
        raise ErrorRar(_motivo_por_mensaje(error + salida[:4096]))
    try:
        bruto = json.loads(salida)
        contenido = bruto["lsarContents"]
        entradas = tuple(_entrada_de(e, i) for i, e in enumerate(contenido))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ErrorRar(MotivoRar.ILEGIBLE) from exc
    # lo que llega de `lsar` es una entrada, no una verdad: un índice fuera de rango iría a `argv` y un
    # tamaño negativo eludiría el tope de bytes declarados (dictamen SecOps B-1)
    if any(not 0 <= e.indice < len(entradas) or e.tamano < 0 for e in entradas):
        raise ErrorRar(MotivoRar.ILEGIBLE)
    if len(entradas) > RAR_MAX_ENTRADAS or sum(e.tamano for e in entradas) > max_bytes_declarados:
        raise ErrorRar(MotivoRar.DEMASIADO_GRANDE)
    if any(e.cifrada for e in entradas):
        raise ErrorRar(MotivoRar.CIFRADO)
    try:
        tamano_archivo = ruta.stat().st_size
    except OSError as exc:
        raise ErrorRar(MotivoRar.ILEGIBLE) from exc
    # `lsar` lista un truncado con código 0: vacío en un archivo grande es sospechoso, no «sin imágenes»
    if not entradas and tamano_archivo > _UMBRAL_LISTADO_VACIO:
        raise ErrorRar(MotivoRar.ILEGIBLE)
    return Listado(entradas)


def _unico_fichero_regular(carpeta: Path) -> Path:
    """El único fichero de `carpeta`: ni enlaces simbólicos, ni dos ficheros, ni nada que escape."""
    hallados: list[Path] = []
    raiz_real = carpeta.resolve()
    for raiz, dirs, ficheros in os.walk(carpeta, followlinks=False):
        for nombre in (*dirs, *ficheros):
            p = Path(raiz) / nombre
            if p.is_symlink():
                raise ErrorRar(MotivoRar.ILEGIBLE)
        for nombre in ficheros:
            p = Path(raiz) / nombre
            if not str(p.resolve()).startswith(str(raiz_real) + os.sep):
                raise ErrorRar(MotivoRar.ILEGIBLE)
            hallados.append(p)
    if len(hallados) != 1:
        raise ErrorRar(MotivoRar.ILEGIBLE)
    return hallados[0]


def leer_entrada(ruta: Path, entrada: EntradaRar, tope: int, *, temporal: Path,
                 timeout: float = RAR_TIMEOUT_EXTRAER_S) -> bytes:
    """Extrae UNA entrada (por índice) y devuelve sus bytes, ya verificados contra el listado
    (tamaño y, si el listado lo trae, CRC32). `temporal` es una carpeta propia y vacía que el
    llamador borra. Falla con `ErrorRar`; un código 0 sin nada escrito es `ilegible`."""
    unar = _localizar("unar")
    if unar is None:
        raise ErrorRar(MotivoRar.HERRAMIENTA_AUSENTE)
    _exigir_ruta_absoluta(ruta)
    if entrada.indice < 0 or entrada.tamano < 0:
        raise ErrorRar(MotivoRar.ILEGIBLE)
    if entrada.es_directorio or entrada.tamano > tope:
        raise ErrorRar(MotivoRar.DEMASIADO_GRANDE)
    destino = temporal / "salida"
    destino.mkdir(mode=0o700)
    try:
        codigo, salida, error = _ejecutar(
            [unar, "-D", "-f", "-i", "-o", str(destino), str(ruta), str(entrada.indice)],
            home=temporal, timeout=timeout, tope_salida=RAR_MAX_SALIDA_ERROR,
            vigilar=destino, tope_escrito=min(tope, entrada.tamano) + 1)
        if codigo != 0:
            raise ErrorRar(_motivo_por_mensaje(error + salida))
        return _bytes_verificados(_unico_fichero_regular(destino), entrada, tope)
    except ErrorRar as exc:
        bsdtar = _segundo_lector(exc)
        if bsdtar is None:
            raise
    borrar_arbol(destino)
    with _anotar_segundo_intento("entrada"):
        fichero = _una_con_bsdtar(bsdtar, ruta, entrada, temporal / "salida-segundo", tope,
                                  home=temporal, timeout=timeout)
        return _bytes_verificados(fichero, entrada, tope)


def _una_con_bsdtar(bsdtar: str, ruta: Path, entrada: EntradaRar, trabajo: Path, tope: int, *,
                    home: Path, timeout: float, pass_fds: tuple[int, ...] = ()) -> Path:
    """Segundo lector para UNA entrada (R5, R7): carpeta nueva, patrón literal y `-q` (primera coincidencia).
    Devuelve el único fichero regular extraído; quien llama lo verifica contra el listado (R8)."""
    trabajo.mkdir(mode=0o700)
    _bsdtar(_ejecutar,
            [bsdtar, "-x", "-q", "-f", str(ruta), "-C", str(trabajo), *_OPCIONES_BSDTAR,
             "--", _patron_literal(entrada.nombre)],
            trabajo, home=home, timeout=timeout, tope_salida=RAR_MAX_SALIDA_ERROR,
            vigilar=trabajo, tope_escrito=min(tope, entrada.tamano) + 1, pass_fds=pass_fds)
    return _unico_fichero_regular(trabajo)


def _bytes_verificados(fichero: Path, entrada: EntradaRar, tope: int) -> bytes:
    """Lee la entrada extraída y la contrasta con el listado: tamaño y, si lo hay, CRC32."""
    try:
        estado = fichero.lstat()
        if estado.st_size != entrada.tamano or estado.st_size > tope:
            raise ErrorRar(MotivoRar.ILEGIBLE)
        datos = fichero.read_bytes()
    except OSError as exc:
        raise ErrorRar(MotivoRar.ILEGIBLE) from exc
    if len(datos) != entrada.tamano:
        raise ErrorRar(MotivoRar.ILEGIBLE)
    if entrada.crc32 is not None and zlib.crc32(datos) != entrada.crc32:
        raise ErrorRar(MotivoRar.ILEGIBLE)
    return datos


@contextlib.contextmanager
def carpeta_temporal(base: Path):
    """Carpeta privada (0700) dentro de `base` —la caché de portadas, nunca junto al original— que
    se borra SIEMPRE al salir, también ante excepción o tiempo agotado."""
    base.mkdir(parents=True, exist_ok=True)
    carpeta = Path(tempfile.mkdtemp(prefix="rar-", dir=base))
    try:
        os.chmod(carpeta, 0o700)
        yield carpeta
    finally:
        borrar_arbol(carpeta)


def extraer_entrada_a(ruta: Path, entrada: EntradaRar, destino: Path, tope: int, *,
                      temporal: Path, timeout: float = RAR_TIMEOUT_EXTRAER_S,
                      pass_fds: tuple[int, ...] = (),
                      destino_dir_fd: int | None = None) -> int:
    """Extrae UNA entrada por índice y la copia EN STREAMING a `destino` (sin cargarla entera).

    Verifica tamaño y CRC contra el listado mientras copia. `temporal` es una carpeta propia y
    vacía; `destino` debe estar dentro de un temporal del llamador (se abre con O_EXCL).
    """
    unar = _localizar("unar")
    if unar is None:
        raise ErrorRar(MotivoRar.HERRAMIENTA_AUSENTE)
    _exigir_ruta_absoluta(ruta)
    if entrada.indice < 0 or entrada.tamano < 0:
        raise ErrorRar(MotivoRar.ILEGIBLE)
    if entrada.es_directorio or entrada.tamano > tope:
        raise ErrorRar(MotivoRar.DEMASIADO_GRANDE)
    trabajo = temporal / f"salida-{entrada.indice}"
    trabajo.mkdir(mode=0o700)
    try:
        codigo, salida, error = _ejecutar(
            [unar, "-D", "-f", "-i", "-o", str(trabajo), str(ruta), str(entrada.indice)],
            home=temporal, timeout=timeout, tope_salida=RAR_MAX_SALIDA_ERROR,
            vigilar=trabajo, tope_escrito=min(tope, entrada.tamano) + 1,
            pass_fds=pass_fds)
        if codigo != 0:
            raise ErrorRar(_motivo_por_mensaje(error + salida))
        return _copiar_verificado(_unico_fichero_regular(trabajo), entrada, destino, tope, destino_dir_fd)
    except ErrorRar as exc:
        bsdtar = _segundo_lector(exc)
        if bsdtar is None:
            raise
    borrar_arbol(trabajo)
    with _anotar_segundo_intento("entrada"):
        fichero = _una_con_bsdtar(bsdtar, ruta, entrada, temporal / f"salida-{entrada.indice}-segundo", tope,
                                  home=temporal, timeout=timeout, pass_fds=pass_fds)
        return _copiar_verificado(fichero, entrada, destino, tope, destino_dir_fd)


def _copiar_verificado(fichero: Path, entrada: EntradaRar, destino: Path, tope: int,
                       destino_dir_fd: int | None) -> int:
    """Copia `fichero` a `destino` en streaming verificando tamaño y CRC contra el listado.

    Si la verificación falla, el `destino` que se creó aquí se borra: así un segundo intento puede volver
    a crearlo (se abre con O_EXCL). El `fichero` extraído se borra siempre.
    """
    creado = False
    try:
        estado = fichero.lstat()
        if estado.st_size != entrada.tamano or estado.st_size > tope:
            raise ErrorRar(MotivoRar.ILEGIBLE)
        crc = 0
        total = 0
        salida_fd = (os.open(destino.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                             | os.O_NOFOLLOW, 0o600, dir_fd=destino_dir_fd)
                     if destino_dir_fd is not None else None)
        try:
            entrada_f = open(fichero, "rb")  # noqa: SIM115
        except BaseException:
            if salida_fd is not None:
                os.close(salida_fd)
                _borrar_destino(destino, destino_dir_fd)
            raise
        with entrada_f, (os.fdopen(salida_fd, "wb") if salida_fd is not None
                         else open(destino, "xb")) as salida_f:
            creado = True
            while bloque := entrada_f.read(1024 * 1024):
                total += len(bloque)
                crc = zlib.crc32(bloque, crc)
                salida_f.write(bloque)
            salida_f.flush()
            os.fsync(salida_f.fileno())
        if total != entrada.tamano or total > tope:
            raise ErrorRar(MotivoRar.ILEGIBLE)
        if entrada.crc32 is not None and crc != entrada.crc32:
            raise ErrorRar(MotivoRar.ILEGIBLE)
        return total
    except (OSError, ErrorRar) as exc:
        if creado:
            _borrar_destino(destino, destino_dir_fd)
        if isinstance(exc, ErrorRar):
            raise
        raise ErrorRar(MotivoRar.ILEGIBLE) from exc
    finally:
        with contextlib.suppress(OSError):
            fichero.unlink()


def _borrar_destino(destino: Path, destino_dir_fd: int | None) -> None:
    with contextlib.suppress(OSError):
        if destino_dir_fd is not None:
            os.unlink(destino.name, dir_fd=destino_dir_fd)
        else:
            destino.unlink()


@dataclass(frozen=True)
class ImagenExtraida:
    """Una imagen ya extraída del RAR, con su ruta temporal y su tamaño."""
    ruta: Path
    tamano: int


def _exigir_nombre_seguro(nombre: str) -> None:
    """Valida el nombre de una entrada ANTES de llamar a `unar` (anti zip-slip)."""
    if not nombre or "\x00" in nombre or "\\" in nombre:
        raise ErrorRar(MotivoRar.ILEGIBLE)
    if nombre.startswith("/") or re.match(r"^[A-Za-z]:", nombre):
        raise ErrorRar(MotivoRar.ILEGIBLE)
    partes = PurePosixPath(nombre).parts
    if not partes or any(parte in ("", ".", "..") for parte in partes):
        raise ErrorRar(MotivoRar.ILEGIBLE)


def extraer_completo(ruta: Path, destino: Path, *, temporal: Path,
                     timeout: float, max_bytes: int, max_ficheros: int) -> tuple[ImagenExtraida, ...]:
    """Extrae el RAR ENTERO al directorio vacío `destino`, con el turno único compartido.

    Es el contrato nuevo de BL-LEC4: no reutiliza el tope de una entrada. Lista primero para
    conocer el tamaño declarado y luego deja que `unar` extraiga todo a un temporal; las rutas
    finales las sanea y renombra el servicio de caché. Falla con `ErrorRar`.

    BL-LEC6: si `unar` falla por `ilegible`, lo intenta `bsdtar` bajo el mismo turno, en una carpeta
    nueva dentro de `temporal`, y solo se acepta si cada imagen cuadra con el listado. Las imágenes
    devueltas pueden estar entonces fuera de `destino` (siempre dentro de `temporal`).
    """
    unar = _localizar("unar")
    if unar is None:
        raise ErrorRar(MotivoRar.HERRAMIENTA_AUSENTE)
    _exigir_ruta_absoluta(ruta)
    destino.mkdir(mode=0o700, parents=True, exist_ok=False)
    with turno():  # listado + extracción completos bajo el mismo turno
        listado = listar(ruta, temporal=temporal, max_bytes_declarados=max_bytes)
        if any(e.es_enlace for e in listado.entradas):
            raise ErrorRar(MotivoRar.ILEGIBLE)
        for entrada in listado.entradas:
            _exigir_nombre_seguro(entrada.nombre)
        imagenes = [e for e in listado.entradas
                    if not e.es_directorio and Path(e.nombre).suffix.lower() in IMAGE_EXTS
                    and Path(e.nombre).name.lower() not in RUIDO]
        if not imagenes:
            raise ErrorRar(MotivoRar.SIN_IMAGENES)
        if len(imagenes) > max_ficheros:
            raise ErrorRar(MotivoRar.DEMASIADO_GRANDE)
        if sum(e.tamano for e in imagenes) > max_bytes:
            raise ErrorRar(MotivoRar.DEMASIADO_GRANDE)
        codigo, salida, error = _ejecutar_con_turno(
            [unar, "-D", "-f", "-q", "-o", str(destino), str(ruta)],
            home=temporal, timeout=timeout, tope_salida=RAR_MAX_SALIDA_ERROR,
            vigilar=destino, tope_escrito=max_bytes, pass_fds=())
        if codigo != 0:
            fallo = ErrorRar(_motivo_por_mensaje(error + salida))
            bsdtar = _segundo_lector(fallo)
            if bsdtar is None:
                raise fallo
            # R6: lo que dejó `unar` se borra y el segundo lector escribe en una carpeta nueva y vacía.
            borrar_arbol(destino)
            carpeta = Path(tempfile.mkdtemp(prefix="segundo-", dir=temporal))
            with _anotar_segundo_intento("completo"):
                _bsdtar(_ejecutar_con_turno,
                        [bsdtar, "-x", "-f", str(ruta), "-C", str(carpeta), *_OPCIONES_BSDTAR],
                        carpeta, home=temporal, timeout=timeout, tope_salida=RAR_MAX_SALIDA_ERROR,
                        vigilar=carpeta, tope_escrito=max_bytes, pass_fds=())
                _verificar_contra_listado(carpeta, imagenes)
                return _imagenes_de(carpeta, max_ficheros=max_ficheros, max_bytes=max_bytes)
    return _imagenes_de(destino, max_ficheros=max_ficheros, max_bytes=max_bytes)


def _verificar_contra_listado(carpeta: Path, imagenes: list[EntradaRar]) -> None:
    """R8: cada imagen del listado está en `carpeta` con su nombre, tamaño y CRC32, como fichero regular
    propio; no hay enlaces ni imágenes que el listado no declare. Un código 0 no prueba nada."""
    raiz = carpeta.resolve()
    esperadas: set[Path] = set()
    for entrada in imagenes:
        fichero = carpeta / entrada.nombre
        try:
            if fichero.is_symlink() or not fichero.is_file():
                raise ErrorRar(MotivoRar.ILEGIBLE)
            estado = fichero.lstat()
            resuelta = fichero.resolve()
            if (estado.st_nlink != 1 or estado.st_size != entrada.tamano
                    or not str(resuelta).startswith(str(raiz) + os.sep)):
                raise ErrorRar(MotivoRar.ILEGIBLE)
            if entrada.crc32 is not None and _crc_de_fichero(fichero) != entrada.crc32:
                raise ErrorRar(MotivoRar.ILEGIBLE)
        except OSError as exc:
            raise ErrorRar(MotivoRar.ILEGIBLE) from exc
        esperadas.add(resuelta)
    for actual in carpeta.rglob("*"):
        if actual.is_symlink():
            raise ErrorRar(MotivoRar.ILEGIBLE)
        if (actual.is_file() and actual.suffix.lower() in IMAGE_EXTS and actual.name.lower() not in RUIDO
                and actual.resolve() not in esperadas):
            raise ErrorRar(MotivoRar.ILEGIBLE)


def _imagenes_de(carpeta: Path, *, max_ficheros: int, max_bytes: int) -> tuple[ImagenExtraida, ...]:
    """Las imágenes extraídas en `carpeta`, en orden natural, sin enlaces ni nada que escape (R9)."""
    raiz = carpeta.resolve()
    halladas: list[ImagenExtraida] = []
    total = 0
    for actual in carpeta.rglob("*"):
        if actual.is_symlink():
            raise ErrorRar(MotivoRar.ILEGIBLE)
        if not actual.is_file():
            continue
        if actual.lstat().st_nlink != 1:
            raise ErrorRar(MotivoRar.ILEGIBLE)
        resuelta = actual.resolve()
        if not str(resuelta).startswith(str(raiz) + os.sep):
            raise ErrorRar(MotivoRar.ILEGIBLE)
        # BL-LEC10: la basura se comprueba como todo lo demás (arriba), pero no se publica.
        if (actual.suffix.lower() not in IMAGE_EXTS
                or es_basura_de_sistema(str(actual.relative_to(carpeta)))):
            continue
        tam = resuelta.stat().st_size
        total += tam
        if len(halladas) >= max_ficheros or total > max_bytes:
            raise ErrorRar(MotivoRar.DEMASIADO_GRANDE)
        halladas.append(ImagenExtraida(resuelta, tam))
    if not halladas:
        raise ErrorRar(MotivoRar.SIN_IMAGENES)
    halladas.sort(key=lambda i: natural_key(str(i.ruta.relative_to(raiz))))
    return tuple(halladas)
