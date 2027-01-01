"""BL-UX15: Inicio no miente sobre el disco (un informe con 0 archivos no es «el último»).

Especificación: docs/design/especificacion-BL-UX15.md. Una prueba por criterio.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from tests.test_inicio import _Fila
from tests.test_library_audit import FakeSession as SesionAuditoria
from tests.test_library_audit import cbz
from tests.test_web_auditoria import FakeExecResult, FakeSession, informe_falso, use_fake_session
from zascarr.models import ImportRun
from zascarr.services import inicio
from zascarr.services.library_audit import LibraryAudit
from zascarr.web import auditoria as web_auditoria

AVISO = "No he encontrado tebeos en la carpeta de la biblioteca."


def _auditor(monkeypatch, biblioteca: Path) -> LibraryAudit:
    monkeypatch.setattr("zascarr.services.library_audit.get_settings",
                        lambda: MagicMock(library_path=biblioteca))
    return LibraryAudit(db=SesionAuditoria())


def _sql(stmt) -> str:
    return str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


class _Captura:
    """Sesión que apunta el SQL de cada consulta y devuelve un resultado vacío."""

    def __init__(self, resultado):
        self.sql: list[str] = []
        self._resultado = resultado

    async def execute(self, stmt):
        self.sql.append(_sql(stmt))
        return self._resultado


# ── R1: una revisión que no ve ningún archivo no se guarda ─────────────────────────────


@pytest.mark.asyncio
async def test_ux15_revision_vacia_no_se_guarda(monkeypatch, tmp_path):
    (tmp_path / "Comics").mkdir()          # la carpeta existe pero está vacía (disco sin montar)
    auditor = _auditor(monkeypatch, tmp_path)

    informe = await auditor.run()

    assert informe.files_scanned == 0
    assert auditor._db.added == []


@pytest.mark.asyncio
async def test_ux15_revision_con_archivos_se_guarda(monkeypatch, tmp_path):
    cbz(tmp_path / "Comics/Superman 001.cbz", b"uno")
    auditor = _auditor(monkeypatch, tmp_path)

    informe = await auditor.run()

    assert informe.files_scanned == 1
    assert [type(x) for x in auditor._db.added] == [ImportRun]
    assert auditor._db.added[0].details["kind"] == "audit"


# ── R2: los lectores ignoran los informes con 0 archivos ───────────────────────────────


@pytest.mark.asyncio
async def test_ux15_inicio_salta_el_informe_vacio():
    sesion = _Captura(_Fila(first=None))

    await inicio.ultimo_informe(sesion)

    assert "files_scanned > 0" in sesion.sql[0]


@pytest.mark.asyncio
async def test_ux15_inicio_sin_informe_real_no_dice_cero():
    fecha = datetime(2026, 12, 16, 10, 11, tzinfo=UTC)
    # Defensa en profundidad: aunque el SQL dejara pasar una fila vacía, no se enseña «había 0».
    assert await inicio.ultimo_informe(_Captura(_Fila(first=(fecha, 0, "0")))) is None


@pytest.mark.asyncio
async def test_ux15_auditoria_salta_el_informe_vacio():
    sesion = _Captura(SimpleNamespace(scalar_one_or_none=lambda: None))

    assert await web_auditoria._ultimo_informe(sesion) is None
    assert "files_scanned > 0" in sesion.sql[0]


# ── R3: si se pide la revisión y no hay archivos, se dice ──────────────────────────────


def _analizar(monkeypatch, escaneados: int):
    class _Falsa:
        def __init__(self, _db): ...

        async def run(self):
            return SimpleNamespace(files_scanned=escaneados)

    monkeypatch.setattr(web_auditoria, "LibraryAudit", _Falsa)
    with use_fake_session(FakeSession([FakeExecResult(informe_falso())])) as client:
        return client.post("/ui/auditoria/analizar")


def test_ux15_analizar_sin_archivos_avisa(monkeypatch):
    r = _analizar(monkeypatch, 0)

    assert r.status_code == 200
    assert AVISO in r.text
    assert "¿Está el disco conectado? No se ha guardado ningún informe nuevo." in r.text
    assert "Se han mirado" in r.text         # el informe anterior sigue a la vista


def test_ux15_analizar_con_archivos_no_avisa(monkeypatch):
    assert AVISO not in _analizar(monkeypatch, 12).text
