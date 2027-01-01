"""Guardarraíl contra el fallo de arranque observado en UXLab (2026-11-23)."""
from pathlib import Path


def test_seed_invoca_el_cli_de_alembic():
    compose = (Path(__file__).resolve().parents[1]
               / "uxlab" / "compose.uxlab.yml").read_text(encoding="utf-8")
    # El paquete alembic no implementa __main__: "python -m alembic" termina con exit 1.
    assert "alembic upgrade head && python /uxlab/seed.py" in compose
    assert "python -m alembic" not in compose


def test_run_no_reejecuta_seed():
    run = (Path(__file__).resolve().parents[1] / "uxlab" / "run.sh").read_text(encoding="utf-8")
    assert "dc run --build --rm --no-deps tests" in run


def test_imagen_de_playwright_coincide_con_el_paquete():
    import json
    raiz = Path(__file__).resolve().parents[1]
    version = json.loads((raiz / "uxlab" / "package.json").read_text())["devDependencies"]["@playwright/test"]
    dockerfile = (raiz / "uxlab" / "Dockerfile").read_text()
    assert f"mcr.microsoft.com/playwright:v{version}-noble" in dockerfile


#: Algunos dominios que Chromium solo abre por HTTPS (lista HSTS precargada). Una máquina que se
#: llame igual que el dominio cae en la regla: con Playwright 1.66, `http://app:8000` da
#: ERR_SSL_PROTOCOL_ERROR.
_SOLO_HTTPS = {"app", "dev", "page", "new", "day", "foo", "zip", "mov"}


def test_el_navegador_no_abre_la_aplicacion_con_un_nombre_que_obliga_a_https():
    import re
    uxlab = Path(__file__).resolve().parents[1] / "uxlab"
    ficheros = [f for patron in ("*.yml", "*.ts", "agents/*.mjs", "nav320/*.mjs")
                for f in uxlab.glob(patron)]
    maquinas = {(f.name, m) for f in ficheros
                for m in re.findall(r"http://([a-z0-9.-]+):\d+", f.read_text(encoding="utf-8"))}
    assert {"compose.uxlab.yml", "compose.agents.yml", "session.mjs"} <= {f for f, _ in maquinas}
    assert [x for x in sorted(maquinas) if x[1].rsplit(".", 1)[-1] in _SOLO_HTTPS] == []


def test_el_nombre_que_abre_el_navegador_existe_en_la_red_y_la_aplicacion_lo_acepta():
    import re
    compose = (Path(__file__).resolve().parents[1]
               / "uxlab" / "compose.uxlab.yml").read_text(encoding="utf-8")
    nombre = re.search(r"BASE_URL: http://([a-z0-9.-]+):8000", compose).group(1)
    assert f"aliases: [{nombre}]" in compose
    assert f"ALLOWED_HOSTS: {nombre}\n" in compose


def test_las_pruebas_de_interfaz_esperan_a_que_la_aplicacion_este_lista():
    """`run --no-deps` no espera a nadie: con las imágenes ya hechas, la primera prueba llegaba
    antes que la aplicación."""
    run = (Path(__file__).resolve().parents[1] / "uxlab" / "run.sh").read_text(encoding="utf-8")
    assert "dc up -d --build --wait app" in run
