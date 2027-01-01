"""B6 — reescritura segura del CBZ (`utils/cbz.py`).

La serialización por fichero **no** vive aquí (un `flock` sobre el propio CBZ no
sobrevive al `os.replace`): se prueba en `test_b6_tagger_pg.py`, contra el
*advisory lock* de PostgreSQL y con tres ejecutores reales.

Lo que se comprueba aquí es lo que protege la colección: el original no se
sustituye hasta que el reemplazo está **verificado**, y cualquier fallo lo deja
intacto y sin temporales sueltos.
"""
from __future__ import annotations

import errno
import hashlib
import os
import stat
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest
from structlog.testing import capture_logs

from zascarr.core.comicinfo_write import MAX_COMICINFO_BYTES, ComicInfoInvalidoError
from zascarr.services.tagger import TaggerService, _Contexto
from zascarr.utils import cbz as zcbz
from zascarr.utils.cbz import (
    CbzInvalidoError,
    SinEspacioError,
    VerificacionError,
    leer_comicinfo,
    reescribir_con_xml,
)

PAGINAS = [f"p{i:03d}.jpg" for i in range(5)]


def _cbz(path: Path, *, xml: bytes | None = None, xml_nombre: str = "ComicInfo.xml",
         extras: dict[str, bytes] | None = None) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in PAGINAS:
            zf.writestr(p, f"contenido-{p}".encode())
        if xml is not None:
            zf.writestr(xml_nombre, xml)
        for nombre, datos in (extras or {}).items():
            zf.writestr(nombre, datos)
    return path


def _manifiesto(path: Path) -> dict[str, str]:
    with zipfile.ZipFile(path) as zf:
        return {i.filename: hashlib.sha256(zf.read(i)).hexdigest()
                for i in zf.infolist() if not i.is_dir()}


def _nombres(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        return [i.filename for i in zf.infolist() if not i.is_dir()]


def _sin_temporales(directorio: Path) -> bool:
    return not [p for p in directorio.iterdir() if p.name.endswith(".zascarr.tmp")]


class TestLectura:

    def test_lee_el_xml(self, tmp_path):
        xml = b"<ComicInfo><Series>Thorgal</Series></ComicInfo>"
        assert leer_comicinfo(_cbz(tmp_path / "a.cbz", xml=xml)) == xml

    def test_sin_comicinfo_devuelve_none(self, tmp_path):
        assert leer_comicinfo(_cbz(tmp_path / "a.cbz")) is None

    def test_un_comicinfo_bomba_no_se_carga_en_memoria(self, tmp_path):
        """Regresión (SecOps, hallazgo 1a): `leer_comicinfo` hacía `zf.read` sin tope. Un XML de
        más de 1 MiB que se comprime cientos de veces (la forma de una bomba de descompresión)
        se rechaza como inválido sin descomprimirlo entero, igual que en el importer."""
        relleno = b"<ComicInfo><Notes>" + b" " * (MAX_COMICINFO_BYTES + 1) + b"</Notes></ComicInfo>"
        ruta = _cbz(tmp_path / "bomba.cbz", xml=relleno)
        with zipfile.ZipFile(ruta) as zf:
            info = zf.getinfo("ComicInfo.xml")
            assert info.file_size > MAX_COMICINFO_BYTES
            assert info.file_size / info.compress_size > 100
        with pytest.raises(ComicInfoInvalidoError, match="ComicInfo.xml"):
            leer_comicinfo(ruta)

    def test_un_comicinfo_grande_pero_no_sospechoso_tambien_se_rechaza_por_tamano(
            self, tmp_path, monkeypatch):
        monkeypatch.setattr(zcbz, "MAX_COMICINFO_BYTES", 64)
        xml = b"<ComicInfo><Series>" + os.urandom(48).hex().encode() + b"</Series></ComicInfo>"
        with pytest.raises(ComicInfoInvalidoError, match="demasiado grande"):
            leer_comicinfo(_cbz(tmp_path / "a.cbz", xml=xml))

    @pytest.mark.asyncio
    async def test_el_tagger_no_toca_un_cbz_con_comicinfo_bomba(self, tmp_path):
        """El plan del tagger lanza `ComicInfoInvalidoError` (que sus llamadores convierten en
        INVALIDO) y el CBZ queda byte a byte como estaba."""
        relleno = b"<ComicInfo><Notes>" + b" " * (MAX_COMICINFO_BYTES + 1) + b"</Notes></ComicInfo>"
        ruta = _cbz(tmp_path / "bomba.cbz", xml=relleno)
        antes = hashlib.sha256(ruta.read_bytes()).hexdigest()
        archivo = SimpleNamespace(file_path=str(ruta), metadata_={})
        ctx = _Contexto(deseados={"Series": "Thorgal"}, bloqueados=set())
        with pytest.raises(ComicInfoInvalidoError):
            await TaggerService(db=None).planificar(archivo, ctx)
        assert hashlib.sha256(ruta.read_bytes()).hexdigest() == antes

    @pytest.mark.parametrize("nombre", ["ComicInfo.xml", "comicinfo.xml", "COMICINFO.XML"])
    def test_nombre_es_case_insensitive(self, tmp_path, nombre):
        xml = b"<ComicInfo><Series>X</Series></ComicInfo>"
        ruta = _cbz(tmp_path / "a.cbz", xml=xml, xml_nombre=nombre)
        assert leer_comicinfo(ruta) == xml


class TestReescritura:

    def test_conserva_todas_las_paginas_byte_a_byte(self, tmp_path):
        ruta = _cbz(tmp_path / "a.cbz", xml=b"<ComicInfo><Series>Viejo</Series></ComicInfo>",
                    extras={"carpeta/nota.txt": b"hola"})
        antes = _manifiesto(ruta)

        reescribir_con_xml(ruta, b"<ComicInfo><Series>Nuevo</Series></ComicInfo>")

        despues = _manifiesto(ruta)
        for nombre in PAGINAS + ["carpeta/nota.txt"]:
            assert despues[nombre] == antes[nombre]
        assert ElementTree.fromstring(leer_comicinfo(ruta)).findtext("Series") == "Nuevo"

    def test_dos_comicinfo_quedan_en_uno(self, tmp_path):
        ruta = _cbz(tmp_path / "a.cbz", xml=b"<ComicInfo><Series>Uno</Series></ComicInfo>")
        with zipfile.ZipFile(ruta, "a") as zf:  # segunda entrada, mismo nombre
            zf.writestr("ComicInfo.xml", b"<ComicInfo><Series>Dos</Series></ComicInfo>")
        assert _nombres(ruta).count("ComicInfo.xml") == 2

        reescribir_con_xml(ruta, b"<ComicInfo><Series>Tres</Series></ComicInfo>")

        assert _nombres(ruta).count("ComicInfo.xml") == 1
        assert ElementTree.fromstring(leer_comicinfo(ruta)).findtext("Series") == "Tres"

    def test_comicinfo_anidado_tambien_se_normaliza(self, tmp_path):
        ruta = _cbz(tmp_path / "a.cbz", xml=b"<ComicInfo><Series>Uno</Series></ComicInfo>",
                    xml_nombre="sub/ComicInfo.xml")
        reescribir_con_xml(ruta, b"<ComicInfo><Series>Dos</Series></ComicInfo>")
        nombres = _nombres(ruta)
        assert sum(1 for n in nombres if os.path.basename(n).lower() == "comicinfo.xml") == 1
        assert "ComicInfo.xml" in nombres

    def test_crea_el_xml_si_no_existia(self, tmp_path):
        ruta = _cbz(tmp_path / "a.cbz")
        reescribir_con_xml(ruta, b"<ComicInfo><Series>Nueva</Series></ComicInfo>")
        assert ElementTree.fromstring(leer_comicinfo(ruta)).findtext("Series") == "Nueva"

    def test_no_deja_temporales(self, tmp_path):
        ruta = _cbz(tmp_path / "a.cbz")
        reescribir_con_xml(ruta, b"<ComicInfo><Series>X</Series></ComicInfo>")
        assert _sin_temporales(tmp_path)


class TestTemporalYBloqueo:
    """El temporal no puede ser un nombre fijo: dos ejecuciones del mismo CBZ se
    pisarían, y `ZipFile(..., "w")` trunca lo que ya exista en esa ruta."""

    def test_cada_escritura_usa_un_temporal_distinto(self, tmp_path, monkeypatch):
        ruta = _cbz(tmp_path / "a.cbz")
        nombres: list[str] = []
        real = tempfile.mkstemp

        def _espia(*args, **kwargs):
            fd, nombre = real(*args, **kwargs)
            nombres.append(nombre)
            return fd, nombre

        monkeypatch.setattr(zcbz.tempfile, "mkstemp", _espia)
        reescribir_con_xml(ruta, b"<ComicInfo><Series>Uno</Series></ComicInfo>")
        reescribir_con_xml(ruta, b"<ComicInfo><Series>Dos</Series></ComicInfo>")

        assert len(nombres) == 2
        assert nombres[0] != nombres[1]
        assert all(Path(n).parent == tmp_path for n in nombres)  # mismo directorio

    def test_el_temporal_se_crea_de_forma_exclusiva(self, tmp_path, monkeypatch):
        """`mkstemp` (O_EXCL), nunca `ZipFile(..., "w")` sobre un nombre fijo."""
        ruta = _cbz(tmp_path / "a.cbz")
        modos: list[str] = []
        real = tempfile.mkstemp

        def _espia(*args, **kwargs):
            modos.append("mkstemp")
            return real(*args, **kwargs)

        monkeypatch.setattr(zcbz.tempfile, "mkstemp", _espia)
        reescribir_con_xml(ruta, b"<ComicInfo/>")
        assert modos == ["mkstemp"]

    def test_limpia_temporales_propios_de_una_ejecucion_muerta(self, tmp_path):
        ruta = _cbz(tmp_path / "a.cbz")
        basura = tmp_path / ".a.cbz.deadbeef.zascarr.tmp"
        basura.write_bytes(b"resto de un kill -9")
        ajeno = tmp_path / "no-tocar.tmp"
        ajeno.write_bytes(b"de otra cosa")

        reescribir_con_xml(ruta, b"<ComicInfo/>")

        assert not basura.exists()
        assert ajeno.read_bytes() == b"de otra cosa"


class TestFallos:

    def test_espacio_insuficiente_aborta_sin_tocar_el_original(self, tmp_path, monkeypatch):
        ruta = _cbz(tmp_path / "a.cbz", xml=b"<ComicInfo><Series>Uno</Series></ComicInfo>")
        original = ruta.read_bytes()
        monkeypatch.setattr(
            zcbz.shutil, "disk_usage",
            lambda _: type("U", (), {"free": 1024, "total": 10**9, "used": 0})(),
        )

        with pytest.raises(SinEspacioError):
            reescribir_con_xml(ruta, b"<ComicInfo><Series>Dos</Series></ComicInfo>")

        assert ruta.read_bytes() == original
        assert _sin_temporales(tmp_path)

    def test_verificacion_fallida_original_intacto(self, tmp_path, monkeypatch):
        """Fallo a mitad de la reconstrucción (p.ej. ZIP corrupto): no se pierde."""
        ruta = _cbz(tmp_path / "a.cbz", xml=b"<ComicInfo><Series>Uno</Series></ComicInfo>")
        original = ruta.read_bytes()
        monkeypatch.setattr(zcbz, "_verificar",
                            lambda *a, **k: (_ for _ in ()).throw(
                                VerificacionError("fallo inyectado")))

        with pytest.raises(VerificacionError):
            reescribir_con_xml(ruta, b"<ComicInfo><Series>Dos</Series></ComicInfo>")

        assert ruta.read_bytes() == original
        assert _sin_temporales(tmp_path)

    def test_entrada_corrupta_no_se_toca(self, tmp_path):
        ruta = tmp_path / "a.cbz"
        ruta.write_bytes(b"esto no es un zip")
        with pytest.raises(CbzInvalidoError):
            reescribir_con_xml(ruta, b"<ComicInfo/>")
        assert ruta.read_bytes() == b"esto no es un zip"
        assert _sin_temporales(tmp_path)

    def test_fichero_inexistente_es_invalido(self, tmp_path):
        with pytest.raises(CbzInvalidoError):
            reescribir_con_xml(tmp_path / "no-existe.cbz", b"<ComicInfo/>")

    def test_manifiesto_distinto_aborta(self, tmp_path, monkeypatch):
        """Si la reconstrucción alterase una página, se aborta (no se publica)."""
        ruta = _cbz(tmp_path / "a.cbz")
        original = ruta.read_bytes()
        real = zcbz._manifiesto
        llamadas = {"n": 0}

        def _manifiesto_tramposo(zf):
            llamadas["n"] += 1
            out = real(zf)
            if llamadas["n"] > 1:  # el del CBZ reconstruido
                out["p000.jpg"] = "0" * 64
            return out

        monkeypatch.setattr(zcbz, "_manifiesto", _manifiesto_tramposo)
        with pytest.raises(VerificacionError):
            reescribir_con_xml(ruta, b"<ComicInfo/>")
        assert ruta.read_bytes() == original


def _modo(ruta: Path) -> int:
    return stat.S_IMODE(ruta.stat().st_mode)


class TestPermisos:
    """BL-PERM1 (#1162): `mkstemp` crea el temporal con 0600 y `os.replace` lo dejaba así, de
    modo que guardar la ficha impedía a Kavita o a Samba abrir el tebeo."""

    XML = b"<ComicInfo><Series>Zorvak</Series></ComicInfo>"

    @pytest.mark.parametrize("modo", [0o664, 0o644, 0o640, 0o444, 0o600], ids=oct)
    def test_guardar_la_ficha_conserva_los_permisos(self, tmp_path, modo):
        ruta = _cbz(tmp_path / "a.cbz")
        ruta.chmod(modo)

        reescribir_con_xml(ruta, self.XML)

        assert leer_comicinfo(ruta) == self.XML
        assert oct(_modo(ruta)) == oct(modo)

    def test_guardar_la_ficha_conserva_el_grupo(self, tmp_path, monkeypatch):
        """Solo el grupo: cambiar el dueño exige ser root y la app no lo es."""
        ruta = _cbz(tmp_path / "a.cbz")
        grupo = ruta.stat().st_gid
        pedidos: list[tuple[int, int]] = []
        monkeypatch.setattr(os, "fchown", lambda fd, uid, gid: pedidos.append((uid, gid)))

        reescribir_con_xml(ruta, self.XML)

        assert pedidos == [(-1, grupo)]

    def test_el_temporal_sigue_cerrado_mientras_se_verifica(self, tmp_path, monkeypatch):
        ruta = _cbz(tmp_path / "a.cbz")
        ruta.chmod(0o664)
        real = zcbz._verificar
        vistos: list[int] = []

        def _espia(temporal, manifiesto):
            vistos.append(_modo(temporal))
            return real(temporal, manifiesto)

        monkeypatch.setattr(zcbz, "_verificar", _espia)
        reescribir_con_xml(ruta, self.XML)

        assert vistos == [0o600]

    def test_un_temporal_cambiado_por_un_enlace_no_se_publica(self, tmp_path, monkeypatch):
        """La carpeta es escribible por el grupo: otro proceso puede cambiar el temporal por un
        enlace. Ni se le dan permisos al archivo enlazado ni el enlace ocupa el sitio del tebeo."""
        ruta = _cbz(tmp_path / "a.cbz")
        ruta.chmod(0o664)
        original = ruta.read_bytes()
        ajeno = tmp_path / "ajeno.txt"
        ajeno.write_text("privado")
        ajeno.chmod(0o600)

        def _sustituye(temporal, _manifiesto):
            temporal.unlink()
            temporal.symlink_to(ajeno)

        monkeypatch.setattr(zcbz, "_verificar", _sustituye)
        with pytest.raises(zcbz.CbzError):
            reescribir_con_xml(ruta, self.XML)

        assert not ruta.is_symlink()
        assert ruta.read_bytes() == original
        assert _modo(ajeno) == 0o600
        assert ajeno.read_text() == "privado"
        assert _sin_temporales(tmp_path)

    def test_un_disco_sin_permisos_no_impide_guardar_la_ficha(self, tmp_path, monkeypatch):
        ruta = _cbz(tmp_path / "Zorvak 01.cbz")
        ruta.chmod(0o664)

        def _no_admite(*_a):
            raise PermissionError(errno.EPERM, "Operation not permitted")

        monkeypatch.setattr(os, "fchmod", _no_admite)
        monkeypatch.setattr(os, "fchown", _no_admite)
        with capture_logs() as registro:
            reescribir_con_xml(ruta, self.XML)

        assert leer_comicinfo(ruta) == self.XML
        avisos = [r for r in registro if r["event"] == "cbz.permisos_no_conservados"]
        assert len(avisos) == 1
        assert "Zorvak" not in repr(avisos), "el registro no lleva rutas ni nombres"
