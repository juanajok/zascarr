"""BL-CONV2: tope manual de 500 MiB; sólidos y conversión automática, en 150 MiB.

Los CBR son ficheros dispersos (`truncate`) con cabeceras RAR sintéticas.
"""
from __future__ import annotations

import ast
import asyncio
import inspect
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from tests.test_conversion import _Entrada, _Lector
from zascarr.services import conversion as mod
from zascarr.services import conversion_cbr as cbr
from zascarr.services.conversion_cbr import ConversionBloqueadaError, MotivoConversion

MIB = 1024 * 1024


def _vint(n: int) -> bytes:
    salida = bytearray()
    while True:
        byte, n = n & 0x7F, n >> 7
        salida.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(salida)


def _rar4(solido: bool) -> bytes:
    banderas = 0x0008 if solido else 0x0000
    principal = b"\0\0\x73" + banderas.to_bytes(2, "little") + b"\x0d\0" + b"\0" * 6
    return b"Rar!\x1a\x07\x00" + principal


def _rar5(solido: bool, *, con_extra: bool = False) -> bytes:
    cuerpo = _vint(1) + _vint(1 if con_extra else 0)  # tipo «principal», banderas
    if con_extra:
        cuerpo += _vint(200)  # tamaño del área extra (vint de 2 bytes)
    cuerpo += _vint(0x0004 if solido else 0x0000)  # banderas del archivo
    return b"Rar!\x1a\x07\x01\x00" + b"\0\0\0\0" + _vint(len(cuerpo)) + cuerpo


def _fichero(tmp_path: Path, cabecera: bytes, tamano: int, nombre="Tebeo.cbr") -> Path:
    ruta = tmp_path / nombre
    ruta.write_bytes(cabecera)
    with ruta.open("r+b") as fh:
        fh.truncate(tamano)
    return ruta


def _lector():
    return _Lector([_Entrada("001.jpg", b"pagina")])


def test_tope_manual_500_mib(tmp_path):
    assert cbr.MAX_CBR_BYTES == 500 * MIB
    ruta = _fichero(tmp_path, _rar5(False), 500 * MIB)
    assert cbr.analizar(ruta, lector=_lector()).metodo == "recomprimir"
    ruta = _fichero(tmp_path, _rar5(False), 500 * MIB + 1)
    with pytest.raises(ConversionBloqueadaError) as exc:
        cbr.analizar(ruta, lector=_lector())
    assert exc.value.motivo is MotivoConversion.DEMASIADO_GRANDE
    assert exc.value.mensaje == "Este CBR ocupa 500 MB y el máximo es 500 MB: no se ha tocado."


@pytest.mark.parametrize("cabecera", [_rar4(True), _rar5(True), b"RAR-falso"],
                         ids=["rar4", "rar5", "ilegible"])
def test_solido_grande_bloqueado(tmp_path, cabecera):
    ruta = _fichero(tmp_path, cabecera, 151 * MIB)
    for funcion in (lambda: cbr.analizar(ruta, lector=_lector()),
                    lambda: cbr.construir_cbz(ruta, tmp_path / "x.cbz", lector=_lector())):
        with pytest.raises(ConversionBloqueadaError) as exc:
            funcion()
        assert exc.value.motivo is MotivoConversion.DEMASIADO_GRANDE
        assert exc.value.mensaje == (
            "Este CBR está comprimido en un solo bloque («sólido») y ocupa 151 MB; así solo se "
            "convierten hasta 150 MB. No se ha tocado: puedes seguir leyéndolo.")
    pequeno = _fichero(tmp_path, cabecera, 150 * MIB, "Pequeno.cbr")
    assert cbr.analizar(pequeno, lector=_lector()).metodo == "recomprimir"


@pytest.mark.parametrize(("cabecera", "solido"), [
    (_rar4(False), False), (_rar4(True), True),
    (_rar5(False), False), (_rar5(True), True),
    (_rar5(False, con_extra=True), False), (_rar5(True, con_extra=True), True),
    (b"", True), (b"RAR-falso", True), (b"Rar!\x1a\x07\x00", True),
    (b"Rar!\x1a\x07\x01\x00\0\0\0\0\x05\x04\x00", True),       # cabeceras cifradas: no se sabe
    (b"Rar!\x1a\x07\x01\x00\0\0\0\0\xff\xff", True),           # vint sin terminar
])
def test_es_rar_solido_por_cabecera(tmp_path, cabecera, solido):
    ruta = tmp_path / "x.cbr"
    ruta.write_bytes(cabecera)
    assert cbr.es_rar_solido(ruta) is solido


def test_importacion_automatica_conserva_150_mib(tmp_path, monkeypatch):
    assert cbr.MAX_CBR_AUTOMATICO == 150 * MIB
    ruta = _fichero(tmp_path, _rar5(False), 151 * MIB)
    with pytest.raises(ConversionBloqueadaError) as exc:
        cbr.analizar(ruta, lector=_lector(), tope=cbr.MAX_CBR_AUTOMATICO)
    assert exc.value.motivo is MotivoConversion.DEMASIADO_GRANDE

    from zascarr.services.importer import Importer

    topes: list[int] = []

    async def _previsualizar(self, *_a):
        topes.append(self._tope)
        return SimpleNamespace(puede_convertir=False, token=None, motivo="demasiado_grande")

    monkeypatch.setattr(mod.ConversionDeArchivo, "previsualizar", _previsualizar)
    importador = object.__new__(Importer)
    importador._db = None
    asyncio.run(importador._convertir_cbr_importado(
        SimpleNamespace(id=uuid4()), SimpleNamespace(series_id=uuid4())))
    assert topes == [cbr.MAX_CBR_AUTOMATICO]
    assert mod.ConversionDeArchivo(None, secret="s")._tope == cbr.MAX_CBR_BYTES


def test_huellas_fuera_del_bucle():
    """Ningún método async de `services/conversion.py` calcula una huella en el hilo del bucle."""
    arbol = ast.parse(inspect.getsource(mod))
    directas = []
    for funcion in ast.walk(arbol):
        if not isinstance(funcion, ast.AsyncFunctionDef) or funcion.name == "_huella":
            continue
        for nodo in ast.walk(funcion):
            if not isinstance(nodo, ast.Call):
                continue
            nombre = getattr(nodo.func, "id", getattr(nodo.func, "attr", ""))
            if nombre == "_sha256":
                directas.append(f"{funcion.name}:{nodo.lineno}")
    assert directas == []
    for nombre in ("_huella", "_token", "_coincide"):
        assert inspect.iscoroutinefunction(
            getattr(mod, nombre, None) or getattr(mod.ConversionDeArchivo, nombre)), nombre


def test_textos_del_tope():
    for mensajes in (mod.MENSAJES, cbr._MENSAJES):
        assert "500 MB" in mensajes[MotivoConversion.DEMASIADO_GRANDE]


@pytest.mark.parametrize(("fichero", "solido"), [
    ("minimo_rar4.cbr", False), ("solido_rar4.cbr", True),
    ("minimo_rar5.cbr", False), ("solido_rar5.cbr", True),
])
def test_es_rar_solido_con_rar_reales(fichero, solido):
    assert cbr.es_rar_solido(Path(__file__).parent / "fixtures" / "rar" / fichero) is solido
