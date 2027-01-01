"""B20: planificación pura de la exportación a Kavita."""
from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import stat
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import structlog

from zascarr.core.exportacion_kavita import (
    ArchivoFuente,
    nombre_de_archivo,
    plan_export,
)
from zascarr.services import exportacion_kavita as svc


def fuente(**cambios):
    base = dict(file_id="f1", issue_id="i1", series_id="s1", series_title="Flash",
                numero="1", issue_title="El origen", source_path="/lib/Flash 1.cbz",
                size_bytes=100, sha256="a" * 64)
    base.update(cambios)
    return ArchivoFuente(**base)


def test_nombre_numerado_y_sin_numero():
    assert nombre_de_archivo("Flash", "1", "El origen", "/x.cbz") == "Flash 001 - El origen.cbz"
    assert nombre_de_archivo("Flash", None, "Especial", "/x.CBR") == "Flash - Especial.cbr"
    assert nombre_de_archivo("Flash", "1.5", "Especial", "/x.cbz") == "Flash 1.5 - Especial.cbz"


def test_plan_una_fila_por_issue_y_omite_desaparecidos():
    plan = plan_export([
        fuente(file_id="f1", issue_id="i1"),
        fuente(file_id="f2", issue_id="i2", numero="2", source_path="/lib/Flash 2.cbz"),
        fuente(file_id="f3", issue_id="i3", is_missing=True),
    ], Path("/export"), folder="Grapas")
    assert plan.folder == "Grapas"
    assert [Path(a.destino_relativo).name for a in plan.archivos] == [
        "Flash 001 - El origen.cbz", "Flash 002 - El origen.cbz"]
    assert plan.omitidos == ["i3"]


def test_plan_detecta_colision_sin_pisar():
    plan = plan_export([
        fuente(file_id="f1", issue_id="i1", numero="1"),
        fuente(file_id="f2", issue_id="i2", numero="01"),
    ], Path("/export"), folder="Grapas")
    assert len(plan.archivos) == 1
    assert plan.colisiones and "Flash 001 - El origen.cbz" in plan.colisiones[0]


def test_plan_no_permite_escapar_de_la_raiz():
    plan = plan_export([fuente(series_title="../../fuera")], Path("/export"), folder="Grapas")
    assert plan.archivos[0].destino_relativo.startswith("Grapas/")
    assert ".." not in plan.archivos[0].destino_relativo.split("/")


def test_raiz_no_puede_estar_dentro_de_biblioteca_ni_ser_symlink(tmp_path):
    import pytest

    from zascarr.services.exportacion_kavita import ExportacionError, _resolver_raiz

    ajustes = lambda root: __import__("types").SimpleNamespace(  # noqa: E731
        export_path=root, library_path=tmp_path / "lib", downloads_path=tmp_path / "dl",
        amule_incoming_dir=tmp_path / "in", carpetas_compartidas=[])
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "export").mkdir()
    with pytest.raises(ExportacionError):
        _resolver_raiz(ajustes(tmp_path / "lib" / "export"))
    enlace = tmp_path / "enlace"
    enlace.symlink_to(tmp_path / "destino", target_is_directory=True)
    with pytest.raises(ExportacionError):
        _resolver_raiz(ajustes(enlace))
    with pytest.raises(ExportacionError):
        _resolver_raiz(ajustes(tmp_path / ".." / "export"))
    with pytest.raises(ExportacionError):
        _resolver_raiz(ajustes(tmp_path))       # padre de la biblioteca


def test_carpetas_de_serie_colisionadas_se_desambiguan():
    plan = plan_export([
        fuente(file_id="f1", issue_id="i1", series_id="s1", series_title="Flash"),
        fuente(file_id="f2", issue_id="i2", series_id="s2", series_title="Flash",
                numero="2", source_path="/lib/2.cbz"),
    ], Path("/export"), folder="Grapas")
    carpetas = {Path(a.destino_relativo).parts[1] for a in plan.archivos}
    assert len(carpetas) == 2
    assert plan.carpetas_colision


def test_extension_no_admitida_se_omite_y_no_se_inventa():
    plan = plan_export([
        fuente(source_path="/lib/Flash 1.txt"),
        fuente(file_id="f2", issue_id="i2", numero="2", source_path="/lib/Flash 2.cbz"),
    ], Path("/export"), folder="Grapas")
    assert [Path(a.destino_relativo).suffix for a in plan.archivos] == [".cbz"]
    assert any("extensión no admitida" in x for x in plan.omitidos)


def test_copiar_deshace_un_hardlink_previo(tmp_path):
    """Regresión QA: «Copiar» debe aislar aunque el destino ya sea un hardlink."""
    from zascarr.services.exportacion_kavita import _materializar

    source = tmp_path / "biblioteca" / "Flash 001.cbz"
    source.parent.mkdir()
    source.write_bytes(b"contenido")
    root = tmp_path / "export"
    root.mkdir()
    plan = plan_export([fuente(source_path=str(source), size_bytes=source.stat().st_size)],
                       root, folder="Grapas")
    _materializar(plan, root)
    destino = root / plan.archivos[0].destino_relativo
    assert destino.stat().st_ino == source.stat().st_ino
    relativo = plan.archivos[0].destino_relativo
    _materializar(
        plan, root, copiar=True,
        previos={relativo: {"sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                                    "mode": "hardlink"}})
    assert destino.stat().st_ino != source.stat().st_ino
    assert destino.read_bytes() == source.read_bytes()


def test_exportacion_no_solapa_ninguna_raiz_de_biblioteca(tmp_path):
    """Corte C: con N raíces, el destino tampoco puede caer dentro de otra."""
    import pytest

    from zascarr.services.exportacion_kavita import ExportacionError, _resolver_raiz

    lib2 = tmp_path / "lib2"
    lib2.mkdir()
    ajustes = __import__("types").SimpleNamespace(
        export_path=lib2 / "export", library_path=tmp_path / "lib",
        downloads_path=tmp_path / "dl", amule_incoming_dir=tmp_path / "in",
        carpetas_compartidas=[])
    with pytest.raises(ExportacionError):
        _resolver_raiz(ajustes, (str(lib2),))


# ── BL-PERM1 (#1162): lo exportado lo tiene que poder abrir Kavita ──────────────────────────────

def _modo(ruta: Path) -> int:
    return stat.S_IMODE(ruta.stat().st_mode)


@pytest.mark.parametrize("sobre_un_enlace", [False, True], ids=["copia_nueva", "sustituye_enlace"])
def test_la_copia_exportada_con_ficha_conserva_los_permisos(tmp_path, sobre_un_enlace):
    from zascarr.services.exportacion_kavita import _materializar

    origen = tmp_path / "biblioteca" / "Zorvak 001.cbz"
    origen.parent.mkdir()
    with zipfile.ZipFile(origen, "w") as zf:
        zf.writestr("p001.jpg", b"pagina")
    origen.chmod(0o664)
    root = tmp_path / "export"
    root.mkdir()
    plan = plan_export([fuente(source_path=str(origen), size_bytes=origen.stat().st_size)],
                       root, folder="Grapas")
    relativo = plan.archivos[0].destino_relativo
    previos = None
    if sobre_un_enlace:
        _materializar(plan, root)
        previos = {relativo: {"sha256": hashlib.sha256(origen.read_bytes()).hexdigest(),
                              "mode": "hardlink"}}

    entradas, *_ = _materializar(
        plan, root, previos=previos, patch_comicinfo=True,
        datos_parche={"f1": ({"Series": "Zorvak"}, set(), {})})

    destino = root / relativo
    assert entradas[0]["patched"] is True
    assert destino.stat().st_ino != origen.stat().st_ino
    assert oct(_modo(destino)) == oct(0o664)
    assert oct(_modo(origen)) == oct(0o664)


def _manifiesto_de_prueba(root: Path) -> Path:
    from zascarr.services.exportacion_kavita import _escribir_manifiesto

    return _escribir_manifiesto(plan_export([], root, folder="Grapas"), root,
                                SimpleNamespace(id="c1", name="Grapas"), [], "copy")


def test_el_manifiesto_exportado_lo_puede_leer_el_grupo(tmp_path):
    """Con cualquier umask: `mkstemp` fija 0600 y la umask no lo cambia."""
    assert oct(_modo(_manifiesto_de_prueba(tmp_path))) == oct(0o664)


def test_el_manifiesto_se_escribe_aunque_el_disco_no_admita_permisos(tmp_path, monkeypatch):
    def _no_admite(*_a):
        raise PermissionError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(os, "fchmod", _no_admite)
    assert json.loads(_manifiesto_de_prueba(tmp_path).read_text())["collection_id"] == "c1"


@pytest.fixture
def _exportacion_en(monkeypatch):
    """Fija la carpeta de exportación (contenedor y disco) sin tocar el resto de los ajustes."""
    def fijar(raiz: Path, host: str = "/media/disco/Exportación"):
        monkeypatch.setattr(svc, "get_settings", lambda: SimpleNamespace(
            export_path=raiz, host_export_dir=host))
    return fijar


@pytest.mark.parametrize("caso", ["raíz cerrada", "carpeta cerrada", "raíz que no es carpeta"])
def test_preparar_destino_avisa_si_no_admite_archivos(tmp_path, _exportacion_en, caso):
    """Regresión (BL-EXP1): salía un `PermissionError` y la persona veía el error general."""
    if os.geteuid() == 0 and "cerrada" in caso:
        pytest.skip("root escribe en cualquier carpeta")
    root = tmp_path / "export"
    carpeta = root / "Grapas"
    if caso == "raíz que no es carpeta":
        root.write_text("no soy una carpeta", encoding="utf-8")
    elif caso == "raíz cerrada":
        root.mkdir()
        root.chmod(0o555)
    else:
        carpeta.mkdir(parents=True)
        carpeta.chmod(0o555)
    _exportacion_en(root)
    try:
        with pytest.raises(svc.ExportacionError) as e:
            svc._preparar_destino(root, carpeta)
    finally:
        for ruta in (root, carpeta):
            if ruta.is_dir():
                ruta.chmod(0o755)
    assert str(e.value) == (
        "ZascArr no puede escribir en la carpeta de exportación (/media/disco/Exportación), "
        "así que no se ha exportado nada. Tu biblioteca no ha cambiado. Comprueba que el disco "
        "está conectado y que ZascArr tiene permiso para escribir en esa carpeta. Después, "
        "vuelve a intentarlo.")


def test_preparar_destino_no_deja_rastro(tmp_path, _exportacion_en):
    root = tmp_path / "export"
    _exportacion_en(root)
    svc._preparar_destino(root, root / "Grapas")
    svc._preparar_destino(root, root / "Grapas")            # volver a exportar: ya existe
    assert [p.name for p in root.iterdir()] == ["Grapas"]
    assert list((root / "Grapas").iterdir()) == []


def test_el_registro_no_lleva_la_ruta_de_exportacion(tmp_path, _exportacion_en):
    root = tmp_path / "export"
    root.write_text("no soy una carpeta", encoding="utf-8")
    _exportacion_en(root)
    with structlog.testing.capture_logs() as registro, pytest.raises(svc.ExportacionError):
        svc._preparar_destino(root, root / "Grapas")
    assert [r["event"] for r in registro] == ["exportacion_kavita.destino_no_escribible"]
    assert "Grapas" not in str(registro) and str(tmp_path) not in str(registro)
    assert "/media/disco" not in str(registro)


def test_no_se_prueba_a_escribir_a_traves_de_un_enlace(tmp_path, _exportacion_en, monkeypatch):
    root = tmp_path / "export"
    root.mkdir()
    ajena = tmp_path / "ajena"
    ajena.mkdir()
    (root / "Grapas").symlink_to(ajena)
    _exportacion_en(root)
    monkeypatch.setattr(svc, "comprobar_escritura",
                        lambda _ruta: pytest.fail("se probó a escribir a través del enlace"))
    with pytest.raises(svc.ExportacionError, match="symlink"):
        svc._preparar_destino(root, root / "Grapas")


def test_la_app_recibe_la_misma_carpeta_de_exportacion_que_se_monta():
    """Con `HOST_EXPORT_DIR` sin fijar, el aviso enseñaría la ruta de dentro del contenedor."""
    raiz = Path(__file__).resolve().parent.parent
    compose = (raiz / "docker-compose.yml").read_text(encoding="utf-8")
    recibida = re.search(r"- HOST_EXPORT_DIR=(\S+)", compose)
    montada = re.search(r"- (\S+):/media/export\b", compose)
    assert recibida and montada and recibida[1] == montada[1]
