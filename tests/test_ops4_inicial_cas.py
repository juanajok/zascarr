"""Pruebas aisladas de publicación inicial condicional."""

from __future__ import annotations

import multiprocessing
import os

import pytest

from deploy.ops import escritor_estado_actualizar_ops4 as escritor


def _terminal(schema: int = 2) -> dict[str, object]:
    if schema == 1:
        return {
            "schema": 1,
            "id": "a" * 32,
            "estado": "hecha",
            "inicio_epoch": 1,
            "actualizado_epoch": 2,
        }
    inicio = escritor.estado_inicial("a" * 32, 1)
    resultado = escritor.calcular_transicion(
        inicio, "hecha", ahora=2, fase="fin", codigo=escritor.CODIGO_EXITO
    )
    assert resultado is not None
    return resultado


def _competir(ruta, inicio, barrera, cola):
    barrera.wait()
    cola.put(escritor.publicar_inicial_condicional(ruta, inicio, None).value)


def test_dos_procesos_compiten_por_ausencia(tmp_path):
    ruta = tmp_path / "estado.json"
    ctx = multiprocessing.get_context("fork")
    barrera, cola = ctx.Barrier(2), ctx.Queue()
    procesos = [
        ctx.Process(
            target=_competir, args=(ruta, escritor.estado_inicial(c * 32, 3), barrera, cola)
        )
        for c in "bc"
    ]
    for proceso in procesos:
        proceso.start()
    for proceso in procesos:
        proceso.join(10)
        assert proceso.exitcode == 0
    assert sorted(cola.get(timeout=2) for _ in procesos) == ["invalido", "ok"]
    assert escritor.leer_estado_estricto(ruta)[1]["id"] in {"b" * 32, "c" * 32}


@pytest.mark.parametrize("schema", [1, 2])
def test_terminal_completo_o_discrepancia(tmp_path, schema):
    ruta = tmp_path / "estado.json"
    previo = _terminal(schema)
    assert escritor.escribir_estado(ruta, previo) == escritor.ResultadoEscritura.OK
    distinto = previo | {"actualizado_epoch": 3}
    nuevo = escritor.estado_inicial("b" * 32, 4)
    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo, distinto)
        == escritor.ResultadoEscritura.INVALIDO
    )
    assert escritor.leer_estado_estricto(ruta)[1] == previo
    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo, previo) == escritor.ResultadoEscritura.OK
    )
    assert escritor.leer_estado_estricto(ruta)[1] == nuevo
    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo, previo)
        == escritor.ResultadoEscritura.INVALIDO
    )


@pytest.mark.parametrize("inicio", [1, 4])
def test_no_se_reutiliza_id_de_terminal_aunque_cambie_epoca(tmp_path, inicio):
    ruta = tmp_path / "estado.json"
    terminal = _terminal()
    assert escritor.escribir_estado(ruta, terminal) is escritor.ResultadoEscritura.OK
    nuevo = escritor.estado_inicial("a" * 32, inicio)
    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo, terminal)
        is escritor.ResultadoEscritura.INVALIDO
    )
    assert escritor.leer_estado_estricto(ruta)[1] == terminal


def test_lectura_invalida_y_argumentos_invalidos_no_publican(tmp_path):
    ruta = tmp_path / "estado.json"
    ruta.write_text('{"schema":1,"schema":1}')
    nuevo = escritor.estado_inicial("b" * 32, 4)
    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo, None)
        == escritor.ResultadoEscritura.INVALIDO
    )
    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo, nuevo)
        == escritor.ResultadoEscritura.INVALIDO
    )
    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo | {"head0": "a" * 40}, None)
        == escritor.ResultadoEscritura.INVALIDO
    )
    assert ruta.read_text() == '{"schema":1,"schema":1}'


def test_subtipo_de_cadena_no_puede_suplantar_unidad_ni_resultado(tmp_path):
    class CadenaSuplantada(str):
        def __eq__(self, otro):
            return True

        def __ne__(self, otro):
            return False

    ruta = tmp_path / "estado.json"
    falso = escritor.estado_inicial("b" * 32, 4)
    falso["unidad"] = CadenaSuplantada("unidad-falsa")
    assert not escritor.validar_estado(falso)
    assert (
        escritor.publicar_inicial_condicional(ruta, falso, None)
        is escritor.ResultadoEscritura.INVALIDO
    )
    assert not ruta.exists()
    terminal = _terminal()
    terminal["resultado"] = CadenaSuplantada("resultado-falso")
    assert not escritor.validar_estado(terminal)


def test_transicion_rechaza_identidad_y_epoca_con_igualdad_manipulada():
    class Identidad(str):
        def __ne__(self, otro):
            return False

    class Epoca(int):
        def __ne__(self, otro):
            return False

    inicial = escritor.estado_inicial("a" * 32, 1)
    assert escritor.calcular_transicion(
        inicial, "en_curso", ahora=2, id_=Identidad("b" * 32),
    ) is None
    assert escritor.calcular_transicion(
        inicial, "en_curso", ahora=2, inicio_epoch=Epoca(999),
    ) is None


def test_clave_subtipo_de_str_no_es_un_esquema_canonico():
    class Clave(str):
        pass

    inicial = escritor.estado_inicial("b" * 32, 4)
    inicial[Clave("unidad")] = inicial.pop("unidad")
    assert not escritor.validar_estado(inicial)


def test_fallo_cerrojo_y_fsync_no_son_exito(tmp_path, monkeypatch):
    ruta = tmp_path / "estado.json"
    nuevo = escritor.estado_inicial("b" * 32, 4)
    with monkeypatch.context() as m:
        m.setattr(escritor, "_tomar_cerrojo", lambda _: False)
        assert (
            escritor.publicar_inicial_condicional(ruta, nuevo, None)
            == escritor.ResultadoEscritura.INCIERTO
        )

    def falla(_fd):
        raise OSError("fsync")

    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo, None, fsync=falla)
        == escritor.ResultadoEscritura.INCIERTO
    )
    assert not ruta.exists()
    assert not list(tmp_path.glob(".estado.json.tmp-*"))


def test_fsync_directorio_incierto_aunque_ya_se_renombro(tmp_path):
    ruta = tmp_path / "estado.json"
    llamadas = 0

    def fsync(fd):
        nonlocal llamadas
        llamadas += 1
        if llamadas == 2:
            raise OSError("directorio")
        os.fsync(fd)

    nuevo = escritor.estado_inicial("b" * 32, 4)
    assert (
        escritor.publicar_inicial_condicional(ruta, nuevo, None, fsync=fsync)
        == escritor.ResultadoEscritura.INCIERTO
    )
    assert escritor.leer_estado_estricto(ruta)[1] == nuevo
