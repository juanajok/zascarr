"""BL-UX24: Deseados, la acción primero. Una prueba por criterio, escritas ANTES del código.

Contrato: `docs/design/especificacion-BL-UX24.md` (decisiones A1, B1 y C1, aprobadas el 2026-12-23).
"""
from __future__ import annotations

import re
from uuid import uuid4

import pytest

from tests.test_web_wishlist import (
    FakeExecResult,
    FakeSession,
    _accepted,
    make_wishlist_item,
    use_fake_session,
)
from zascarr.models import ComicTradition, Series, WishlistStatus
from zascarr.services import orchestrator as o
from zascarr.services.causa_deseo import causa_de_motivo

FRASE = "Eres responsable de tener derecho a lo que pidas aquí. Aviso legal."
BUSCABLES = [WishlistStatus.WANTED, WishlistStatus.FAILED]


def _texto(html: str) -> str:
    return re.sub(r"\s+([.,;])", r"\1", " ".join(re.sub(r"<[^>]+>", " ", html).split()))


def _pagina(*filas, aceptado: bool = True) -> str:
    items = []
    for i, (estado, motivo) in enumerate(filas):
        serie = Series(id=uuid4(), title=f"Sandman {i}", tradition=ComicTradition.AMERICAN)
        item = make_wishlist_item(serie, status=estado)
        item.series, item.issue, item.last_error = serie, None, motivo
        items.append(item)
    cola = [FakeExecResult(items), _accepted() if aceptado else FakeExecResult([])]
    with use_fake_session(FakeSession(exec_queue=cola)) as client:
        r = client.get("/ui/wishlist")
    assert r.status_code == 200
    return r.text


def _estado(html: str) -> str:
    """El contenedor de estado de la única fila, con sus acciones."""
    inicio = html.index('<div class="wishlist-estado"')
    return html[inicio:html.index('class="candidatos-wishlist"')]


def _detalle(html: str) -> tuple[str, str, str]:
    """(atributos, summary, contenido) del desplegable de la fila."""
    m = re.search(r"<details([^>]*data-causa=[^>]*)>\s*<summary>(.*?)</summary>(.*?)</details>",
                  html, re.S)
    assert m, "la fila no tiene un desplegable con su causa"
    return m.group(1), m.group(2), m.group(3)


# ── R1. El aviso ────────────────────────────────────────────────────────────────────────────────

def test_ux24_aceptado_una_frase_con_enlace():
    t = _pagina()
    m = re.search(r'<p class="legal-notice">(.*?)</p>', t, re.S)
    assert m and _texto(m.group(1)) == FRASE
    assert '<a href="/legal">Aviso legal</a>' in m.group(1)
    assert "Uso responsable" not in t and "Aviso legal pendiente" not in t
    antes = t[:m.start()]
    assert antes.count("<details") == antes.count("</details>")      # visible, nunca plegada
    assert m.start() < t.index('id="q-deseados"')


def test_la_ayuda_de_deseados_menciona_blog_rss():
    t = _texto(_pagina())
    assert "blogs/RSS" in t


def test_ux24_sin_aceptar_el_aviso_no_cambia():
    t = _pagina(aceptado=False)
    v = _texto(t)
    assert ("Aviso legal pendiente. Las búsquedas automáticas están en pausa hasta que lo aceptes. "
            "Aceptarlo ahora.") in v
    assert ("Uso responsable. Añadir una serie aquí puede disparar búsquedas y descargas a "
            "través de las integraciones que actives. Eres responsable de verificar que tienes "
            "derecho a acceder al contenido que solicites. Aviso legal.") in v
    assert FRASE not in v


# ── R2. Una línea de estado por fila ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("estado", BUSCABLES)
def test_ux24_una_sola_etiqueta_por_fila(estado):
    fila = _estado(_pagina((estado, o.MOTIVO_SIN_RESULTADOS)))
    assert len(re.findall(r'<span class="chip', fila)) == 1
    assert "Última búsqueda: sin resultados" in _detalle(fila)[1]
    assert "Por buscar" not in fila


@pytest.mark.parametrize("motivo", [o.MOTIVO_SIN_RESULTADOS, o.MOTIVO_TRANSMISSION_INACCESIBLE,
                                    o.MOTIVO_FORO_ESPERA, o.MOTIVO_ELIGE_TU, o.MOTIVO_SIN_FUENTE])
def test_ux24_el_detalle_no_pierde_nada(motivo):
    causa = causa_de_motivo(motivo)
    _, _, dentro = _detalle(_pagina((WishlistStatus.WANTED, motivo)))
    v = _texto(dentro)
    assert motivo in v and causa.accion in v
    if causa.destino:
        assert f'<a href="{causa.destino}">{causa.enlace}</a>' in dentro
    else:
        assert "<a " not in dentro


@pytest.mark.parametrize(("motivo", "abierto"), [
    (o.MOTIVO_SIN_FUENTE, True), (o.MOTIVO_TRANSMISSION_INACCESIBLE, True),
    (o.MOTIVO_ELIGE_TU, True), (o.MOTIVO_SIN_RESULTADOS, False), (o.MOTIVO_FORO_ESPERA, False)])
def test_ux24_abierto_solo_si_pide_algo(motivo, abierto):
    atributos, _, _ = _detalle(_pagina((WishlistStatus.WANTED, motivo)))
    assert bool(re.search(r"\sopen(?=\s|$)", atributos)) is abierto


@pytest.mark.parametrize(("estado", "motivo", "etiqueta"), [
    (WishlistStatus.WANTED, None, "Por buscar"),
    (WishlistStatus.FAILED, "Texto que ZascArr no conoce", "Sin resultados"),
    (WishlistStatus.DOWNLOADING, o.MOTIVO_SIN_RESULTADOS, "Descargando…"),
    (WishlistStatus.SEARCHING, None, "Buscando…")])
def test_ux24_los_demas_estados_no_cambian(estado, motivo, etiqueta):
    t = _pagina((estado, motivo))
    fila = t[t.index('<div class="wishlist-estado"'):t.index('src="/static/wishlist-tanda.js"')]
    assert "<details" not in fila
    assert etiqueta in _texto(fila)
    if motivo:
        assert f'<span class="wishlist-motivo" title="{motivo}">{motivo}</span>' in fila
    if causa_de_motivo(motivo):
        assert '<span class="wishlist-causa" data-causa="sin_resultados">' in fila


def test_ux24_el_desplegable_nombra_la_serie():
    _, resumen, _ = _detalle(_pagina((WishlistStatus.WANTED, o.MOTIVO_SIN_RESULTADOS)))
    assert '<span class="sr"> — detalles de Sandman 0</span>' in resumen


def test_ux24_las_acciones_no_cambian():
    fila = _estado(_pagina((WishlistStatus.FAILED, o.MOTIVO_SIN_RESULTADOS)))
    fuera = fila[fila.index("</details>"):]
    orden = [fuera.index(x) for x in ('class="btn-reintentar"', 'class="btn-buscar-ahora"',
                                      'class="btn-ignorar"')]
    assert orden == sorted(orden)                                     # las tres, a la vista (B1)
    for contrato in ('/reintentar"', '/buscar-ahora"', '/quitar"', 'hx-swap="outerHTML"',
                     "¿Quitar «Sandman 0» de Deseados? No se descarga ni se borra nada.",
                     'aria-label="Reintentar la búsqueda de Sandman 0"',
                     'aria-label="Buscar ahora Sandman 0"',
                     'aria-label="Quitar Sandman 0 de Deseados"'):
        assert contrato in fuera


# ── R3. Por qué hasta 8 ─────────────────────────────────────────────────────────────────────────

def test_ux24_explica_el_tope_solo_si_hace_falta(monkeypatch):
    buscable = (WishlistStatus.WANTED, None)
    descargando = (WishlistStatus.DOWNLOADING, None)
    con_nueve = _pagina(*[buscable] * 9)
    assert ("Se buscan uno tras otro y cada uno puede tardar hasta 2 minutos; por eso, 8 como "
            "máximo por tanda.") in _texto(con_nueve)
    ident = re.search(r'<button[^>]*id="marcar-lote"[^>]*aria-describedby="([^"]+)"', con_nueve)
    assert ident and f'id="{ident.group(1)}"' in con_nueve

    con_ocho = _pagina(*[buscable] * 8, descargando)                  # solo cuentan los buscables
    assert "Se buscan uno tras otro" not in con_ocho
    assert "aria-describedby" not in con_ocho[con_ocho.index('id="marcar-lote"'):][:80]

    monkeypatch.setattr("zascarr.web.wishlist.MAX_LOTE", 5)
    assert "por eso, 5 como máximo por tanda." in _texto(_pagina(*[buscable] * 6))
