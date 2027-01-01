"""HTML sintético de Deseados para probar el marcado en un navegador, sin BD."""
from __future__ import annotations

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_web_wishlist import FakeExecResult, FakeSession, _accepted
from tests.test_web_wishlist_lote import _item
from zascarr.database import get_db
from zascarr.models import WishlistStatus
from zascarr.web.wishlist import _row, router, templates


def _pagina(n: int) -> str:
    items = [_item() for _ in range(n)]
    if n:
        items.append(_item(status=WishlistStatus.DOWNLOADED))
    app = FastAPI()
    app.include_router(router)
    sesion = FakeSession(exec_queue=[FakeExecResult(items), _accepted()])
    app.dependency_overrides[get_db] = lambda: sesion
    with TestClient(app) as client:
        respuesta = client.get("/ui/wishlist")
    respuesta.raise_for_status()
    return respuesta.text


if __name__ == "__main__":
    fila = templates.env.get_template("_fila_wishlist.html")
    print(json.dumps({
        "vacia": _pagina(0),
        "corta": _pagina(3),
        "larga": _pagina(10),
        "fila": fila.render(row=_row(_item())),
        "noSeleccionable": fila.render(row=_row(_item(status=WishlistStatus.DOWNLOADED))),
    }))
