# ruff: noqa: E501
"""BL-REC1: ayudas para cortar una importación y mirar qué queda. Datos inventados y Postgres real.

Ejecutado como programa (`python -m tests._rec1_pg '{json}'`) es un ciclo del importador en otro proceso, que
muere de verdad (`os._exit`, sin `finally` ni `rollback`) en el paso que se le pide. Los cortes se enganchan a
`os` y a la sesión, no a funciones del importador, para que valgan con cualquier orden de los pasos."""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from tests._pg import url_asyncpg
from zascarr.models import File
from zascarr.services import importer as mod
from zascarr.services.importer import Importer, ImportReport
from zascarr.services.orchestrator import Orchestrator

RAIZ_REPO = Path(__file__).resolve().parents[1]


def separar_discos(poner, lib: Path) -> None:
    """Como si la biblioteca estuviera en otro disco: hay que copiar, y no se puede afirmar que falte algo."""
    dispositivo = mod._dispositivo
    poner(os, "geteuid", lambda: os.stat(lib).st_uid + 1)
    poner(mod, "_dispositivo", lambda ruta: dispositivo(ruta) + (lib in [Path(ruta), *Path(ruta).parents]))


def marcar_fichas(sesion, *_):
    """Deja dicho en la sesión que lo próximo que se guarde lleva la ficha de un archivo presente."""
    if any(isinstance(o, File) and not o.is_missing for o in [*sesion.new, *sesion.dirty]):
        sesion.info["ficha"] = True


# ── En la prueba ────────────────────────────────────────────────────────────────────────────────

async def cortar(t, url: str, paso: str, *, otro_disco: bool = False) -> None:
    """Un ciclo en otro proceso que muere en `paso`."""
    ajustes = {k: str(v) if isinstance(v, Path) else v for k, v in vars(t.ajustes).items()}
    encargo = {"url": url, "lib": str(t.lib), "ajustes": ajustes, "paso": paso, "otro_disco": otro_disco}
    entorno = {**os.environ, "LIBRARY_PATH": str(t.lib), "LIBRARY_ROOTS": str(t.lib),
               "PYTHONPATH": os.pathsep.join([str(RAIZ_REPO / "src"), str(RAIZ_REPO)])}
    p = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "tests._rec1_pg", json.dumps(encargo), cwd=RAIZ_REPO, env=entorno,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    salida, _ = await asyncio.wait_for(p.communicate(), 60)
    assert p.returncode == 137, f"no murió en «{paso}»: {salida.decode()[-1500:]}"


async def ciclo(t) -> ImportReport:
    """Como `Taller.ciclo`, pero sin exigir que no haya errores."""
    async with t.fabrica() as s:
        informe = await Importer(s).scan_and_import()
        await s.commit()
    await cerrar_deseos(t)
    return informe


async def cerrar_deseos(t) -> None:
    async with t.fabrica() as s:
        await Orchestrator(s).check_completions()
        await s.commit()


def visibles(t) -> list[str]:
    return sorted(str(p.relative_to(t.lib)) for p in t.lib.rglob("*")
                  if p.is_file() and not any(x.startswith(".") for x in p.relative_to(t.lib).parts))


def ocultos(t) -> list[str]:
    return sorted(p.name for p in t.lib.rglob("*.part"))


async def fichas(t) -> dict[str, str]:
    """Ruta → id de las fichas que no se sembraron con la serie."""
    async with t.fabrica() as s:
        filas = (await s.execute(select(File.file_path, File.id)
                                 .where(~File.file_path.startswith("/fuera/")))).all()
    return {ruta: str(id_) for ruta, id_ in filas}


async def cuadra(t, cuantas: int | None = None) -> None:
    """Lo que promete la historia: cada archivo visible con su ficha, cada ficha con su archivo, y nada oculto."""
    con_ficha = sorted(str(Path(r).relative_to(t.lib)) for r in await fichas(t))
    assert visibles(t) == con_ficha
    assert ocultos(t) == []
    if cuantas is not None:
        assert len(con_ficha) == cuantas


class Enlaces:
    """Espía de `os.link` hacia un nombre visible: el momento en que un archivo aparece en la biblioteca."""

    def __init__(self, monkeypatch, *, antes=None, despues=None):
        self.nombres: list[str] = []
        real = os.link

        def enlazar(src, dst, **k):
            if Path(str(dst)).name.startswith("."):
                return real(src, dst, **k)
            self.nombres.append(Path(str(dst)).name)
            if antes is not None:
                antes(Path(str(dst)).name)
            real(src, dst, **k)
            if despues is not None:
                despues()

        monkeypatch.setattr(os, "link", enlazar)


async def total(t, modelo) -> int:
    async with t.fabrica() as s:
        return (await s.execute(select(func.count()).select_from(modelo))).scalar_one()


# ── En el otro proceso ──────────────────────────────────────────────────────────────────────────

def _morir(*_):
    os._exit(137)


def _preparar_corte(paso: str) -> None:
    if paso == "copiar":
        os.fsync = _morir
    elif paso in ("antes_de_guardar", "guardar"):
        event.listen(Session, "after_flush", marcar_fichas)
        # También avisa al cerrar un `begin_nested`, que no guarda nada.
        event.listen(Session, "before_commit" if paso == "antes_de_guardar" else "after_commit",
                     lambda s: s.info.get("ficha") and not s.in_nested_transaction() and _morir())
    elif paso == "colocar":
        enlazar = os.link

        def link(src, dst, **k):
            enlazar(src, dst, **k)
            if not Path(str(dst)).name.startswith("."):
                _morir()
        os.link = link
    elif paso == "borrar":
        borrar = os.unlink

        def unlink(ruta, **k):
            borrar(ruta, **k)
            if not Path(str(ruta)).name.startswith("."):
                _morir()
        os.unlink = unlink
    else:
        raise ValueError(paso)


async def _ciclo_que_muere(encargo: dict) -> None:
    ajustes = SimpleNamespace(**encargo["ajustes"])
    ajustes.library_path, ajustes.downloads_path = Path(ajustes.library_path), Path(ajustes.downloads_path)
    mod.get_settings = lambda: ajustes
    if encargo["otro_disco"]:
        separar_discos(setattr, Path(encargo["lib"]))
    _preparar_corte(encargo["paso"])
    motor = create_async_engine(url_asyncpg(encargo["url"]))
    async with async_sessionmaker(motor, expire_on_commit=False)() as s:
        await Importer(s).scan_and_import()
        await s.commit()


if __name__ == "__main__":
    asyncio.run(_ciclo_que_muere(json.loads(sys.argv[1])))
