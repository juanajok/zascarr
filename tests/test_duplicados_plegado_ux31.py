"""BL-UX31: Duplicados enseña primero lo que pide una decisión.

Las ediciones distintas del mismo número son informativas: van plegadas, al final y con su total."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_web_auditoria import FakeExecResult, FakeSession, informe_falso, use_fake_session

EDICIONES = "El mismo número, en dos ediciones"
IDENTICOS = "El mismo tebeo, dos veces"


def _obras(n: int) -> list[dict]:
    return [{"obra": f"serie {i} #1", "rutas": [f"/a/{i}.cbr", f"/b/{i}.cbz"]} for i in range(n)]


def _identicos(n: int) -> list[dict]:
    return [{"sha256": f"{i:064d}", "size_bytes": 10, "rutas": [f"/a/{i}.cbz", f"/b/{i}.cbz"]}
            for i in range(n)]


def _pagina(*, contadores: dict | None = None, **extra) -> str:
    informe = informe_falso(**extra)
    for nombre, valor in (contadores or {}).items():
        setattr(informe, nombre, valor)
    with use_fake_session(FakeSession([FakeExecResult(informe)])) as client:
        r = client.get("/ui/auditoria")
    assert r.status_code == 200
    return r.text


def _bloque(pagina: str, titulo: str) -> str:
    """La sección del informe que lleva ese título, entera."""
    return next(b for b in re.findall(r'<section class="audit-block">.*?</section>', pagina, re.S)
                if titulo in b)


def _cifra(bloque: str) -> str:
    return re.search(r'<span class="audit-count">\s*(.*?)\s*</span>', bloque, re.S).group(1)


# ── Criterio 1: plegado, con título, cifra y explicación a la vista ────────────────────


def test_las_ediciones_van_plegadas_con_titulo_y_explicacion_a_la_vista():
    bloque = _bloque(_pagina(misma_obra=_obras(3)), EDICIONES)
    assert bloque.count("<details") == 1
    a_la_vista, plegado = bloque.split("<details", 1)
    assert not re.match(r"[^>]*\bopen\b", plegado)
    assert _cifra(a_la_vista) == "3"
    assert "Puede que los quieras los dos" in a_la_vista
    assert "audit-item" not in a_la_vista
    assert plegado.count('class="audit-item"') == 3
    assert "/a/2.cbr" in plegado


@pytest.mark.parametrize(("guardados", "total", "texto"), [
    (1, 1, "Ver el número"),
    (3, 3, "Ver los 3 números"),
    (200, 202, "Ver los primeros 200 de 202"),
])
def test_el_desplegable_dice_cuantos_ensena(guardados, total, texto):
    bloque = _bloque(_pagina(misma_obra=_obras(guardados), contadores={"unsorted_count": total}),
                     EDICIONES)
    assert re.search(r"<summary>\s*(.*?)\s*</summary>", bloque, re.S).group(1) == texto


# ── Criterio 2: al final del informe ───────────────────────────────────────────────────


def test_las_ediciones_van_al_final_del_informe():
    pagina = _pagina(
        misma_obra=_obras(1), mismo_contenido=_identicos(1),
        carpetas_repetidas=[{"ruta_a": "/a", "ruta_b": "/b", "comunes": 2,
                             "solo_en_a": 0, "solo_en_b": 0}],
        carpetas_vacias=[{"ruta": "/v", "subcarpetas": 0}],
        no_reconocidos=[{"ruta": "/x.pdf", "motivo": "No es un tebeo."}])
    titulos = ["Carpetas repetidas", IDENTICOS, "Carpetas sin ningún tebeo",
               "Archivos que ZascArr no reconoce", EDICIONES]
    sitios = [pagina.index(t) for t in titulos]
    assert sitios == sorted(sitios)


# ── Criterio 3: la cifra es el total, no los casos guardados ───────────────────────────


def test_la_cifra_es_el_total_y_no_los_guardados():
    pagina = _pagina(misma_obra=_obras(200), mismo_contenido=_identicos(200), truncado=True,
                     contadores={"unsorted_count": 202, "duplicate_count": 310})
    assert _cifra(_bloque(pagina, EDICIONES)) == "202"
    assert _cifra(_bloque(pagina, IDENTICOS)) == "310"


@pytest.mark.parametrize("contadores", [
    {},
    {"unsorted_count": None, "duplicate_count": None},
    {"unsorted_count": 0, "duplicate_count": 0},
])
def test_sin_total_guardado_cuenta_la_lista(contadores):
    pagina = _pagina(misma_obra=_obras(3), mismo_contenido=_identicos(2), contadores=contadores)
    assert _cifra(_bloque(pagina, EDICIONES)) == "3"
    assert _cifra(_bloque(pagina, IDENTICOS)) == "2"
    assert "Ver los 3 números" in pagina


# ── Criterio 4: el informe dice de cuándo es ───────────────────────────────────────────


def test_el_informe_dice_su_fecha():
    texto = " ".join(re.sub(r"<[^>]+>", "", _pagina()).split())
    assert "Se han mirado 42 tebeos del disco el 25 de septiembre de 2026." in texto


# ── Criterio 5: la ruta de la cuarentena se parte dentro de su caja ────────────────────


def test_la_ruta_de_la_cuarentena_se_parte():
    css = re.sub(r"/\*.*?\*/", "", Path("src/zascarr/static/web.css").read_text(encoding="utf-8"),
                 flags=re.S)
    reglas = [d for s, d in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
              if ".audit-block code" in [x.strip() for x in s.split(",")]]
    assert any("overflow-wrap: anywhere" in d for d in reglas)
    plantilla = Path("src/zascarr/web/templates/_duplicados.html").read_text(encoding="utf-8")
    assert re.search(r'<section class="audit-block[^"]*"', plantilla)
    assert "<code>{{ duplicados.cuarentena.ruta | ruta_visible }}</code>" in plantilla
