# ruff: noqa: E501
"""Biblioteca: barra única, contador OOB, panel y limpiar (rebanada 1)."""
from __future__ import annotations

import re
from uuid import uuid4

from fastapi.testclient import TestClient

from tests.test_web_library import (
    FakeExecResult,
    FakeSession,
    make_series,
    override_get_db,
)
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import Publisher


def _index(path="/ui/biblioteca"):
    editorial = Publisher(id=uuid4(), name="Bruguera")
    if path.startswith("/ui/biblioteca/resultados"):
        cola = [FakeExecResult(2),
                FakeExecResult([make_series("Alfa"), make_series("Beta")])]
    else:
        cola = [FakeExecResult([editorial]), FakeExecResult(2),
                FakeExecResult([make_series("Alfa"), make_series("Beta")])]
    session = FakeSession(cola)
    app.dependency_overrides[get_db] = override_get_db(session)
    try:
        client = TestClient(app, base_url="http://localhost",
                            headers={"Origin": "http://localhost"})
        return client.get(path).text
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_barra_unica_con_busqueda_acciones_y_panel():
    html = _index()
    assert "barra-buscar" not in html  # no existe una segunda barra de búsqueda
    assert 'class="barra-busqueda"' in html
    assert 'class="barra-acciones"' in html
    assert 'id="panel-filtros"' in html
    assert 'id="f-orden"' in html
    assert 'barra-vista-grupo' in html
    assert "Buscar por título" in html


def test_panel_tiene_labels_visibles_y_los_siete_filtros():
    html = _index()
    panel = html[html.index('id="panel-filtros"'):]
    panel = panel[:panel.index("</details>")]
    for etiqueta, campo in (
        ("Tradición", "f-tradition"), ("Editorial", "f-publisher"),
        ("Lectura", "f-leido"), ("Personaje", "f-personaje"),
        ("Saga", "f-saga"), ("Autor", "f-autor"), ("Idioma", "f-idioma"),
        ("Género", "f-genero"),
        ("Edición", "f-edicion"), ("Desde el año", "f-anio-desde"),
        ("Hasta el año", "f-anio-hasta"), ("Etiquetas", "f-etiquetas"),
    ):
        assert f'<label for="{campo}">{etiqueta}</label>' in panel
    assert "<noscript>" in panel and "Aplicar filtros" in panel


def test_idioma_seleccion_legible_y_desconocidos_en_resultados():
    html = _index(path="/ui/biblioteca?idioma=es")
    assert '<option value="es" selected>Español</option>' in html
    assert "Idioma: Español" in html
    assert "Idioma no indicado" in html


def test_idioma_conserva_codigos_de_busquedas_existentes():
    html = _index(path="/ui/biblioteca?idioma=ca")
    assert '<option value="ca" selected>ca</option>' in html


def test_fragmento_actualiza_contador_y_cuenta_por_oob():
    html = _index(path="/ui/biblioteca/resultados?tradition=tebeo&orden=reciente")
    assert 'id="contador-texto" hx-swap-oob="true"' in html
    assert "2 series" in html
    assert "2 series coinciden con estos filtros." in html
    assert 'id="cuenta-filtros" hx-swap-oob="true">Filtros (1)' in html
    assert 'id="control-vista"' in html
    control = html[html.index('id="control-vista"'):]
    control = control[:control.index("</a>")]
    assert 'hx-swap-oob="true"' in control
    assert 'id="filtros-campos" class="barra-panel-campos" hx-swap-oob="true"' in html


def test_cuenta_de_filtros_no_incluye_busqueda_orden_ni_vista():
    html = _index(path="/ui/biblioteca?q=alfa&tradition=tebeo&orden=reciente&vista=lista")
    assert "Filtros (2)" in html


def test_limpiar_filtros_conserva_orden_y_vista():
    html = _index(path="/ui/biblioteca?tradition=tebeo&orden=reciente&vista=lista")
    assert 'href="/ui/biblioteca?orden=reciente&amp;vista=lista&amp;page=1"' in html
    assert "Limpiar filtros" in html


def test_css_de_barra_compacta_y_44_px():
    from pathlib import Path
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert ".barra-biblioteca {" in css
    assert "border: var(--border-panel) solid var(--ink);" in css
    assert "background: var(--paper-2);" in css
    assert ".barra-busqueda { flex: 1 1 320px; max-width: 560px;" in css
    assert ".barra-acciones { display: flex; flex-wrap: wrap; align-items: center;" in css
    assert "margin-left: auto;" in css
    assert ".barra-acciones > * { min-height: 44px; }" in css
    assert "min-height: 44px" in css
    assert "max-height: calc(100dvh - 8.5rem)" in css


def test_panel_conserva_los_tres_buscadores_y_sus_endpoints():
    html = _index()
    panel = html[html.index('id="panel-filtros"'):]
    panel = panel[:panel.index("</details>")]
    assert 'hx-get="/ui/biblioteca/etiquetas/sugerir"' in panel
    assert 'hx-target="#sugerencias-etiquetas"' in panel
    assert 'hx-get="/ui/biblioteca/buscar-personaje"' in panel
    assert 'hx-target="#resultados-personaje"' in panel
    assert 'hx-get="/ui/biblioteca/buscar-saga"' in panel
    assert 'hx-target="#resultados-saga"' in panel
    assert 'hx-get="/ui/biblioteca/buscar-autor"' in panel
    assert 'hx-target="#resultados-autor"' in panel
    assert 'hx-include="#filtros"' in panel
    assert 'aria-live="polite"' in panel


def test_abrir_el_panel_es_nativo_y_no_roba_el_foco():
    html = _index()
    panel = html[html.index('id="panel-filtros"'):]
    panel = panel[:panel.index("</details>")]
    assert "<summary" in panel
    assert 'aria-controls="filtros-campos"' in panel
    assert "autofocus" not in panel
    assert "onclick=" not in panel and "hx-confirm" not in panel


def test_oob_incluye_campos_del_panel_para_no_resucitar_filtros():
    html = _index(path="/ui/biblioteca/resultados?quitar=todos&tradicion=&orden=reciente&vista=lista")
    assert 'id="filtros-campos" class="barra-panel-campos" hx-swap-oob="true"' in html
    for campo in ("f-tradition", "f-leido", "f-personaje", "f-saga", "f-etiquetas"):
        assert f'id="{campo}"' in html
    assert 'id="f-publisher"' not in html  # 0 editoriales y sin filtro activo: no resucita
    assert 'id="control-vista"' in html
    control = html[html.index('id="control-vista"'):]
    control = control[:control.index("</a>")]
    assert 'hx-swap-oob="true"' in control


def test_formulario_conserva_vista_y_no_revierte_a_tarjetas():
    html = _index(path="/ui/biblioteca?vista=lista&orden=reciente")
    assert '<input type="hidden" id="f-vista" name="vista" value="lista">' in html
    assert "value=\"reciente\" selected" in html


def test_css_objetivos_tactiles_y_panel_ancho_completo():
    from pathlib import Path
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert ".barra-busqueda input[type=\"search\"] { width: 100%; min-height: 44px; }" in css
    assert ".barra-panel-campos .series-results a { min-height: 44px;" in css
    assert ".faceta-etiqueta a { font-size: var(--text-secundario); min-height: 44px;" in css
    bloque_quitar = css.split(".quitar-filtro {", 1)[1].split("}", 1)[0]
    assert "min-height: 44px" in bloque_quitar and "min-width: 44px" in bloque_quitar
    assert ".barra-panel { min-width: 0; position: relative; }" in css
    assert ".barra-panel-campos {" in css
    assert "top: calc(100% + 8px);" in css and "right: 0;" in css
    assert "max-height: calc(100dvh - 8.5rem)" in css
    assert ".barra-biblioteca .barra-panel-campos select" in css
    assert "max-width: none; width: 100%;" in css


def test_flujo_vista_lista_cambiar_orden_conserva_vista():
    # Fragmento tras cambiar de vista: el hidden y el control se actualizan por OOB.
    fragmento = _index(path="/ui/biblioteca/resultados?vista=lista&orden=reciente")
    assert '<input type="hidden" id="f-vista" name="vista" value="lista" hx-swap-oob="true">' in fragmento
    assert 'id="control-vista"' in fragmento
    # Página completa equivalente: el form lleva vista=lista.
    pagina = _index(path="/ui/biblioteca?vista=lista&orden=reciente")
    assert '<input type="hidden" id="f-vista" name="vista" value="lista">' in pagina


def test_css_panel_filtros_en_tablet_usa_hoja_dentro_de_la_pantalla():
    """Regresión #1125: entre 641 y 900 px el panel no puede anclarse al botón y salirse por la izquierda."""
    from pathlib import Path
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert "@media (min-width: 901px) {\n  .barra-panel-campos" in css
    bloque = css.split("@media (max-width: 900px)", 1)[1].split("@media (max-width: 640px)", 1)[0]
    assert ".barra-panel-campos" in bloque
    assert "position: fixed" in bloque
    assert "left: var(--space-2)" in bloque and "right: var(--space-2)" in bloque
    assert "bottom: calc(64px + env(safe-area-inset-bottom, 0px))" in bloque
    assert "width: auto" in bloque and "max-width: none" in bloque
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in bloque


def test_css_panel_absoluto_tambien_en_movil_y_tactil_ancho():
    from pathlib import Path
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    bloque = css.split("@media (max-width: 640px)", 1)[1].split("@media (max-width: 360px)", 1)[0]
    assert "position: fixed" in bloque and "bottom: 64px" in bloque
    assert "left: 0" in bloque and "right: 0" in bloque
    assert ".faceta-etiqueta a { font-size: var(--text-secundario); min-height: 44px; min-width: 44px;" in css
    assert "min-width: 44px" in css.split(".quitar-filtro {", 1)[1][:200]


def test_flujo_htmx_vista_y_luego_orden_usa_el_hidden_actualizado():
    import re
    # Página inicial (tarjetas) y fragmento al cambiar a lista.
    pagina = _index(path="/ui/biblioteca")
    fragmento = _index(path="/ui/biblioteca/resultados?vista=lista")
    hidden_oob = re.search(r'<input[^>]*id="f-vista"[^>]*hx-swap-oob="true"[^>]*>', fragmento)
    assert hidden_oob is not None
    # htmx sustituye el hidden fuera de #rejilla; simulamos ese paso y comprobamos
    # que el siguiente cambio (orden) envía vista=lista.
    pagina_tras_swap = re.sub(
        r'<input[^>]*id="f-vista"[^>]*>', hidden_oob.group(0), pagina, count=1)
    assert 'id="f-vista" name="vista" value="lista"' in pagina_tras_swap


def test_barra_es_un_panel_con_busqueda_acotada_y_acciones_a_la_derecha():
    from pathlib import Path
    html = _index()
    assert '<form id="filtros" class="barra-biblioteca"' in html
    assert '<div class="barra-busqueda">' in html
    assert '<div class="barra-acciones">' in html
    assert 'class="contador-resumen" role="status"' in html
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert ".barra-biblioteca {" in css and "border: var(--border-panel) solid var(--ink);" in css
    assert "padding: 10px var(--space-3);" in css
    assert "background: var(--paper-2);" in css
    assert ".barra-busqueda { flex: 1 1 320px; max-width: 560px;" in css
    assert ".barra-acciones { display: flex; flex-wrap: wrap; align-items: center;" in css
    assert "margin-left: auto;" in css


def test_summary_es_un_boton_con_chevron_y_estado_abierto():
    from pathlib import Path
    html = _index()
    assert '<summary class="barra-panel-boton"' in html
    assert 'aria-controls="filtros-campos"' in html
    assert 'class="barra-panel-chevron"' in html
    assert "m6 9 6 6 6-6" in html  # chevron-down de Lucide
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert ".barra-panel-boton {" in css
    assert "border: var(--border-chip) solid var(--ink);" in css
    assert "border-radius: var(--radius-pill);" in css
    assert "box-shadow: var(--shadow-ink-sm);" in css
    assert ".barra-panel[open] > .barra-panel-boton { background: var(--ink); color: var(--paper); }" in css


def test_vista_es_segmentada_con_aria_current_y_oob():
    html = _index()
    assert '<div id="control-vista" class="barra-vista barra-vista-grupo" role="group"' in html
    # BL-UX5: el selector de modo también usa barra-vista-opcion; se cuenta solo el de vista.
    vista = html[html.index('id="control-vista"'):]
    vista = vista[:vista.index("</div>")]
    assert vista.count('class="barra-vista-opcion') == 2
    assert 'aria-current="page"' in html
    assert ">Tarjetas</span>" in html and ">Lista</span>" in html
    fragmento = _index(path="/ui/biblioteca/resultados?vista=lista")
    control = fragmento[fragmento.index('id="control-vista"'):]
    control = control[:control.index("</div>")]
    assert 'hx-swap-oob="true"' in control
    assert 'aria-current="page"' in control
    assert "barra-vista-opcion-actual" in control


def test_orden_tiene_etiqueta_visible_y_opciones_cortas():
    html = _index(path="/ui/biblioteca?orden=reciente")
    assert '<label for="f-orden">Orden</label>' in html
    assert 'value="reciente" selected' in html
    for opcion in (">A-Z</option>", ">Z-A</option>", ">Recientes</option>",
                   ">Antiguas</option>", ">Añadidas</option>"):
        assert opcion in html
    assert "Ordenar por</label>" not in html


def test_alturas_44_y_movil_con_contador_y_vista_en_su_fila():
    from pathlib import Path
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    for selector in (".barra-contador {", ".barra-panel-boton {", ".barra-orden select {",
                     ".barra-vista-opcion {"):
        bloque = css.split(selector, 1)[1].split("}", 1)[0]
        assert "min-height: 44px" in bloque, selector
    assert ".barra-acciones > * { min-height: 44px; }" in css
    assert ".contador-resumen { display: none; }" in css
    assert "@media (max-width: 480px)" in css
    bloque = css.split("@media (max-width: 480px)", 1)[1].split("@media (max-width: 360px)", 1)[0]
    assert "display: inline-flex; order: 4;" in bloque
    assert "order: 5; margin-left: auto;" in bloque
    assert ".barra-panel { order: 1; }" in bloque
    assert ".barra-orden { order: 2; }" in bloque
    assert ".contador-resumen { display: none; }" in bloque
    assert ".barra-contador { display: none; }" not in bloque


def test_cabecera_accion_es_boton_y_no_enlace_subrayado():
    from pathlib import Path
    html = _index()
    assert 'class="biblioteca-acciones"' in html
    # BL-UX17: el único botón es «Actualizar la biblioteca» (#1160); lo demás son enlaces, no botones.
    # Botón neutro del sistema de diseño (`.btn.sm`: borde, papel y sombra), no un `ghost` repintado.
    assert html.count('class="btn sm biblioteca-accion"') == 1
    assert "ghost" not in html.split('class="biblioteca-acciones"', 1)[1].split("</div>", 1)[0]
    assert 'href="/ui/mejoras"' in html
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert ".biblioteca-acciones {" in css
    assert ".biblioteca-acciones .biblioteca-accion {" not in css
    assert "display: flex;" in css.split(".biblioteca-acciones {", 1)[1].split("}", 1)[0]
    assert "text-decoration: none;" in css
    assert "grid-template-areas: \"titulo accion\" \"subtitulo subtitulo\";" in css


def test_contador_es_dato_no_boton():
    from pathlib import Path
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    bloque = css.split(".barra-contador {", 1)[1].split("}", 1)[0]
    assert "border:" not in bloque and "background:" not in bloque and "border-radius:" not in bloque
    assert "color: var(--ink-soft);" in bloque
    assert "font-weight: 700;" in bloque
    assert "min-height: 44px;" in bloque
    assert "font-variant-numeric: tabular-nums;" in bloque


def test_chips_son_texto_sin_flecha_y_quitar_es_icono_accesible():
    html = _index(path="/ui/biblioteca?tradition=tebeo")
    assert '<span class="chip filtro-chip">Tradición: Tebeo español</span>' in html
    assert "↑" not in html
    assert 'class="quitar-filtro"' in html
    assert 'aria-label="Quitar filtro: Tradición: Tebeo español"' in html
    assert 'title="Quitar filtro: Tradición: Tebeo español"' in html
    quitar = html[html.index('class="quitar-filtro"'):]
    quitar = quitar[:quitar.index("</a>")]
    assert 'M18 6 6 18' in quitar and ">Quitar<" not in quitar


def test_limpiar_es_boton_pildora_no_texto_subrayado():
    html = _index(path="/ui/biblioteca?tradition=tebeo")
    assert 'class="btn sm limpiar-filtros"' in html
    assert "ghost" not in html.split('class="btn sm limpiar-filtros"', 1)[1].split(">", 1)[0]
    assert ">Limpiar filtros</a>" in html
    from pathlib import Path
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    bloque = css.split(".limpiar-filtros {", 1)[1].split("}", 1)[0]
    assert "border-radius: var(--radius-pill);" in bloque
    assert "min-height: 44px;" in bloque
    assert "text-decoration" not in bloque
    assert "width: 44px; min-width: 44px; min-height: 44px;" in css.split(".quitar-filtro {", 1)[1][:160]


def _pagina_biblioteca(cola):
    session = FakeSession(cola)
    app.dependency_overrides[get_db] = override_get_db(session)
    try:
        client = TestClient(app, base_url="http://localhost",
                            headers={"Origin": "http://localhost"})
        return client
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_sin_editoriales_ni_filtro_no_pinta_el_select_vacio():
    serie = make_series("Sin editoriales")
    session = FakeSession([FakeExecResult([]), FakeExecResult(1), FakeExecResult([serie])])
    app.dependency_overrides[get_db] = override_get_db(session)
    try:
        client = TestClient(app, base_url="http://localhost", headers={"Origin": "http://localhost"})
        r = client.get("/ui/biblioteca")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200
    panel = r.text[r.text.index('id="panel-filtros"'):]
    panel = panel[:panel.index("</details>")]
    assert 'id="f-publisher"' not in panel


def test_con_editorial_activa_y_cero_editoriales_conserva_el_campo_y_su_etiqueta():
    from uuid import uuid4 as _uuid4
    publisher_id = _uuid4()
    serie = make_series("Con editorial")
    session = FakeSession([FakeExecResult([]), FakeExecResult(1), FakeExecResult([serie])])
    app.dependency_overrides[get_db] = override_get_db(session)
    try:
        client = TestClient(app, base_url="http://localhost", headers={"Origin": "http://localhost"})
        r = client.get(f"/ui/biblioteca?publisher_id={publisher_id}")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200
    panel = r.text[r.text.index('id="panel-filtros"'):]
    panel = panel[:panel.index("</details>")]
    assert 'id="f-publisher"' in panel
    assert "Editorial seleccionada" in panel


def test_fragmento_con_editorial_activa_conserva_el_campo_y_la_etiqueta():
    from uuid import uuid4 as _uuid4
    publisher_id = _uuid4()
    serie = make_series("Con editorial")
    session = FakeSession([FakeExecResult(1), FakeExecResult([serie]),
                           FakeExecResult("Bruguera")])
    app.dependency_overrides[get_db] = override_get_db(session)
    try:
        client = TestClient(app, base_url="http://localhost", headers={
            "Origin": "http://localhost", "HX-Request": "true"})
        r = client.get(f"/ui/biblioteca/resultados?publisher_id={publisher_id}")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200
    assert 'id="f-publisher"' in r.text
    publicador = r.text[r.text.index('id="f-publisher"'):]
    publicador = publicador[:publicador.index("</select>")]
    assert "Editorial seleccionada" in publicador or "Bruguera" in publicador
    assert re.search(r'<option value="[^"]+" selected>', publicador)


def test_fragmento_sin_editoriales_y_sin_filtro_no_pinta_el_select():
    serie = make_series("Sin editoriales")
    session = FakeSession([FakeExecResult(0), FakeExecResult([serie]), FakeExecResult([])])
    app.dependency_overrides[get_db] = override_get_db(session)
    try:
        client = TestClient(app, base_url="http://localhost", headers={
            "Origin": "http://localhost", "HX-Request": "true"})
        r = client.get("/ui/biblioteca/resultados?quitar=todos")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200
    panel = r.text[r.text.index('id="filtros-campos"'):]
    panel = panel[:panel.index("</details>") if "</details>" in panel else len(panel)]
    assert 'id="f-publisher"' not in panel


def test_busqueda_tiene_disparador_visible_que_funciona_sin_javascript():
    """#1120: el formulario es un GET normal con un botón «Buscar» visible; Enter y el botón
    funcionan sin JavaScript, y con él las consultas rápidas se cancelan entre sí."""
    html = _index()
    formulario = html[html.index('<form id="filtros"'):html.index("</form>")]
    assert 'action="/ui/biblioteca"' in formulario and 'method="get"' in formulario
    assert 'hx-sync="this:replace"' in formulario
    assert re.search(r'<button type="submit" class="btn" id="f-buscar">Buscar</button>', formulario)
    assert formulario.index('id="f-q"') < formulario.index('id="f-buscar"')


def test_hay_region_viva_estable_y_plantilla_del_aviso_de_fallo():
    """#1120: la región `role=alert` existe vacía desde el principio (se anuncia al rellenarla) y el
    aviso con «Reintentar» viene del servidor, sin duplicar el marcado en JavaScript."""
    html = _index()
    assert re.search(r'<div id="busqueda-fallo" role="alert" aria-atomic="true"></div>', html)
    plantilla = html[html.index('<template id="busqueda-fallo-plantilla">'):html.index("</template>")]
    assert "data-consulta" in plantilla and "data-reintentar" in plantilla
    assert "búsqueda anterior" in plantilla
    assert 'role="' not in plantilla  # la región externa ya es la viva: sin alertas anidadas
    assert html.index('id="busqueda-fallo"') < html.index('id="rejilla"')


def test_busqueda_y_filtros_van_antes_que_las_acciones_auxiliares():
    """UXA-08: a 320 px las acciones auxiliares encima de la barra (~400 px) dejaban la búsqueda bajo la
    barra inferior. El orden del DOM es el de lectura y el del teclado: búsqueda, «Filtros», acciones, lista."""
    html = _index()
    orden = [html.index(marca) for marca in (
        'id="f-q"', 'id="panel-filtros"', 'class="biblioteca-acciones"', 'id="rejilla"')]
    assert orden == sorted(orden)
    cabecera = html.split("</header>", 1)[0]
    assert "biblioteca-accion" not in cabecera
    assert 'aria-label="Más acciones de la biblioteca"' in html


def test_el_panel_de_filtros_tiene_cierre_visible_en_la_barra_y_en_el_oob():
    """UXA-08: «Cerrar filtros» va dentro de los campos, que el OOB de HTMX vuelve a pintar."""
    for ruta in ("/ui/biblioteca", "/ui/biblioteca/resultados"):
        html = _index(ruta)
        assert html.count("data-cerrar-filtros") == 1, ruta
        assert "Cerrar filtros" in html, ruta
        # Dentro de los campos (no en la barra): el OOB sustituye ese contenedor entero.
        assert html.index('id="filtros-campos"') < html.index("data-cerrar-filtros"), ruta
        assert 'type="button" class="btn barra-panel-cerrar"' in html, ruta
