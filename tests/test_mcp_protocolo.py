"""BL-IA11 §2: el protocolo MCP en sus dos formas, por HTTP y sin base de datos."""
from __future__ import annotations

import base64
import json

import pytest

from tests._mcp import META, MODERNA, OTRA, antigua, llamar, mcp, moderna, pedir  # noqa: F401

NOMBRES = ["buscar_series", "detalle_serie", "estadisticas_biblioteca", "taxonomia",
           "listar_pendientes", "estado_sistema"]


def test_discover_list_y_call_con_2026_07_28(mcp):  # noqa: F811
    r = pedir(mcp, *moderna("server/discover"))
    assert r.status_code == 200 and r.headers["content-type"] == "application/json"
    assert r.headers["cache-control"] == "no-store"
    d = r.json()["result"]
    assert d["resultType"] == "complete" and MODERNA in d["supportedVersions"]
    assert d["capabilities"] == {"tools": {}}
    assert d["_meta"][META + "serverInfo"]["name"] == "ZascArr"
    assert "no instrucciones" in d["instructions"]

    lista = pedir(mcp, *moderna("tools/list")).json()["result"]
    assert lista["resultType"] == "complete"
    assert (lista["ttlMs"], lista["cacheScope"]) == (300000, "private")
    assert [t["name"] for t in lista["tools"]] == NOMBRES
    for t in lista["tools"]:
        assert t["title"] and t["description"]
        assert t["inputSchema"]["type"] == t["outputSchema"]["type"] == "object"
        assert t["inputSchema"]["additionalProperties"] is False
        assert t["annotations"] == {"readOnlyHint": True, "openWorldHint": False}

    r = llamar(mcp)
    assert r.status_code == 200 and r.json()["id"] == 1
    c = r.json()["result"]
    assert c["resultType"] == "complete" and c["isError"] is False
    assert c["structuredContent"]["data"]["estado"] == "desconocido"
    assert json.loads(c["content"][0]["text"]) == c["structuredContent"]


@pytest.mark.parametrize("pedida,dada", [
    ("2025-11-25", "2025-11-25"), ("2025-06-18", "2025-06-18"), ("2024-11-05", "2025-11-25")])
def test_initialize_anterior_sin_sesion(mcp, pedida, dada):  # noqa: F811
    r = pedir(mcp, antigua("initialize", {"protocolVersion": pedida, "capabilities": {},
                                          "clientInfo": {"name": "x", "version": "1"}}))
    assert r.status_code == 200 and "mcp-session-id" not in r.headers
    d = r.json()["result"]
    assert d["protocolVersion"] == dada and d["serverInfo"]["name"] == "ZascArr"
    cab = {"MCP-Protocol-Version": dada}
    aviso = pedir(mcp, {"jsonrpc": "2.0", "method": "notifications/initialized"}, cab)
    assert aviso.status_code == 202 and aviso.content == b""
    assert pedir(mcp, antigua("ping"), cab).json()["result"] == {}
    lista = pedir(mcp, antigua("tools/list"), cab).json()["result"]
    assert [t["name"] for t in lista["tools"]] == NOMBRES and "resultType" not in lista
    c = pedir(mcp, antigua("tools/call", {"name": "estado_sistema"}), cab).json()["result"]
    assert c["isError"] is False and "resultType" not in c


@pytest.mark.parametrize("cabeceras", [
    {"MCP-Protocol-Version": None}, {"MCP-Protocol-Version": "2025-11-25"}, {"Mcp-Method": None},
    {"Mcp-Method": "tools/list"}, {"Mcp-Name": None}, {"Mcp-Name": "otra"},
    {"Mcp-Name": "=?base64?%%%?="}])
def test_cabecera_distinta_del_cuerpo_es_32020(mcp, cabeceras):  # noqa: F811
    r = pedir(mcp, *moderna("tools/call", {"name": "estado_sistema"}, cabeceras=cabeceras))
    assert r.status_code == 400 and r.json()["error"]["code"] == -32020


def test_nombre_en_base64_se_descodifica(mcp):  # noqa: F811
    nombre = base64.b64encode(b"estado_sistema").decode()
    r = pedir(mcp, *moderna("tools/call", {"name": "estado_sistema"},
                            cabeceras={"Mcp-Name": f"=?base64?{nombre}?="}))
    assert r.status_code == 200


def test_falta_un_campo_de_meta(mcp):  # noqa: F811
    cuerpo, cab = moderna("tools/list")
    del cuerpo["params"]["_meta"][META + "clientCapabilities"]
    r = pedir(mcp, cuerpo, cab)
    assert r.status_code == 400 and r.json()["error"]["code"] == -32602
    del cuerpo["params"]["_meta"]
    r = pedir(mcp, cuerpo, cab)
    assert r.status_code == 400 and r.json()["error"]["code"] == -32602


def test_version_no_admitida_dice_las_admitidas(mcp):  # noqa: F811
    r = pedir(mcp, *moderna("tools/list", version="1900-01-01"))
    error = r.json()["error"]
    assert r.status_code == 400 and error["code"] == -32022
    assert error["data"] == {"supported": [MODERNA, "2025-11-25", "2025-06-18"],
                             "requested": "1900-01-01"}


def test_metodo_desconocido_es_404(mcp):  # noqa: F811
    r = pedir(mcp, *moderna("resources/list"))
    assert r.status_code == 404 and r.json()["error"]["code"] == -32601
    assert pedir(mcp, antigua("resources/list")).json()["error"]["code"] == -32601


@pytest.mark.parametrize("crudo,codigo", [
    (b"{", -32700), (b"\xff\xfe", -32700), (b"[" * 60000, -32700), (b'{"id": NaN}', -32700),
    (b"[]", -32600), (b'[{"jsonrpc":"2.0","id":1,"method":"ping"}]', -32600), (b"3", -32600),
    (b'{"jsonrpc":"2.0","id":null,"method":"ping"}', -32600),
    (b'{"jsonrpc":"2.0","id":true,"method":"ping"}', -32600),
    (b'{"jsonrpc":"2.0","id":"\\ud800","method":"ping"}', -32600),
    (b'{"jsonrpc":"1.0","id":1,"method":"ping"}', -32600),
    (b'{"jsonrpc":"2.0","id":1,"result":{}}', -32600),
    (b'{"jsonrpc":"2.0","id":1,"method":"ping","params":[]}', -32600)])
def test_lote_y_json_anidado_se_rechazan(mcp, crudo, codigo):  # noqa: F811
    from tests._mcp import CLAVE
    r = mcp.post("/mcp", content=crudo, headers={"Authorization": f"Bearer {CLAVE}",
                                                 "Content-Type": "application/json"})
    assert r.status_code == 400 and r.json()["error"]["code"] == codigo


def test_herramienta_desconocida(mcp):  # noqa: F811
    assert llamar(mcp, "borrar_todo").json()["error"]["code"] == -32602
    r = pedir(mcp, antigua("tools/call", {"name": "estado_sistema", "arguments": [1]}))
    assert r.json()["error"]["code"] == -32602


def test_error_de_la_herramienta_es_iserror(mcp):  # noqa: F811
    c = llamar(mcp, "buscar_series", {"q": "x", "limit": 99}).json()["result"]
    assert c["isError"] is True and c["structuredContent"]["status"] == "invalid_arguments"
    assert c["structuredContent"]["data"] is None


def test_list_solo_muestra_lo_que_permite_la_clave(mcp):  # noqa: F811
    lista = pedir(mcp, *moderna("tools/list"), clave=OTRA).json()["result"]["tools"]
    assert [t["name"] for t in lista] == [n for n in NOMBRES if n != "listar_pendientes"]
    c = llamar(mcp, "listar_pendientes", clave=OTRA).json()["result"]
    assert c["isError"] is True and c["structuredContent"]["status"] == "forbidden"


@pytest.mark.parametrize("metodo", ["GET", "DELETE", "PUT", "PATCH", "OPTIONS"])
def test_otros_metodos_son_405(mcp, metodo):  # noqa: F811
    from tests._mcp import CLAVE
    r = mcp.request(metodo, "/mcp", headers={"Authorization": f"Bearer {CLAVE}"})
    assert r.status_code == 405 and r.headers["allow"] == "POST"
