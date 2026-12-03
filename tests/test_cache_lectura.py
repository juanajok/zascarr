"""Caché de extracción de CBR (BL-LEC4): clave, nombres saneados, concurrencia y cuota."""
from __future__ import annotations

import asyncio
import os
import time
from uuid import uuid4

import pytest

from zascarr.models import File, FileFormat, MotivoRar
from zascarr.services import cache_lectura as cache
from zascarr.utils.lector_rar import ErrorRar, ImagenExtraida


def _file(tmp_path, *, size=100, digest="a" * 64):
    ruta = tmp_path / "original.cbr"
    ruta.write_bytes(b"x" * size)
    return File(id=uuid4(), issue_id=uuid4(), file_path=str(ruta),
                file_name=ruta.name, file_format=FileFormat.CBR,
                file_size_bytes=size, sha256_hash=digest, metadata_={})


def _imagenes(tmp_path, cantidad=3):
    salida = []
    for i in range(1, cantidad + 1):
        p = tmp_path / f"entrada-{i}.jpg"
        p.write_bytes(b"imagen" * i)
        salida.append(ImagenExtraida(p, p.stat().st_size))
    return tuple(salida)


@pytest.mark.asyncio
async def test_prepara_renombra_a_indices_y_sirve_paginas(tmp_path, monkeypatch):
    f = _file(tmp_path)
    ajustes = cache.CacheLectura(tmp_path / "cache", 10_000_000, 10, 1_000_000, 100)

    def falso(_ruta, destino, **_kw):
        destino.mkdir(parents=True)
        imagenes = _imagenes(tmp_path)
        for imagen in imagenes:
            (destino / imagen.ruta.name).write_bytes(imagen.ruta.read_bytes())
        return tuple(ImagenExtraida(destino / i.ruta.name, i.tamano) for i in imagenes)

    monkeypatch.setattr(cache, "extraer_completo", falso)
    assert (await ajustes.preparar(f)).estado == "preparando"
    await asyncio.gather(*(ajustes.preparar(f) for _ in range(3)))
    for tarea in list(ajustes._tareas.values()):
        await tarea
    assert ajustes.estado(f).estado == "listo"
    final = ajustes.ruta(f)
    assert sorted(p.name for p in final.iterdir()) == ["00001.jpg", "00002.jpg", "00003.jpg"]
    datos, tipo = ajustes.leer_pagina(f, 1)
    assert datos and tipo == "image/jpeg"


@pytest.mark.asyncio
async def test_concurrencia_una_sola_extraccion(tmp_path, monkeypatch):
    f = _file(tmp_path)
    ajustes = cache.CacheLectura(tmp_path / "cache", 10_000_000, 10, 1_000_000, 100)
    llamadas = []

    def lento(_ruta, destino, **_kw):
        llamadas.append(1)
        time.sleep(0.05)
        destino.mkdir(parents=True)
        (destino / "x.jpg").write_bytes(b"x")
        return (ImagenExtraida(destino / "x.jpg", 1),)

    monkeypatch.setattr(cache, "extraer_completo", lento)
    resultados = await asyncio.gather(*(ajustes.preparar(f) for _ in range(3)))
    assert [r.estado for r in resultados] == ["preparando"] * 3
    await asyncio.gather(*list(ajustes._tareas.values()))
    assert len(llamadas) == 1


def test_hacer_sitio_borra_lo_mas_antiguo_sin_tocar_activo(tmp_path):
    base = tmp_path / "cache"
    base.mkdir()
    viejo, activo = base / "viejo", base / "activo"
    for d in (viejo, activo):
        d.mkdir()
        (d / "x.jpg").write_bytes(b"x" * 100)
    ahora = time.time()
    os.utime(viejo, (ahora - 4000, ahora - 4000))
    os.utime(activo, (ahora, ahora))
    ajustes = cache.CacheLectura(base, 250, 10, 1_000_000, 100)
    ajustes._hacer_sitio(100, "activo")
    assert not viejo.exists() and activo.exists()


def test_error_si_no_cabe(tmp_path):
    base = tmp_path / "cache"
    base.mkdir()
    activo = base / "activo"
    activo.mkdir()
    (activo / "x.jpg").write_bytes(b"x" * 100)
    ajustes = cache.CacheLectura(base, 50, 10, 1_000_000, 100)
    with pytest.raises(cache.CacheError):
        ajustes._hacer_sitio(100, "activo")


def test_barrer_temporales_solo_borra_tmp(tmp_path):
    base = tmp_path / "cache"
    (base / ".tmp-viejo").mkdir(parents=True)
    (base / "publicada").mkdir()
    assert cache.barrer_temporales(base) == 1
    assert (base / "publicada").exists()


# ── BL-LEC6 (CA1): la caché prepara un RAR que solo lee el segundo lector ──────────────────────
@pytest.mark.asyncio
async def test_cache_lectura_prepara_un_rar_que_solo_lee_bsdtar(tmp_path, monkeypatch):
    import zlib

    from tests._rar_falso import entrada, instalar
    from zascarr.utils import lector_rar

    monkeypatch.setattr(lector_rar, "_SOPORTA_EL_FLAG", None)
    falso = instalar(tmp_path / "bin", monkeypatch)
    paginas = {f"{i:03d}D.jpg": b"\xff\xd8" + bytes([i]) * (200 + i) + b"\xff\xd9"
               for i in range(1, 4)}
    falso.listado([entrada(i, n, len(d), zlib.crc32(d))
                   for i, (n, d) in enumerate(paginas.items())])
    falso.bsdtar_contenido(paginas)
    falso.modo(unar="rc1", mensaje="Attempted to read more data than was available", bsdtar="ok")
    f = _file(tmp_path)
    f.file_path = str((tmp_path / "AIDP 18.cbr").resolve())
    (tmp_path / "AIDP 18.cbr").write_bytes(b"Rar!\x1a\x07\x01\x00" + b"x" * 100)
    lectura = cache.CacheLectura(tmp_path / "cache", 10_000_000, 10, 1_000_000, 100)
    await lectura.preparar(f)
    for tarea in list(lectura._tareas.values()):
        await tarea
    assert lectura.estado(f).estado == "listo", lectura.estado(f)
    assert [lectura.leer_pagina(f, n)[0] for n in (1, 2, 3)] == list(paginas.values())
    assert len(falso.llamadas_de("bsdtar")) == 1


# ── BL-LEC6 rev. 2 (CA14): un directorio en 000 no deja residuos fuera de la cuota ────────
@pytest.mark.asyncio
async def test_cache_lectura_no_deja_residuos_con_un_directorio_en_000(tmp_path, monkeypatch):
    import zlib

    from tests._rar_falso import entrada, instalar
    from zascarr.utils import lector_rar

    monkeypatch.setattr(lector_rar, "_SOPORTA_EL_FLAG", None)
    falso = instalar(tmp_path / "bin", monkeypatch)
    paginas = {f"{i:03d}.jpg": b"\xff\xd8" + bytes([i]) * (300 + i) + b"\xff\xd9"
               for i in range(1, 3)}
    falso.listado([entrada(i, n, len(d), zlib.crc32(d))
                   for i, (n, d) in enumerate(paginas.items())])
    falso.bsdtar_contenido(paginas)
    falso.modo(unar="rc1", mensaje="Attempted to read more data than was available",
               bsdtar="dir000")
    f = _file(tmp_path)
    f.file_path = str((tmp_path / "AIDP 18.cbr").resolve())
    (tmp_path / "AIDP 18.cbr").write_bytes(b"Rar!\x1a\x07\x01\x00" + b"x" * 100)
    base = tmp_path / "cache"
    lectura = cache.CacheLectura(base, 10_000_000, 10, 1_000_000, 100)
    await lectura.preparar(f)
    for tarea in list(lectura._tareas.values()):
        await tarea
    assert lectura.estado(f).estado == "listo", lectura.estado(f)
    # ningún `.tmp-*` que sobreviva
    assert [x.name for x in base.iterdir()] == [lectura.clave(f)]
    en_disco = sum(x.lstat().st_size for x in base.rglob("*") if x.is_file())
    assert en_disco == sum(len(d) for d in paginas.values())


# ── BL-LEC8 (R7, R8): «ocupado» y «tarda demasiado» son errores transitorios visibles ──────────────────
def _con_fallos(monkeypatch, motivos):
    """`extraer_completo` falla con cada motivo de `motivos` (None = extrae una página) y cuenta las llamadas."""
    llamadas = []

    def falso(_ruta, destino, **_kw):
        motivo = motivos[min(len(llamadas), len(motivos) - 1)]
        llamadas.append(motivo)
        if motivo is not None:
            raise ErrorRar(motivo)
        destino.mkdir(parents=True)
        (destino / "x.jpg").write_bytes(b"x")
        return (ImagenExtraida(destino / "x.jpg", 1),)

    monkeypatch.setattr(cache, "extraer_completo", falso)
    return llamadas


async def _esperar_tareas(lectura):
    for tarea in list(lectura._tareas.values()):
        await tarea


@pytest.mark.asyncio
@pytest.mark.parametrize(("motivo", "texto"), [
    (MotivoRar.OCUPADO, "El lector está ocupado preparando otro tebeo; vuelve a intentarlo."),
    (MotivoRar.TIEMPO, "El archivo tarda demasiado en prepararse; vuelve a intentarlo."),
])
async def test_ocupado_y_tiempo_quedan_como_error_transitorio_con_su_texto(tmp_path, monkeypatch, motivo, texto):
    """CA6 (R7): hoy no se recuerdan y el estado se queda en «preparando» sin nada en marcha."""
    f = _file(tmp_path)
    lectura = cache.CacheLectura(tmp_path / "cache", 10_000_000, 10, 1_000_000, 100)
    _con_fallos(monkeypatch, [motivo])
    await lectura.preparar(f)
    await _esperar_tareas(lectura)
    assert lectura.estado(f) == cache.Estado("error", texto)


@pytest.mark.asyncio
async def test_preparar_con_reintentar_borra_el_transitorio_y_relanza(tmp_path, monkeypatch):
    """CA7 (R8): «Reintentar» (la página del lector) borra el transitorio y relanza; la segunda vez extrae."""
    f = _file(tmp_path)
    lectura = cache.CacheLectura(tmp_path / "cache", 10_000_000, 10, 1_000_000, 100)
    llamadas = _con_fallos(monkeypatch, [MotivoRar.OCUPADO, None])
    await lectura.preparar(f)
    await _esperar_tareas(lectura)
    assert (await lectura.preparar(f, reintentar=True)).estado == "preparando"
    await _esperar_tareas(lectura)
    assert len(llamadas) == 2
    assert lectura.estado(f).estado == "listo"


@pytest.mark.asyncio
async def test_preparar_sin_reintentar_devuelve_el_transitorio_sin_lanzar(tmp_path, monkeypatch):
    """CA7 (R8, R9): la consulta de estado no relanza en bucle una extracción que agotó su tiempo."""
    f = _file(tmp_path)
    lectura = cache.CacheLectura(tmp_path / "cache", 10_000_000, 10, 1_000_000, 100)
    llamadas = _con_fallos(monkeypatch, [MotivoRar.TIEMPO, None])
    await lectura.preparar(f)
    await _esperar_tareas(lectura)
    estado = await lectura.preparar(f)
    await _esperar_tareas(lectura)
    assert estado == cache.Estado("error", "El archivo tarda demasiado en prepararse; vuelve a intentarlo.")
    assert len(llamadas) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("reintentar", [False, True])
async def test_preparar_no_relanza_un_error_definitivo(tmp_path, monkeypatch, reintentar):
    """CA7: un error definitivo (dañado) no se borra nunca, ni con «Reintentar»."""
    f = _file(tmp_path)
    lectura = cache.CacheLectura(tmp_path / "cache", 10_000_000, 10, 1_000_000, 100)
    llamadas = _con_fallos(monkeypatch, [MotivoRar.ILEGIBLE, None])
    await lectura.preparar(f)
    await _esperar_tareas(lectura)
    estado = await lectura.preparar(f, reintentar=reintentar)
    await _esperar_tareas(lectura)
    assert estado == cache.Estado("error", "El archivo está dañado o no se puede leer.")
    assert len(llamadas) == 1


@pytest.mark.asyncio
async def test_preparar_relanza_tras_reiniciar_si_no_hay_tarea_ni_paginas(tmp_path, monkeypatch):
    """CA8 (R9): un proceso nuevo (sin tareas ni errores en memoria) lanza la extracción al consultar."""
    f = _file(tmp_path)
    lectura = cache.CacheLectura(tmp_path / "cache", 10_000_000, 10, 1_000_000, 100)
    llamadas = _con_fallos(monkeypatch, [None])
    assert (await lectura.preparar(f)).estado == "preparando"
    await _esperar_tareas(lectura)
    assert len(llamadas) == 1 and lectura.estado(f).estado == "listo"
