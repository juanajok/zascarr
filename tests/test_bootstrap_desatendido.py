# ruff: noqa: E501
"""BL-INST1 — instalar y reinstalar ZascArr sin terminal.

Especificación: `docs/design/especificacion-BL-INST1.md`. Cada prueba lleva el
criterio (CA) que cubre.

La fase de comprobación (R0) vive en `scripts/_respuestas.sh` porque la usa
`bootstrap.sh` en el host, antes de que exista nada instalado. Aquí se carga en
un `bash` de verdad, sin root ni Docker, con un `.env` y un repositorio Git
temporales. Lo que depende del orden dentro de `bootstrap.sh` (que la fase vaya
antes de tocar nada) se comprueba sobre su texto, como `test_bootstrap_usuario.py`.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("realpath") is None or shutil.which("git") is None,
    reason="requiere bash, realpath y git",
)

RAIZ = Path(__file__).resolve().parents[1]
RUTAS_SH = RAIZ / "scripts" / "_rutas.sh"
CREDENCIALES_SH = RAIZ / "scripts" / "_credenciales.sh"
RESPUESTAS_SH = RAIZ / "scripts" / "_respuestas.sh"
BOOTSTRAP = RAIZ / "bootstrap.sh"
ESPEC = RAIZ / "docs" / "design" / "especificacion-BL-INST1.md"

SALIDAS = ("LIBRARY", "DOWNLOADS_ROOT", "HOST_AMULE_INCOMING_DIR", "APP_LOCALE", "ZASCARR_USER",
           "ZASCARR_GROUP", "ORIGEN_LIBRARY", "ORIGEN_DOWNLOADS", "ORIGEN_LOCALE", "ORIGEN_USER")

PREGUNTA_BIBLIOTECA = "¿Dónde están tus tebeos ya organizados?"
PREGUNTA_DESCARGAS = "¿Dónde caen tus descargas ya completadas (la carpeta exacta, no una raíz)?"
PREGUNTA_IDIOMA = "¿Idioma de la interfaz?"
PREGUNTA_USUARIO = "¿Usuario de servicio del sistema?"

SHA_FALSO = "0123456789abcdef0123456789abcdef01234567"


# ── Utilidades ────────────────────────────────────────────────────────────────

def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Pruebas", "-c", "user.email=pruebas@example.invalid",
         "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, capture_output=True, text=True, check=True,
    ).stdout.strip()


def _repo(tmp_path: Path) -> Path:
    """Un clon mínimo con un commit (hace de SCRIPT_DIR)."""
    repo = tmp_path / "zascarr"
    if (repo / ".git").exists():
        return repo
    repo.mkdir()
    _git("init", "-q", cwd=repo)
    (repo / "LEEME").write_text("uno\n", encoding="utf-8")
    _git("add", ".", cwd=repo)
    _git("commit", "-q", "-m", "uno", cwd=repo)
    return repo


def _entorno_limpio(**extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ZASCARR_")}
    env.update(extra)
    return env


class Resultado:
    def __init__(self, proc: subprocess.CompletedProcess[str]):
        self.proc = proc
        self.salida = proc.stdout
        self.errores = proc.stderr
        self.todo = proc.stdout + proc.stderr
        m = re.search(r"^RC=(\d+)$", proc.stdout, re.MULTILINE)
        self.rc = int(m.group(1)) if m else None
        self.valores = dict(re.findall(r"^VALOR (\w+)=(.*)$", proc.stdout, re.MULTILINE))


def _fase(tmp_path: Path, *, env_previo: str | None = None, stdin: str = "", interactivo: str = "0",
          cambiar: str = "0", comprobar: str = "0", repo: Path | None = None,
          plan: bool = False, **variables: str) -> Resultado:
    """Ejecuta `fase_de_comprobacion` (y, si se pide, `imprimir_plan`) en un bash limpio."""
    raiz = tmp_path / "root"
    raiz.mkdir(exist_ok=True)
    env_file = raiz / ".env"
    if env_previo is not None:
        env_file.write_text(env_previo, encoding="utf-8")
    repo = repo or _repo(tmp_path)
    imprimir = "".join(f'printf "VALOR {v}=%s\\n" "${{{v}:-}}"\n' for v in SALIDAS)
    guion = (
        "set -uo pipefail\n"
        f'source "{RUTAS_SH}"\n'
        f'source "{CREDENCIALES_SH}"\n'
        f'source "{RESPUESTAS_SH}"\n'
        "fase_de_comprobacion\n"
        "rc=$?\n"
        + ("if [[ $rc -eq 0 ]]; then imprimir_plan; fi\n" if plan else "")
        + 'echo "RC=${rc}"\n'
        + imprimir
    )
    variables.setdefault("DATA_DIR", str(tmp_path / "datos"))
    env = _entorno_limpio(
        ENV_FILE=str(env_file), SCRIPT_DIR=str(repo), INTERACTIVO=interactivo,
        CAMBIAR_CONFIGURACION=cambiar, COMPROBAR=comprobar,
        **{f"ZASCARR_{k}": v for k, v in variables.items()},
    )
    proc = subprocess.run(["bash", "-c", guion], input=stdin, capture_output=True, text=True,
                          env=env, timeout=60, check=False)
    return Resultado(proc)


def _rutas(tmp_path: Path) -> tuple[str, str]:
    lib = tmp_path / "tebeos"
    dl = tmp_path / "descargas"
    lib.mkdir(exist_ok=True)
    dl.mkdir(exist_ok=True)
    return str(lib), str(dl)


def _foto(carpeta: Path) -> dict[str, str]:
    """Huella de todo lo que hay debajo de una carpeta (rutas y contenido)."""
    foto = {}
    for p in sorted(carpeta.rglob("*")):
        if ".git" in p.parts:
            continue
        foto[str(p.relative_to(carpeta))] = (
            hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir")
    return foto


def _bootstrap(*args: str, script: Path = BOOTSTRAP, **variables: str) -> subprocess.CompletedProcess[str]:
    env = _entorno_limpio(**{f"ZASCARR_{k}": v for k, v in variables.items()})
    return subprocess.run(["bash", str(script), *args], input="", capture_output=True, text=True,
                          env=env, timeout=60, check=False)


def _texto_bootstrap() -> str:
    return BOOTSTRAP.read_text(encoding="utf-8")


def _tras_el_clon(texto: str) -> str:
    marca = "# ── A partir de aquí, siempre dentro de un clon real del repo"
    assert marca in texto
    return texto[texto.index(marca):]


# ── CA1: el entorno gana a la terminal y no se pregunta ───────────────────────

def test_entorno_gana_y_no_pregunta(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="1", stdin=f"{dl}\n\n\n", LIBRARY_DIR=lib)
    assert r.rc == 0, r.todo
    assert r.valores["LIBRARY"] == lib
    assert r.valores["ORIGEN_LIBRARY"] == "entorno"
    assert PREGUNTA_BIBLIOTECA not in r.todo
    assert PREGUNTA_DESCARGAS in r.todo


# ── CA2: con terminal, el valor ofrecido es el del .env previo ────────────────

def test_con_terminal_ofrece_el_valor_del_env_previo(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="1", stdin="\n\n\n\n",
              env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\nHOST_AMULE_INCOMING_DIR={dl}\n")
    assert r.rc == 0, r.todo
    assert f"{PREGUNTA_BIBLIOTECA} [{lib}]" in r.todo
    assert f"{PREGUNTA_DESCARGAS} [{dl}]" in r.todo
    assert r.valores["LIBRARY"] == lib
    assert r.valores["DOWNLOADS_ROOT"] == dl


# ── CA3: sin terminal, una reejecución no pisa el .env (regresión de P2) ──────

def test_reejecucion_sin_terminal_no_pisa_las_rutas_del_env(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", env_previo=(
        f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\nHOST_AMULE_INCOMING_DIR={dl}\n"
        "APP_LOCALE=en\nZASCARR_USER=tebeos\nZASCARR_GROUP=tebeos\n"))
    assert r.rc == 0, r.todo
    assert r.valores["LIBRARY"] == lib
    assert r.valores["DOWNLOADS_ROOT"] == dl
    assert r.valores["APP_LOCALE"] == "en"
    assert r.valores["ZASCARR_USER"] == "tebeos"
    assert r.valores["ZASCARR_GROUP"] == "tebeos"
    assert r.valores["ORIGEN_LIBRARY"] == "env"
    assert "/media/library" not in r.valores.values()


# ── CA4: --no-interactivo no lee la entrada aunque haya terminal ──────────────

def test_no_interactivo_no_lee_la_entrada(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", stdin="/otra/carpeta\n/otra/mas\nen\notro\n",
              env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\n")
    assert r.rc == 0, r.todo
    assert r.valores["LIBRARY"] == lib
    assert PREGUNTA_BIBLIOTECA not in r.todo


@pytest.mark.skipif(shutil.which("script") is None, reason="requiere script (util-linux)")
@pytest.mark.parametrize("no_interactivo,esperado", [("", "0"), ("1", "1")])
def test_modo_interactivo_con_terminal(no_interactivo, esperado):
    """Con una terminal de verdad, solo `ZASCARR_NO_INTERACTIVO=1` apaga las preguntas."""
    orden = f'source "{RESPUESTAS_SH}"; modo_interactivo; echo "MODO=$?"'
    env = _entorno_limpio(ZASCARR_NO_INTERACTIVO=no_interactivo)
    proc = subprocess.run(["script", "-qec", f"bash -c '{orden}'", "/dev/null"],
                          capture_output=True, text=True, env=env, timeout=30, check=False)
    assert re.findall(r"MODO=(\d+)", proc.stdout) == [esperado], proc.stdout + proc.stderr


def test_modo_interactivo_sin_terminal_es_no():
    orden = f'source "{RESPUESTAS_SH}"; modo_interactivo; echo "MODO=$?"'
    proc = subprocess.run(["bash", "-c", orden], input="", capture_output=True, text=True,
                          env=_entorno_limpio(), timeout=30, check=False)
    assert re.findall(r"MODO=(\d+)", proc.stdout) == ["1"], proc.stdout + proc.stderr


def test_bootstrap_acepta_no_interactivo_por_opcion_y_por_variable():
    texto = _texto_bootstrap()
    assert "--no-interactivo)" in texto
    assert "--cambiar-configuracion)" in texto
    assert "--comprobar)" in texto
    assert "ZASCARR_NO_INTERACTIVO" in texto or "ZASCARR_NO_INTERACTIVO" in RESPUESTAS_SH.read_text(encoding="utf-8")


# ── CA5: sin ruta y sin terminal, 30, antes de tocar nada ─────────────────────

def test_sin_ruta_sale_30(tmp_path):
    r = _fase(tmp_path, interactivo="0")
    assert r.rc == 30, r.todo
    assert "ZASCARR_LIBRARY_DIR=/ruta/a/tus/tebeos" in r.todo
    assert "No he tocado nada" in r.todo


def test_sin_ruta_de_descargas_sale_30(tmp_path):
    lib, _ = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=lib)
    assert r.rc == 30, r.todo
    assert "ZASCARR_DOWNLOADS_DIR=/ruta/a/tus/descargas" in r.todo


def test_fase_sin_env_no_lo_crea(tmp_path):
    lib, dl = _rutas(tmp_path)
    antes = _foto(tmp_path)
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=lib + "/nueva", DOWNLOADS_DIR=dl)
    assert r.rc == 0, r.todo
    assert not (tmp_path / "root" / ".env").exists()
    assert not (tmp_path / "tebeos" / "nueva").exists()
    despues = {k: v for k, v in _foto(tmp_path).items() if not k.startswith(("root", "zascarr"))}
    assert despues == {k: v for k, v in antes.items() if not k.startswith(("root", "zascarr"))}


def test_fase_de_comprobacion_va_antes_de_tocar_nada():
    texto = _tras_el_clon(_texto_bootstrap())
    llamada = texto.index("fase_de_comprobacion ||")
    assert texto.index("autoactualizar_codigo") < llamada, "la autoactualización relanza: va antes (R0)"
    for paso in ("instalar_requisitos_si_faltan\n", "instalar_docker_si_falta\n",
                 'mkdir -p "${ZASCARR_ROOT}"',
                 'proteger_configuracion "${ENV_FILE}"', '.env.example" "${ENV_FILE}"',
                 'asegurar_credenciales "${ENV_FILE}"', "set_env_var \"HOST_LIBRARY_DIR\""):
        assert paso in texto, paso
        assert llamada < texto.index(paso), f"la fase tiene que ir antes de {paso!r}"


def test_bootstrap_ya_no_pregunta_las_rutas_por_su_cuenta():
    """Las preguntas viven en la fase: si quedara un `read` suelto, volvería a leer la entrada sin terminal."""
    texto = _texto_bootstrap()
    for pregunta in (PREGUNTA_BIBLIOTECA, PREGUNTA_DESCARGAS, PREGUNTA_IDIOMA, PREGUNTA_USUARIO):
        assert pregunta not in texto, pregunta


# ── CA6: sin terminal y sin idioma, es ────────────────────────────────────────

def test_sin_terminal_idioma_por_defecto_es(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=lib, DOWNLOADS_DIR=dl)
    assert r.rc == 0, r.todo
    assert r.valores["APP_LOCALE"] == "es"


# ── CA7: valor de entorno no válido, 31 ───────────────────────────────────────

@pytest.mark.parametrize("variable,valor", [
    ("LIBRARY_DIR", "tebeos/relativa"),
    ("LIBRARY_DIR", "/con\nsalto"),
    ("DOWNLOADS_DIR", "descargas"),
    ("LOCALE", "fr"),
    ("USER", "Mal Usuario"),
    ("GROUP", "grupo!"),
    ("REF", "v1.15.1"),
])
def test_entorno_invalido_sale_31(tmp_path, variable, valor):
    lib, dl = _rutas(tmp_path)
    base = {"LIBRARY_DIR": lib, "DOWNLOADS_DIR": dl}
    base[variable] = valor
    r = _fase(tmp_path, interactivo="0", **base)
    assert r.rc == 31, r.todo
    assert "No he tocado nada" in r.todo


def test_ref_con_formato_invalido_sale_31_antes_de_nada():
    """El formato de ZASCARR_REF se comprueba arriba del todo, también sin clon y sin root."""
    proc = _bootstrap(REF="main")
    assert proc.returncode == 31, proc.stdout + proc.stderr
    assert "40 caracteres" in proc.stderr


# ── CA8: choque con el .env ───────────────────────────────────────────────────

def test_choque_con_env_sale_32(tmp_path):
    lib, dl = _rutas(tmp_path)
    otra = str(tmp_path / "otra")
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=otra,
              env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\n")
    assert r.rc == 32, r.todo
    assert f"ZASCARR_LIBRARY_DIR dice {otra}, pero tu instalación usa {lib} en HOST_LIBRARY_DIR" in r.todo
    assert "--cambiar-configuracion" in r.todo


def test_valor_igual_al_env_no_choca(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=lib + "/",
              env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\n")
    assert r.rc == 0, r.todo


def test_cambiar_configuracion_permite_el_cambio(tmp_path):
    lib, dl = _rutas(tmp_path)
    otra = str(tmp_path / "otra")
    r = _fase(tmp_path, interactivo="0", cambiar="1", LIBRARY_DIR=otra,
              env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\n")
    assert r.rc == 0, r.todo
    assert r.valores["LIBRARY"] == otra
    assert f"Cambio HOST_LIBRARY_DIR: {lib} → {otra}, porque lo has pedido." in r.todo


def test_valor_guardado_vacio_no_choca(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=lib, DOWNLOADS_DIR=dl,
              env_previo="HOST_LIBRARY_DIR=\nHOST_DOWNLOADS_DIR=\nHOST_AMULE_INCOMING_DIR=\nAPP_LOCALE=\n")
    assert r.rc == 0, r.todo
    assert r.valores["LIBRARY"] == lib


def test_descargas_choca_tambien_con_amule(tmp_path):
    lib, dl = _rutas(tmp_path)
    otra = str(tmp_path / "otra")
    r = _fase(tmp_path, interactivo="0", DOWNLOADS_DIR=otra,
              env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\nHOST_AMULE_INCOMING_DIR={dl}\n")
    assert r.rc == 32, r.todo
    assert "en HOST_DOWNLOADS_DIR" in r.todo
    assert "en HOST_AMULE_INCOMING_DIR" in r.todo


def test_cambiar_descargas_avisa_tambien_de_amule(tmp_path):
    lib, dl = _rutas(tmp_path)
    amule = str(tmp_path / "amule")
    otra = str(tmp_path / "otra")
    r = _fase(tmp_path, interactivo="0", cambiar="1", DOWNLOADS_DIR=otra,
              env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\nHOST_AMULE_INCOMING_DIR={amule}\n")
    assert r.rc == 0, r.todo
    assert r.valores["HOST_AMULE_INCOMING_DIR"] == otra
    assert f"Cambio HOST_AMULE_INCOMING_DIR: {amule} → {otra}" in r.todo


def test_amule_separada_a_mano_se_conserva(tmp_path):
    lib, dl = _rutas(tmp_path)
    amule = str(tmp_path / "amule")
    previo = f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\nHOST_AMULE_INCOMING_DIR={amule}\n"
    r = _fase(tmp_path, interactivo="0", env_previo=previo)
    assert r.rc == 0, r.todo
    assert r.valores["HOST_AMULE_INCOMING_DIR"] == amule
    r = _fase(tmp_path, interactivo="0", env_previo=previo, DOWNLOADS_DIR=dl)
    assert r.rc == 0, r.todo
    assert r.valores["HOST_AMULE_INCOMING_DIR"] == amule


def test_choque_de_usuario_sale_32(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", USER="otro",
              env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\nZASCARR_USER=media\n")
    assert r.rc == 32, r.todo
    assert "en ZASCARR_USER" in r.todo


# ── CA9: solapamiento (33) y rutas no comprobables (34) ───────────────────────

def test_solapamiento_sin_terminal_sale_33(tmp_path):
    _, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=dl + "/tebeos", DOWNLOADS_DIR=dl)
    assert r.rc == 33, r.todo
    assert "revisa ZASCARR_LIBRARY_DIR y ZASCARR_DOWNLOADS_DIR" in r.todo


def test_ruta_no_comprobable_sale_34(tmp_path):
    _, dl = _rutas(tmp_path)
    roto = tmp_path / "roto"
    roto.symlink_to(tmp_path / "no-existe")
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=str(roto / "tebeos"), DOWNLOADS_DIR=dl)
    assert r.rc == 34, r.todo


# ── CA10: ZASCARR_REF ─────────────────────────────────────────────────────────

def _origen_con_commit_nuevo(tmp_path: Path) -> tuple[Path, str, str]:
    """Un origen con dos commits y un clon que se quedó en el primero."""
    origen = tmp_path / "origen"
    origen.mkdir()
    _git("init", "-q", cwd=origen)
    (origen / "LEEME").write_text("uno\n", encoding="utf-8")
    _git("add", ".", cwd=origen)
    _git("commit", "-q", "-m", "uno", cwd=origen)
    clon = tmp_path / "clon"
    _git("clone", "-q", str(origen), str(clon), cwd=tmp_path)
    uno = _git("rev-parse", "HEAD", cwd=clon)
    (origen / "LEEME").write_text("dos\n", encoding="utf-8")
    _git("commit", "-q", "-am", "dos", cwd=origen)
    dos = _git("rev-parse", "HEAD", cwd=origen)
    return clon, uno, dos


def _autoactualizar(clon: Path, **variables: str) -> Resultado:
    guion = (f'source "{RESPUESTAS_SH}"\n'
             f'autoactualizar_codigo "{clon}"\n'
             'echo "RC=$?"\n')
    env = _entorno_limpio(**variables)
    env.update({"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
    proc = subprocess.run(["bash", "-c", guion], capture_output=True, text=True, env=env,
                          timeout=60, check=False)
    return Resultado(proc)


def test_autoactualizar_sigue_main_sin_ref(tmp_path):
    """Control: sin ZASCARR_REF ni --comprobar, el instalador sigue `main` como hoy."""
    clon, _, dos = _origen_con_commit_nuevo(tmp_path)
    r = _autoactualizar(clon)
    assert r.rc == 10, r.todo
    assert _git("rev-parse", "HEAD", cwd=clon) == dos


def test_ref_no_toca_git_remoto(tmp_path):
    clon, uno, _ = _origen_con_commit_nuevo(tmp_path)
    r = _autoactualizar(clon, ZASCARR_REF=uno)
    assert r.rc == 0, r.todo
    assert _git("rev-parse", "HEAD", cwd=clon) == uno
    assert _git("rev-parse", "refs/remotes/origin/main", cwd=clon) == uno, "no debe haber fetch"
    assert "como pide ZASCARR_REF" in r.todo


def test_ref_distinto_del_head_sale_35(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=lib, DOWNLOADS_DIR=dl, REF=SHA_FALSO)
    assert r.rc == 35, r.todo
    assert "update.sh" in r.todo


def test_ref_igual_al_head_sigue(tmp_path):
    lib, dl = _rutas(tmp_path)
    repo = _repo(tmp_path)
    r = _fase(tmp_path, repo=repo, interactivo="0", LIBRARY_DIR=lib, DOWNLOADS_DIR=dl,
              REF=_git("rev-parse", "HEAD", cwd=repo))
    assert r.rc == 0, r.todo


def test_ref_en_clon_nuevo_fija_el_commit():
    """Sin clon previo, se clona y se fija el commit; con clon previo, no se hace fetch ni merge."""
    texto = _texto_bootstrap()
    frio = texto[:texto.index("# ── A partir de aquí, siempre dentro de un clon real del repo")]
    assert 'checkout -q --detach "${ZASCARR_REF}"' in frio
    assert "exit 35" in frio or "SALIDA_REF" in frio or "salir 35" in frio


# ── CA11: base de datos sin su contraseña, 20 ─────────────────────────────────

def test_credenciales_perdidas_sale_20():
    texto = _texto_bootstrap()
    rama = texto[texto.index("    20) "):texto.index("    *)  die \"No pude generar o guardar la contraseña")]
    assert "exit 20" in rama or "SALIDA_CREDENCIALES" in rama
    assert "die " not in rama


# ── CA12: --comprobar ─────────────────────────────────────────────────────────

def test_comprobar_no_escribe(tmp_path):
    lib, dl = _rutas(tmp_path)
    previo = f"HOST_LIBRARY_DIR={lib}/nueva\nHOST_DOWNLOADS_DIR={dl}\nDB_PASSWORD=\n"
    (tmp_path / "root").mkdir()
    (tmp_path / "root" / ".env").write_text(previo, encoding="utf-8")
    antes = _foto(tmp_path)
    r = _fase(tmp_path, interactivo="0", comprobar="1", plan=True)
    assert r.rc == 0, r.todo
    assert "Solo compruebo: no voy a cambiar nada." in r.todo
    assert "Haría:" in r.todo
    despues = _foto(tmp_path)
    assert {k: v for k, v in despues.items() if not k.startswith("zascarr")} == \
        {k: v for k, v in antes.items() if not k.startswith("zascarr")}


def test_comprobar_no_toca_git_sin_ref(tmp_path):
    clon, uno, _ = _origen_con_commit_nuevo(tmp_path)
    r = _autoactualizar(clon, COMPROBAR="1")
    assert r.rc == 0, r.todo
    assert _git("rev-parse", "HEAD", cwd=clon) == uno
    assert _git("rev-parse", "refs/remotes/origin/main", cwd=clon) == uno


@pytest.mark.parametrize("caso,esperado", [("falta", 30), ("invalido", 31), ("choque", 32)])
def test_comprobar_mismos_codigos(tmp_path, caso, esperado):
    lib, dl = _rutas(tmp_path)
    if caso == "falta":
        r = _fase(tmp_path, interactivo="0", comprobar="1", plan=True)
    elif caso == "invalido":
        r = _fase(tmp_path, interactivo="0", comprobar="1", plan=True, LIBRARY_DIR="relativa", DOWNLOADS_DIR=dl)
    else:
        r = _fase(tmp_path, interactivo="0", comprobar="1", plan=True, LIBRARY_DIR=str(tmp_path / "otra"),
                  env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\n")
    assert r.rc == esperado, r.todo


@pytest.mark.parametrize("linea", ["", "DB_PASSWORD=\n", "DB_PASSWORD=cambia_esto_ahora\n"])
@pytest.mark.parametrize("comprobar", ["0", "1"])
def test_base_de_datos_sin_su_contrasena_sale_20_en_la_fase(tmp_path, linea, comprobar):
    """CA12: `--comprobar` no puede dar por buena una instalación que se pararía después."""
    lib, dl = _rutas(tmp_path)
    pg = tmp_path / "datos" / "postgres"
    pg.mkdir(parents=True)
    (pg / "PG_VERSION").write_text("15\n", encoding="utf-8")
    previo = f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\n{linea}"
    r = _fase(tmp_path, env_previo=previo, comprobar=comprobar)
    assert r.rc == 20, r.todo
    assert "no encuentro su contraseña" in r.errores
    assert (tmp_path / "root" / ".env").read_text(encoding="utf-8") == previo


def test_base_de_datos_con_su_contrasena_sigue(tmp_path):
    lib, dl = _rutas(tmp_path)
    pg = tmp_path / "datos" / "postgres"
    pg.mkdir(parents=True)
    (pg / "PG_VERSION").write_text("15\n", encoding="utf-8")
    r = _fase(tmp_path, env_previo=f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\nDB_PASSWORD='una propia'\n")
    assert r.rc == 0, r.todo
    assert "una propia" not in r.todo


def test_comprobar_termina_antes_de_tocar_nada():
    texto = _tras_el_clon(_texto_bootstrap())
    plan = texto.index("imprimir_plan")
    for paso in ("instalar_requisitos_si_faltan\n", "instalar_docker_si_falta\n",
                 'proteger_configuracion "${ENV_FILE}"', 'asegurar_credenciales "${ENV_FILE}"'):
        assert plan < texto.index(paso), paso


def test_comprobar_sin_clon_sale_2(tmp_path):
    suelto = tmp_path / "bootstrap.sh"
    shutil.copy(BOOTSTRAP, suelto)
    proc = _bootstrap("--comprobar", script=suelto)
    assert proc.returncode == 2, proc.stdout + proc.stderr


def test_opcion_desconocida_sale_2():
    proc = _bootstrap("--no-existe")
    assert proc.returncode == 2, proc.stdout + proc.stderr


# ── CA13: la red sin terminal todavía no se acepta ────────────────────────────

def test_exposicion_por_entorno_aun_no_se_acepta(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", LIBRARY_DIR=lib, DOWNLOADS_DIR=dl, EXPOSICION="red")
    assert r.rc == 31, r.todo
    assert "Abrir a la red sin terminal todavía no se puede" in r.todo


# ── CA14: el resumen dice el origen y no muestra credenciales ─────────────────

@pytest.mark.parametrize("origen,texto", [
    ("entorno", "(indicada al instalar)"),
    ("env", "(de la instalación anterior)"),
    ("persona", None),
])
def test_resumen_dice_el_origen_sin_credenciales(origen, texto):
    orden = f'source "{RESPUESTAS_SH}"; linea_resumen "Biblioteca:" "/x" "{origen}"'
    proc = subprocess.run(["bash", "-c", orden], capture_output=True, text=True,
                          env=_entorno_limpio(), timeout=30, check=False)
    assert "Biblioteca:" in proc.stdout and "/x" in proc.stdout
    if texto:
        assert texto in proc.stdout
    else:
        assert "(" not in proc.stdout


def test_la_fase_no_muestra_la_contrasena(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="0", comprobar="1", plan=True, env_previo=(
        f"HOST_LIBRARY_DIR={lib}\nHOST_DOWNLOADS_DIR={dl}\nDB_PASSWORD=Secreto-de-prueba-1234567890\n"))
    assert r.rc == 0, r.todo
    assert "Secreto-de-prueba" not in r.todo


# ── CA15: con terminal y sin variables, como hoy ──────────────────────────────

def test_con_terminal_sin_variables_pregunta_como_hoy(tmp_path):
    lib, dl = _rutas(tmp_path)
    r = _fase(tmp_path, interactivo="1", stdin=f"{lib}\n{dl}\n\n\n")
    assert r.rc == 0, r.todo
    posiciones = [r.todo.index(p) for p in (
        f"{PREGUNTA_BIBLIOTECA} [/media/library]", f"{PREGUNTA_DESCARGAS} [/media/data]",
        f"{PREGUNTA_IDIOMA} [es/en, por defecto es]", f"{PREGUNTA_USUARIO} [media]")]
    assert posiciones == sorted(posiciones)
    assert r.valores["LIBRARY"] == lib
    assert r.valores["APP_LOCALE"] == "es"
    assert r.valores["ZASCARR_USER"] == "media"


def test_con_terminal_vacio_usa_el_valor_de_hoy(tmp_path):
    r = _fase(tmp_path, interactivo="1", stdin="\n\n\n\n")
    assert r.rc == 0, r.todo
    assert r.valores["LIBRARY"] == "/media/library"
    assert r.valores["DOWNLOADS_ROOT"] == "/media/data"


# ── CA16: los códigos de salida son contrato ──────────────────────────────────

def test_codigos_de_salida_son_contrato():
    espec = ESPEC.read_text(encoding="utf-8")
    seccion = espec[espec.index("## 5. Códigos de salida"):espec.index("## 6.")]
    en_espec = {int(c) for c in re.findall(r"^\| (\d+) \|", seccion, re.MULTILINE)} - {0, 1}
    orden = f'source "{RESPUESTAS_SH}"; for v in ${{!SALIDA_@}}; do echo "${{!v}}"; done'
    proc = subprocess.run(["bash", "-c", orden], capture_output=True, text=True,
                          env=_entorno_limpio(), timeout=30, check=False)
    en_codigo = {int(x) for x in proc.stdout.split()}
    assert en_espec == {2, 20, 30, 31, 32, 33, 34, 35}
    assert en_codigo == en_espec
