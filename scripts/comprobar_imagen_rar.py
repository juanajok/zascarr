#!/usr/bin/env python3
# ruff: noqa: E501
"""Comprobación DENTRO de la imagen de producción (dictamen de SecOps C-3 y C-4 sobre #455).

    docker run --rm --entrypoint runuser IMAGEN -u zascarr -- python /app/scripts/comprobar_imagen_rar.py

La suite de la CI prueba con el `unar` del ejecutor (v1.10.8); la imagen de producción, desde #528, es Debian trixie con
`unar`/`lsar` 1.10.8. Aquí se comprueba, con el `unar` de la imagen y como el usuario de servicio: que los ejecutables y
ficheros de servicio de `gnustep-base-runtime` ya no están (trixie añade `gdomap-helper`, `gdomap.service` y
`gdomap_probes`), que no hay ningún `setuid`/`setgid` nuevo, y que el lector lee los fixtures RAR (los tres legibles dan
portada; el RAR 5 sólido falla con `ilegible`, limitación conocida de `unar`) y que los seis RAR 4 hostiles de SecOps (N-1)
no escriben fuera del temporal, ni dan otra excepción que un motivo de dominio, ni dejan rastro, y dan el resultado
ESPERADO de cada caso. Imprime las versiones para dejar rastro. Sale con 1 si algo no cuadra.
"""
from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))    # para `tests._rar_hostiles` (stdlib; viaja en la imagen)

from tests._rar_hostiles import CASOS, ESPERADO, generar, generar_con_zip_pegado  # noqa: E402
from zascarr.config import get_settings
from zascarr.models import MotivoRar
from zascarr.utils import lector_rar
from zascarr.utils.lector_rar import ErrorRar
from zascarr.utils.portada_rar import portada_de_rar

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "rar"
LEGIBLES = ("minimo_rar4.cbr", "minimo_rar5.cbr", "solido_rar4.cbr")
SETUID_DE_LA_BASE = {"chage", "chfn", "chsh", "expiry", "gpasswd", "mount", "newgrp", "passwd", "su", "umount", "unix_chkpwd"}
#: #530 R1: ejecutables de trixie que la limpieza debe haber retirado del runtime. Se comprueban con
#: `shutil.which` (lo que de verdad se puede ejecutar), no con el listado de paquetes de dpkg.
HERRAMIENTAS_QUE_NO_DEBEN_ESTAR = (
    "gnutls-cli", "gnutls-serv", "certtool", "make", "patch", "dpkg-buildpackage",
    "dpkg-shlibdeps", "dot", "as", "ld", "ar", "corelist", "cpan", "prove", "perlbug",
    "bsdcat", "bsdcpio", "bsdunzip",                  # BL-LEC6: de libarchive-tools solo queda `bsdtar`
)
#: Excepciones de RUNTIME que sí deben seguir: GNUstep y sus dependencias inmediatas.
HERRAMIENTAS_QUE_DEBEN_ESTAR = ("dpkg-architecture", "perl", "dpkg", "lsar", "unar", "bsdtar")
#: BL-LEC7 (ADR 0029, D2): versión MÍNIMA de libarchive (forky), la medida con AIDP 18–21 y los fixtures. Una mayor
#: pasa: así llegan sus correcciones al reconstruir; una menor (p. ej. la de trixie, con CVE-2026-14164) es rojo.
VERSION_MINIMA_LIBARCHIVE = "3.8.11-1"
VERSION_MINIMA_BSDTAR = (3, 8, 11)
PAQUETES_LIBARCHIVE = ("libarchive-tools", "libarchive13t64")


def _version_ge(version: str, minima: str) -> bool:
    """Comparación de versiones de Debian con `dpkg --compare-versions` (la misma que usa el Dockerfile)."""
    return subprocess.run(["dpkg", "--compare-versions", version, "ge", minima], check=False).returncode == 0


def problemas_de_libarchive(versiones: dict[str, str]) -> list[str]:
    """`versiones` = {paquete: versión de dpkg}. Rojo si falta un paquete o es menor que la mínima."""
    return [f"{paquete}: {versiones.get(paquete)!r}, se esperaba ≥ {VERSION_MINIMA_LIBARCHIVE!r} (ADR 0029)"
            for paquete in PAQUETES_LIBARCHIVE
            if versiones.get(paquete) is None or not _version_ge(versiones[paquete], VERSION_MINIMA_LIBARCHIVE)]


def problemas_de_bsdtar(version: str) -> list[str]:
    """`bsdtar --version` («bsdtar 3.8.11 - libarchive 3.8.11 …»): rojo si no es ≥ la mínima."""
    m = re.match(r"bsdtar (\d+)\.(\d+)\.(\d+)", version)
    if m and tuple(int(x) for x in m.groups()) >= VERSION_MINIMA_BSDTAR:
        return []
    return [f"bsdtar no es ≥ {'.'.join(map(str, VERSION_MINIMA_BSDTAR))} (ADR 0029): {version!r}"]


@contextlib.contextmanager
def _unar_que_falla():
    """Fuerza el segundo lector: toda llamada a `unar` falla como con AIDP 18; `lsar` y `bsdtar` son los reales."""
    originales = (lector_rar._ejecutar, lector_rar._ejecutar_con_turno)

    def envolver(real):
        def ejecutar(argv, **kw):
            if Path(argv[0]).name == "unar":
                return 1, b"", b"Attempted to read more data than was available"
            return real(argv, **kw)
        return ejecutar

    lector_rar._ejecutar, lector_rar._ejecutar_con_turno = (envolver(f) for f in originales)
    try:
        yield
    finally:
        lector_rar._ejecutar, lector_rar._ejecutar_con_turno = originales


@contextlib.contextmanager
def _libarchive(encendido: bool):
    ajustes = get_settings()
    antes = ajustes.lector_rar_libarchive_enabled
    ajustes.lector_rar_libarchive_enabled = encendido
    try:
        yield
    finally:
        ajustes.lector_rar_libarchive_enabled = antes


def _libarchive_encendido():
    return _libarchive(True)


def _libarchive_apagado():
    return _libarchive(False)



def _salida(*orden: str) -> str:
    return subprocess.run(orden, capture_output=True, text=True, check=False).stdout.strip()   # noqa: S603


def problemas_de_herramientas(which=shutil.which) -> list[str]:
    """#530 R1: ausencia de las herramientas de trixie y presencia de las excepciones de runtime.

    `which` se inyecta para poder probarlo sin depender de la imagen; en la imagen es `shutil.which`.
    """
    out: list[str] = []
    for nombre in HERRAMIENTAS_QUE_NO_DEBEN_ESTAR:
        if which(nombre) is not None:
            out.append(f"sigue en la imagen: {nombre}")
    for nombre in HERRAMIENTAS_QUE_DEBEN_ESTAR:
        if which(nombre) is None:
            out.append(f"falta en la imagen: {nombre}")
    return out


def main() -> int:
    problemas: list[str] = []
    print("unar:", _salida("unar", "-v"), "| lsar:", _salida("lsar", "-v"))
    print(_salida("dpkg-query", "-W", "-f", "${Package} ${Version}\\n", "unar", "gnustep-base-runtime", "libgnustep-base1.31",
                  "libarchive-tools", "libarchive13t64"))
    versiones = dict(linea.split(" ", 1) for linea in
                     _salida("dpkg-query", "-W", "-f", "${Package} ${Version}\\n", *PAQUETES_LIBARCHIVE).splitlines()
                     if " " in linea)
    problemas += problemas_de_libarchive(versiones)
    version_bsdtar = _salida("bsdtar", "--version")
    print("bsdtar:", version_bsdtar)
    problemas += problemas_de_bsdtar(version_bsdtar)

    # #530 C2/R1: `lsar`/`unar` (GNUstep) invocan `dpkg-architecture` en runtime para DEB_HOST_MULTIARCH;
    # sin él abortan (SIGABRT) y el lector entero deja de funcionar. Y es un script Perl. La limpieza
    # de trixie borra ejecutables de construcción: aquí se exige que no quede ninguno de la lista y que
    # sigan las excepciones de runtime.
    problemas += problemas_de_herramientas()

    ficheros = _salida("dpkg", "-L", "gnustep-base-runtime").splitlines()
    sobran = [f for f in ficheros if f.startswith(("/usr/bin/", "/usr/sbin/", "/etc/init.d/", "/etc/default/"))
              and Path(f).is_file()]
    # trixie mete además ficheros de servicio fuera de esas carpetas (helper, unit de systemd, sondas):
    # el Dockerfile los borra; aquí se exige que no quede ninguno por nombre del demonio.
    sobran += [f for f in ficheros if Path(f).is_file() and Path(f).name.startswith(("gdomap", "gdnc", "gpbs"))]
    if sobran:
        problemas.append(f"quedan ejecutables de gnustep-base-runtime: {sobran}")

    setuid = _salida("find", "/", "-xdev", "-perm", "/6000", "-type", "f").splitlines()
    nuevos = [f for f in setuid if Path(f).name not in SETUID_DE_LA_BASE]
    if nuevos:
        problemas.append(f"setuid/setgid fuera de la base de Debian: {nuevos}")

    with tempfile.TemporaryDirectory() as tmp:
        covers = Path(tmp)
        for nombre in LEGIBLES:
            try:
                jpeg, _ = portada_de_rar(FIXTURES / nombre, covers, ancho=600)
                print(f"{nombre}: portada de {len(jpeg)} B")
            except ErrorRar as exc:
                problemas.append(f"{nombre}: no se leyó ({exc.motivo.value})")
        # BL-LEC6 (ADR 0028): `unar` sigue sin extraer el RAR 5 sólido. BL-LEC7 (R8, ADR 0029): con el valor por
        # defecto el segundo lector está ENCENDIDO y lo lee `bsdtar`; apagado a propósito, sale `ilegible`.
        if not get_settings().lector_rar_libarchive_enabled:
            problemas.append("el segundo lector está APAGADO por defecto en esta imagen (ADR 0029: encendido)")
        try:
            jpeg, _ = portada_de_rar(FIXTURES / "solido_rar5.cbr", covers, ancho=600)
            print(f"solido_rar5.cbr por defecto: portada de {len(jpeg)} B (segundo lector)")
        except ErrorRar as exc:
            problemas.append(f"solido_rar5.cbr: no se leyó con el valor por defecto ({exc.motivo.value})")
        with _libarchive_apagado():
            try:
                portada_de_rar(FIXTURES / "solido_rar5.cbr", covers / "apagado", ancho=600)
                problemas.append("solido_rar5.cbr: se leyó con el interruptor apagado (debía dar ilegible)")
            except ErrorRar as exc:
                print(f"solido_rar5.cbr apagado: {exc.motivo.value} (esperado ilegible)")
                if exc.motivo is not MotivoRar.ILEGIBLE:
                    problemas.append(f"solido_rar5.cbr apagado: {exc.motivo.value}, se esperaba ilegible")
    # N-1 (SecOps): los seis RAR hostiles con el unar de ESTA imagen y como este usuario, con el mismo criterio que
    # `tests/test_lector_rar_real.py::test_rar_real_hostil_…`: nada fuera del temporal, el temporal se borra, ningún
    # nombre en el mensaje y solo `ErrorRar` como fallo.
    for caso in sorted(CASOS):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            ruta = generar(raiz / "entrada", caso)
            covers = raiz / "covers"
            covers.mkdir()
            antes = {str(p.relative_to(raiz)) for p in raiz.rglob("*")}
            try:
                portada_de_rar(ruta, covers, ancho=600)
                resultado = "portada"
            except ErrorRar as exc:
                resultado = exc.motivo.value
                if "secops" in str(exc).lower() or "passwd" in str(exc).lower():
                    problemas.append(f"hostil {caso}: el mensaje del error lleva un nombre")
            except Exception as exc:                       # noqa: BLE001
                problemas.append(f"hostil {caso}: excepción que no es ErrorRar: {type(exc).__name__}")
                continue
            nuevos = {str(p.relative_to(raiz)) for p in raiz.rglob("*")} - antes
            if nuevos - {"covers/.rar-tmp"}:
                problemas.append(f"hostil {caso}: escribió fuera del temporal: {sorted(nuevos)}")
            if (covers / ".rar-tmp").exists() and list((covers / ".rar-tmp").iterdir()):
                problemas.append(f"hostil {caso}: dejó un temporal")
            if resultado != ESPERADO[caso]:
                problemas.append(f"hostil {caso}: salió {resultado!r}, se esperaba {ESPERADO[caso]!r}")
            print(f"hostil {caso}: {resultado} (esperado {ESPERADO[caso]})")
    # BL-LEC6 rev. 2 (R17): los siete hostiles y un RAR con un ZIP pegado, forzados por el SEGUNDO lector (`bsdtar`
    # de esta imagen, como este usuario). No se fija un resultado por hostil (eso es de `unar`, arriba): nada fuera
    # del temporal, nada que quede, solo `ErrorRar`. El políglota debe dar `ilegible` (R14).
    with _libarchive_encendido(), _unar_que_falla():
        for caso in [*sorted(CASOS), "con_zip.cbr"]:
            with tempfile.TemporaryDirectory() as tmp:
                raiz = Path(tmp)
                ruta = (generar_con_zip_pegado(raiz / "entrada") if caso == "con_zip.cbr"
                        else generar(raiz / "entrada", caso))
                covers = raiz / "covers"
                covers.mkdir()
                antes = {str(p.relative_to(raiz)) for p in raiz.rglob("*")}
                try:
                    portada_de_rar(ruta, covers, ancho=600)
                    resultado = "portada"
                except ErrorRar as exc:
                    resultado = exc.motivo.value
                except Exception as exc:                   # noqa: BLE001
                    problemas.append(f"segundo lector, {caso}: excepción que no es ErrorRar: {type(exc).__name__}")
                    continue
                nuevos = {str(p.relative_to(raiz)) for p in raiz.rglob("*")} - antes
                if nuevos - {"covers/.rar-tmp"}:
                    problemas.append(f"segundo lector, {caso}: escribió fuera del temporal: {sorted(nuevos)}")
                if (covers / ".rar-tmp").exists() and list((covers / ".rar-tmp").iterdir()):
                    problemas.append(f"segundo lector, {caso}: dejó un temporal")
                if caso == "con_zip.cbr" and resultado != MotivoRar.ILEGIBLE.value:
                    problemas.append(f"segundo lector, RAR con ZIP pegado: salió {resultado!r}, se esperaba 'ilegible'")
                print(f"segundo lector, {caso}: {resultado}")
    if list(Path("/tmp").glob("secops-*")):
        problemas.append("algún hostil escribió en /tmp fuera del destino")
    print("uid:", os.getuid())
    for p in problemas:
        print(f"::error::{p}", file=sys.stderr)
    return 1 if problemas else 0


if __name__ == "__main__":
    raise SystemExit(main())
