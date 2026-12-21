# ruff: noqa: E501
"""#334 — lo que VE la persona en `/estado` cuando la última copia de seguridad ha fallado.

`/estado` se pinta en el navegador: el servidor sirve el esqueleto y un `<script>` en línea convierte el JSON de
`/api/health` en filas y avisos. Por eso `test_health.py::test_estado_pinta_la_fila_de_copias` (que solo busca cadenas
en la plantilla) no acredita lo que se ve. Aquí se enlaza el recorrido entero: el fichero de estado que escribe
`backup.sh` → `/api/health` real → el script REAL de la página, ejecutado con Node sobre un DOM mínimo → el texto que
queda visible y el que queda plegado en «Detalle técnico».

Requiere `node` (viene en los runners de GitHub); sin él se salta y NO cuenta como pasada.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from zascarr.api.health import _BACKUP_ERRORES
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="requiere node para ejecutar el script de /estado")

#: El DOM mínimo que usa el script de la página. `textContent` y `innerHTML` se guardan tal cual; `append*` apila hijos.
CONTROLADOR_NODE = r"""
const vm = require("vm");
const DATA = JSON.parse(process.env.HEALTH_JSON);
class El {
  constructor(tag) { this.tag = tag; this.className = ""; this._text = ""; this._html = ""; this.children = [];
                     this.classList = { add() {}, remove() {} }; }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text; }
  set innerHTML(v) { this._html = String(v); this.children = []; }
  get innerHTML() { return this._html; }
  appendChild(c) { this.children.push(c); return c; }
  append(...cs) { cs.forEach((c) => this.children.push(c)); }
}
const porId = {};
global.document = {
  getElementById: (id) => (porId[id] = porId[id] || new El(id)),
  createElement: (tag) => new El(tag),
};
global.fetch = async () => ({ json: async () => DATA });
global.setInterval = () => 0;
vm.runInThisContext(process.env.SCRIPT_PAGINA);
setTimeout(() => {
  const g = (id) => porId[id];
  console.log(JSON.stringify({
    etiqueta: g("summary-label")._text, detalle: g("summary-detail")._text,
    detalleHtml: g("summary-detail")._html, punto: g("summary-dot").className,
    filas: g("checks").children.map((r) => r._html),
    avisos: g("warnings-list").children.map((li) => ({
      visible: li._text,
      plegado: li.children.filter((c) => c.tag === "details").map((d) => ({ resumen: d.children[0]._text, detalle: d.children[1]._text })),
    })),
  }));
}, 30);
"""

#: Lo que NO puede aparecer a la vista: nombres de programas, códigos internos del script y del registro.
JERGA = ("pg_dump", "gzip", "alembic", "sha256", "manifest", ".sql", "_failed", "_invalid", "_missing", "_distinto",
         "unexpected", "traceback", "undefined", "null", "none")


@pytest.fixture(autouse=True)
def _lector_rar_presente(monkeypatch):
    """Estas pruebas cuentan los avisos de Estado: el del lector de RAR (#418) depende de si la máquina
    tiene `unar`, no de la copia de seguridad."""
    monkeypatch.setattr("zascarr.utils.lector_rar.disponible", lambda: True)


class _SesionFalsa:
    async def execute(self, _sentencia):
        return None

    async def rollback(self):
        return None


def _sin_html(fragmento: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragmento)).strip()


def _dibujar(pagina, salud) -> dict:
    guiones = re.findall(r"<script>(.*?)</script>", pagina.text, re.S)
    script = next(s for s in guiones if "function renderHealth" in s)
    ejecucion = subprocess.run(
        ["node", "-e", CONTROLADOR_NODE], capture_output=True, text=True, timeout=30, check=False,
        env={"PATH": "/usr/bin:/bin:/usr/local/bin", "HEALTH_JSON": json.dumps(salud), "SCRIPT_PAGINA": script},
    )
    assert ejecucion.returncode == 0, ejecucion.stderr
    return json.loads(ejecucion.stdout)


def _pedir_la_pagina(tmp_path, monkeypatch, codigo: str) -> dict:
    """Lo que dibuja el script de `/estado` cuando `backup.sh` dejó `status=failed` con ese código de error."""
    fichero = tmp_path / "status.json"
    fichero.write_text(json.dumps({"status": "failed", "error": codigo, "last_success_at_epoch": time.time()}),
                       encoding="utf-8")
    vpn, restauracion = tmp_path / "vpn.json", tmp_path / "restore-status.json"      # lo demás, sano y reciente
    vpn.write_text(json.dumps({"updated_at_epoch": time.time(), "vpn_active": True, "interface": "wg0"}), encoding="utf-8")
    restauracion.write_text(json.dumps({"status": "ok", "error": None, "last_ok_at_epoch": time.time()}), encoding="utf-8")
    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "backup_status_file", str(fichero))
    monkeypatch.setattr(ajustes, "vpn_state_file", str(vpn))
    monkeypatch.setattr(ajustes, "restore_status_file", str(restauracion))
    monkeypatch.setattr(ajustes, "transmission_enabled", True)
    monkeypatch.setattr(ajustes, "amule_enabled", True)

    async def _get_db():
        yield _SesionFalsa()

    app.dependency_overrides[get_db] = _get_db
    try:
        with (
            patch("zascarr.api.health._check_transmission", AsyncMock(return_value=True)),
            patch("zascarr.api.health._check_amule", AsyncMock(return_value=True)),
            patch("zascarr.api.health._database_status", AsyncMock(return_value=("ok", "Conectada y migrada."))),
        ):
            cliente = TestClient(app)
            salud = cliente.get("/api/health").json()
            pagina = cliente.get("/estado")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert pagina.status_code == 200
    return {"salud": salud, "dibujo": _dibujar(pagina, salud)}


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _causas_que_emiten_los_scripts() -> set[str]:
    """Las causas con que `backup.sh` y `_comun.sh` pueden dejar `status=failed|degraded` (literales y asignaciones)."""
    texto = "\n".join((SCRIPTS / f).read_text(encoding="utf-8") for f in ("backup.sh", "_comun.sh"))
    causas = set(re.findall(r'(?:VERIFY_ERROR_CODE|OFFSITE_ERROR|ANCHOR_ERROR)="([a-z_]+)"', texto))
    causas |= set(re.findall(r'escribir_estado "(?:failed|degraded)" "([a-z_]+)"', texto))
    causas |= set(re.findall(r'VERIFY_ERROR_CODE:-([a-z_]+)\}', texto))         # la causa de respaldo de la verificación
    # `on_exit` escribe la causa con la variable de fase (`unexpected`, y `precondition_failed` en la preparación)
    causas |= set(re.findall(r'codigo="([a-z_]+)"', texto))
    return causas


EMITIDAS = _causas_que_emiten_los_scripts()


def test_se_encontraron_las_causas_de_los_scripts():
    """Control: si el patrón dejara de casar, las pruebas de abajo serían vacuas."""
    assert {"pg_dump_failed", "gzip_invalid", "not_found", "empty", "verify_failed", "offsite_mount_missing",
            "anchor_sync_failed", "manifest_failed", "unexpected"} <= EMITIDAS


def test_toda_causa_que_emiten_los_scripts_tiene_su_frase_en_llano():
    """#334 punto 4: una causa nueva en los scripts sin entrada en `_BACKUP_ERRORES` saldría a la pantalla como código crudo."""
    sin_frase = sorted(EMITIDAS - set(_BACKUP_ERRORES))
    assert sin_frase == [], f"causas de los scripts sin texto en llano en health.py::_BACKUP_ERRORES: {sin_frase}"
    for codigo in sorted(EMITIDAS):
        frase = _BACKUP_ERRORES[codigo]
        assert frase.strip(), f"frase vacía para {codigo}"
        assert frase != codigo, f"la frase de {codigo} es el propio código"
        assert "_" not in frase, f"la frase de {codigo} conserva un código interno: {frase}"


@pytest.mark.parametrize("codigo", [*sorted(EMITIDAS | set(_BACKUP_ERRORES)), "codigo_nuevo_sin_traducir"])
def test_una_copia_fallida_se_ve_en_llano_y_lo_tecnico_va_plegado(tmp_path, monkeypatch, codigo):
    r = _pedir_la_pagina(tmp_path, monkeypatch, codigo)
    salud, dibujo = r["salud"], r["dibujo"]
    if codigo in EMITIDAS:                                 # lo traducido, no el código crudo
        assert salud["warnings"]["backup"] == f"La última copia falló: {_BACKUP_ERRORES[codigo]}."
    assert salud["checks"]["backup"] == "error"            # lo que la API entrega...

    # ...y lo que la persona ve: el resumen, la fila de copias en rojo y el resto sin tocar.
    assert dibujo["etiqueta"] == "Atención" and "estado-warn" in dibujo["punto"]
    assert _sin_html(dibujo["detalleHtml"]) == "Errores: Copias de seguridad"
    assert 'href="#check-backup"' in dibujo["detalleHtml"]
    filas = {re.search(r'estado-check-name">(.*?)<', f).group(1): f for f in dibujo["filas"]}
    copias = filas["Copias de seguridad"]
    assert "estado-bad" in copias and _sin_html(copias) == "Copias de seguridad La última copia falló"
    assert _sin_html(filas["Base de datos"]) == "Base de datos Funciona"

    # El aviso visible es una frase llana con qué hacer; el texto de la API, tal cual, queda plegado.
    assert len(dibujo["avisos"]) == 1
    aviso = dibujo["avisos"][0]
    assert aviso["visible"] == "La copia de seguridad tiene un problema: revisa el aviso de copias que está más abajo y el disco de respaldo."
    assert aviso["plegado"] == [
        {"resumen": "Detalle técnico: Copias de seguridad", "detalle": salud["warnings"]["backup"]}]
    assert salud["warnings"]["backup"].startswith("La última copia falló: ")

    # Nada técnico a la vista: resumen, filas y frase del aviso (lo plegado, «Detalle técnico», sí puede serlo).
    a_la_vista = " ".join([dibujo["etiqueta"], _sin_html(dibujo["detalleHtml"]),
                           *(_sin_html(f) for f in dibujo["filas"]), aviso["visible"]])
    hallados = [j for j in JERGA if j in a_la_vista.lower()]
    assert hallados == [], f"jerga a la vista: {hallados} en «{a_la_vista}»"


def test_el_resumen_separa_sin_datos_de_errores(tmp_path, monkeypatch):
    """H-04: una VPN sin estado no se presenta como un fallo; enlaza a cada fila."""
    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "backup_status_file", str(tmp_path / "no-backup.json"))
    monkeypatch.setattr(ajustes, "restore_status_file", str(tmp_path / "no-restore.json"))
    monkeypatch.setattr(ajustes, "vpn_state_file", str(tmp_path / "no-vpn.json"))
    monkeypatch.setattr(ajustes, "transmission_enabled", False)
    monkeypatch.setattr(ajustes, "amule_enabled", False)

    async def _get_db():
        yield _SesionFalsa()

    app.dependency_overrides[get_db] = _get_db
    try:
        with (
            patch("zascarr.api.health._check_transmission", AsyncMock(return_value=True)),
            patch("zascarr.api.health._check_amule", AsyncMock(return_value=True)),
            patch("zascarr.api.health._database_status", AsyncMock(return_value=("ok", "Conectada y migrada."))),
        ):
            cliente = TestClient(app)
            salud = cliente.get("/api/health").json()
            pagina = cliente.get("/estado")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert pagina.status_code == 200
    dibujo = _dibujar(pagina, salud)
    detalle = _sin_html(dibujo["detalleHtml"])
    assert dibujo["etiqueta"] == "Atención"
    assert "Sin datos:" in detalle
    for label in ("VPN", "Copias de seguridad", "Comprobación de restauración"):
        assert label in detalle
    assert "Errores:" not in detalle
    for key in ("vpn", "backup", "restore"):
        assert f'href="#check-{key}"' in dibujo["detalleHtml"]
