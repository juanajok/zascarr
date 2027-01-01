# ruff: noqa: E501
"""BL-INT4: dobles de prueba del CLI `zascarr-interpretar` (sesión, catálogo y `decide()` simulados).

Sin red ni Postgres: la sesión registra cada sentencia (para comprobar la primera, el `ROLLBACK` y que
no se escribe) y el «matcher» registra cada llamada a `decide()` con los argumentos que recibe.
Nombres SINTÉTICOS. Especificación: `docs/design/especificacion-BL-INT4.md`.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from zascarr.core.matcher import MatchResult, MatchStatus


def uid(n: int) -> UUID:
    """UUID reconocible por sus 8 primeros caracteres (`serie=` del detalle): `000000nn`."""
    return UUID(f"{n:08x}-0000-0000-0000-000000000000")


class FakeResult:
    def __init__(self, rows: list[tuple]):
        self.rows = rows

    def __iter__(self):
        return iter(self.rows)

    def all(self):
        return list(self.rows)

    def one(self):
        return self.rows[0]

    def first(self):
        return self.rows[0] if self.rows else None


class FakeSavepoint:
    def __init__(self, db: FakeDb):
        self.db = db

    async def commit(self):
        self.db.sentencias.append("RELEASE SAVEPOINT")

    async def rollback(self):
        self.db.sentencias.append("ROLLBACK TO SAVEPOINT")
        if self.db.fallo_rollback_savepoint:
            raise RuntimeError("el rollback del savepoint falló")


class FakeDb:
    """Sesión de solo lectura simulada. `archivos` = {ruta: (series_id, issue_id)} para `--contrastar`."""

    def __init__(self, *, publishers: list[str] | None = None, series_publisher: dict[UUID, str] | None = None,
                 conteos: tuple[int, int, int] = (3, 10, 20), archivos: dict[str, tuple[Any, Any]] | None = None,
                 fallo_rollback_savepoint: bool = False):
        self.publishers = publishers if publishers is not None else ["Editorial Ficticia"]
        self.series_publisher = series_publisher or {}
        self.conteos = conteos
        self.archivos = archivos or {}
        self.fallo_rollback_savepoint = fallo_rollback_savepoint
        self.sentencias: list[str] = []
        self.parametros: list[Any] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def execute(self, stmt, params=None):
        sql = " ".join(str(stmt).split())
        self.sentencias.append(sql)
        self.parametros.append(params)
        bajo = sql.lower()
        if bajo.startswith("set transaction"):
            return FakeResult([])
        if "join publishers" in bajo:
            return FakeResult([(sid, p) for sid, p in self.series_publisher.items()])
        if "from publishers" in bajo:
            return FakeResult([(p,) for p in self.publishers])
        if "count(" in bajo:
            return FakeResult([tuple(self.conteos)])
        if "from files" in bajo:
            pedidas = (params or {}).get("rutas", [])
            return FakeResult([(r, *self.archivos[r]) for r in pedidas if r in self.archivos])
        return FakeResult([])

    async def begin_nested(self):
        self.sentencias.append("SAVEPOINT")
        return FakeSavepoint(self)

    async def rollback(self):
        self.sentencias.append("ROLLBACK")

    async def commit(self):  # pragma: no cover - el piloto NUNCA debe confirmar
        self.sentencias.append("COMMIT")


class FakeMatcher:
    """`SeriesMatcher` simulado: `comportamiento(triage, extractor, kwargs) -> MatchResult | excepción`."""

    llamadas: list[dict] = []
    comportamiento: Callable[..., MatchResult] = staticmethod(lambda *_a, **_k: MatchResult(MatchStatus.UNSORTED))

    def __init__(self, db):
        self.db = db

    async def decide(self, triage, *, extractor, **kwargs):
        nombre = triage.path.name
        registro = {"nombre": nombre, "ruta": triage.path, "kwargs": dict(kwargs), "extraido": extractor(nombre),
                    "strong_candidate": triage.strong_candidate, "comic_info": triage.comic_info}
        FakeMatcher.llamadas.append(registro)
        return FakeMatcher.comportamiento(triage, extractor, kwargs)


def instalar(monkeypatch, db: FakeDb, comportamiento: Callable[..., MatchResult]) -> type[FakeMatcher]:
    """Sustituye la fábrica de sesiones y el matcher que importa el CLI (importados dentro de `_ejecutar`)."""
    FakeMatcher.llamadas = []
    FakeMatcher.comportamiento = staticmethod(comportamiento)
    monkeypatch.setattr("zascarr.database.async_session_factory", lambda: db)
    monkeypatch.setattr("zascarr.core.matcher.SeriesMatcher", FakeMatcher)
    return FakeMatcher


def directo(serie: int = 1, issue: int | None = 1) -> MatchResult:
    return MatchResult(MatchStatus.DIRECT, uid(serie), uid(issue) if issue is not None else None, 1.0)


def abstiene(*notas: str) -> MatchResult:
    return MatchResult(MatchStatus.UNSORTED, notes=list(notas))
