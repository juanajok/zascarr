# ruff: noqa: E501
"""Estado: bloque de versión y progreso visible de la actualización (#443).

Especificación: docs/design/especificacion-ops4-progreso.md (P-*, PR-*).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from tests import test_web_estado_actualizacion_intento as base
from zascarr.services.estado_actualizacion import UNIDAD, leer_ultimo_intento
from zascarr.web import actualizacion as web_actualizacion
from zascarr.web import estado as web_estado

cliente = base.cliente
_RAIZ = Path(__file__).resolve().parents[1]
_ID = "c" * 32
_HEAD0 = "a" * 40
_SHA = "b" * 40


def _escribir(ruta: Path, *, estado: str, fase: str, inicio: int | None = None,
              actualizado: int | None = None, resultado: str | None = None,
              codigo: str | None = None, head0: str | None = None,
              sha_actual: str | None = None) -> None:
    ahora = int(time.time())
    ruta.write_text(json.dumps({
        "schema": 2, "id": _ID, "unidad": UNIDAD, "estado": estado, "fase": fase,
        "inicio_epoch": ahora - 150 if inicio is None else inicio,
        "actualizado_epoch": ahora - 2 if actualizado is None else actualizado,
        "head0": head0, "sha_destino": sha_actual, "sha_actual": sha_actual,
        "resultado": resultado, "codigo": codigo,
    }), encoding="utf-8")
    ruta.chmod(0o640)
    assert leer_ultimo_intento(ruta) is not None, "la fixture debe ser un estado válido"


def _activa(ruta: Path, fase: str = "build", **kw) -> None:
    estado = "aceptada" if fase == "aceptada" else "en_curso"
    _escribir(ruta, estado=estado, fase=fase, **kw)


#: Un éxito reciente: el de más de 24 horas cambia de texto (BL-UX32, `test_estado_ux32.py`).
_HACE_UN_RATO = int(time.time()) - 600


def _hecha(ruta: Path, *, cambio: bool) -> None:
    _escribir(ruta, estado="hecha", fase="fin", resultado="hecha", codigo="success:exited:0",
              head0=_HEAD0, sha_actual=_SHA if cambio else _HEAD0,
              inicio=_HACE_UN_RATO - 25, actualizado=_HACE_UN_RATO)


def _preparar(monkeypatch, ruta: Path, *, version: str = "actualizada") -> None:
    base._parchear(monkeypatch, habilitada=True, ruta=str(ruta))
    monkeypatch.setattr(web_estado.aviso_version, "estado", lambda: version)
    monkeypatch.setitem(web_estado.templates.env.globals, "auth_activo", lambda: True)
    monkeypatch.setattr(web_actualizacion, "get_settings", web_estado.get_settings)


def _seccion(html: str, ident: str) -> str:
    m = re.search(rf'<section id="{ident}".*?</section>', html, re.S)
    assert m, ident
    return m.group(0)


def _visible(html: str) -> str:
    sin_detalles = re.sub(r"<details.*?</details>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", sin_detalles))


# ── P: bloque de versión ────────────────────────────────────────────────────────────────────────────


def test_estado_version_y_actualizacion_en_una_seccion_tras_el_resumen(  # P-1
        cliente, tmp_path, monkeypatch) -> None:
    _preparar(monkeypatch, tmp_path / "no-existe.json")
    html = cliente.get("/estado").text
    bloque = re.search(r'<div class="bloque-version">(.*?)</div>\s*<!-- /bloque-version -->', html, re.S)
    assert bloque, "falta el bloque único de versión"
    assert 'id="version"' in bloque.group(1) and 'id="actualizacion"' in bloque.group(1)
    assert re.search(r'<h3 id="actualizacion-titulo"[^>]*>Actualizar ZascArr</h3>', bloque.group(1))
    assert html.index("estado-summary") < html.index('class="bloque-version"')


def test_formulario_abierto_solo_con_version_nueva(cliente, tmp_path, monkeypatch) -> None:  # P-2
    _preparar(monkeypatch, tmp_path / "no-existe.json", version="disponible")
    seccion = _seccion(cliente.get("/estado").text, "actualizacion")
    assert "<form" in seccion and "<details" not in seccion
    assert "Actualizar a la versión nueva" in seccion


@pytest.mark.parametrize("version", ["actualizada", "comprobando", "desconocida"])
def test_formulario_plegado_si_ya_esta_al_dia(cliente, tmp_path, monkeypatch, version) -> None:  # P-3
    _preparar(monkeypatch, tmp_path / "no-existe.json", version=version)
    seccion = _seccion(cliente.get("/estado").text, "actualizacion")
    plegado = re.search(r"<details[^>]*>\s*<summary>Actualizar de todos modos</summary>(.*?)</details>",
                        seccion, re.S)
    assert plegado, seccion
    assert "<form" in plegado.group(1)
    assert "No hay nada nuevo que instalar: se rehará y reiniciará ZascArr igualmente." in plegado.group(1)


def test_formulario_apilado_y_boton_no_principal(cliente, tmp_path, monkeypatch) -> None:  # P-4
    _preparar(monkeypatch, tmp_path / "no-existe.json", version="disponible")
    seccion = _seccion(cliente.get("/estado").text, "actualizacion")
    assert 'class="form-actualizar"' in seccion
    boton = re.search(r"<button[^>]*>Actualizar a la versión nueva</button>", seccion).group(0)
    assert "primary" not in boton
    css = (_RAIZ / "src/zascarr/static/web.css").read_text(encoding="utf-8")
    regla = re.search(r"\.form-actualizar\s*\{([^}]*)\}", css)
    assert regla and "flex-direction: column" in regla.group(1)
    assert re.search(r"\.form-actualizar input\[type=\"password\"\]\s*\{[^}]*max-width: 24rem", css)


@pytest.mark.parametrize("fase", ["aceptada", "build"])
def test_sin_formulario_con_intento_activo(cliente, tmp_path, monkeypatch, fase) -> None:  # P-5
    ruta = tmp_path / "estado.json"
    _activa(ruta, fase)
    _preparar(monkeypatch, ruta, version="disponible")
    seccion = _seccion(cliente.get("/estado").text, "actualizacion")
    assert "<form" not in seccion
    assert 'id="actualizacion-progreso"' in seccion


def test_formulario_vuelve_con_sin_noticias(cliente, tmp_path, monkeypatch) -> None:  # P-5
    ruta = tmp_path / "estado.json"
    _activa(ruta, "migracion", inicio=int(time.time()) - 9000, actualizado=int(time.time()) - 8000)
    _preparar(monkeypatch, ruta, version="disponible")
    seccion = _seccion(cliente.get("/estado").text, "actualizacion")
    assert "<form" in seccion
    assert "No hay noticias de la última actualización" in seccion
    assert 'hx-trigger' not in seccion


# ── PR: panel de progreso ───────────────────────────────────────────────────────────────────────────

_PASOS = ["Preparando", "Copia de seguridad", "Descargando la versión", "Preparando la versión nueva",
          "Actualizando la base de datos", "Reiniciando ZascArr", "Listo"]


@pytest.mark.parametrize(("fase", "indice"), [
    ("aceptada", 0), ("reservada", 0), ("preparacion", 0), ("copia", 1), ("git", 2),
    ("build", 3), ("migracion", 4), ("arranque", 5),
])
def test_progreso_pinta_pasos_hechos_actual_y_pendientes(  # PR-2
        cliente, tmp_path, monkeypatch, fase, indice) -> None:
    ruta = tmp_path / "estado.json"
    _activa(ruta, fase)
    _preparar(monkeypatch, ruta)
    html = cliente.get("/ui/actualizar/progreso").text
    items = re.findall(r'<li class="paso paso-(hecho|actual|pendiente)"[^>]*>(.*?)</li>', html, re.S)
    sin_sr = [re.sub(r'<span class="sr">.*?</span>', "", t) for _, t in items]
    assert [re.sub(r"<[^>]+>", "", t).strip() for t in sin_sr] == _PASOS
    esperado = ["hecho"] * indice + ["actual"] + ["pendiente"] * (len(_PASOS) - indice - 1)
    assert [e for e, _ in items] == esperado
    # El estado no depende solo del color: los pasos hechos lo dicen al lector de pantalla.
    assert all(('<span class="sr">Hecho: </span>' in t) == (e == "hecho") for e, t in items)
    assert 'aria-current="step"' in html
    assert "%" not in _visible(html) and "<progress" not in html


def test_progreso_dice_cuando_empezo_y_avisa_del_build(cliente, tmp_path, monkeypatch) -> None:  # PR-3
    ruta = tmp_path / "estado.json"
    inicio = int(time.time()) - 150
    _activa(ruta, "build", inicio=inicio)
    _preparar(monkeypatch, ruta)
    texto = _visible(cliente.get("/ui/actualizar/progreso").text)
    hora = time.strftime("%H:%M", time.localtime(inicio))
    assert f"Empezó a las {hora} · lleva 2 min" in texto
    assert "Es el paso más largo: en una Pi puede tardar varios minutos." in texto
    _activa(ruta, "migracion", inicio=inicio)
    assert "Es el paso más largo" not in _visible(cliente.get("/ui/actualizar/progreso").text)


def test_fragmento_activo_lleva_disparador_sin_filtro(cliente, tmp_path, monkeypatch) -> None:  # PR-4
    ruta = tmp_path / "estado.json"
    _activa(ruta, "git")
    _preparar(monkeypatch, ruta)
    html = cliente.get("/ui/actualizar/progreso").text
    panel = re.search(r'<div id="actualizacion-progreso"[^>]*>', html).group(0)
    assert 'hx-get="/ui/actualizar/progreso"' in panel
    assert 'hx-trigger="every 3s"' in panel and "[" not in panel
    assert 'hx-swap="outerHTML"' in panel
    assert 'data-activa="si"' in panel and 'data-paso="git"' in panel


def test_fragmento_terminal_sin_disparador(cliente, tmp_path, monkeypatch) -> None:  # PR-4
    ruta = tmp_path / "estado.json"
    _hecha(ruta, cambio=False)
    _preparar(monkeypatch, ruta)
    html = cliente.get("/ui/actualizar/progreso").text
    assert 'id="actualizacion-progreso"' in html
    assert "hx-trigger" not in html and "hx-get" not in html


def test_fragmento_no_store_y_tras_la_puerta(cliente, tmp_path, monkeypatch) -> None:  # PR-4, PR-10
    ruta = tmp_path / "estado.json"
    _activa(ruta, "git")
    _preparar(monkeypatch, ruta)
    respuesta = cliente.get("/ui/actualizar/progreso")
    assert respuesta.status_code == 200
    assert respuesta.headers["cache-control"] == "no-store"
    base._parchear(monkeypatch, habilitada=False, ruta=str(ruta))
    monkeypatch.setattr(web_actualizacion, "get_settings", web_estado.get_settings)
    assert cliente.get("/ui/actualizar/progreso").status_code == 404


def test_fragmento_exige_sesion_y_falla_en_silencio() -> None:  # PR-4
    """Exige sesión (no es exenta ni de diagnóstico) y, sin ella, responde 204 vacío."""
    from zascarr.services import auth
    ruta = "/ui/actualizar/progreso"
    assert ruta in auth.RUTAS_FRAGMENTO_SILENCIOSO
    assert ruta not in auth._RUTAS_EXENTAS and ruta not in auth._RUTAS_DIAGNOSTICO


def test_hecha_sin_cambios_dice_que_ya_estaba_al_dia(cliente, tmp_path, monkeypatch) -> None:  # PR-6
    ruta = tmp_path / "estado.json"
    _hecha(ruta, cambio=False)
    _preparar(monkeypatch, ruta)
    texto = _visible(_seccion(cliente.get("/estado").text, "actualizacion"))
    fecha = time.strftime("%d/%m/%Y", time.localtime(_HACE_UN_RATO))
    hora = time.strftime("%H:%M", time.localtime(_HACE_UN_RATO))
    assert (f"Ya tenías la versión más reciente. Se ha revisado y reiniciado ZascArr el {fecha} "
            f"a las {hora}.") in texto
    assert "Recargar la página" not in texto


def test_hecha_con_cambios_sin_sha_visible(cliente, tmp_path, monkeypatch) -> None:  # PR-6
    ruta = tmp_path / "estado.json"
    _hecha(ruta, cambio=True)
    _preparar(monkeypatch, ruta)
    html = cliente.get("/ui/actualizar/progreso").text
    texto = _visible(html)
    assert "ZascArr se ha actualizado a la versión más reciente el " in texto
    assert "aaaaaaa" not in texto and "bbbbbbb" not in texto
    detalle = re.search(r"<details[^>]*>\s*<summary>Detalle técnico</summary>(.*?)</details>", html, re.S)
    assert detalle and "aaaaaaa" in detalle.group(1) and "bbbbbbb" in detalle.group(1)
    boton = re.search(r'<button[^>]*>Recargar la página</button>', html)
    assert boton and "primary" in boton.group(0)


def test_fallida_75_invita_a_reintentar_sin_alarma(cliente, tmp_path, monkeypatch) -> None:  # PR-7
    ruta = tmp_path / "estado.json"
    _escribir(ruta, estado="fallida", fase="fin", resultado="fallida", codigo="exit-code:exited:75")
    _preparar(monkeypatch, ruta)
    texto = _visible(_seccion(cliente.get("/estado").text, "actualizacion"))
    assert ("No se ha actualizado: el equipo estaba ocupado con otra tarea, como una copia de "
            "seguridad. No se ha tocado nada; puedes volver a intentarlo cuando termine.") in texto
    assert "Revisa el equipo" not in texto and "revisa el equipo" not in texto


def test_incierta_y_sin_noticias_conservan_texto(cliente, tmp_path, monkeypatch) -> None:  # PR-7
    ruta = tmp_path / "estado.json"
    _escribir(ruta, estado="incierta", fase="fin", resultado="incierta", codigo="otro")
    _preparar(monkeypatch, ruta)
    texto = _visible(_seccion(cliente.get("/estado").text, "actualizacion"))
    assert "No se puede confirmar qué quedó instalado. No vuelvas a intentarlo" in texto
    _escribir(ruta, estado="fallida", fase="fin", resultado="fallida", codigo="reconciliada")
    texto = _visible(_seccion(cliente.get("/estado").text, "actualizacion"))
    assert "sin poder confirmar si hubo efectos" in texto


async def test_aceptada_redirige_303_a_estado(monkeypatch, tmp_path) -> None:  # PR-8
    from starlette.requests import Request

    from zascarr.services.solicitud_actualizacion_v4 import ResultadoSolicitudV4, SolicitudV4
    monkeypatch.setattr(web_actualizacion, "get_settings", lambda: base.get_settings().model_copy(update={
        "ops4_actualizacion_habilitada": True, "ops4_estado_file": str(tmp_path / "e.json")}))
    monkeypatch.setattr(web_actualizacion, "leer_clave_autorizacion", lambda *a, **k: b"k" * 32)

    async def aceptada(*_a, **_k):
        return SolicitudV4(ResultadoSolicitudV4.ACEPTADA, "d" * 32)
    monkeypatch.setattr(web_actualizacion, "solicitar_actualizacion_v4", aceptada)
    request = Request({"type": "http", "method": "POST", "path": "/ui/actualizar", "headers": [],
                       "query_string": b""})
    respuesta = await web_actualizacion.actualizar(request, contrasena="x", entiendo="si")
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/estado#actualizacion"


@pytest.mark.parametrize("resultado", ["RECHAZADA", "INCIERTA", "RESPUESTA_INVALIDA", "OCUPADA"])
async def test_otros_resultados_siguen_en_pagina_de_resultado(  # PR-8
        monkeypatch, tmp_path, resultado) -> None:
    from starlette.requests import Request

    from zascarr.services.solicitud_actualizacion_v4 import ResultadoSolicitudV4, SolicitudV4
    monkeypatch.setattr(web_actualizacion, "get_settings", lambda: base.get_settings().model_copy(update={
        "ops4_actualizacion_habilitada": True, "ops4_estado_file": str(tmp_path / "e.json")}))
    monkeypatch.setattr(web_actualizacion, "leer_clave_autorizacion", lambda *a, **k: b"k" * 32)

    async def otro(*_a, **_k):
        return SolicitudV4(ResultadoSolicitudV4[resultado], None)
    monkeypatch.setattr(web_actualizacion, "solicitar_actualizacion_v4", otro)
    request = Request({"type": "http", "method": "POST", "path": "/ui/actualizar", "headers": [],
                       "query_string": b""})
    respuesta = await web_actualizacion.actualizar(request, contrasena="x", entiendo="si")
    assert respuesta.status_code == 200
    assert b"Volver a Estado" in respuesta.body


def test_progreso_role_status_y_no_reescribe_sin_cambio(cliente, tmp_path, monkeypatch) -> None:  # PR-9
    ruta = tmp_path / "estado.json"
    _activa(ruta, "git")
    _preparar(monkeypatch, ruta)
    html = cliente.get("/estado").text
    anuncio = re.search(r'<p id="actualizacion-anuncio"[^>]*>', html)
    assert anuncio and 'role="status"' in anuncio.group(0) and 'aria-live="polite"' in anuncio.group(0)
    panel = _seccion(html, "actualizacion")
    assert 'aria-live' not in re.search(r'<div id="actualizacion-progreso"[^>]*>', panel).group(0)
    resultado = _ejecutar_script_progreso(html, [
        {"tipo": "swap", "paso": "git", "texto": "Descargando la versión"},
        {"tipo": "swap", "paso": "git", "texto": "Descargando la versión"},
        {"tipo": "swap", "paso": "build", "texto": "Preparando la versión nueva"},
    ])
    assert resultado["escrituras"] == ["Paso actual: Descargando la versión",
                                       "Paso actual: Preparando la versión nueva"]


def test_reinicio_no_pinta_no_responde(cliente, tmp_path, monkeypatch) -> None:  # PR-5
    ruta = tmp_path / "estado.json"
    _activa(ruta, "arranque")
    _preparar(monkeypatch, ruta)
    html = cliente.get("/estado").text
    resultado = _ejecutar_script_progreso(html, [
        {"tipo": "error"}, {"tipo": "status", "codigo": 503},
    ])
    assert resultado["panel"] == [
        "ZascArr se está reiniciando. Esta página volverá sola en unos segundos.",
    ] * 2
    assert resultado["cancelados"] == [True]
    assert resultado["resumen"] == "Actualizando…"
    css = (_RAIZ / "src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert re.search(r"@media \(prefers-reduced-motion: reduce\)[^@]*\.paso-actual", css)


def test_fragmento_sin_id_unidad_rutas_ni_codigos(cliente, tmp_path, monkeypatch) -> None:  # PR-10
    ruta = tmp_path / "estado.json"
    for preparar in (lambda: _activa(ruta, "build"), lambda: _hecha(ruta, cambio=True),
                     lambda: _escribir(ruta, estado="fallida", fase="fin", resultado="fallida",
                                       codigo="exit-code:exited:75")):
        preparar()
        _preparar(monkeypatch, ruta)
        html = cliente.get("/ui/actualizar/progreso").text
        for prohibido in (_ID, UNIDAD, str(tmp_path), "exit-code", "success:exited", "/var/lib", "zascarr-"):
            assert prohibido not in html, prohibido
        assert _HEAD0 not in html and _SHA not in html  # SHA completos tampoco: solo 7 caracteres


def test_error_de_lectura_no_tumba_el_fragmento(cliente, tmp_path, monkeypatch) -> None:  # PR-10
    roto = tmp_path / "roto.json"
    roto.write_text("{no es json", encoding="utf-8")
    _preparar(monkeypatch, roto)
    respuesta = cliente.get("/ui/actualizar/progreso")
    assert respuesta.status_code == 200
    assert "No se puede comprobar el estado de la última actualización." in respuesta.text
    assert "hx-trigger" not in respuesta.text


def test_progreso_lee_fuera_del_bucle() -> None:  # PR-10
    fuente = (_RAIZ / "src/zascarr/web/actualizacion.py").read_text(encoding="utf-8")
    assert re.search(r"asyncio\.to_thread\(\s*vista_actualizacion", fuente)


# ── Ejecución del script real de la página con Node (PR-5, PR-9) ─────────────────────────────────

_CONTROLADOR = r"""
const vm = require("vm");
const PASOS = JSON.parse(process.env.PASOS);
const escuchas = {};
class El {
  constructor(id) { this.id = id; this._text = ""; this.dataset = {}; this.className = ""; this.children = [];
                    this.classList = { add() {}, remove() {} }; }
  set textContent(v) { this._text = String(v); if (this.id === "actualizacion-anuncio") escrituras.push(this._text); }
  get textContent() { return this._text; }
  set innerHTML(v) { this._text = String(v); } get innerHTML() { return this._text; }
  appendChild(c) { this.children.push(c); return c; } append(...c) { this.children.push(...c); }
  querySelector(sel) { return sel === ".paso-actual" ? { textContent: actualTexto } : null; }
}
const escrituras = [], panelTextos = [], cancelados = [];
let actualTexto = "";
const porId = {};
global.window = global;
global.document = {
  getElementById: (id) => (porId[id] = porId[id] || new El(id)),
  createElement: (t) => new El(t),
  addEventListener: (n, f) => { (escuchas[n] = escuchas[n] || []).push(f); },
  body: { addEventListener: (n, f) => { (escuchas[n] = escuchas[n] || []).push(f); } },
};
const panel = document.getElementById("actualizacion-progreso");
panel.dataset.activa = "si"; panel.dataset.paso = process.env.PASO_INICIAL;
const aviso = document.getElementById("actualizacion-progreso-aviso");
global.fetch = async () => { throw new Error("caída"); };
global.setInterval = () => 0;
for (const s of JSON.parse(process.env.SCRIPTS)) vm.runInThisContext(s);
const disparar = (n, detail) => { let cancel = false;
  const ev = { detail, target: panel, preventDefault() { cancel = true; } };
  (escuchas[n] || []).forEach((f) => f(ev)); return cancel; };
(async () => {
  await new Promise((r) => setTimeout(r, 10));
  for (const p of PASOS) {
    if (p.tipo === "swap") { panel.dataset.paso = p.paso; actualTexto = p.texto; disparar("htmx:after:swap", {}); }
    if (p.tipo === "error") { disparar("htmx:error", {}); panelTextos.push(aviso.textContent); }
    if (p.tipo === "status") {
      cancelados.push(disparar("htmx:before:swap", { ctx: { response: { status: p.codigo }, sourceElement: panel } }));
      panelTextos.push(aviso.textContent);
    }
  }
  console.log(JSON.stringify({ escrituras, panel: panelTextos, cancelados,
                               resumen: porId["summary-label"] ? porId["summary-label"]._text : null }));
})();
"""


def _ejecutar_script_progreso(html: str, pasos: list[dict]) -> dict:
    if shutil.which("node") is None:
        pytest.skip("requiere node para ejecutar el script de /estado")
    guiones = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert any("actualizacion-progreso" in s for s in guiones), "falta el script del progreso"
    paso = re.search(r'data-paso="([a-z]+)"', html).group(1)
    ejecucion = subprocess.run(
        ["node", "-e", _CONTROLADOR], capture_output=True, text=True, timeout=30, check=False,
        env={"PATH": "/usr/bin:/bin:/usr/local/bin", "PASOS": json.dumps(pasos),
             "SCRIPTS": json.dumps(guiones), "PASO_INICIAL": paso},
    )
    assert ejecucion.returncode == 0, ejecucion.stderr
    return json.loads(ejecucion.stdout)


def test_script_del_progreso_solo_en_el_contenido(cliente, tmp_path, monkeypatch) -> None:  # regresión
    """Visto en el navegador: el script acabó también dentro de <title> (se reemplazó cada endblock)."""
    ruta = tmp_path / "estado.json"
    _activa(ruta, "build")
    _preparar(monkeypatch, ruta)
    html = cliente.get("/estado").text
    titulo = re.search(r"<title>(.*?)</title>", html, re.S).group(1)
    assert "<script" not in titulo and "Panel de progreso" not in titulo
    assert html.count("Panel de progreso de la actualización") == 1


def test_aviso_oculto_del_panel_no_ocupa_sitio() -> None:  # regresión
    """Visto en el navegador: `.caption` pisaba el atributo `hidden` y dejaba una caja vacía."""
    css = (_RAIZ / "src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert re.search(r"\.actualizacion-progreso \[hidden\]\s*\{\s*display: none", css)
