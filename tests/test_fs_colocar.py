"""BL-REC1: preparar, colocar y borrar el original, por separado (`utils/fs.py`)."""
from __future__ import annotations

import errno
import hashlib
import os

import pytest

from zascarr.utils import fs

CONTENIDO = b"un tebeo inventado"
SHA = hashlib.sha256(CONTENIDO).hexdigest()


@pytest.fixture
def raiz(tmp_path):
    (tmp_path / "biblioteca").mkdir()
    return tmp_path / "biblioteca"


@pytest.fixture
def origen(tmp_path):
    ruta = tmp_path / "descargas" / "Zorvak 1.cbz"
    ruta.parent.mkdir()
    ruta.write_bytes(CONTENIDO)
    ruta.chmod(0o600)
    return ruta


@pytest.fixture(params=["enlace", "otro-usuario", "otro-montaje"])
def modo(request, monkeypatch):
    """Los tres casos: se enlaza, o hay que copiar porque es de otro o porque es otro montaje."""
    if request.param == "otro-usuario":
        monkeypatch.setattr(fs.os, "geteuid", lambda: os.getuid() + 1)
    elif request.param == "otro-montaje":       # Docker: dos carpetas del mismo disco
        enlazar = os.link

        def link(src, dst, **k):
            if str(dst).startswith(".zascarr-"):
                raise OSError(errno.EXDEV, "Invalid cross-device link")
            return enlazar(src, dst, **k)
        monkeypatch.setattr(fs.os, "link", link)
    return request.param


def en(raiz):
    return sorted(str(p.relative_to(raiz)) for p in raiz.rglob("*") if p.is_file())


def test_los_tres_pasos(raiz, origen, modo):
    destino = raiz / "Comics" / "Zorvak" / "Zorvak #001.cbz"
    p = fs.preparar_en_raiz(origen, destino, raiz, sha256=SHA)
    assert en(raiz) == [f"Comics/Zorvak/.zascarr-{SHA}.part"]
    assert (p.oculto.stat().st_ino == origen.stat().st_ino) is (modo == "enlace")

    fs.colocar_en_raiz(p, destino, raiz)
    assert en(raiz) == ["Comics/Zorvak/Zorvak #001.cbz"] and origen.exists()
    st = destino.stat()
    assert destino.read_bytes() == CONTENIDO and st.st_mode & 0o777 == fs.MODO_ARCHIVO
    assert (st.st_size, st.st_mtime_ns) == (p.st.st_size, p.st.st_mtime_ns)

    fs.borrar_original(p)
    fs.borrar_original(p)
    fs.descartar_preparado(p, raiz)
    assert not origen.exists() and en(raiz) == ["Comics/Zorvak/Zorvak #001.cbz"]


def test_no_pisa_y_se_puede_reintentar_con_otro_nombre(raiz, origen, modo):
    ocupado = raiz / "Zorvak.cbz"
    ocupado.write_bytes(b"de otra persona")
    p = fs.preparar_en_raiz(origen, ocupado, raiz, sha256=SHA)
    with pytest.raises(FileExistsError):
        fs.colocar_en_raiz(p, ocupado, raiz)
    fs.colocar_en_raiz(p, raiz / "Zorvak (1).cbz", raiz)
    assert ocupado.read_bytes() == b"de otra persona"
    assert en(raiz) == ["Zorvak (1).cbz", "Zorvak.cbz"]


def test_descartar_no_toca_el_original(raiz, origen, modo):
    p = fs.preparar_en_raiz(origen, raiz / "a.cbz", raiz, sha256=SHA)
    fs.descartar_preparado(p, raiz)
    fs.descartar_preparado(p, raiz)
    assert en(raiz) == [] and origen.read_bytes() == CONTENIDO


def test_sustituye_lo_que_dejara_un_intento_anterior(raiz, origen, modo):
    fs.ruta_oculta(raiz, SHA).write_bytes(b"a medias")
    p = fs.preparar_en_raiz(origen, raiz / "a.cbz", raiz, sha256=SHA)
    assert p.oculto.read_bytes() == CONTENIDO


def test_si_cambia_al_copiarlo_no_queda_nada(raiz, origen, monkeypatch):
    monkeypatch.setattr(fs.os, "geteuid", lambda: os.getuid() + 1)
    with pytest.raises(OSError, match="sha256"):
        fs.preparar_en_raiz(origen, raiz / "a.cbz", raiz, sha256="0" * 64)
    assert en(raiz) == [] and origen.exists()


def test_no_borra_un_original_que_ha_cambiado(raiz, origen, modo):
    p = fs.preparar_en_raiz(origen, raiz / "a.cbz", raiz, sha256=SHA)
    fs.colocar_en_raiz(p, raiz / "a.cbz", raiz)
    origen.unlink()
    origen.write_bytes(b"otra descarga con el mismo nombre")
    with pytest.raises(OSError, match="ha cambiado"):
        fs.borrar_original(p)
    assert origen.exists()


def test_un_disco_sin_fsync_de_carpetas_vale(raiz, origen, monkeypatch):
    p = fs.preparar_en_raiz(origen, raiz / "a.cbz", raiz, sha256=SHA)

    def fsync(_fd):
        raise OSError(errno.EINVAL, "Invalid argument")
    monkeypatch.setattr(fs.os, "fsync", fsync)
    fs.colocar_en_raiz(p, raiz / "a.cbz", raiz)
    assert en(raiz) == ["a.cbz"]


@pytest.mark.parametrize("destino", ["../fuera.cbz", "../biblioteca-2/a.cbz", "salida/a.cbz"])
def test_no_sale_de_la_raiz(raiz, origen, modo, destino, tmp_path):
    (tmp_path / "ajena").mkdir()
    (raiz / "salida").symlink_to(tmp_path / "ajena")
    with pytest.raises(fs.DestinoFueraDeRaizError):
        fs.preparar_en_raiz(origen, raiz / destino, raiz, sha256=SHA)
    p = fs.preparar_en_raiz(origen, raiz / "a.cbz", raiz, sha256=SHA)
    with pytest.raises(fs.DestinoFueraDeRaizError):
        fs.colocar_en_raiz(p, raiz / destino, raiz)
    assert en(tmp_path / "ajena") == [] and origen.exists()


def test_un_origen_que_es_un_enlace_simbolico_se_rechaza(raiz, origen):
    atajo = origen.with_name("atajo.cbz")
    atajo.symlink_to(origen)
    with pytest.raises(fs.DestinoFueraDeRaizError):
        fs.preparar_en_raiz(atajo, raiz / "a.cbz", raiz, sha256=SHA)
    assert en(raiz) == []
