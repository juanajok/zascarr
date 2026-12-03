"""Instalador OPS4 en directorios temporales; no toca systemd ni la Pi."""
from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "scripts" / "instalar_actualizacion_ops4.sh"


def ejecutar(tmp_path: Path, *args: str, extra_env: dict | None = None,
             sin_grupo: bool = False):
    entorno = os.environ.copy()
    entorno.update({
        "ZASCARR_PRUEBAS": "1",
        "OPS4_DATA_DIR": str(tmp_path / "data"),
        "OPS4_DEST_AUX": str(tmp_path / "bin" / "actualizar-aux"),
        "OPS4_DEST_LIB": str(tmp_path / "lib"),
        "OPS4_DEST_SBIN": str(tmp_path / "sbin"),
        "OPS4_DEST_UNIDADES": str(tmp_path / "units"),
        "OPS4_DEST_TMPFILES": str(tmp_path / "tmpfiles"),
        "ZASCARR_BACKUP_DIR": str(tmp_path / "backups"),
        "OPS4_GROUP": subprocess.check_output(["id", "-gn"], text=True).strip(),
    })
    if sin_grupo:
        entorno.pop("OPS4_GROUP", None)
    if extra_env:
        entorno.update(extra_env)
    return subprocess.run(
        ["bash", str(SCRIPT), *args], env=entorno, capture_output=True,
        text=True, timeout=60,
    )


def test_instalador_no_sobrescribe_generacion_instalada(tmp_path: Path) -> None:
    units = tmp_path / "units"
    units.mkdir()
    (units / "zascarr-actualizar.service").write_text("[Service]\n", encoding="utf-8")
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode != 0
    assert "generación OPS4 instalada" in r.stderr
    assert (units / "zascarr-actualizar.service").read_text(encoding="utf-8") == "[Service]\n"


@pytest.mark.parametrize("destino", [
    "units/zascarr-actualizar.socket", "units/zascarr-actualizar@.service",
    "lib/protocolo_actualizar_v4_ops4.py", "sbin/zascarr-migrar-ops4",
    "tmpfiles/zascarr-ops.conf",
])
@pytest.mark.parametrize("enlace_roto", [False, True])
def test_bootstrap_no_sobrescribe_destinos_parciales(
    tmp_path: Path, destino: str, enlace_roto: bool,
) -> None:
    ruta = tmp_path / destino
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if enlace_roto:
        ruta.symlink_to("inexistente")
    else:
        ruta.write_text("anterior", encoding="utf-8")
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode != 0
    assert "generación OPS4 instalada o parcial" in r.stderr
    assert ruta.is_symlink() if enlace_roto else ruta.read_text(encoding="utf-8") == "anterior"
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("extra", [(), ("--quitar",), ("--dry-run",)])
def test_solo_migrador_rechaza_y_conserva_modulos(
    tmp_path: Path, extra: tuple[str, ...],
) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    modulo = lib / "admision_ops4.py"
    modulo.write_text("generacion A\n", encoding="utf-8")
    r = ejecutar(tmp_path, "--yes", "--sin-systemd", "--solo-migrador", *extra)
    assert r.returncode != 0
    assert "no está disponible" in r.stderr
    assert modulo.read_text(encoding="utf-8") == "generacion A\n"
    assert not (tmp_path / "sbin").exists()
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("nombre", ["migracion.json", "admision-cerrada.json"])
@pytest.mark.parametrize("enlace_roto", [False, True])
def test_instalador_no_escribe_sobre_generacion_viva(
    tmp_path: Path, nombre: str, enlace_roto: bool,
) -> None:
    ops4 = tmp_path / "data" / "ops4"
    ops4.mkdir(parents=True, mode=0o700)
    registro = ops4 / nombre
    if enlace_roto:
        registro.symlink_to("inexistente")
    else:
        registro.write_text("{}", encoding="utf-8")
        registro.chmod(0o600)
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode != 0
    assert "generación OPS4 viva" in r.stderr
    assert "Conserva el estado" in r.stderr
    assert "--quitar" not in r.stderr
    assert registro.is_symlink() if enlace_roto else registro.read_text(encoding="utf-8") == "{}"
    assert not (tmp_path / "bin" / "actualizar-aux").exists()


@pytest.mark.parametrize("nombre", ["ops4", "update-home", "update-docker"])
@pytest.mark.parametrize("enlace_roto", [False, True])
def test_bootstrap_no_modifica_directorios_previos(
    tmp_path: Path, nombre: str, enlace_roto: bool,
) -> None:
    ruta = tmp_path / "data" / nombre
    ruta.parent.mkdir(parents=True)
    if enlace_roto:
        ruta.symlink_to("inexistente", target_is_directory=True)
    else:
        ruta.mkdir(mode=0o755)
        (ruta / "prueba").write_text("anterior", encoding="utf-8")
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode != 0
    assert "directorio OPS4 previo" in r.stderr
    if enlace_roto:
        assert ruta.is_symlink()
    else:
        assert stat.S_IMODE(ruta.stat().st_mode) == 0o755
        assert (ruta / "prueba").read_text(encoding="utf-8") == "anterior"
    assert not (tmp_path / "units").exists()
    assert not (tmp_path / "data" / "ops" / "actualizar.key").exists()


@pytest.mark.parametrize("tipo", ["fichero", "enlace", "enlace_roto"])
def test_bootstrap_no_acepta_clave_preexistente(tmp_path: Path, tipo: str) -> None:
    ops = tmp_path / "data" / "ops"
    ops.mkdir(parents=True)
    clave = ops / "actualizar.key"
    destino = tmp_path / "destino"
    if tipo == "fichero":
        clave.write_text("anterior", encoding="utf-8")
    else:
        if tipo == "enlace":
            destino.write_text("ajeno", encoding="utf-8")
        clave.symlink_to(destino)
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode != 0
    assert "clave OPS4 previa" in r.stderr
    assert not (tmp_path / "data" / "ops4").exists()
    assert not (tmp_path / "units").exists()
    if tipo == "fichero":
        assert clave.read_text(encoding="utf-8") == "anterior"
    else:
        assert clave.is_symlink()
        if tipo == "enlace":
            assert destino.read_text(encoding="utf-8") == "ajeno"


def test_fallo_generando_clave_elimina_temporal(tmp_path: Path) -> None:
    fake_bin = tmp_path / "fake-python"
    fake_bin.mkdir()
    falso = fake_bin / "python3"
    falso.write_text("#!/bin/sh\nexit 42\n", encoding="utf-8")
    falso.chmod(0o755)
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd",
        extra_env={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
    )
    assert r.returncode != 0
    ops = tmp_path / "data" / "ops"
    assert not (ops / "actualizar.key").exists()
    assert not list(ops.glob(".actualizar.key.*"))
    assert not (tmp_path / "units").exists()
    assert (tmp_path / "data" / "ops4").is_dir()
    reintento = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert reintento.returncode != 0
    assert "directorio OPS4 previo" in reintento.stderr
    assert not (ops / "actualizar.key").exists()


def test_fallo_de_copia_limpia_temporal_sin_declarar_exito(tmp_path: Path) -> None:
    fake_bin = tmp_path / "fake-install"
    fake_bin.mkdir()
    temporales = tmp_path / "temporales"
    temporales.mkdir()
    falso = fake_bin / "install"
    falso.write_text(
        '#!/bin/sh\nif [ "$1" = "-D" ]; then exit 34; fi\n'
        'exec /usr/bin/install "$@"\n', encoding="utf-8",
    )
    falso.chmod(0o755)
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd",
        extra_env={"PATH": f"{fake_bin}:{os.environ['PATH']}", "TMPDIR": str(temporales)},
    )
    assert r.returncode != 0
    assert list(temporales.iterdir()) == []
    assert not (tmp_path / "bin" / "actualizar-aux").exists()
    clave = tmp_path / "data" / "ops" / "actualizar.key"
    antes = clave.read_bytes()
    assert len(antes) == 65
    reintento = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert reintento.returncode != 0
    assert "clave OPS4 previa" in reintento.stderr
    assert clave.read_bytes() == antes
    assert not (tmp_path / "bin" / "actualizar-aux").exists()


def test_colision_al_publicar_clave_no_declara_exito(tmp_path: Path) -> None:
    fake_bin = tmp_path / "fake-ln"
    fake_bin.mkdir()
    falso = fake_bin / "ln"
    falso.write_text('#!/bin/sh\nprintf rival > "$4"\nexit 1\n', encoding="utf-8")
    falso.chmod(0o755)
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd",
        extra_env={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
    )
    assert r.returncode != 0
    assert "No se pudo publicar la clave" in r.stderr
    assert "Clave de actualización creada" not in r.stdout
    ops = tmp_path / "data" / "ops"
    assert (ops / "actualizar.key").read_text(encoding="utf-8") == "rival"
    assert not list(ops.glob(".actualizar.key.*"))
    assert not (tmp_path / "units").exists()


def test_colision_de_directorio_no_publica_clave_en_su_interior(tmp_path: Path) -> None:
    fake_bin = tmp_path / "fake-ln-dir"
    fake_bin.mkdir()
    falso = fake_bin / "ln"
    falso.write_text('#!/bin/sh\nmkdir "$4"\nexec /usr/bin/ln "$@"\n', encoding="utf-8")
    falso.chmod(0o755)
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd",
        extra_env={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
    )
    assert r.returncode != 0
    assert "No se pudo publicar la clave" in r.stderr
    assert "Clave de actualización creada" not in r.stdout
    ops = tmp_path / "data" / "ops"
    assert (ops / "actualizar.key").is_dir()
    assert list((ops / "actualizar.key").iterdir()) == []
    assert not list(ops.glob(".actualizar.key.*"))


def test_fallo_de_lectura_de_plantilla_aborta_simulacion(tmp_path: Path) -> None:
    fake_bin = tmp_path / "fake-cat"
    fake_bin.mkdir()
    falso = fake_bin / "cat"
    falso.write_text('#!/bin/sh\nprintf parcial\nexit 1\n', encoding="utf-8")
    falso.chmod(0o755)
    r = ejecutar(
        tmp_path, "--dry-run", "--sin-systemd",
        extra_env={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
    )
    assert r.returncode != 0
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "units").exists()


def test_instala_clave_dirs_modulos_y_unidades_sin_activar(tmp_path: Path) -> None:
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    assert "--si bloqueado" in r.stdout
    assert "migración nueva bloqueada" in r.stdout
    key = tmp_path / "data" / "ops" / "actualizar.key"
    assert key.exists() and key.stat().st_size == 65
    assert key.stat().st_mode & 0o777 == 0o440
    assert (tmp_path / "data" / "ops4" / "consumidos").is_dir()
    assert (tmp_path / "data" / "ops4" / "intentos").is_dir()
    assert (tmp_path / "data" / "update-home").is_dir()
    assert (tmp_path / "data" / "update-docker").is_dir()
    gitconfig = tmp_path / "data" / "update-home" / ".gitconfig"
    assert gitconfig.is_file()
    assert stat.S_IMODE(gitconfig.stat().st_mode) == 0o600
    assert (tmp_path / "backups").is_dir()
    assert stat.S_IMODE((tmp_path / "data" / "ops4" / "intentos").stat().st_mode) == 0o700
    assert (tmp_path / "bin" / "actualizar-aux").is_file()
    assert (tmp_path / "lib" / "zascarr-estado-actualizar-ops4").is_file()
    assert (tmp_path / "lib" / "zascarr-actualizar-entrada").is_file()
    assert (tmp_path / "lib" / "zascarr-reconciliar-reserva-ops4").is_file()
    comando = tmp_path / "sbin" / "zascarr-reconciliar-reserva-ops4"
    assert comando.is_symlink()
    assert comando.resolve() == (tmp_path / "lib" / "zascarr-reconciliar-reserva-ops4")
    assert stat.S_IMODE(comando.stat().st_mode) & 0o111
    reabrir = tmp_path / "sbin" / "zascarr-reabrir-admision-ops4"
    assert reabrir.is_symlink()
    assert reabrir.resolve() == (tmp_path / "lib" / "zascarr-reabrir-admision-ops4")
    assert (tmp_path / "lib" / "zascarr-reabrir-admision-ops4").is_file()
    assert (tmp_path / "lib" / "zascarr-migrar-ops4").is_file()
    migrar = tmp_path / "sbin" / "zascarr-migrar-ops4"
    assert migrar.is_symlink()
    assert migrar.resolve() == (tmp_path / "lib" / "zascarr-migrar-ops4")
    assert not list((tmp_path / "units").glob("*reconciliar*"))
    for modulo in ("protocolo_actualizar_v4_ops4.py",
                   "verificador_autorizacion_ops4.py",
                   "registro_repeticiones_ops4.py",
                   "admision_ops4.py", "catalogo_ops4.py",
                   "reentrada_ops4.py", "manifiesto_ops4.py",
                   "guarda_ops4.py"):
        assert (tmp_path / "lib" / modulo).is_file()
    assert (tmp_path / "tmpfiles" / "zascarr-ops.conf").is_file()
    for unidad in ("zascarr-actualizar.socket", "zascarr-actualizar@.service",
                   "zascarr-actualizar.service",
                   "zascarr-actualizar-trabajo@.service"):
        destino = tmp_path / "units" / unidad
        assert destino.is_file()
        texto = destino.read_text(encoding="utf-8")
        if unidad not in ("zascarr-actualizar.service",
                         "zascarr-actualizar-trabajo@.service"):
            assert str(tmp_path / "data") in texto
    unit_actualizar = (
        tmp_path / "units" / "zascarr-actualizar.service"
    ).read_text(encoding="utf-8")
    assert str(RAIZ) in unit_actualizar
    assert "@REPO@" not in unit_actualizar
    plantilla = (tmp_path / "units" / "zascarr-actualizar-trabajo@.service").read_text(
        encoding="utf-8",
    )
    assert "ExecStart=/usr/local/lib/zascarr/zascarr-actualizar-entrada %i" in plantilla
    assert "@REPO@" not in plantilla
    assert "systemd omitido" in r.stdout
    assert "OPS4_ACTUALIZACION_HABILITADA (por defecto false)" in r.stdout


def test_comando_migrar_instalado_arranca_sin_systemd(tmp_path: Path) -> None:
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    comando = tmp_path / "sbin" / "zascarr-migrar-ops4"
    proceso = subprocess.run(
        [sys.executable, str(comando), "--help"], capture_output=True,
        text=True, timeout=30,
    )
    assert proceso.returncode == 0, proceso.stderr
    assert "--seco" in proceso.stdout
    assert "--si" in proceso.stdout
    assert "--archivar" in proceso.stdout
    assert not list((tmp_path / "units").glob("*migrar*"))


def test_comando_reabrir_instalado_arranca_sin_systemd(tmp_path: Path) -> None:
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    comando = tmp_path / "sbin" / "zascarr-reabrir-admision-ops4"
    proceso = subprocess.run(
        [sys.executable, str(comando), "--help"], capture_output=True,
        text=True, timeout=30,
    )
    assert proceso.returncode == 0, proceso.stderr
    assert "--id" in proceso.stdout
    assert "--seco" in proceso.stdout
    assert "--si" in proceso.stdout


def test_comando_reconciliador_instalado_arranca_sin_systemd(tmp_path: Path) -> None:
    """El comando de `sbin` encuentra sus módulos y no necesita una unidad."""
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    comando = tmp_path / "sbin" / "zascarr-reconciliar-reserva-ops4"
    proceso = subprocess.run(
        [sys.executable, str(comando), "--help"], capture_output=True,
        text=True, timeout=30,
    )
    assert proceso.returncode == 0, proceso.stderr
    assert "--id" in proceso.stdout
    assert "--si" in proceso.stdout
    assert "--seco" in proceso.stdout


def test_unidad_instalada_sustituye_grupo_sin_activar(tmp_path: Path) -> None:
    resultado = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert resultado.returncode == 0, resultado.stderr
    grupo = subprocess.check_output(["id", "-gn"], text=True).strip()
    unidad = (tmp_path / "units" / "zascarr-actualizar@.service").read_text(
        encoding="utf-8"
    )
    assert "User=root\n" in unidad
    assert f"Group={grupo}\n" in unidad
    assert "@GRUPO@" not in unidad
    assert "CapabilityBoundingSet=\n" in unidad
    assert "[Install]" not in unidad


def test_no_reinstala_sobre_b_y_conserva_la_clave(tmp_path: Path) -> None:
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    key = tmp_path / "data" / "ops" / "actualizar.key"
    antes = hashlib.sha256(key.read_bytes()).hexdigest()
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode != 0
    assert "generación OPS4 instalada" in r.stderr
    assert hashlib.sha256(key.read_bytes()).hexdigest() == antes


@pytest.mark.parametrize("nombre", ["migracion.json", "admision-cerrada.json"])
@pytest.mark.parametrize("enlace_roto", [False, True])
def test_quitar_rechaza_estado_y_conserva_herramientas(
    tmp_path: Path, nombre: str, enlace_roto: bool,
) -> None:
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    ops4 = tmp_path / "data" / "ops4"
    estado = ops4 / nombre
    if enlace_roto:
        estado.symlink_to("destino-inexistente")
    else:
        estado.write_text("{}", encoding="utf-8")
    herramienta = tmp_path / "lib" / "zascarr-migrar-ops4"
    antes = herramienta.read_bytes()
    r = ejecutar(tmp_path, "--yes", "--sin-systemd", "--quitar")
    assert r.returncode != 0
    assert "--quitar no está disponible" in r.stderr
    assert estado.is_symlink() if enlace_roto else estado.read_text(encoding="utf-8") == "{}"
    assert herramienta.read_bytes() == antes
    assert (tmp_path / "units" / "zascarr-actualizar.service").exists()


def test_dry_run_no_escribe(tmp_path: Path) -> None:
    r = ejecutar(tmp_path, "--dry-run")
    assert r.returncode == 0
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "units").exists()
    assert not (tmp_path / "sbin").exists()
    assert "dry-run" in r.stdout


def test_dry_run_no_invoca_mktemp_al_preparar_copias(tmp_path: Path) -> None:
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    falso = fake_bin / "mktemp"
    falso.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
    falso.chmod(0o755)
    r = ejecutar(
        tmp_path, "--dry-run", "--sin-systemd",
        extra_env={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
    )
    assert r.returncode == 0, r.stderr
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "units").exists()
    assert not (tmp_path / "sbin").exists()


@pytest.mark.parametrize("extra", [(), ("--quitar",)])
def test_sin_systemd_fuera_de_pruebas_rechaza_sin_escribir(
    tmp_path: Path, extra: tuple[str, ...],
) -> None:
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd", *extra,
        extra_env={"ZASCARR_PRUEBAS": "0"},
    )
    assert r.returncode != 0
    assert "solo se permite para pruebas aisladas o simulación" in r.stderr
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "units").exists()


def test_quitar_dry_run_conserva_guardas_y_directorios(tmp_path: Path) -> None:
    unidades = (
        "zascarr-actualizar.service", "zascarr-actualizar.socket",
        "zascarr-actualizar@.service", "zascarr-actualizar-trabajo@.service",
    )
    for unidad in unidades:
        directorio = tmp_path / "units" / f"{unidad}.d"
        directorio.mkdir(parents=True)
        (directorio / "zz-ops4-guarda.conf").write_text("guarda", encoding="utf-8")
    r = ejecutar(tmp_path, "--quitar", "--dry-run", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    for unidad in unidades:
        guarda = tmp_path / "units" / f"{unidad}.d" / "zz-ops4-guarda.conf"
        assert guarda.read_text(encoding="utf-8") == "guarda"


@pytest.mark.parametrize("extra", [(), ("--borrar-clave",)])
def test_quitar_desactivado_conserva_clave_y_componentes(
    tmp_path: Path, extra: tuple[str, ...],
) -> None:
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    key = tmp_path / "data" / "ops" / "actualizar.key"
    clave_antes = key.read_bytes()
    unidad = tmp_path / "units" / "zascarr-actualizar.socket"
    unidad_antes = unidad.read_bytes()
    migrador = tmp_path / "lib" / "zascarr-migrar-ops4"
    migrador_antes = migrador.read_bytes()
    r = ejecutar(tmp_path, "--quitar", "--sin-systemd", *extra)
    assert r.returncode != 0
    assert "--quitar no está disponible" in r.stderr
    assert key.read_bytes() == clave_antes
    assert unidad.read_bytes() == unidad_antes
    assert migrador.read_bytes() == migrador_antes


@pytest.mark.parametrize("args", [("--opcion-mala",), ("--borrar-clave",)])
def test_argumentos_invalidos(tmp_path: Path, args) -> None:
    assert ejecutar(tmp_path, *args).returncode == 2


def test_grupo_por_defecto_desde_env_pgid(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / ".env").write_text(
        f"PGID={subprocess.check_output(['id', '-g'], text=True).strip()}\n",
        encoding="utf-8",
    )
    grupo = subprocess.check_output(["id", "-gn"], text=True).strip()
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd", sin_grupo=True,
        extra_env={"ENV_FILE": str(root / ".env"), "ZASCARR_ROOT": str(root)},
    )
    assert r.returncode == 0, r.stderr
    unit = tmp_path / "units" / "zascarr-actualizar.socket"
    assert f"SocketGroup={grupo}" in unit.read_text(encoding="utf-8")


def test_ruta_con_espacios_aborta_sin_instalar(tmp_path: Path) -> None:
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd",
        extra_env={"OPS4_DATA_DIR": str(tmp_path / "con espacio")},
    )
    assert r.returncode == 1
    assert "no pueden contener espacios" in r.stderr
    assert not (tmp_path / "con espacio").exists()


@pytest.mark.parametrize("ruta", [
    "relativa", "/tmp/%n", "/tmp/../otro", "/tmp/./otro",
    "/tmp//otro", "/tmp/barra/", "/tmp/\\\\escape", "/tmp/ñ",
])
def test_ruta_no_representable_aborta_sin_escribir(tmp_path: Path, ruta: str) -> None:
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd", extra_env={"OPS4_DATA_DIR": ruta},
    )
    assert r.returncode != 0
    assert "absolutas, normalizadas y aptas para systemd" in r.stderr
    assert not (tmp_path / "units").exists()
    assert not (tmp_path / "lib").exists()
    assert not (tmp_path / "sbin").exists()


def test_ruta_unicode_se_rechaza_con_locale_espanol(tmp_path: Path) -> None:
    disponibles = subprocess.check_output(["locale", "-a"], text=True).splitlines()
    if "es_ES.utf8" not in disponibles:
        pytest.skip("locale español no disponible")
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd",
        extra_env={"OPS4_DATA_DIR": "/tmp/á", "LC_ALL": "es_ES.utf8"},
    )
    assert r.returncode != 0
    assert "absolutas, normalizadas y aptas para systemd" in r.stderr
    assert not (tmp_path / "units").exists()


def test_grupo_no_resuelto_aborta(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / ".env").write_text("PGID=424242\n", encoding="utf-8")
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd", sin_grupo=True,
        extra_env={"ENV_FILE": str(root / ".env"), "ZASCARR_ROOT": str(root)},
    )
    assert r.returncode == 1
    assert "No se pudo resolver el grupo" in r.stderr
    assert not (tmp_path / "data").exists()


def test_directorio_del_estado_queda_0750_para_el_grupo(tmp_path: Path) -> None:
    """H-5: la app corre con PUID:PGID; `ops` debe ser 0750 root:<grupo>."""
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    ops = tmp_path / "data" / "ops"
    assert stat.S_IMODE(ops.stat().st_mode) == 0o750


@pytest.mark.parametrize("extra", [(), ("--dry-run",), ("--sin-systemd",)])
def test_activar_bloqueado_no_escribe(tmp_path: Path, extra: tuple[str, ...]) -> None:
    r = ejecutar(tmp_path, "--yes", "--activar", *extra)
    assert r.returncode != 0
    assert "--activar no está disponible" in r.stderr
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "units").exists()
    assert not (tmp_path / "sbin").exists()


def test_instalador_prepara_permisos_sin_habilitar() -> None:
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'install -d -m 0750 "${OPS_DIR}"' in script
    assert 'chown "root:${GRUPO}" "${OPS_DIR}"' in script
    # El prototipo no contiene una vía de arranque del socket.
    assert "systemctl enable" not in script.replace("systemctl disable", "")
    assert "systemctl start zascarr-actualizar.socket" not in script
    assert "systemctl enable --now" not in script


def test_unidad_instalada_cierra_estado_sin_execstartpost(tmp_path: Path) -> None:
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    texto = (tmp_path / "units" / "zascarr-actualizar.service").read_text(encoding="utf-8")
    assert "ExecStartPost=" not in texto
    stops = [linea for linea in texto.splitlines() if linea.startswith("ExecStopPost=")]
    assert len(stops) == 1
    assert stops[0].startswith("ExecStopPost=-")
    assert "-/run/zascarr-ops.lock" in texto
    assert str(tmp_path / "data") in texto
    assert "@ZASCARR_DATA_DIR@" not in texto


def _fake_systemctl(tmp_path: Path, caso: str) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "systemctl"
    unidades = (
        'echo "zascarr-actualizar.service loaded active running"'
        if caso == "activa" else "true"
    )
    trabajos = (
        'echo "123 zascarr-actualizar.service start running"'
        if caso == "job" else "true"
    )
    script.write_text(
        "#!/bin/bash\n"
        "case \"$1\" in\n"
        "  list-units)\n"
        f"    {unidades}\n"
        "    ;;\n"
        "  list-jobs)\n"
        f"    {trabajos}\n"
        "    ;;\n"
        "  *) exit 0 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return bin_dir

@pytest.mark.parametrize("caso,mensaje", [
    ("activa", "unidad OPS4 viva"),
    ("job", "trabajos OPS4 encolados"),
])
def test_no_instala_con_unidad_o_job_ops4_vivo(tmp_path, caso, mensaje) -> None:
    bin_dir = _fake_systemctl(tmp_path, caso)
    entorno = {"PATH": f"{bin_dir}:{os.environ['PATH']}"}
    r = ejecutar(tmp_path, "--yes", extra_env=entorno)
    assert r.returncode == 1
    assert mensaje in r.stderr
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "units").exists()
    retirada = ejecutar(tmp_path, "--quitar", extra_env=entorno)
    assert retirada.returncode == 1
    assert "--quitar no está disponible" in retirada.stderr


def test_instalador_incluye_origenes(tmp_path: Path) -> None:
    """ORG-12: la lista de orígenes auditados viaja con el migrador."""
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "lib" / "origenes_ops4.py").is_file()
    texto = SCRIPT.read_text(encoding="utf-8")
    assert '"${DEST_LIB}/origenes_ops4.py"' in texto


def test_instalador_incluye_firma(tmp_path: Path) -> None:
    """FIR-11: la verificación de la firma del PO viaja con el migrador."""
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "lib" / "firma_ops4.py").is_file()
    texto = SCRIPT.read_text(encoding="utf-8")
    assert '"${DEST_LIB}/firma_ops4.py"' in texto
