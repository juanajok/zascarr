# ruff: noqa: E501
"""BL-EXT1: un tebeo con la extensión en mayúsculas también es un tebeo. Ficheros reales, datos inventados.

Especificación: `docs/design/especificacion-BL-EXT1.md`. La parte con Postgres, en
`tests/test_extension_en_mayusculas_pg.py`."""
from __future__ import annotations

import os
import re
import zipfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import test_library_adopter as adopcion
from zascarr.services.importer import COMIC_EXTS
from zascarr.services.library_adopter import EstadoAdopcion
from zascarr.services.library_audit import AuditReport, LibraryAudit
from zascarr.utils.fs import listar_comics, recorrer_comics

SRC = Path(__file__).resolve().parents[1] / "src" / "zascarr"
CAJAS = [caja(e) for e in sorted(COMIC_EXTS) for caja in (str.upper, str.title)]      # .CBR, .Cbr…


def _archivo(ruta: Path, contenido: bytes = b"x") -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    return ruta


def _cbz(ruta: Path, marca: bytes) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("001.jpg", marca)
    return ruta


def _nombres(archivos) -> list[str]:
    return sorted(p.name for p in archivos)


@pytest.fixture
def duplicados(monkeypatch, tmp_path):
    """La revisión del disco de Duplicados, sin base de datos."""
    monkeypatch.setattr("zascarr.services.library_audit.get_settings",
                        lambda: SimpleNamespace(library_path=tmp_path))

    def revisar() -> AuditReport:
        informe = AuditReport(started_at=None)
        LibraryAudit(db=None)._analizar(informe)
        return informe
    return revisar


# ── R1: qué es un tebeo ─────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("ext", CAJAS)
def test_listar_comics_no_distingue_mayusculas(tmp_path, ext):
    _archivo(tmp_path / "sub" / f"Zorvak 01{ext}")
    assert _nombres(listar_comics([tmp_path], COMIC_EXTS)) == [f"Zorvak 01{ext}"]


@pytest.mark.parametrize("ext", CAJAS)
def test_recorrer_comics_no_distingue_mayusculas(tmp_path, ext):
    _archivo(tmp_path / "sub" / f"Zorvak 01{ext}")
    visto = recorrer_comics([tmp_path], COMIC_EXTS)
    assert _nombres(visto.archivos) == [f"Zorvak 01{ext}"] and visto.completo


def test_lo_que_no_es_tebeo_sigue_fuera(tmp_path):
    for nombre in ("notas.TXT", "Zorvak 01.CBR.part", "Zorvak 02.cbr.zip", "Zorvak 03 cbr", "portada.JPG", "suelto.RAR"):
        _archivo(tmp_path / nombre)
    assert listar_comics([tmp_path], COMIC_EXTS) == []
    assert recorrer_comics([tmp_path], COMIC_EXTS).archivos == []


@pytest.mark.asyncio
async def test_biblioteca_solo_con_mayusculas_ofrece_registrar(monkeypatch, tmp_path):
    _archivo(tmp_path / "Zorvak" / "Zorvak 01.CBR")
    estado = await adopcion.TestEstado._estado(monkeypatch, tmp_path, marcador=False, series=0)
    assert estado is EstadoAdopcion.PENDIENTE


def test_duplicados_ve_la_extension_en_mayusculas(duplicados, tmp_path):
    _cbz(tmp_path / "a" / "Zorvak 01.cbz", b"identico")
    _cbz(tmp_path / "b" / "Zorvak 01.CBZ", b"identico")
    informe = duplicados()
    assert informe.files_scanned == 2
    (grupo,) = informe.mismo_contenido
    assert [Path(r).name for r in grupo.rutas] == ["Zorvak 01.cbz", "Zorvak 01.CBZ"]


def test_carpeta_solo_con_mayusculas_no_esta_vacia(duplicados, tmp_path):
    _cbz(tmp_path / "Quimera" / "Quimera 01.Cbz", b"x")
    (tmp_path / "De verdad vacía").mkdir()
    assert [Path(v.ruta).name for v in duplicados().carpetas_vacias] == ["De verdad vacía"]


# ── R3: los avisos de Duplicados ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(("nombre", "formato"), [("suelto.RAR", ".rar"), ("suelto.7Z", ".7z"), ("suelto.Cbt", "CBT")])
def test_contenedor_en_mayusculas_sale_como_no_reconocido(duplicados, tmp_path, nombre, formato):
    _archivo(tmp_path / nombre)
    (aviso,) = duplicados().no_reconocidos
    assert Path(aviso.ruta).name == nombre and formato in aviso.motivo


# ── R4: solo archivos, y con extensión ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre", ["Zorvak 01.cbr", "Zorvak 01.CBR", "Zorvak 01.rar"])
def test_ni_carpetas_ni_nombres_sin_extension(duplicados, tmp_path, nombre):
    (tmp_path / nombre).mkdir()
    _archivo(tmp_path / "otros" / ".cbr")
    assert listar_comics([tmp_path], COMIC_EXTS) == []
    assert recorrer_comics([tmp_path], COMIC_EXTS).archivos == []
    informe = duplicados()
    assert informe.files_scanned == 0 and informe.no_reconocidos == []
    assert {Path(v.ruta).name for v in informe.carpetas_vacias} == {nombre, "otros"}


# ── R2 y R7: un solo criterio y una sola pasada ─────────────────────────────────────────────────

# `rglob(f"*{ext}")` o `rglob("*.cbr")`: compara el final del nombre tal cual.
_TAL_CUAL = re.compile(r"glob\(\s*(?:f[\"'][^\"']*\{|[rf]?[\"'][^\"']*\.(?:cb[zr7t]|pdf|epub|rar|7z))")


def test_nadie_busca_la_extension_tal_cual():
    assert _TAL_CUAL.search('raiz.rglob(f"*{ext}")') and _TAL_CUAL.search("raiz.glob('*.cbr')")     # la regla muerde
    assert not _TAL_CUAL.search('raiz.rglob("*")')
    culpables = [f"{f.relative_to(SRC)}:{n}" for f in sorted(SRC.rglob("*.py"))
                 for n, linea in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if _TAL_CUAL.search(linea)]
    assert culpables == []


def test_cada_busqueda_recorre_una_vez_cada_carpeta(duplicados, monkeypatch, tmp_path):
    for i in range(3):
        _archivo(tmp_path / "a" / f"n{i}" / f"Zorvak 0{i}.cbz")
    real, vistas = os.scandir, Counter()

    def contar(ruta="."):
        vistas[os.fspath(ruta)] += 1
        return real(ruta)

    auditoria = LibraryAudit(db=None)
    for buscar in (lambda: listar_comics([tmp_path], COMIC_EXTS), auditoria._listar_comics,
                   lambda: recorrer_comics([tmp_path], COMIC_EXTS).archivos):
        vistas.clear()
        with monkeypatch.context() as m:
            m.setattr(os, "scandir", contar)
            assert len(buscar()) == 3
        assert len(vistas) == 5 and set(vistas.values()) == {1}, vistas
