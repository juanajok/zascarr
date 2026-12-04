"""Refresco de OPS4 desde update.sh (ADR 0030, #443).

Especificación: docs/design/especificacion-ops4-refresco.md. Destinos temporales
(`ZASCARR_PRUEBAS=1`) y un `systemctl` falso que registra las llamadas.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "scripts" / "instalar_actualizacion_ops4.sh"


def _systemctl(tmp_path: Path, *, unidad_viva: bool = False) -> tuple[Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    registro = tmp_path / "systemctl.log"
    viva = 'echo "zascarr-actualizar-trabajo@abc.service loaded active running"' \
        if unidad_viva else "true"
    script = bin_dir / "systemctl"
    script.write_text(
        "#!/bin/bash\n"
        f'echo "$*" >> "{registro}"\n'
        "case \"$1\" in\n"
        f"  list-units) {viva} ;;\n"
        "  *) exit 0 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    tmpfiles = bin_dir / "systemd-tmpfiles"
    tmpfiles.write_text(f'#!/bin/bash\necho "tmpfiles $*" >> "{registro}"\n', encoding="utf-8")
    tmpfiles.chmod(0o755)
    return bin_dir, registro


def _ejecutar(tmp_path: Path, *args: str, bin_dir: Path, script: Path = SCRIPT):
    entorno = os.environ.copy()
    entorno.update({
        "ZASCARR_PRUEBAS": "1",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "OPS4_DATA_DIR": str(tmp_path / "data"),
        "OPS4_DEST_AUX": str(tmp_path / "lib" / "zascarr-actualizar-aux"),
        "OPS4_DEST_LIB": str(tmp_path / "lib"),
        "OPS4_DEST_SBIN": str(tmp_path / "sbin"),
        "OPS4_DEST_UNIDADES": str(tmp_path / "units"),
        "OPS4_DEST_TMPFILES": str(tmp_path / "tmpfiles"),
        "ZASCARR_BACKUP_DIR": str(tmp_path / "backups"),
        "OPS4_GROUP": subprocess.check_output(["id", "-gn"], text=True).strip(),
    })
    return subprocess.run(
        ["bash", str(script), *args], env=entorno, capture_output=True, text=True, timeout=60,
    )


def _llamadas(registro: Path) -> list[str]:
    return registro.read_text(encoding="utf-8").splitlines() if registro.exists() else []


def _instalar(tmp_path: Path, bin_dir: Path, registro: Path) -> None:
    r = _ejecutar(tmp_path, "--yes", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    registro.unlink(missing_ok=True)


def _inodos(tmp_path: Path) -> dict[str, int]:
    return {
        str(p.relative_to(tmp_path)): p.stat().st_ino
        for raiz in ("lib", "units", "tmpfiles") for p in (tmp_path / raiz).rglob("*")
        if p.is_file() and not p.is_symlink()
    }


def test_refrescar_sin_instalar_solo_informa(tmp_path) -> None:  # RF-1
    bin_dir, registro = _systemctl(tmp_path)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    assert "sudo bash scripts/instalar_actualizacion_ops4.sh" in r.stdout
    for nombre in ("data", "lib", "units", "tmpfiles", "sbin"):
        assert not (tmp_path / nombre).exists(), nombre
    assert _llamadas(registro) == []


def test_refrescar_copia_solo_lo_que_cambia(tmp_path) -> None:  # RF-2
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    antes = _inodos(tmp_path)
    modulo = tmp_path / "lib" / "admision_ops4.py"
    modulo.write_text("viejo\n", encoding="utf-8")
    tocado = str(modulo.relative_to(tmp_path))
    antes[tocado] = modulo.stat().st_ino
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    despues = _inodos(tmp_path)
    assert modulo.read_bytes() == (RAIZ / "deploy/ops/admision_ops4.py").read_bytes()
    cambiados = {k for k in antes if antes[k] != despues.get(k)}
    assert cambiados == {tocado}


def test_refrescar_no_se_detiene_con_unidad_viva(tmp_path) -> None:  # RF-3
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    (tmp_path / "lib" / "zascarr-actualizar-entrada").write_text("viejo\n", encoding="utf-8")
    bin_vivo, _ = _systemctl(tmp_path, unidad_viva=True)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_vivo)
    assert r.returncode == 0, r.stderr
    assert "viva" not in r.stderr
    assert (tmp_path / "lib" / "zascarr-actualizar-entrada").read_bytes() == \
        (RAIZ / "deploy/ops/zascarr_actualizar_entrada.py").read_bytes()


def test_refrescar_no_toca_clave_ni_activa(tmp_path) -> None:  # RF-4
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    clave = tmp_path / "data" / "ops" / "actualizar.key"
    contenido, inodo = clave.read_bytes(), clave.stat().st_ino
    (tmp_path / "units" / "zascarr-actualizar.socket").write_text("viejo\n", encoding="utf-8")
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    assert clave.read_bytes() == contenido and clave.stat().st_ino == inodo
    verbos = [linea.split()[0] for linea in _llamadas(registro) if linea.strip()]
    assert not {"enable", "start", "restart"} & set(verbos), verbos


MARCA = "ops4-sincronizacion-pendiente"


def test_refrescar_sincroniza_solo_si_cambia_o_queda_pendiente(tmp_path) -> None:  # RF-5
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0 and "Sin cambios" in r.stdout
    assert _llamadas(registro) == [], "un update.sh normal no reinicia el socket"
    (tmp_path / "lib" / "zascarr-actualizar-aux").write_text("viejo\n", encoding="utf-8")
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0 and "OPS4 actualizado" in r.stdout
    assert _llamadas(registro) == ["daemon-reload", "try-restart zascarr-actualizar.socket"]
    assert not (tmp_path / "lib" / MARCA).exists()


@pytest.mark.parametrize("fallo", ["daemon-reload", "try-restart"])
def test_refrescar_reintenta_sincronizacion_systemd(tmp_path, fallo) -> None:  # RF-5
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    (tmp_path / "lib" / "zascarr-actualizar-aux").write_text("viejo\n", encoding="utf-8")
    comando = bin_dir / "systemctl"
    original = comando.read_text(encoding="utf-8")
    comando.write_text(
        original.replace('case "$1" in', f'[[ "$1" == "{fallo}" ]] && exit 1\ncase "$1" in'),
        encoding="utf-8",
    )
    assert _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir).returncode == 1
    assert (tmp_path / "lib" / MARCA).is_file()
    comando.write_text(original, encoding="utf-8")
    registro.unlink(missing_ok=True)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    assert "recarga de systemd pendiente" in r.stdout
    assert _llamadas(registro) == ["daemon-reload", "try-restart zascarr-actualizar.socket"]
    assert not (tmp_path / "lib" / MARCA).exists()
    registro.unlink(missing_ok=True)
    assert _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir).returncode == 0
    assert _llamadas(registro) == []


def test_refrescar_marca_no_creable_no_instala_nada(tmp_path) -> None:  # RF-5
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    aux = tmp_path / "lib" / "zascarr-actualizar-aux"
    aux.write_text("viejo\n", encoding="utf-8")
    estorbo = tmp_path / "lib" / MARCA
    estorbo.mkdir()
    (estorbo / "x").write_text("", encoding="utf-8")
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert "No se refresca nada" in r.stderr
    assert aux.read_text(encoding="utf-8") == "viejo\n"
    assert _llamadas(registro) == []


def test_refrescar_marca_enlace_no_instala_nada(tmp_path) -> None:  # RF-5, N1
    """Una marca que es un enlace no se sigue: no se crea nada en su destino."""
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    aux = tmp_path / "lib" / "zascarr-actualizar-aux"
    aux.write_text("viejo\n", encoding="utf-8")
    objetivo = tmp_path / "fuera" / "plantado"
    objetivo.parent.mkdir()
    (tmp_path / "lib" / MARCA).symlink_to(objetivo)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert "No se refresca nada" in r.stderr
    assert not objetivo.exists()
    assert aux.read_text(encoding="utf-8") == "viejo\n"
    assert _llamadas(registro) == []


@pytest.mark.parametrize("otra", ["--quitar", "--activar", "--borrar-clave", "--dry-run"])
def test_refrescar_no_se_combina(tmp_path, otra) -> None:  # RF-6
    bin_dir, registro = _systemctl(tmp_path)
    r = _ejecutar(tmp_path, "--refrescar", otra, bin_dir=bin_dir)
    assert r.returncode == 2
    assert not (tmp_path / "data").exists() and _llamadas(registro) == []


def test_update_refresca_ops4_sin_tumbar_la_actualizacion() -> None:  # UP-1
    texto = (RAIZ / "scripts" / "update.sh").read_text(encoding="utf-8")
    ops1 = texto.index('instalar_ops.sh" --refrescar')
    linea = next(
        fila for fila in texto.splitlines() if 'instalar_actualizacion_ops4.sh" --refrescar' in fila
    )
    assert texto.index(linea) > ops1
    assert "|| warn" in linea and "la actualización sigue válida" in linea


def _copia_repo(tmp_path: Path) -> Path:
    """Copia scripts/ y deploy/ para poder estropear un origen sin tocar el repo."""
    repo = tmp_path / "repo"
    for parte in ("scripts", "deploy"):
        shutil.copytree(RAIZ / parte, repo / parte)
    return repo / "scripts" / "instalar_actualizacion_ops4.sh"


def _huella(tmp_path: Path) -> dict[str, tuple[int, bytes]]:
    return {
        str(p.relative_to(tmp_path)): (p.stat().st_ino, p.read_bytes())
        for raiz in ("lib", "units", "tmpfiles") for p in (tmp_path / raiz).rglob("*")
        if p.is_file() and not p.is_symlink()
    }


def _preparar_estropeado(tmp_path: Path):
    bin_dir, registro = _systemctl(tmp_path)
    script = _copia_repo(tmp_path)
    r = _ejecutar(tmp_path, "--yes", bin_dir=bin_dir, script=script)
    assert r.returncode == 0, r.stderr
    registro.unlink(missing_ok=True)
    # Que haya algo que refrescar: si no, el fallo no se vería.
    (tmp_path / "lib" / "zascarr-actualizar-aux").write_text("viejo\n", encoding="utf-8")
    return bin_dir, registro, script


def test_refrescar_origen_ausente_no_instala_nada(tmp_path) -> None:  # RF-7
    bin_dir, registro, script = _preparar_estropeado(tmp_path)
    (script.parents[1] / "deploy" / "ops" / "admision_ops4.py").unlink()
    antes = _huella(tmp_path)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir, script=script)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert "No se refresca nada" in r.stderr
    assert "OPS4 actualizado" not in r.stdout
    assert _huella(tmp_path) == antes
    assert _llamadas(registro) == []


def test_refrescar_marcador_sin_sustituir_no_instala_nada(tmp_path) -> None:  # RF-7
    bin_dir, registro, script = _preparar_estropeado(tmp_path)
    unidad = script.parents[1] / "deploy" / "systemd" / "zascarr-actualizar-trabajo@.service"
    texto = unidad.read_text(encoding="utf-8")
    unidad.write_text(texto + "Environment=X=@NUEVO@\n", encoding="utf-8")
    antes = _huella(tmp_path)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir, script=script)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert "No se refresca nada" in r.stderr
    assert _huella(tmp_path) == antes
    assert _llamadas(registro) == []


def _bloque_refrescar() -> str:
    texto = SCRIPT.read_text(encoding="utf-8")
    inicio = texto.index("if (( REFRESCAR )); then\n    if [[ ! -e")
    return texto[texto.index("copiar_si_cambia()"):inicio + texto[inicio:].index("\nfi\n")]


def test_refrescar_sustituye_con_rename_sin_install() -> None:  # RF-8
    bloque = _bloque_refrescar()
    assert "mv -f" in bloque
    assert re.search(r"^\s*install\b", bloque, re.M) is None, "install borra y recrea el destino"


def test_refrescar_no_deja_temporales(tmp_path) -> None:  # RF-8
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    for destino in ("lib/zascarr-actualizar-aux", "lib/admision_ops4.py",
                    "units/zascarr-actualizar.socket", "tmpfiles/zascarr-ops.conf"):
        (tmp_path / destino).write_text("viejo\n", encoding="utf-8")
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    restos = [p.name for raiz in ("lib", "units", "tmpfiles")
              for p in (tmp_path / raiz).iterdir() if p.name.startswith(".")]
    assert restos == []
    assert os.stat(tmp_path / "lib" / "zascarr-actualizar-aux").st_mode & 0o777 == 0o755
    assert os.stat(tmp_path / "units" / "zascarr-actualizar.socket").st_mode & 0o777 == 0o644


def test_ayuda_avisa_del_cerrojo(tmp_path) -> None:  # RF-9
    bin_dir, _ = _systemctl(tmp_path)
    r = _ejecutar(tmp_path, "--help", bin_dir=bin_dir)
    assert r.returncode == 0
    assert "cerrojo" in r.stdout and "update.sh" in r.stdout


_ADR_REPETIDOS_PREVIOS = frozenset({"0020", "0021"})


def test_numeros_de_adr_unicos() -> None:  # C2
    numeros: dict[str, list[str]] = {}
    for adr in (RAIZ / "docs" / "adr").glob("[0-9][0-9][0-9][0-9]-*.md"):
        numeros.setdefault(adr.name[:4], []).append(adr.name)
    repetidos = {n for n, f in numeros.items() if len(f) > 1}
    # Deuda previa en main (dos 0020 y dos 0021): no se renumeran aquí. Cualquier
    # repetición nueva falla, como el 0029 duplicado del dictamen d31a4c39.
    assert repetidos <= _ADR_REPETIDOS_PREVIOS, repetidos - _ADR_REPETIDOS_PREVIOS
    assert (RAIZ / "docs" / "adr" / "0030-ops4-se-refresca-con-update.md").is_file()


def test_refrescar_fallo_de_escritura_no_instala_vacio(tmp_path) -> None:  # RF-10
    """Disco lleno a mitad de copia: no se instala un fichero vacío ni se recarga."""
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    modulo = tmp_path / "lib" / "admision_ops4.py"
    otro = tmp_path / "lib" / "escritor_estado_actualizar_ops4.py"
    for destino in (modulo, otro, tmp_path / "lib" / "zascarr-actualizar-aux"):
        destino.write_text("viejo\n", encoding="utf-8")
    real = shutil.which("cat")
    falso = bin_dir / "cat"
    falso.write_text(
        "#!/bin/bash\n"
        'destino="$(readlink /proc/$$/fd/1)"\n'
        'if [[ "${destino}" == */lib/.admision_ops4.py.* ]]; then\n'
        f'  "{real}" "$@" | head -c 10; exit 1\n'
        "fi\n"
        f'exec "{real}" "$@"\n',
        encoding="utf-8",
    )
    falso.chmod(0o755)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert "El refresco se detuvo" in r.stderr
    assert "OPS4 actualizado" not in r.stdout
    assert modulo.read_text(encoding="utf-8") == "viejo\n"
    # Lo que va después del fallo no se toca; lo de antes ya quedó sustituido.
    assert otro.read_text(encoding="utf-8") == "viejo\n"
    assert (tmp_path / "lib" / "zascarr-actualizar-aux").read_bytes() == \
        (RAIZ / "deploy/ops/zascarr_actualizar_aux.py").read_bytes()
    assert [p.name for p in (tmp_path / "lib").iterdir() if p.name.startswith(".")] == []
    assert _llamadas(registro) == []
