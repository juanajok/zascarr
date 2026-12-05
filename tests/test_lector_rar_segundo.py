# ruff: noqa: E501
"""BL-LEC6: segundo lector de RAR (`bsdtar`, libarchive) cuando `unar` falla por `ilegible`.

Con `lsar`, `unar` y `bsdtar` FALSOS (`tests/_rar_falso.py`). Contrato y criterios en
`docs/design/especificacion-BL-LEC6.md`; la decisión, en el ADR 0028. Caso real: AIDP 18–21, RAR 5 `-m5`
sanos en los que `unar` 1.10.8 falla con «Attempted to read more data than was available».

Las pruebas que solo vigilan que lo de hoy no cambie (CA2–CA4) ya pasan antes de implementar; las del
comportamiento nuevo exigen que `bsdtar` se haya llamado, así que fallan hasta que exista el segundo lector.
"""
from __future__ import annotations

import os
import stat
import time
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from tests._rar_falso import FORMATO_RAR5, entrada, instalar
from zascarr.models import MotivoRar
from zascarr.utils import lector_rar
from zascarr.utils.lector_rar import (
    EntradaRar,
    ErrorRar,
    carpeta_temporal,
    extraer_completo,
    extraer_entrada_a,
    leer_entrada,
)

UNO = b"\xff\xd8" + b"pagina-uno" * 30 + b"\xff\xd9"
DOS = b"\xff\xd8" + b"pagina-dos" * 40 + b"\xff\xd9"
FALLO_UNAR = "Attempted to read more data than was available"


@pytest.fixture
def falso(tmp_path, monkeypatch):
    monkeypatch.setattr(lector_rar, "_SOPORTA_EL_FLAG", None)
    return instalar(tmp_path / "bin", monkeypatch)


@pytest.fixture
def rar(tmp_path):
    f = tmp_path / "serie" / "AIDP 18.cbr"
    f.parent.mkdir()
    f.write_bytes(b"Rar!\x1a\x07\x01\x00" + b"x" * 100)
    return f


@pytest.fixture
def base(tmp_path):
    return tmp_path / "cache" / ".rar"


def _dos_paginas(falso):
    """Listado de dos páginas con CRC, y lo que `bsdtar` sabría sacar de ellas."""
    falso.listado([entrada(0, "01.jpg", len(UNO), zlib.crc32(UNO)),
                   entrada(1, "02.jpg", len(DOS), zlib.crc32(DOS))])
    falso.bsdtar_contenido({"01.jpg": UNO, "02.jpg": DOS})


def _completo(rar: Path, base: Path, **kw):
    with carpeta_temporal(base) as tmp:
        imagenes = extraer_completo(rar, tmp / "salida", temporal=tmp, timeout=kw.pop("timeout", 10),
                                    max_bytes=kw.pop("max_bytes", 1 << 20), max_ficheros=100)
        return [(i.ruta.name, i.ruta.read_bytes()) for i in imagenes], sorted(
            str(p.relative_to(tmp)) for p in tmp.rglob("*") if p.is_file())


def _una(rar: Path, base: Path, e: dict, tope: int = 1 << 20):
    with carpeta_temporal(base) as tmp:
        return leer_entrada(rar, lector_rar._entrada_de(e, e["XADIndex"]), tope, temporal=tmp, timeout=10)


# ── CA1: el segundo lector entra cuando `unar` falla por `ilegible` ──────────────────────────────────
def test_segundo_lector_extrae_completo_si_unar_falla_ilegible(falso, rar, base):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    imagenes, _ = _completo(rar, base)
    assert imagenes == [("01.jpg", UNO), ("02.jpg", DOS)]
    assert len(falso.llamadas_de("bsdtar")) == 1


def test_segundo_lector_lee_una_entrada_si_unar_falla_ilegible(falso, rar, base):
    e = entrada(1, "02.jpg", len(DOS), zlib.crc32(DOS))
    falso.bsdtar_contenido({"02.jpg": DOS})
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    assert _una(rar, base, e) == DOS
    assert len(falso.llamadas_de("bsdtar")) == 1


def test_segundo_lector_extrae_una_entrada_a_destino_si_unar_falla(falso, rar, base, tmp_path):
    e = lector_rar._entrada_de(entrada(0, "01.jpg", len(UNO), zlib.crc32(UNO)), 0)
    falso.bsdtar_contenido({"01.jpg": UNO})
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    with carpeta_temporal(base) as tmp:
        destino = tmp / "salida.jpg"
        assert extraer_entrada_a(rar, e, destino, 1 << 20, temporal=tmp, timeout=10) == len(UNO)
        assert destino.read_bytes() == UNO
    assert len(falso.llamadas_de("bsdtar")) == 1


# ── CA2: si `unar` puede, `bsdtar` no se toca (vigila lo de hoy) ─────────────────────────────────────
def test_segundo_lector_no_se_llama_si_unar_tiene_exito(falso, rar, base):
    crc = falso.contenido(UNO)
    falso.listado([entrada(0, "p.jpg", len(UNO), crc)])
    falso.modo(unar="ok", bsdtar="ok")
    imagenes, _ = _completo(rar, base)
    assert imagenes == [("p.jpg", UNO)]
    assert _una(rar, base, entrada(0, "p.jpg", len(UNO), crc)) == UNO
    assert falso.llamadas_de("bsdtar") == []


# ── CA3: motivos que no son `ilegible` no dan segundo intento (vigila lo de hoy) ─────────────────────
@pytest.mark.parametrize(("unar", "mensaje", "motivo"), [
    ("rc1", "Archive is encrypted, password required", MotivoRar.CIFRADO),
    ("rc1", "Missing next volume", MotivoRar.MULTIVOLUMEN),
    ("cuelga", "", MotivoRar.TIEMPO),
    ("enorme", "", MotivoRar.DEMASIADO_GRANDE),
])
def test_segundo_lector_no_entra_con_motivos_no_recuperables(falso, rar, base, unar, mensaje, motivo):
    _dos_paginas(falso)
    falso.contenido(UNO)
    falso.modo(unar=unar, mensaje=mensaje, bsdtar="ok")
    with pytest.raises(ErrorRar) as exc:
        _completo(rar, base, timeout=0.8, max_bytes=2000)
    assert exc.value.motivo is motivo
    assert falso.llamadas_de("bsdtar") == []


def test_segundo_lector_no_entra_si_no_hay_imagenes(falso, rar, base):
    falso.listado([entrada(0, "LEEME.txt", 10, 0)])
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    with pytest.raises(ErrorRar) as exc:
        _completo(rar, base)
    assert exc.value.motivo is MotivoRar.SIN_IMAGENES
    assert falso.llamadas_de("bsdtar") == []


def test_segundo_lector_no_entra_si_no_hay_turno(falso, rar, base, monkeypatch):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    monkeypatch.setattr(lector_rar, "RAR_ESPERA_TURNO_S", 0.1)
    assert lector_rar._SEMAFORO.acquire(timeout=1)
    try:
        with pytest.raises(ErrorRar) as exc:
            _completo(rar, base)
    finally:
        lector_rar._SEMAFORO.release()
    assert exc.value.motivo is MotivoRar.OCUPADO
    assert falso.llamadas_de("bsdtar") == []


# ── CA4: un rechazo de las comprobaciones previas no es un fallo de `unar` (vigila lo de hoy) ────────
@pytest.mark.parametrize("lista", [
    [{**entrada(0, "01.jpg", 10, 0), "XADIsLink": 1}],
    [entrada(0, "../fuera.jpg", 10, 0)],
    [entrada(0, "/etc/fuera.jpg", 10, 0)],
])
def test_segundo_lector_no_entra_si_el_listado_trae_enlace_o_nombre_inseguro(falso, rar, base, lista):
    falso.listado(lista)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    with pytest.raises(ErrorRar) as exc:
        _completo(rar, base)
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert falso.llamadas_de("unar") == [] and falso.llamadas_de("bsdtar") == []


def test_segundo_lector_no_entra_con_indice_negativo_en_una_entrada(falso, rar, base):
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    with pytest.raises(ErrorRar) as exc, carpeta_temporal(base) as tmp:
        leer_entrada(rar, EntradaRar(-1, "01.jpg", 10, None, False, False), 1 << 20, temporal=tmp)
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert falso.llamadas() == []


# ── CA5: sin `bsdtar` o con el interruptor apagado, lo de hoy ───────────────────────────────────────
def test_sin_bsdtar_el_resultado_es_el_de_hoy_y_avisa_una_vez(falso, rar, base, monkeypatch):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    real = lector_rar._localizar
    monkeypatch.setattr(lector_rar, "_localizar", lambda n: None if n == "bsdtar" else real(n))
    monkeypatch.setattr(lector_rar, "_LIBARCHIVE_AVISADO", False)
    registro = MagicMock()
    monkeypatch.setattr(lector_rar, "logger", registro)
    assert lector_rar.libarchive_disponible() is False
    for _ in range(2):
        with pytest.raises(ErrorRar) as exc:
            _completo(rar, base)
        assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert falso.llamadas_de("bsdtar") == []
    avisos = [c for c in registro.method_calls if c.args and c.args[0] == "lector_rar.libarchive_no_disponible"]
    assert len(avisos) == 1
    assert avisos[0].kwargs == {}                               # sin rutas ni nombres


def test_interruptor_apagado_no_llama_a_bsdtar(falso, rar, base, monkeypatch):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    monkeypatch.setattr(lector_rar, "get_settings", lambda: SimpleNamespace(lector_rar_libarchive_enabled=False))
    with pytest.raises(ErrorRar) as exc:
        _completo(rar, base)
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert falso.llamadas_de("bsdtar") == []


def test_interruptor_se_lee_en_cada_intento(falso, rar, base, monkeypatch):
    """R1b: sin caché propia; volver a encenderlo surte efecto en la siguiente lectura."""
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    estado = SimpleNamespace(lector_rar_libarchive_enabled=False)
    monkeypatch.setattr(lector_rar, "get_settings", lambda: estado)
    with pytest.raises(ErrorRar):
        _completo(rar, base)
    estado.lector_rar_libarchive_enabled = True
    imagenes, _ = _completo(rar, base)
    assert [n for n, _ in imagenes] == ["01.jpg", "02.jpg"]


def test_interruptor_encendido_por_defecto():
    """BL-LEC7, R5 (D3 del ADR 0029): con libarchive de forky, el segundo lector viene encendido."""
    from zascarr.config import Settings
    assert Settings().lector_rar_libarchive_enabled is True


def test_interruptor_encendido_por_defecto_llama_a_bsdtar(falso, rar, base, monkeypatch):
    """BL-LEC7, CA1: sin la variable (ajustes recién creados), si `unar` falla, lee `bsdtar`."""
    from zascarr.config import Settings
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    monkeypatch.delenv("LECTOR_RAR_LIBARCHIVE_ENABLED", raising=False)
    monkeypatch.setattr(lector_rar, "get_settings", Settings)
    imagenes, _ = _completo(rar, base)
    assert [n for n, _ in imagenes] == ["01.jpg", "02.jpg"]
    assert len(falso.llamadas_de("bsdtar")) == 1


def test_interruptor_apagado_explicito_no_llama_a_bsdtar(falso, rar, base, monkeypatch):
    """BL-LEC7, CA2 (R7): `LECTOR_RAR_LIBARCHIVE_ENABLED=false` en el entorno lo sigue apagando."""
    from zascarr.config import Settings
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    monkeypatch.setenv("LECTOR_RAR_LIBARCHIVE_ENABLED", "false")
    monkeypatch.setattr(lector_rar, "get_settings", Settings)
    with pytest.raises(ErrorRar) as exc:
        _completo(rar, base)
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert falso.llamadas_de("bsdtar") == []


def test_compose_enciende_libarchive_por_defecto():
    """BL-LEC7, CA3 (R6)."""
    raiz = Path(__file__).resolve().parents[1]
    assert "LECTOR_RAR_LIBARCHIVE_ENABLED=${LECTOR_RAR_LIBARCHIVE_ENABLED:-true}" in (raiz / "docker-compose.yml").read_text()
    assert "# LECTOR_RAR_LIBARCHIVE_ENABLED=true" in (raiz / ".env.example").read_text()


# ── Rev. 2, R14 (C3): solo se acepta lo que `bsdtar` identifica como RAR ──────────────────────────────
NO_RAR = {
    "zip": "Archive Format: ZIP 2.0 (uncompressed),  Compression: none\n",
    "tar": "Archive Format: GNU tar format,  Compression: none\n",
    "sin_linea": "",
    "dos_lineas": FORMATO_RAR5 + FORMATO_RAR5,
    "comprimido": "Archive Format: RAR5,  Compression: gzip\n",
    "otro_texto": "Archive Format: RAR5,  Compression: none\nx 01.jpg\n",
}


@pytest.mark.parametrize("caso", sorted(NO_RAR))
def test_segundo_lector_rechaza_un_formato_que_no_es_rar(falso, rar, base, caso):
    """CA13: aunque las páginas cuadren con el listado (el ZIP pegado las trae iguales), si `bsdtar` no dice RAR,
    es `ilegible`: en el libro completo y en una entrada."""
    _dos_paginas(falso)
    falso.formato(NO_RAR[caso])
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    with pytest.raises(ErrorRar) as exc:
        _completo(rar, base)
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    with pytest.raises(ErrorRar) as exc:
        _una(rar, base, entrada(0, "01.jpg", len(UNO), zlib.crc32(UNO)))
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert len(falso.llamadas_de("bsdtar")) == 2
    assert list(base.iterdir()) == []


@pytest.mark.parametrize("formato", ["RAR", "RAR5"])
def test_segundo_lector_acepta_rar_y_rar5(falso, rar, base, formato):
    _dos_paginas(falso)
    falso.formato(f"Archive Format: {formato},  Compression: none\n")
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    imagenes, _ = _completo(rar, base)
    assert imagenes == [("01.jpg", UNO), ("02.jpg", DOS)]
    assert _una(rar, base, entrada(1, "02.jpg", len(DOS), zlib.crc32(DOS))) == DOS


def test_segundo_lector_pide_el_formato_con_vvv(falso, rar, base):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    _completo(rar, base)
    _una(rar, base, entrada(0, "01.jpg", len(UNO), zlib.crc32(UNO)))
    llamadas = falso.llamadas_de("bsdtar")
    assert len(llamadas) == 2
    for llamada in llamadas:
        assert "-vvv" in llamada.split(" "), llamada


# ── Rev. 2, R15 (C1): permisos devueltos antes de verificar y de borrar ───────────────────────────────
@pytest.mark.parametrize("modo", ["dir000", "dir000_rc1"])
def test_segundo_lector_devuelve_permisos_antes_de_borrar(falso, rar, base, modo):
    """CA14: libarchive deja en 000 un directorio del archivo; el temporal se borra entero igualmente."""
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar=modo)
    try:
        imagenes, _ = _completo(rar, base)
        assert [n for n, _ in imagenes] == ["01.jpg", "02.jpg"]
    except ErrorRar as exc:
        assert modo == "dir000_rc1" and exc.motivo is MotivoRar.ILEGIBLE
    with pytest.raises(ErrorRar):
        falso.modo(bsdtar="dir000_rc1")
        _una(rar, base, entrada(0, "01.jpg", len(UNO), zlib.crc32(UNO)))
    assert list(base.iterdir()) == [], [str(x) for x in base.rglob("*")]


def test_borrar_arbol_borra_directorios_sin_permisos_y_no_sigue_enlaces(tmp_path):
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "intacto.txt").write_text("no se toca")
    fuera.chmod(0o500)
    arbol = tmp_path / "arbol"
    (arbol / "a" / "b").mkdir(parents=True)
    (arbol / "a" / "b" / "f.bin").write_bytes(b"x")
    (arbol / "a" / "enlace").symlink_to(fuera, target_is_directory=True)
    (arbol / "a" / "b").chmod(0o000)
    (arbol / "a").chmod(0o500)
    try:
        lector_rar.borrar_arbol(arbol)
        assert not arbol.exists()
        assert stat.S_IMODE(fuera.stat().st_mode) == 0o500
        assert (fuera / "intacto.txt").read_text() == "no se toca"
        lector_rar.borrar_arbol(arbol)                          # ya no existe: no lanza
    finally:
        fuera.chmod(0o700)


@pytest.mark.parametrize("modulo", ["cache_lectura", "portada_rar"])
def test_barrer_temporales_borra_un_residuo_en_000(tmp_path, modulo):
    """R15: un residuo antiguo (p. ej. de `338b7d21`) también se limpia al arrancar."""
    if modulo == "cache_lectura":
        from zascarr.services.cache_lectura import barrer_temporales
        base = tmp_path / "lectura"
        residuo = base / ".tmp-abc-123"
    else:
        from zascarr.utils.portada_rar import _CARPETA_TEMPORAL, barrer_temporales
        base = tmp_path / "covers"
        residuo = base / _CARPETA_TEMPORAL / "rar-123"
    encerrada = residuo / "segundo-x" / "d"
    encerrada.mkdir(parents=True)
    (encerrada / "p.jpg").write_bytes(b"x" * 1000)
    encerrada.chmod(0o000)
    assert barrer_temporales(base) == 1
    assert not residuo.exists()
    assert os.access(base, os.W_OK)


# ── CA6: un código 0 de `bsdtar` no prueba nada ─────────────────────────────────────────────────────
@pytest.mark.parametrize("modo", ["crc", "enlace", "sobrante", "rc1"])
def test_segundo_lector_rechaza_lo_que_no_cuadra_con_el_listado(falso, rar, base, modo):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar=modo)
    with pytest.raises(ErrorRar) as exc:
        _completo(rar, base)
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert len(falso.llamadas_de("bsdtar")) == 1


def test_segundo_lector_rechaza_tamano_o_crc_que_no_cuadran(falso, rar, base):
    """Mismo nombre, otro contenido: tamaño distinto, y mismo tamaño con CRC distinto."""
    otro = b"\xff\xd8" + b"Pagina-uno" * 30 + b"\xff\xd9"           # mismo tamaño que UNO, otro CRC
    for contenido in (UNO + b"x", otro):
        falso.bsdtar_contenido({"01.jpg": contenido})
        falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
        with pytest.raises(ErrorRar) as exc:
            _una(rar, base, entrada(0, "01.jpg", len(UNO), zlib.crc32(UNO)))
        assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert len(falso.llamadas_de("bsdtar")) == 2


def test_segundo_lector_rechaza_enlace_o_sobrante_en_la_salida(falso, rar, base):
    for modo in ("enlace", "sobrante"):
        falso.bsdtar_contenido({"01.jpg": UNO})
        falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar=modo)
        with pytest.raises(ErrorRar) as exc:
            _una(rar, base, entrada(0, "01.jpg", len(UNO), zlib.crc32(UNO)))
        assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert len(falso.llamadas_de("bsdtar")) == 2


def test_segundo_lector_homonimo_equivocado_es_ilegible(falso, rar, base):
    """R7: la función recibe la entrada 1; `bsdtar -q` saca el primer «01.jpg» del archivo (otro contenido)."""
    falso.bsdtar_contenido({"01.jpg": UNO})
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    with pytest.raises(ErrorRar) as exc:
        _una(rar, base, entrada(1, "01.jpg", len(DOS), zlib.crc32(DOS)))
    assert exc.value.motivo is MotivoRar.ILEGIBLE
    assert len(falso.llamadas_de("bsdtar")) == 1


def test_segundo_lector_que_se_cuelga_vence_y_mata_el_grupo(falso, rar, base):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="cuelga")
    with pytest.raises(ErrorRar) as exc:
        _completo(rar, base, timeout=0.8)
    assert exc.value.motivo is MotivoRar.TIEMPO
    final = time.monotonic() + 3
    while time.monotonic() < final and falso.hijo_vivo():
        time.sleep(0.02)
    assert not falso.hijo_vivo()
    assert len(falso.llamadas_de("bsdtar")) == 1


# ── R5 y R6: encierro ───────────────────────────────────────────────────────────────────────────────
def test_segundo_lector_usa_carpeta_nueva_y_borra_lo_de_unar(falso, rar, base):
    _dos_paginas(falso)
    falso.contenido(UNO)
    falso.modo(unar="parcial_rc1", bsdtar="ok")                 # `unar` deja `p.jpg` a medias y sale con 1
    imagenes, ficheros = _completo(rar, base)
    assert [n for n, _ in imagenes] == ["01.jpg", "02.jpg"]
    assert not [f for f in ficheros if Path(f).name == "p.jpg"], ficheros
    assert list(base.iterdir()) == []                            # y el temporal se borra al salir


def test_segundo_lector_argumentos_fijos_sin_p_ni_insecure(falso, rar, base):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    _completo(rar, base)
    [llamada] = falso.llamadas_de("bsdtar")
    argv = llamada.split(" ")
    for opcion in ("--no-same-owner", "--no-same-permissions", "--no-xattrs", "--no-acls", "--no-fflags", "-C"):
        assert opcion in argv, llamada
    assert "-x" in argv or any(a.startswith("-x") for a in argv), llamada
    assert str(rar) in llamada
    assert "-vvv" in argv, llamada                              # rev. 2, R14
    for prohibida in ("-P", "--insecure", "-s", "--absolute-paths"):
        assert prohibida not in argv, llamada
    entornos = falso.entornos()
    assert "PATH=/usr/bin:/bin" in entornos
    assert all(not linea.startswith("HOME=") or str(base) in linea for linea in entornos)


def test_segundo_lector_escapa_comodines_en_el_nombre(falso, rar, base):
    nombre = "[a]*?.jpg"
    falso.bsdtar_contenido({nombre: UNO})
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    assert _una(rar, base, entrada(3, nombre, len(UNO), zlib.crc32(UNO))) == UNO
    [llamada] = falso.llamadas_de("bsdtar")
    assert llamada.endswith(r"-- \[a\]\*\?.jpg"), llamada
    assert "-q" in llamada.split(" ") or any(a.startswith("-") and "q" in a and not a.startswith("--")
                                             for a in llamada.split(" ")), llamada


def test_segundo_lector_comparte_el_turno_unico(falso, rar, base, monkeypatch):
    """Tres lecturas a la vez: nunca hay dos herramientas (`lsar`, `unar` o `bsdtar`) vivas a la vez."""
    import threading
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    vivos, maximo, candado = [0], [0], threading.Lock()
    real = lector_rar._ejecutar_con_turno

    def contado(*a, **k):
        with candado:
            vivos[0] += 1
            maximo[0] = max(maximo[0], vivos[0])
        try:
            time.sleep(0.05)
            return real(*a, **k)
        finally:
            with candado:
                vivos[0] -= 1

    monkeypatch.setattr(lector_rar, "_ejecutar_con_turno", contado)
    errores: list[BaseException] = []

    def leer():
        try:
            _completo(rar, base)
        except BaseException as exc:  # noqa: BLE001 — se comprueba fuera del hilo
            errores.append(exc)

    hilos = [threading.Thread(target=leer) for _ in range(3)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert maximo[0] == 1
    assert errores == []
    assert len(falso.llamadas_de("bsdtar")) == 3


# ── CA10: registro sin rutas ni nombres ─────────────────────────────────────────────────────────────
def test_segundo_lector_registra_sin_rutas_ni_nombres(falso, rar, base, monkeypatch):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="ok")
    registro = MagicMock()
    monkeypatch.setattr(lector_rar, "logger", registro)
    _completo(rar, base)
    eventos = [c for c in registro.method_calls if c.args and c.args[0] == "lector_rar.segundo_intento"]
    assert len(eventos) == 1
    campos = eventos[0].kwargs
    assert campos["operacion"] == "completo" and campos["resultado"] == "ok"
    assert isinstance(campos["ms"], int) and campos["ms"] >= 0
    texto = repr(registro.method_calls)
    for dato in (str(rar), "AIDP", "01.jpg", str(base)):
        assert dato not in texto, dato


def test_segundo_lector_registra_el_motivo_si_tambien_falla(falso, rar, base, monkeypatch):
    _dos_paginas(falso)
    falso.modo(unar="rc1", mensaje=FALLO_UNAR, bsdtar="crc")
    registro = MagicMock()
    monkeypatch.setattr(lector_rar, "logger", registro)
    with pytest.raises(ErrorRar):
        _completo(rar, base)
    [evento] = [c for c in registro.method_calls if c.args and c.args[0] == "lector_rar.segundo_intento"]
    assert evento.kwargs["resultado"] == MotivoRar.ILEGIBLE.value
