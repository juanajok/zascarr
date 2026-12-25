# ruff: noqa: E501
"""BL-IA07: variantes del mensaje de sistema («4», «5a», «5b») y comparación controlada.

Especificación: `docs/design/especificacion-BL-IA07.md` §3 y §4 (P1–P8, P11–P14). Sin proveedor: solo
se construyen mensajes; lo que el modelo responde se mide en los experimentos (§5).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.test_ia_mensaje import _datos, _entrada, _resultado, _serie
from zascarr.services import ia_mensaje as m

RAIZ = Path(__file__).resolve().parents[1]
SPEC7 = (RAIZ / "docs/design/especificacion-BL-IA07.md").read_text("utf-8")
SPEC6 = (RAIZ / "docs/design/especificacion-BL-IA06.md").read_text("utf-8")
TAREAS = ("elegir_edicion", "encontrar_edicion", "identificar_numero")


def _bloques(texto: str) -> list[str]:
    """Los bloques ```text de un trozo de la especificación, sin el salto final."""
    return [b.rstrip("\n") for b in re.findall(r"```text\n(.*?)```", texto, flags=re.S)]


def _seccion(spec: str, desde: str, hasta: str) -> str:
    return spec.split(desde, 1)[1].split(hasta, 1)[0]


SALIDA = _bloques(_seccion(SPEC7, "**SALIDA común.**", "El analizador de respuestas"))[0]
CINCO_A = _bloques(_seccion(SPEC7, "### 3.2 Variante «5a»", "### 3.3"))[0]
COMUN_5B, TAREA_5B = _bloques(_seccion(SPEC7, "### 3.3 Variante «5b»", "### 3.4"))[:2]


def _tarea_5b(tarea: str) -> str:
    """El bloque de una tarea dentro del bloque TAREA de la especificación."""
    partes = re.split(r"^\[(\w+)\]\n", TAREA_5B, flags=re.M)
    return dict(zip(partes[1::2], (p.strip("\n") for p in partes[2::2]), strict=True))[tarea]


# ── P1, P2, P3 ───────────────────────────────────────────────────────────────────────────────────


def test_p1_ia07_la_version_4_sigue_siendo_la_de_bl_ia06_y_es_la_de_produccion():
    texto = _bloques(_seccion(SPEC6, "### 3.1 C1", "### 3.2"))[0]
    assert m.VERSION_PROMPT == "4"
    assert texto == m.PROMPT_SISTEMA
    assert all(m.prompt_sistema("4", t) == texto for t in TAREAS)


def test_p2_ia07_5a_y_5b_son_los_textos_de_la_especificacion():
    for tarea in TAREAS:
        assert m.prompt_sistema("5a", tarea) == CINCO_A + "\n\n" + SALIDA
        assert m.prompt_sistema("5b", tarea) == COMUN_5B + "\n\n" + _tarea_5b(tarea) + "\n\n" + SALIDA


def test_p3_ia07_5b_elige_la_tarea_y_comparte_comun_y_salida():
    textos = {t: m.prompt_sistema("5b", t) for t in TAREAS}
    assert len(set(textos.values())) == 3
    for t, texto in textos.items():
        assert texto.startswith(COMUN_5B) and texto.endswith(SALIDA)
        assert _tarea_5b(t) in texto
        assert not [o for o in TAREAS if o != t and _tarea_5b(o) in texto]
    # «5a» no depende de la tarea.
    assert len({m.prompt_sistema("5a", t) for t in TAREAS}) == 1


# ── P4, P5, P6 ───────────────────────────────────────────────────────────────────────────────────


def test_p4_ia07_version_o_tarea_desconocida_es_un_error_y_no_cae_a_otra():
    with pytest.raises(ValueError):
        m.prompt_sistema("6", "elegir_edicion")
    with pytest.raises(ValueError):
        m.prompt_sistema("5b", "otra_tarea")
    with pytest.raises(ValueError):
        _construir_v(entrada=_entrada(m), version="6")


def _construir_v(entrada, *, version=None, version_recorte=None, fichas=(), consultas=()):
    kw = {k: v for k, v in (("version", version), ("version_recorte", version_recorte)) if v is not None}
    return m.construir_mensaje(entrada, list(fichas), list(consultas), 2, modelo="modelo-de-prueba",
                               valores=frozenset(), **kw)


def _sistema(mensaje) -> str:
    return json.loads(mensaje.cuerpo)["messages"][0]["content"]


def test_p5_ia07_sin_version_se_usa_la_4():
    entrada = _entrada(m)
    por_defecto, explicita = _construir_v(entrada), _construir_v(entrada, version="4")
    assert por_defecto.cuerpo == explicita.cuerpo
    assert _sistema(por_defecto) == m.PROMPT_SISTEMA


@pytest.mark.parametrize("version", ["4", "5a", "5b"])
def test_p6_ia07_el_cuerpo_conserva_claves_y_limites_con_cualquier_version(version):
    for tarea in TAREAS:
        mensaje = _construir_v(_entrada(m, tarea=tarea), version=version)
        cuerpo, datos = _datos(mensaje)
        assert set(cuerpo) == {"model", "messages", "response_format", "max_tokens", "temperature"}
        assert cuerpo["max_tokens"] == 8000 and cuerpo["temperature"] == 0
        assert [x["role"] for x in cuerpo["messages"]] == ["system", "user"]
        assert cuerpo["messages"][0]["content"] == m.prompt_sistema(version, tarea)
        assert set(datos) <= {"pendiente", "tarea", "fichas", "catalogo", "consultas_hechas", "presupuesto"}
        assert len(mensaje.cuerpo) <= m.TOPE_BYTES


def test_p6_ia07_con_datos_pequenos_los_datos_son_los_mismos_en_las_tres_versiones():
    entrada = _entrada(m, tarea="identificar_numero", catalogo=[_serie(m)])
    datos = [_datos(_construir_v(entrada, version=v))[1] for v in ("4", "5a", "5b")]
    assert datos[0] == datos[1] == datos[2]


# ── P7 ───────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("version", ["5a", "5b"])
def test_p7_ia07_los_textos_no_llevan_rutas_credenciales_ni_datos_de_la_biblioteca(version):
    for tarea in TAREAS:
        texto = m.prompt_sistema(version, tarea)
        assert not re.search(r"/(media|home|mnt|tmp)/", texto)
        assert not re.search(r"(?i)api[_ ]?key|password|contraseña|token[ :=]|sk-[A-Za-z0-9]", texto)
        assert not re.search(r"\.(cbz|cbr|pdf|epub)\b", texto)
        assert "juanjo" not in texto.lower() and "zascarr" not in texto.lower()


# ── P8 ───────────────────────────────────────────────────────────────────────────────────────────


def test_p8_ia07_la_reserva_se_calcula_sobre_los_bytes_de_cada_variante():
    from decimal import Decimal
    from types import SimpleNamespace

    from zascarr.services import ia_coste

    ajustes = SimpleNamespace(ia_modo_coste="por_uso", ia_tarifa_entrada_eur_mtok="1",
                              ia_tarifa_salida_eur_mtok="2", ia_peticiones_mes=0)
    entrada = _entrada(m, tarea="identificar_numero", catalogo=[_serie(m)])
    pares = []
    for version in ("4", "5b", "5a"):
        cuerpo = _construir_v(entrada, version=version).cuerpo
        esperada = (Decimal(len(cuerpo)) * 1 + 8000 * 2) / 1_000_000
        eur = ia_coste.estimar(cuerpo, settings=ajustes).eur
        assert eur == esperada.quantize(Decimal("0.0001"), "ROUND_CEILING")
        pares.append((len(cuerpo), eur))
    # Más bytes nunca reservan menos: la reserva sigue al cuerpo, no a la versión.
    pares.sort()
    assert [e for _, e in pares] == sorted(e for _, e in pares)


# ── P11, P12: comparación justa ──────────────────────────────────────────────────────────────────


def _entrada_que_obliga_a_recortar():
    series = [_serie(m, sid=f"S{i}", titulo=f"Serie {i}", numeros=tuple(f"{n:06d}" for n in range(1, 501)))
              for i in range(20)]
    fichas = [m.Ficha.desde_resultado(_resultado(ident=str(i), titulo=f"Ficha {i}", description=None))
              for i in range(40)]
    return _entrada(m, tarea="identificar_numero", catalogo=series), fichas


def test_p11_ia07_con_version_recorte_las_tres_versiones_envian_los_mismos_datos_aunque_haya_recorte():
    entrada, fichas = _entrada_que_obliga_a_recortar()
    mensajes = {v: _construir_v(entrada, version=v, version_recorte="5a", fichas=fichas) for v in ("4", "5a", "5b")}
    assert mensajes["4"].recortado
    huellas = {mm.huella_datos for mm in mensajes.values()}
    assert len(huellas) == 1 and len(next(iter(huellas))) == 64
    assert len({(mm.n_fichas, mm.n_numeros) for mm in mensajes.values()}) == 1
    assert len({json.dumps(_datos(mm)[1], sort_keys=True) for mm in mensajes.values()}) == 1
    assert all(len(mm.cuerpo) <= m.TOPE_BYTES for mm in mensajes.values())


def test_p12_ia07_sin_version_recorte_el_recorte_natural_de_cada_version_es_medible():
    entrada, fichas = _entrada_que_obliga_a_recortar()
    cuatro = _construir_v(entrada, version="4", fichas=fichas)
    cinco_a = _construir_v(entrada, version="5a", fichas=fichas)
    assert cinco_a.n_numeros < cuatro.n_numeros              # el sistema más largo deja menos sitio
    assert cinco_a.huella_datos != cuatro.huella_datos
    assert cuatro.recortado and cinco_a.recortado
    _, datos = _datos(cinco_a)
    assert sum(len(c.get("numeros", ())) for c in datos["catalogo"]) == cinco_a.n_numeros
    assert len(datos["fichas"]) == cinco_a.n_fichas


def test_p11_ia07_la_huella_no_lleva_contenido_y_depende_solo_de_los_datos():
    entrada = _entrada(m, catalogo=[_serie(m)])
    uno, otro = _construir_v(entrada, version="5a"), _construir_v(entrada, version="5b")
    assert uno.huella_datos == otro.huella_datos and re.fullmatch(r"[0-9a-f]{64}", uno.huella_datos)
    assert "Spirou" not in uno.huella_datos


# ── P13, P14 ─────────────────────────────────────────────────────────────────────────────────────

GARANTIAS = {
    "G1": ("información de terceros no fiable",),
    "G2": ("una sola evidencia",),
    "G3": ("obra", "entrega", "copia"),
    "G4": ("pista positiva",),
    "G5": ("Un campo ausente",),
    "G6": ("consulta o abstente",),
}


@pytest.mark.parametrize("version", ["5a", "5b"])
def test_p13_ia07_las_seis_garantias_estan_en_cada_variante_y_en_cada_tarea(version):
    for tarea in TAREAS:
        texto = m.prompt_sistema(version, tarea)
        faltan = {g: [f for f in frases if f not in texto] for g, frases in GARANTIAS.items()}
        assert not {g: f for g, f in faltan.items() if f}, (version, tarea)


def test_p13_ia07_la_tabla_de_garantias_de_la_especificacion_son_las_de_la_prueba():
    tabla = _seccion(SPEC7, "### 3.4", "### 3.5")
    assert sorted(re.findall(r"\| (G\d) \|", tabla)) == sorted(GARANTIAS)


def test_p14_ia07_la_regla_de_traducciones_es_literal_y_la_salida_es_la_misma():
    d1 = re.search(r"^  > (Una traducción publicada.*)$", SPEC7, flags=re.M).group(1)
    assert d1.startswith("Una traducción publicada constituye una edición propia.")
    for version in ("5a", "5b"):
        for tarea in TAREAS:
            texto = m.prompt_sistema(version, tarea)
            assert d1 in texto
            assert texto.endswith(SALIDA)
