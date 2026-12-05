"""BL-LEC10: la basura de macOS no es una página (`docs/design/especificacion-BL-LEC10.md`).

Caso real: Batman Vol 1 #705, ZIP con extensión `.cbr` hecho en un Mac; las entradas
`__MACOSX/…/._*.jpg` son metadatos AppleDouble y quedaban delante de las páginas.
"""
from __future__ import annotations

import io
import json
import zipfile
import zlib
from types import SimpleNamespace
from uuid import uuid4

import pytest
from PIL import Image

from tests._rar_falso import entrada, instalar
from tests.test_pendientes import FakeExecResult, FakeSession
from zascarr.core import formato_contenedor
from zascarr.core.importer_triage import triage
from zascarr.models import ClaseZip, File, FileFormat, Issue, MotivoRar
from zascarr.services import lector, portada_numero
from zascarr.services.cache_lectura import CacheLectura
from zascarr.services.paquetes_extraccion import PaqueteExtraccionError, _verificar_contenido
from zascarr.utils import lector_rar, portada_rar
from zascarr.utils.cover import extract_cover_thumbnail

APPLEDOUBLE = b"\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X        " + b"\x00" * 100
COMICINFO = b"<?xml version='1.0'?><ComicInfo><Series>Batman</Series></ComicInfo>"
FORMATO = {"firma": "zip", "clase": "tebeo", "contrato": 1}


def _jpeg(ancho: int, color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (ancho, ancho * 3 // 2), color).save(buf, "JPEG", quality=95)
    return buf.getvalue()


def _de_mac(tmp_path, nombre="Batman 705.cbr", *, paginas=3, comicinfo=False):
    ruta = tmp_path / nombre
    with zipfile.ZipFile(ruta, "w") as z:
        if comicinfo:
            z.writestr("__MACOSX/Batman #705/._ComicInfo.xml", APPLEDOUBLE)
        for n in range(1, paginas + 1):
            z.writestr(f"Batman #705/Bats705 {n:02d}.jpg", _jpeg(80 + n, (200, 10 * n, 10)))
            z.writestr(f"__MACOSX/Batman #705/._Bats705 {n:02d}.jpg", APPLEDOUBLE)
        if comicinfo:
            z.writestr("ComicInfo.xml", COMICINFO)
    return ruta


def _file(ruta, formato=FileFormat.CBR):
    return File(id=uuid4(), issue_id=uuid4(), file_path=str(ruta), file_name=ruta.name,
                file_format=formato, sha256_hash="a" * 64, metadata_={"formato_contenido": FORMATO})


# ── P1 ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(("nombre", "basura"), [
    ("__MACOSX/a/01.jpg", True),
    ("a/__macosx/01.jpg", True),
    ("a\\__MACOSX\\01.jpg", True),
    ("a/._01.jpg", True),
    ("a/.DS_Store", True),
    ("Thumbs.db", True),
    ("a/desktop.ini", True),
    ("ComicInfo.xml", True),
    ("a/01.jpg", False),
    ("a/.01.jpg", False),
    ("macosx/01.jpg", False),
    ("a/x__MACOSX.jpg", False),
])
def test_regla_de_basura(nombre, basura):
    assert formato_contenedor.es_basura_de_sistema(nombre) is basura


# ── P2 y P3 ─────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_lector_ignora_macosx(tmp_path):
    f = _file(_de_mac(tmp_path))
    db = FakeSession(get_map={(File, f.id): f})
    assert await lector.total_paginas(db, f.id) == 3
    primera = await lector.pagina(db, f.id, 1)
    assert primera.datos == _jpeg(81, (200, 10, 10))


@pytest.mark.asyncio
async def test_lector_solo_basura(tmp_path):
    ruta = tmp_path / "vacio.cbz"
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("__MACOSX/._01.jpg", APPLEDOUBLE)
    f = _file(ruta, FileFormat.CBZ)
    db = FakeSession(get_map={(File, f.id): f})
    with pytest.raises(lector.ArchivoNoLegibleError, match="no tiene páginas de imagen"):
        await lector.total_paginas(db, f.id)


# ── P4 ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("nombre", ["Batman 705.cbr", "Batman 705.cbz"])
def test_portada_ignora_macosx(tmp_path, nombre):
    resultado = extract_cover_thumbnail(_de_mac(tmp_path, nombre), FORMATO, ancho=600)
    assert resultado is not None
    with Image.open(io.BytesIO(resultado[0])) as img:
        assert img.width == 81


# ── P5 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_triaje_ignora_macosx(tmp_path):
    resultado = triage(_de_mac(tmp_path, "Batman 705.cbz", comicinfo=True))
    assert resultado.width_px == 81
    assert resultado.comic_info is not None and resultado.comic_info.series == "Batman"
    assert not [a for a in resultado.warnings if "ComicInfo" in a or "portada" in a]


# ── P6 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_clasificacion_ignora_macosx():
    nombres = [f"a/{n:02d}.jpg" for n in range(1, 13)]
    nombres += ["__MACOSX/a/._01.jpg", "__MACOSX/a/._extra.zip"]
    c = formato_contenedor.clasificar_infos([zipfile.ZipInfo(n) for n in nombres])
    assert c.clase is ClaseZip.TEBEO
    assert (c.entradas, c.imagenes, c.anidados) == (14, 12, 0)
    assert c.primera_pagina == "a/01.jpg"


# ── P7 ──────────────────────────────────────────────────────────────────────────────────────────────
def _entrada(i, nombre, tam=10, *, enlace=False):
    return lector_rar.EntradaRar(i, nombre, tam, None, False, False, es_enlace=enlace)


def _extraer_con_unar_falso(tmp_path, monkeypatch, entradas, ficheros):
    ruta = tmp_path / "x.cbr"
    ruta.write_bytes(b"Rar!\x1a\x07\x00" + b"x" * 50)
    temporal = tmp_path / "tmp"
    temporal.mkdir()
    destino = tmp_path / "salida"
    llamadas = []

    def ejecutar(_argv, **_kw):
        llamadas.append(1)
        for nombre in ficheros:
            camino = destino / nombre
            camino.parent.mkdir(parents=True, exist_ok=True)
            camino.write_bytes(b"a" * 10)
        return 0, b"", b""

    monkeypatch.setattr(lector_rar, "_localizar", lambda n: f"/usr/bin/{n}")
    monkeypatch.setattr(lector_rar, "listar", lambda *a, **k: lector_rar.Listado(tuple(entradas)))
    monkeypatch.setattr(lector_rar, "_ejecutar_con_turno", ejecutar)

    def correr():
        imagenes = lector_rar.extraer_completo(
            ruta, destino, temporal=temporal, timeout=10, max_bytes=1000, max_ficheros=10)
        return [str(i.ruta.relative_to(destino.resolve())) for i in imagenes]

    return correr, llamadas


def test_rar_no_publica_basura(tmp_path, monkeypatch):
    nombres = ["__MACOSX/a/._01.jpg", "a/._01.jpg", "a/01.jpg"]
    correr, _ = _extraer_con_unar_falso(
        tmp_path, monkeypatch, [_entrada(i, n) for i, n in enumerate(nombres)], nombres)
    assert correr() == ["a/01.jpg"]


def test_rar_solo_basura(tmp_path, monkeypatch):
    nombres = ["__MACOSX/a/._01.jpg"]
    correr, _ = _extraer_con_unar_falso(tmp_path, monkeypatch, [_entrada(0, nombres[0])], nombres)
    with pytest.raises(lector_rar.ErrorRar) as exc:
        correr()
    assert exc.value.motivo is MotivoRar.SIN_IMAGENES


@pytest.mark.parametrize("mala", [
    _entrada(1, "__MACOSX/../../fuera.jpg"),
    _entrada(1, "__MACOSX/._enlace.jpg", enlace=True),
])
def test_rar_basura_no_relaja_comprobaciones(tmp_path, monkeypatch, mala):
    correr, llamadas = _extraer_con_unar_falso(
        tmp_path, monkeypatch, [_entrada(0, "a/01.jpg"), mala], ["a/01.jpg"])
    with pytest.raises(lector_rar.ErrorRar):
        correr()
    assert llamadas == []


def test_portada_rar_ignora_macosx_interior():
    listado = lector_rar.Listado((_entrada(0, "a/__MACOSX/01.jpg"), _entrada(1, "b/01.jpg")))
    assert portada_rar.elegir_pagina(listado, ".cbr").nombre == "b/01.jpg"


# ── P8 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_segundo_lector_con_basura(tmp_path, monkeypatch):
    monkeypatch.setattr(lector_rar, "_SOPORTA_EL_FLAG", None)
    falso = instalar(tmp_path / "bin", monkeypatch)
    pagina = b"\xff\xd8" + b"pagina" * 30 + b"\xff\xd9"
    falso.listado([entrada(0, "._01.jpg", len(APPLEDOUBLE), zlib.crc32(APPLEDOUBLE)),
                   entrada(1, "01.jpg", len(pagina), zlib.crc32(pagina))])
    falso.bsdtar_contenido({"._01.jpg": APPLEDOUBLE, "01.jpg": pagina})
    falso.modo(unar="rc1", mensaje="Attempted to read more data than was available", bsdtar="ok")
    rar = tmp_path / "x.cbr"
    rar.write_bytes(b"Rar!\x1a\x07\x01\x00" + b"x" * 100)
    with lector_rar.carpeta_temporal(tmp_path / "cache") as tmp:
        imagenes = lector_rar.extraer_completo(
            rar, tmp / "salida", temporal=tmp, timeout=10, max_bytes=1 << 20, max_ficheros=100)
        assert [i.ruta.name for i in imagenes] == ["01.jpg"]
    assert len(falso.llamadas_de("bsdtar")) == 1


# ── P9 ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_etag_y_clave_v2(tmp_path):
    f = _file(_de_mac(tmp_path))
    db = FakeSession(get_map={(File, f.id): f})
    assert (await lector.pagina(db, f.id, 1)).etag == f'"{"a" * 64}-v2-1"'
    cache = CacheLectura(tmp_path / "cache", 1000, 1, 1000, 10)
    assert cache.clave(f) == f"{f.id}-{'a' * 12}-v2"


# ── P10 ─────────────────────────────────────────────────────────────────────────────────────────────
def test_marca_negativa_antigua_no_vale(tmp_path):
    archivo = _de_mac(tmp_path)
    camino = tmp_path / "numero" / "x.jpg"
    camino.parent.mkdir()
    st = archivo.stat()
    marca = portada_numero._camino_huella(camino, negativa=True)
    marca.write_text(json.dumps({"tamano": st.st_size, "mtime_ns": st.st_mtime_ns}))
    assert portada_numero._huella_vigente(camino, archivo, negativa=True) is False
    portada_numero._escribir_huella(camino, archivo, negativa=True)
    assert portada_numero._huella_vigente(camino, archivo, negativa=True) is True


def test_huella_positiva_antigua_sigue_valiendo(tmp_path):
    archivo = _de_mac(tmp_path)
    camino = tmp_path / "x.jpg"
    st = archivo.stat()
    portada_numero._camino_huella(camino).write_text(
        json.dumps({"tamano": st.st_size, "mtime_ns": st.st_mtime_ns}))
    assert portada_numero._huella_vigente(camino, archivo) is True


# ── P11 ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
@pytest.mark.parametrize(("origen", "esperado"), [("lector", 21), ("comicinfo", 42), (None, 42)])
async def test_page_count_del_lector_se_corrige(origen, esperado):
    meta = {} if origen is None else {"page_count_origen": origen}
    numero = SimpleNamespace(id=uuid4(), page_count=42, metadata_=meta)
    f = SimpleNamespace(issue_id=numero.id)
    db = FakeSession(get_map={(Issue, numero.id): numero}, exec_queue=[FakeExecResult([1])])
    await lector._rellenar_page_count(db, f, 21)
    assert numero.page_count == esperado


# ── P12 ─────────────────────────────────────────────────────────────────────────────────────────────
def test_paquete_ignora_macosx(tmp_path):
    temp = tmp_path / "t"
    temp.mkdir()
    ruta = _de_mac(temp, "0001.cbz")
    with zipfile.ZipFile(ruta) as z:
        reales = [(i.filename, z.read(i)) for i in z.infolist()]
    reales.sort(key=lambda par: not par[0].startswith("__MACOSX"))  # la basura, la primera
    with zipfile.ZipFile(ruta, "w") as z:
        for nombre, datos in reales:
            z.writestr(nombre, datos)
    _verificar_contenido([{"nombre": "0001.cbz", "bytes": ruta.stat().st_size}], temp)


def test_paquete_solo_basura_sigue_rechazado(tmp_path):
    temp = tmp_path / "t"
    temp.mkdir()
    with zipfile.ZipFile(temp / "0001.cbz", "w") as z:
        z.writestr("__MACOSX/._01.jpg", APPLEDOUBLE)
    with pytest.raises(PaqueteExtraccionError, match="no tiene páginas"):
        _verificar_contenido([{"nombre": "0001.cbz", "bytes": 100}], temp)
