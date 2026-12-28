"""BL-INF4 (#590): miniatura de portada por número (servicio, sin BD real)."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from PIL import Image

from zascarr.models import MotivoRar
from zascarr.services import portada_numero
from zascarr.utils.lector_rar import ErrorRar


class _Resultado:
    def __init__(self, filas):
        self._filas = filas

    def all(self):
        return self._filas


class _Sesion:
    def __init__(self, filas):
        self._filas = filas

    async def execute(self, *_a, **_k):
        return _Resultado(self._filas)


def _covers(tmp_path) -> Path:
    return tmp_path / "covers"


def _settings(tmp_path, *, lector_rar=False):
    return SimpleNamespace(covers_cache_path=_covers(tmp_path), lector_rar_enabled=lector_rar)


class _SesionArchivo(_Sesion):
    """Sesión falsa para `ruta_previa_de_archivo`: `db.get` devuelve un único archivo."""

    def __init__(self, archivo):
        super().__init__([])
        self._archivo = archivo

    async def get(self, _modelo, file_id):
        if self._archivo is not None and self._archivo.id == file_id:
            return self._archivo
        return None


def _archivo(file_id, ruta: Path, formato=None):
    metadata = {} if formato is None else {"formato_contenido": formato}
    return SimpleNamespace(id=file_id, file_path=str(ruta), is_missing=False, metadata_=metadata)


def _cbz(ruta: Path) -> Path:
    buffer = io.BytesIO()
    Image.new("RGB", (80, 120), (10, 90, 160)).save(buffer, "JPEG")
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("001.jpg", buffer.getvalue())
        z.writestr("002.jpg", buffer.getvalue())
    return ruta


@pytest.mark.asyncio
async def test_genera_la_miniatura_y_la_cachea_por_archivo(tmp_path):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    file_id = uuid4()
    sesion = _Sesion([(file_id, str(cbz), None)])
    ajustes = _settings(tmp_path)

    ruta = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes)

    assert ruta is not None and ruta.is_file()
    assert ruta.name == f"{file_id}.jpg"
    assert ruta.read_bytes().startswith(b"\xff\xd8")
    # La biblioteca no se toca.
    assert cbz.exists()


@pytest.mark.asyncio
async def test_la_segunda_vez_no_vuelve_a_extraer(tmp_path, monkeypatch):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    sesion = _Sesion([(uuid4(), str(cbz), None)])
    ajustes = _settings(tmp_path)
    primera = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes)

    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("no debería extraer otra vez")

    monkeypatch.setattr(portada_numero, "extract_cover_thumbnail", _no_debe_llamarse)
    segunda = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes)

    assert segunda == primera and segunda.is_file()


@pytest.mark.asyncio
async def test_numero_sin_archivos_no_tiene_previa(tmp_path):
    ajustes = _settings(tmp_path)
    assert await portada_numero.ruta_previa(_Sesion([]), uuid4(), uuid4(), settings=ajustes) is None


@pytest.mark.asyncio
async def test_archivo_que_no_es_zip_no_tiene_previa(tmp_path):
    roto = tmp_path / "roto.cbz"
    roto.write_bytes(b"no es un zip")
    ajustes = _settings(tmp_path)
    assert await portada_numero.ruta_previa(
        _Sesion([(uuid4(), str(roto), None)]), uuid4(), uuid4(), settings=ajustes) is None


@pytest.mark.asyncio
async def test_la_previa_admite_una_pagina_4k(tmp_path):
    """Regresión: 2619×4106 (10,75 Mpx) superaba el límite de 6 Mpx y no daba miniatura."""
    buffer = io.BytesIO()
    Image.new("RGB", (2619, 4106), (10, 90, 160)).save(buffer, "JPEG", quality=60)
    cbz = tmp_path / "Tebeo 4K.cbz"
    with zipfile.ZipFile(cbz, "w") as z:
        z.writestr("001.jpg", buffer.getvalue())
    fid = uuid4()
    ruta = await portada_numero.ruta_previa(
        _Sesion([(fid, str(cbz), None)]), uuid4(), uuid4(), settings=_settings(tmp_path))
    assert ruta is not None and ruta.is_file()


@pytest.mark.asyncio
async def test_la_ficha_usa_su_propia_cache_a_600(tmp_path):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    fid = uuid4()
    sesion = _Sesion([(fid, str(cbz), None)])
    ajustes = _settings(tmp_path)

    previa = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes)
    ficha = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), ancho=600, settings=ajustes)

    assert previa is not None and ficha is not None
    assert previa.name == f"{fid}.jpg" and ficha.name == f"{fid}-600.jpg"
    assert previa != ficha and previa.is_file() and ficha.is_file()


@pytest.mark.asyncio
async def test_con_el_lector_apagado_no_se_manda_el_rar(tmp_path, monkeypatch):
    cbr = tmp_path / "Tebeo 01.cbr"
    cbr.write_bytes(b"Rar!\x1a\x07\x00" + b"0" * 32)
    fid = uuid4()
    llamadas: list[int] = []
    monkeypatch.setattr(portada_numero, "es_rar_candidato", lambda *_a, **_k: True)
    monkeypatch.setattr(portada_numero, "lector_rar_disponible", lambda: True)

    def _portada(*_a, **_k):
        llamadas.append(1)
        return b"\xff\xd8\xff\xd9", "image/jpeg"

    monkeypatch.setattr(portada_numero, "portada_de_rar", _portada)
    apagado = _settings(tmp_path)
    assert apagado.lector_rar_enabled is False
    assert await portada_numero.ruta_previa(
        _Sesion([(fid, str(cbr), None)]), uuid4(), uuid4(), settings=apagado) is None
    assert llamadas == []

    encendido = _settings(tmp_path)
    encendido.lector_rar_enabled = True
    assert await portada_numero.ruta_previa(
        _Sesion([(fid, str(cbr), None)]), uuid4(), uuid4(), settings=encendido) is not None
    assert llamadas == [1]


class _SesionConRollback(_Sesion):
    def __init__(self, filas):
        super().__init__(filas)
        self.rollbacks = 0

    async def rollback(self):
        self.rollbacks += 1


@pytest.mark.asyncio
async def test_libera_la_conexion_antes_de_generar(tmp_path):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    sesion = _SesionConRollback([(uuid4(), str(cbz), None)])
    await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=_settings(tmp_path))
    assert sesion.rollbacks == 1


@pytest.mark.asyncio
async def test_sustituir_el_archivo_invalida_la_miniatura(tmp_path, monkeypatch):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    fid = uuid4()
    sesion = _Sesion([(fid, str(cbz), None)])
    ajustes = _settings(tmp_path)
    primera = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes)
    assert primera is not None
    # Mismo file_id, archivo distinto (mtime/tamaño): la huella invalida la caché.
    cbz.write_bytes(b"contenido nuevo")
    extraidas = []
    monkeypatch.setattr(portada_numero, "_generar", lambda *a, **k: extraidas.append(1) or None)
    segunda = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes)
    assert segunda is None and extraidas == [1]


@pytest.mark.asyncio
async def test_sin_portada_no_repite_la_extraccion(tmp_path, monkeypatch):
    roto = tmp_path / "roto.cbz"
    roto.write_bytes(b"no es un zip")
    sesion = _Sesion([(uuid4(), str(roto), None)])
    ajustes = _settings(tmp_path)
    primera = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes)
    assert primera is None

    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("no debería extraer otra vez")

    monkeypatch.setattr(portada_numero, "_generar", _no_debe_llamarse)
    segunda = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes)
    assert segunda is None


@pytest.mark.asyncio
async def test_tiempo_agotado_no_deja_cache_negativa(tmp_path, monkeypatch):
    """Un fallo por presupuesto no significa «este archivo no tiene portada».

    Regresión real: 8 miniaturas de CBZ grandes agotaron los 6 s, se marcaron como negativas y
    la ficha no volvió a intentarlo aunque el archivo sí tenía portada.
    """
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    fid = uuid4()
    sesion = _Sesion([(fid, str(cbz), None)])
    ajustes = _settings(tmp_path)

    def _agotado(*args, **kwargs):
        estado = args[4] if len(args) > 4 else kwargs.get("estado")
        if estado is not None:
            estado["agotado"] = True
        return None

    monkeypatch.setattr(portada_numero, "_generar", _agotado)
    assert await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), settings=ajustes) is None
    carpeta = portada_numero.carpeta_de_previas(ajustes)
    marca = portada_numero._camino(carpeta, fid, portada_numero.ANCHO_PREVIA)
    assert not marca.with_name(marca.name + ".sin-portada.json").exists()


@pytest.mark.asyncio
async def test_no_hay_mas_de_dos_generaciones_simultaneas(tmp_path, monkeypatch):
    import asyncio
    import threading
    import time

    activos = 0
    maximo = 0
    candado = threading.Lock()
    archivos = []
    sesiones = []
    for i in range(4):
        cbz = _cbz(tmp_path / f"Tebeo {i}.cbz")
        fid = uuid4()
        archivos.append((fid, str(cbz), None))
        sesiones.append(_Sesion([(fid, str(cbz), None)]))
    ajustes = _settings(tmp_path)

    def _lento(lista, *_a, **_k):
        nonlocal activos, maximo
        with candado:
            activos += 1
            maximo = max(maximo, activos)
        time.sleep(0.08)
        with candado:
            activos -= 1
        return b"\xff\xd8\xff\xd9", lista[0][0]

    monkeypatch.setattr(portada_numero, "_generar", _lento)
    await asyncio.gather(*(portada_numero.ruta_previa(
        sesion, uuid4(), uuid4(), settings=ajustes) for sesion in sesiones))
    assert maximo <= 2


@pytest.mark.asyncio
async def test_hd_1200_tiene_su_propia_cache_e_invalida_por_huella(tmp_path, monkeypatch):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    fid = uuid4()
    sesion = _Sesion([(fid, str(cbz), None)])
    ajustes = _settings(tmp_path)
    hd = await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), ancho=1200, settings=ajustes)
    assert hd is not None and hd.name == f"{fid}-1200.jpg"
    # Sustituir el archivo invalida la huella: vuelve a generar.
    cbz.write_bytes(b"contenido nuevo")
    llamadas = []
    monkeypatch.setattr(portada_numero, "_generar", lambda *a, **k: llamadas.append(1) or None)
    assert await portada_numero.ruta_previa(sesion, uuid4(), uuid4(), ancho=1200,
                                            settings=ajustes) is None
    assert llamadas == [1]


# ── BL-PORT8: miniatura de un archivo suelto en «Por revisar» ───────────────────────────────
def test_puede_tener_previa_rar_zip_y_lector(monkeypatch):
    """El predicado de la tarjeta no abre ni hace stat: decide con lo guardado y la extensión."""
    def _no_io(*_a, **_k):
        raise AssertionError("el predicado no debe leer ni extraer el archivo")

    monkeypatch.setattr(portada_numero, "es_rar_candidato", _no_io)
    monkeypatch.setattr(portada_numero, "extract_cover_thumbnail", _no_io)
    assert portada_numero.puede_tener_previa("X.cbz")
    assert portada_numero.puede_tener_previa("X.zip")
    assert portada_numero.puede_tener_previa("X.cbr", {"firma": "zip", "clase": "tebeo"})
    assert not portada_numero.puede_tener_previa("X.cbr", {"firma": "zip", "clase": "no_tebeo"})
    assert portada_numero.puede_tener_previa("X.cbr", {"firma": "rar"})
    assert portada_numero.puede_tener_previa("X.cbr", {"firma": "ilegible"})
    assert portada_numero.puede_tener_previa("X.cbr")
    assert portada_numero.puede_tener_previa("X.rar", {"firma": "rar"})
    assert not portada_numero.puede_tener_previa("X.cbr", {"firma": "rar"}, lector_rar=False)
    assert not portada_numero.puede_tener_previa("X.cbr", lector_rar=False)
    assert not portada_numero.puede_tener_previa("X.cbr", {"firma": "7z"})
    assert not portada_numero.puede_tener_previa("X.cb7", {"firma": "rar"})
    assert not portada_numero.puede_tener_previa("X.pdf")
    assert not portada_numero.puede_tener_previa("X.epub")


@pytest.mark.asyncio
async def test_ruta_previa_de_archivo_genera_y_cachea(tmp_path, monkeypatch):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    fid = uuid4()
    sesion = _SesionArchivo(_archivo(fid, cbz))
    ajustes = _settings(tmp_path)

    ruta = await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes)

    assert ruta is not None and ruta.is_file()
    assert ruta.name == f"{fid}.jpg" and ruta.read_bytes().startswith(b"\xff\xd8")

    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("la segunda petición no debe extraer")

    monkeypatch.setattr(portada_numero, "extract_cover_thumbnail", _no_debe_llamarse)
    assert await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes) == ruta


@pytest.mark.asyncio
async def test_ruta_previa_de_archivo_genera_un_rar(tmp_path, monkeypatch):
    cbr = tmp_path / "Tebeo 01.cbr"
    cbr.write_bytes(b"Rar!\x1a\x07\x00")
    fid = uuid4()
    sesion = _SesionArchivo(_archivo(fid, cbr, {"firma": "rar"}))
    ajustes = _settings(tmp_path, lector_rar=True)
    monkeypatch.setattr(portada_numero, "es_rar_candidato", lambda *_a, **_k: True)
    monkeypatch.setattr(portada_numero, "lector_rar_disponible", lambda: True)
    monkeypatch.setattr(portada_numero, "portada_de_rar",
                        lambda *_a, **_k: (b"\xff\xd8\xff\xd9", "image/jpeg"))

    ruta = await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes)

    assert ruta is not None and ruta.name == f"{fid}.jpg"


@pytest.mark.asyncio
async def test_ruta_previa_de_archivo_invalida_por_huella(tmp_path, monkeypatch):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    fid = uuid4()
    sesion = _SesionArchivo(_archivo(fid, cbz))
    ajustes = _settings(tmp_path)
    assert await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes)

    cbz.write_bytes(b"contenido nuevo")
    extraidas = []
    monkeypatch.setattr(portada_numero, "_generar", lambda *_a, **_k: extraidas.append(1) or None)
    assert await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes) is None
    assert extraidas == [1]


@pytest.mark.asyncio
async def test_ruta_previa_de_archivo_lector_apagado_sin_marca(tmp_path, monkeypatch):
    cbr = tmp_path / "Tebeo 01.cbr"
    cbr.write_bytes(b"Rar!\x1a\x07\x00")
    fid = uuid4()
    sesion = _SesionArchivo(_archivo(fid, cbr, {"firma": "rar"}))
    ajustes = _settings(tmp_path)
    monkeypatch.setattr(portada_numero, "es_rar_candidato", lambda *_a, **_k: True)

    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("el lector de RAR está apagado")

    monkeypatch.setattr(portada_numero, "lector_rar_disponible", _no_debe_llamarse)
    monkeypatch.setattr(portada_numero, "portada_de_rar", _no_debe_llamarse)

    assert await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes) is None
    carpeta = portada_numero.carpeta_de_previas(ajustes)
    marca = portada_numero._camino(carpeta, fid, portada_numero.ANCHO_PREVIA)
    assert not marca.with_name(marca.name + ".sin-portada.json").exists()


@pytest.mark.asyncio
async def test_ruta_previa_de_archivo_sin_herramienta_sin_marca(tmp_path, monkeypatch):
    cbr = tmp_path / "Tebeo 01.cbr"
    cbr.write_bytes(b"Rar!\x1a\x07\x00")
    fid = uuid4()
    sesion = _SesionArchivo(_archivo(fid, cbr, {"firma": "rar"}))
    ajustes = _settings(tmp_path, lector_rar=True)
    monkeypatch.setattr(portada_numero, "es_rar_candidato", lambda *_a, **_k: True)
    monkeypatch.setattr(portada_numero, "lector_rar_disponible", lambda: False)

    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("sin herramienta no se lanza el lector")

    monkeypatch.setattr(portada_numero, "portada_de_rar", _no_debe_llamarse)

    assert await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes) is None
    carpeta = portada_numero.carpeta_de_previas(ajustes)
    marca = portada_numero._camino(carpeta, fid, portada_numero.ANCHO_PREVIA)
    assert not marca.with_name(marca.name + ".sin-portada.json").exists()


@pytest.mark.asyncio
async def test_ruta_previa_de_archivo_presupuesto_agotado_sin_marca(tmp_path, monkeypatch):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    fid = uuid4()
    sesion = _SesionArchivo(_archivo(fid, cbz))
    ajustes = _settings(tmp_path)

    def _agotado(*args, **kwargs):
        estado = args[4] if len(args) > 4 else kwargs.get("estado")
        if estado is not None:
            estado["agotado"] = True
        return None

    monkeypatch.setattr(portada_numero, "_generar", _agotado)
    assert await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes) is None
    carpeta = portada_numero.carpeta_de_previas(ajustes)
    marca = portada_numero._camino(carpeta, fid, portada_numero.ANCHO_PREVIA)
    assert not marca.with_name(marca.name + ".sin-portada.json").exists()


@pytest.mark.asyncio
async def test_ruta_previa_de_archivo_rar_roto_marca_y_no_reintenta(tmp_path, monkeypatch):
    cbr = tmp_path / "Tebeo 01.cbr"
    cbr.write_bytes(b"Rar!\x1a\x07\x00")
    fid = uuid4()
    sesion = _SesionArchivo(_archivo(fid, cbr, {"firma": "rar"}))
    ajustes = _settings(tmp_path, lector_rar=True)
    monkeypatch.setattr(portada_numero, "es_rar_candidato", lambda *_a, **_k: True)
    monkeypatch.setattr(portada_numero, "lector_rar_disponible", lambda: True)
    llamadas = []

    def _roto(*_a, **_k):
        llamadas.append(1)
        raise ErrorRar(MotivoRar.SIN_IMAGENES)

    monkeypatch.setattr(portada_numero, "portada_de_rar", _roto)

    assert await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes) is None
    assert llamadas == [1]
    assert await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes) is None
    assert llamadas == [1]
    from zascarr.utils import portada_rar
    assert portada_rar.marca_vigente(Path(ajustes.covers_cache_path) / "v3", fid, cbr)
    carpeta = portada_numero.carpeta_de_previas(ajustes)
    marca = portada_numero._camino(carpeta, fid, portada_numero.ANCHO_PREVIA)
    assert not marca.with_name(marca.name + ".sin-portada.json").exists()


@pytest.mark.asyncio
async def test_ruta_previa_de_archivo_no_escribe_en_biblioteca(tmp_path):
    biblioteca = tmp_path / "biblioteca"
    biblioteca.mkdir()
    cbz = _cbz(biblioteca / "Tebeo 01.cbz")
    fid = uuid4()
    sesion = _SesionArchivo(_archivo(fid, cbz))
    ajustes = _settings(tmp_path)
    antes = sorted(p.name for p in biblioteca.iterdir())
    contenido = cbz.read_bytes()

    ruta = await portada_numero.ruta_previa_de_archivo(sesion, fid, settings=ajustes)

    assert ruta is not None
    assert sorted(p.name for p in biblioteca.iterdir()) == antes
    assert cbz.read_bytes() == contenido


@pytest.mark.asyncio
async def test_la_previa_del_numero_reutiliza_la_del_archivo(tmp_path, monkeypatch):
    cbz = _cbz(tmp_path / "Tebeo 01.cbz")
    fid = uuid4()
    ajustes = _settings(tmp_path)
    previa = await portada_numero.ruta_previa_de_archivo(
        _SesionArchivo(_archivo(fid, cbz)), fid, settings=ajustes)
    assert previa is not None

    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("debe salir de la caché del archivo")

    monkeypatch.setattr(portada_numero, "_generar", _no_debe_llamarse)
    numero = await portada_numero.ruta_previa(
        _Sesion([(fid, str(cbz), None)]), uuid4(), uuid4(), settings=ajustes)
    assert numero == previa
