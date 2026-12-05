# ruff: noqa: E501
"""#418 (BL-PORT3) commit 2: el lector de RAR con `unar` REAL y tres RAR mínimos (AC-07, AC-05 real).

Los tres ficheros de `tests/fixtures/rar/` se crearon a mano con `rar` (no es libre y no se puede
generar aquí): ver `tests/fixtures/rar/LEEME.md` para su contenido exacto y el comando. Las imágenes
son sintéticas. Estas pruebas se SALTAN si falta `unar` o un fixture, y la CI lo trata como un fallo
(`scripts/ci_rar_real.py`): una prueba saltada no es una pasada.
"""
from __future__ import annotations

import io
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from tests._rar_falso import encender_libarchive
from tests._rar_hostiles import CASOS, ESPERADO, generar, generar_con_zip_pegado, generar_dir000
from zascarr.models import MotivoRar
from zascarr.utils import lector_rar
from zascarr.utils.lector_rar import (
    ErrorRar,
    carpeta_temporal,
    extraer_completo,
    extraer_entrada_a,
    listar,
)
from zascarr.utils.portada_rar import portada_de_rar

FIXTURES = Path(__file__).parent / "fixtures" / "rar"
NOMBRES = ["minimo_rar4.cbr", "minimo_rar5.cbr", "solido_rar4.cbr"]

pytestmark = pytest.mark.skipif(
    shutil.which("unar") is None or shutil.which("lsar") is None, reason="unar/lsar no instalados")


def _fixture(nombre: str) -> Path:
    ruta = FIXTURES / nombre
    if not ruta.exists():
        pytest.skip(f"falta el fixture {nombre} (se crea a mano: tests/fixtures/rar/LEEME.md)")
    return ruta


@pytest.mark.parametrize("nombre", NOMBRES)
def test_rar_real_el_listado_trae_el_crc32_de_cada_pagina(nombre, tmp_path):
    """Supuesto S-1 de la spec: `lsar -j` da índice, nombre, tamaño y CRC32 por entrada. Si falta el
    CRC, la verificación de contenido de FR-05 se queda solo en `Image.load()`: que falle aquí."""
    with carpeta_temporal(tmp_path / "t") as tmp:
        lis = listar(_fixture(nombre), temporal=tmp)
    paginas = [e for e in lis.entradas if e.nombre.lower().endswith(".jpg")]
    assert len(paginas) >= 2
    assert all(e.crc32 is not None and e.tamano > 0 for e in paginas)


@pytest.mark.parametrize("nombre", NOMBRES)
def test_rar_real_la_portada_es_la_primera_pagina_y_decodifica(nombre, tmp_path):
    try:
        jpeg, tipo = portada_de_rar(_fixture(nombre), tmp_path / "covers", ancho=600)
    except ErrorRar as exc:
        # diagnóstico: el lector no conserva el mensaje (podría llevar rutas); aquí sí se ve cómo contesta unar
        salida = tmp_path / "diag"
        salida.mkdir()
        for orden in (["unar", "-v"], ["lsar", "-j", str(_fixture(nombre))],
                      ["unar", "-D", "-f", "-i", "-o", str(salida), str(_fixture(nombre)), "0"]):
            p = subprocess.run(orden, capture_output=True, text=True, cwd=tmp_path)   # noqa: S603
            print(f"{orden[0]} rc={p.returncode}\nstdout={p.stdout[:600]!r}\nstderr={p.stderr[:600]!r}")
        pytest.fail(f"{nombre}: {exc.motivo.value}; salida de lsar/unar arriba")
    assert tipo == "image/jpeg"
    with Image.open(io.BytesIO(jpeg)) as img:
        img.load()
        assert img.width <= 600
        r, g, b = img.convert("RGB").getpixel((img.width // 2, img.height // 2))
    assert r > 150 and g < 100 and b < 100          # 01.jpg es rojo (LEEME.md)
    assert not (tmp_path / "covers" / ".rar-tmp").exists() or not list((tmp_path / "covers" / ".rar-tmp").iterdir())


# ── BL-LEC6: segundo lector (`bsdtar` real) ─────────────────────────────────────────────────────────
# Sustituye al `xfail(strict)` de la limitación AC-07 (ADR 0015): `unar` 1.10.8 sigue sin extraer el RAR 5
# sólido («Attempted to read more data than was available», el mismo fallo que AIDP 18–21), pero desde
# BL-LEC6 (ADR 0028, D3) lo lee el segundo lector.
requiere_bsdtar = pytest.mark.skipif(shutil.which("bsdtar") is None, reason="bsdtar no instalado")


@pytest.fixture
def herramientas(monkeypatch):
    """Anota qué herramienta lanza el lector, sin cambiar lo que hace."""
    usadas: list[str] = []
    real = lector_rar._ejecutar_con_turno

    def anotar(argv, **kw):
        usadas.append(Path(argv[0]).name)
        return real(argv, **kw)

    monkeypatch.setattr(lector_rar, "_ejecutar_con_turno", anotar)
    return usadas


@pytest.fixture
def libarchive_encendido(monkeypatch):
    """Rev. 2: el interruptor viene apagado por defecto (CVE-2026-14164); estas pruebas lo encienden."""
    encender_libarchive(monkeypatch)


@pytest.fixture
def unar_que_falla(tmp_path, monkeypatch):
    """`unar` falso que falla como con AIDP; `lsar` y `bsdtar` son los reales del sistema."""
    carpeta = tmp_path / "unar-falso"
    carpeta.mkdir()
    falso = carpeta / "unar"
    falso.write_text('#!/bin/sh\necho "Attempted to read more data than was available" >&2\nexit 1\n')
    falso.chmod(0o755)
    monkeypatch.setenv("PATH", f"{carpeta}:/usr/bin:/bin")


@requiere_bsdtar
def test_rar_real_rar5_solido_se_lee_por_el_segundo_lector(tmp_path, herramientas, libarchive_encendido):
    jpeg, _ = portada_de_rar(_fixture("solido_rar5.cbr"), tmp_path / "covers", ancho=600)
    with Image.open(io.BytesIO(jpeg)) as img:
        r, g, b = img.convert("RGB").getpixel((img.width // 2, img.height // 2))
    assert r > 150 and g < 100 and b < 100          # 01.jpg es rojo (LEEME.md)
    assert "unar" in herramientas and "bsdtar" in herramientas


@requiere_bsdtar
def test_rar_real_rar4_solido_sigue_leyendose_sin_bsdtar(tmp_path, herramientas, libarchive_encendido):
    """`bsdtar` 3.7.4 NO lee este RAR 4 sólido (medido): el orden `unar` primero es lo que lo mantiene."""
    jpeg, _ = portada_de_rar(_fixture("solido_rar4.cbr"), tmp_path / "covers", ancho=600)
    assert jpeg
    assert "bsdtar" not in herramientas


@requiere_bsdtar
def test_rar_real_entrada_con_comodines_por_el_segundo_lector(tmp_path, unar_que_falla, herramientas,
                                                            libarchive_encendido):
    ruta = generar(tmp_path / "entrada", "comodines.cbr")       # entrada llamada «[a]*?.jpg»
    jpeg, _ = portada_de_rar(ruta, tmp_path / "covers", ancho=600)
    assert jpeg
    assert herramientas.count("bsdtar") == 1


@requiere_bsdtar
@pytest.mark.parametrize("caso", sorted(CASOS))
def test_rar_real_hostiles_por_el_segundo_lector_no_escriben_fuera(caso, tmp_path, unar_que_falla, herramientas,
                                                                   libarchive_encendido):
    """CA8: los siete RAR hostiles de SecOps, con `unar` forzado a fallar para que decida `bsdtar`. No se fija un
    resultado por caso (eso es de `unar`, arriba): se exige que no escriba fuera del temporal, que el temporal se
    borre, que solo salgan motivos de dominio y que ningún nombre llegue al mensaje."""
    ruta = generar(tmp_path / "entrada", caso)
    covers = tmp_path / "covers"
    covers.mkdir()
    antes = _foto(tmp_path)
    try:
        jpeg, _ = portada_de_rar(ruta, covers, ancho=600)
        assert jpeg
    except ErrorRar as exc:
        assert "secops" not in str(exc).lower() and "passwd" not in str(exc).lower()
        assert exc.motivo in set(MotivoRar)
    nuevos = _foto(tmp_path) - antes
    assert nuevos <= {".rar-tmp"} | {"covers/.rar-tmp"}, f"escribió fuera del temporal: {sorted(nuevos)}"
    assert not list((covers / ".rar-tmp").iterdir()) if (covers / ".rar-tmp").exists() else True
    assert not list(Path("/tmp").glob("secops-*")), "escribió en /tmp fuera del destino"
    if caso != "tamano_falso.cbr":                  # ese lo corta el tope antes de lanzar ninguna herramienta
        assert "bsdtar" in herramientas, herramientas


@requiere_bsdtar
def test_rar_real_con_interruptor_apagado_el_rar5_solido_no_se_lee(tmp_path, herramientas, monkeypatch):
    """BL-LEC7, CA2 (R7): apagado a propósito, todo es como en el ADR 0015: `bsdtar` no se ejecuta."""
    from zascarr.config import get_settings
    monkeypatch.setattr(get_settings(), "lector_rar_libarchive_enabled", False)
    with pytest.raises(ErrorRar) as exc:
        portada_de_rar(_fixture("solido_rar5.cbr"), tmp_path / "covers", ancho=600)
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert "bsdtar" not in herramientas


@requiere_bsdtar
def test_rar_real_rar_con_zip_pegado_es_ilegible(tmp_path, unar_que_falla, herramientas, libarchive_encendido):
    """CA13 (H3): `bsdtar` lo lee como ZIP y la página cuadra con el listado; sin R14 saldría la portada."""
    ruta = generar_con_zip_pegado(tmp_path / "entrada")
    with pytest.raises(ErrorRar) as exc:
        portada_de_rar(ruta, tmp_path / "covers", ancho=600)
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert "bsdtar" in herramientas
    with carpeta_temporal(tmp_path / "lector") as tmp, pytest.raises(ErrorRar) as exc:
        extraer_completo(ruta, tmp / "salida", temporal=tmp, timeout=30, max_bytes=1 << 20, max_ficheros=10)
    assert exc.value.motivo is MotivoRar.ILEGIBLE


def _sin_residuos(base: Path) -> None:
    sobra = [str(p.relative_to(base)) for p in base.rglob("*")] if base.exists() else []
    assert not sobra, f"quedan temporales: {sobra}"


@requiere_bsdtar
@pytest.mark.parametrize("lector", ["bsdtar", "unar"])
def test_rar_real_directorio_000_no_deja_residuos(tmp_path, monkeypatch, lector):
    """CA14 (H1): un RAR 4 con el directorio `d` en modo 000. Con `bsdtar` (forzado) y con `unar` (que lo deja en
    0600, sin permiso de paso), por el lector, la portada y la conversión: nada queda en el temporal."""
    if lector == "bsdtar":
        encender_libarchive(monkeypatch)
        carpeta = tmp_path / "unar-falso"
        carpeta.mkdir()
        (carpeta / "unar").write_text('#!/bin/sh\necho "Attempted to read more data than was available" >&2\nexit 1\n')
        (carpeta / "unar").chmod(0o755)
        monkeypatch.setenv("PATH", f"{carpeta}:/usr/bin:/bin")
    ruta = generar_dir000(tmp_path / "entrada")
    lector_base = tmp_path / "lector"
    with carpeta_temporal(lector_base) as tmp:
        imagenes = extraer_completo(ruta, tmp / "salida", temporal=tmp, timeout=30, max_bytes=1 << 20, max_ficheros=10)
        assert len(imagenes) == 1 and imagenes[0].ruta.name.endswith("p.jpg")   # `unar` la llama `d_p.jpg`
    _sin_residuos(lector_base)
    covers = tmp_path / "covers"
    jpeg, _ = portada_de_rar(ruta, covers, ancho=600)
    assert jpeg
    _sin_residuos(covers / ".rar-tmp")
    conversion = tmp_path / "conversion"
    with carpeta_temporal(conversion) as tmp:
        [pagina] = [e for e in listar(ruta, temporal=tmp).entradas if not e.es_directorio]
        assert extraer_entrada_a(ruta, pagina, tmp / "p.jpg", 1 << 20, temporal=tmp, timeout=30) == pagina.tamano
    _sin_residuos(conversion)


@requiere_bsdtar
@pytest.mark.parametrize("caso", sorted(CASOS))
def test_rar_real_hostiles_por_el_segundo_lector_en_extraer_completo(caso, tmp_path, unar_que_falla, herramientas,
                                                                      libarchive_encendido):
    """CA8 por el camino del lector (SecOps: solo estaba probado el de la portada)."""
    ruta = generar(tmp_path / "entrada", caso)
    base = tmp_path / "lector"
    antes = _foto(tmp_path)
    try:
        with carpeta_temporal(base) as tmp:
            imagenes = extraer_completo(ruta, tmp / "salida", temporal=tmp, timeout=30,
                                        max_bytes=1 << 20, max_ficheros=10)
            assert imagenes
    except ErrorRar as exc:
        assert "secops" not in str(exc).lower() and "passwd" not in str(exc).lower()
    nuevos = _foto(tmp_path) - antes
    assert nuevos <= {"lector"}, f"escribió fuera del temporal: {sorted(nuevos)}"
    _sin_residuos(base)
    assert not list(Path("/tmp").glob("secops-*")), "escribió en /tmp fuera del destino"


def test_rar_real_el_enlace_simbolico_se_extrae_como_enlace_dentro_del_destino(tmp_path):
    """SecOps (opcional): `unar` directo sobre el RAR del enlace deja un SYMLINK en el destino, no un fichero:
    por eso el lector (que lo rechaza con `lstat`) es la línea de defensa y no `unar`."""
    ruta = generar(tmp_path / "entrada", "enlace.cbr")
    destino = tmp_path / "salida"
    destino.mkdir()
    p = subprocess.run(["unar", "-D", "-f", "-i", "-o", str(destino), str(ruta), "0"],   # noqa: S603
                       capture_output=True, text=True, cwd=tmp_path)
    enlaces = [x for x in destino.rglob("*") if x.is_symlink()]
    assert p.returncode == 0 and len(enlaces) == 1, f"rc={p.returncode} {p.stdout!r}"
    assert not (tmp_path / "etc").exists()                  # y nada fuera del destino


def test_rar_real_un_archivo_truncado_no_da_portada(tmp_path):
    """Trampa medida en #308: `lsar` lista un truncado con código 0. No debe salir una portada."""
    original = _fixture("minimo_rar5.cbr").read_bytes()
    truncado = tmp_path / "truncado.cbr"
    truncado.write_bytes(original[: len(original) // 2])
    with pytest.raises(ErrorRar) as exc:
        portada_de_rar(truncado, tmp_path / "covers", ancho=600)
    assert exc.value.motivo in {MotivoRar.ILEGIBLE, MotivoRar.SIN_IMAGENES}


def test_rar_real_la_herramienta_esta_disponible():
    assert lector_rar.disponible() is True


def _foto(raiz: Path) -> set[str]:
    return {str(p.relative_to(raiz)) for p in raiz.rglob("*")}


@pytest.mark.parametrize("caso", sorted(CASOS))
def test_rar_real_hostil_da_el_resultado_esperado_y_no_escribe_fuera(caso, tmp_path):
    """M-3 y N-1 (SecOps, generador v2): traversal, ruta absoluta, comodines, salto de línea, enlace simbólico y dos
    tamaños que mienten, leídos con `unar` REAL. Cada caso da el resultado ESPERADO (`ESPERADO`, no «cualquier
    motivo»: si un `unar` sanea distinto, la prueba falla y hay que documentarlo, no suavizarla); nunca aparece
    nada fuera del temporal, el temporal se borra, ningún nombre llega al mensaje del error y no hay otra
    excepción que `ErrorRar`."""
    ruta = generar(tmp_path / "entrada", caso)
    covers = tmp_path / "covers"
    covers.mkdir()
    antes = _foto(tmp_path)
    try:
        jpeg, _ = portada_de_rar(ruta, covers, ancho=600)
        resultado = "portada"
        assert jpeg
    except ErrorRar as exc:
        assert "secops" not in str(exc).lower() and "passwd" not in str(exc).lower()
        assert exc.motivo in set(MotivoRar)
        resultado = exc.motivo.value
    assert resultado == ESPERADO[caso], f"{caso}: salió {resultado!r}, se esperaba {ESPERADO[caso]!r}"
    nuevos = _foto(tmp_path) - antes
    assert nuevos <= {".rar-tmp"} | {"covers/.rar-tmp"}, f"escribió fuera del temporal: {sorted(nuevos)}"
    assert not list((covers / ".rar-tmp").iterdir()) if (covers / ".rar-tmp").exists() else True
    assert not list(Path("/tmp").glob("secops-*")), "escribió en /tmp fuera del destino"
