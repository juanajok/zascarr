# ruff: noqa: E501
"""BL-IA03, pieza G: G0-b con el agente por la misma ruta que la app (especificación §8 y §8.1).

Con dobles del proveedor y de las fuentes (los de `test_investigar_pendiente.py`): nada sale a la
red ni a un proveedor real. I26 usa Postgres real para el libro y el cerrojo.
"""
from __future__ import annotations

import os
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.test_g0b_subordenes import CATALOGO, FUENTES, S_A, S_B, _cargar, _filas, _rellenar
from tests.test_investigar_pendiente import (
    _ajustes,
    _Cerrojo,
    _contexto,
    _Fuentes,
    _Libro,
    _Proveedor,
)
from zascarr.services import ia_coste
from zascarr.services import investigar_pendiente as ip


@pytest.fixture(scope="module")
def g():
    _cargar("medir_ambiguedad_cola")
    return _cargar("g0b")


# El catálogo de la foto va ordenado por `edicion`: la referencia de S_B depende de los UUID.
CATALOGO_IDS = (S_A, S_B)
_REF_B = f"r{sorted([f'catalogo:{x}' for x in CATALOGO_IDS]).index(f'catalogo:{S_B}') + 1}"
PROPUESTA = {"tipo": "propuesta", "edicion": _REF_B, "numero": None, "explicacion": "la de 2011"}
RESPONDIERON = "gcd=respondio;comic_vine=respondio"


def _expediente_sellado(g, tmp_path, n=3):
    exp = g.congelar(_filas(n_elegir=n, n_encontrar=0, n_numero=0), CATALOGO, semilla=1300, fuentes=FUENTES)
    ruta = tmp_path / "a.csv"
    g.exportar(exp, "elegir_edicion", ruta)
    _rellenar(ruta, {f"x{i:03d}": {"edicion": f"catalogo:{S_B}", "fuentes_consultadas": RESPONDIERON} for i in range(n)})
    return g.sellar_tarea(exp, "elegir_edicion", ruta)


async def _nada():
    return None


def _creador(**kw):
    """Un `ContextoIA` NUEVO por investigación, con dobles; cuenta cuántos se crean."""
    creados = []

    def crear():
        ctx = _contexto(**{k: (v() if callable(v) and k in ("libro", "cerrojo") else v) for k, v in kw.items()})
        creados.append(ctx)
        return ctx
    crear.creados = creados
    return crear


# --- I25: usa `investigar`, y 64 / 69 en la CLI ---------------------------------------------------


@pytest.mark.asyncio
async def test_g0b_agente_usa_investigar_con_un_contexto_por_caso(g, tmp_path, monkeypatch):
    exp = _expediente_sellado(g, tmp_path)
    llamadas = []
    original = ip.investigar

    async def espia(entrada, *, contexto, **kw):
        llamadas.append(entrada)
        return await original(entrada, contexto=contexto, **kw)

    monkeypatch.setattr(ip, "investigar", espia)
    crear = _creador(fuentes=("gcd", "comic_vine"), llamar=_Proveedor(PROPUESTA, PROPUESTA, PROPUESTA))
    nuevo = await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear,
                                   recargar_ajustes=_nada)
    t = nuevo["tareas"]["elegir_edicion"]
    assert len(llamadas) == 3 and len(crear.creados) == 3          # un contexto por investigación
    assert set(t["propuestas"]["agente"]) == set(t["muestra"])
    assert all(p["edicion"] == f"catalogo:{S_B}" for p in t["propuestas"]["agente"].values())
    assert t["huella_propuestas"]["agente"] == g.huella_de(t["propuestas"]["agente"])
    assert Decimal(t["gasto"]["agente"]) > 0
    # La entrada es la de la interfaz: ni ruta ni notas llegan al servicio.
    assert all("/media/" not in repr(e) and "empate" not in repr(e) for e in llamadas)
    casos = t["casos_agente"]
    assert [c["caso"] for c in casos] == t["muestra"] and all({"llamadas", "coste_reservado", "motivo"} <= set(c) for c in casos)


def test_g0b_agente_cli_sale_64_sin_tope_y_69_si_la_ia_no_esta_activada(g, tmp_path, monkeypatch, capsys):
    exp = _expediente_sellado(g, tmp_path)
    ruta_exp = tmp_path / "e.json"
    g.guardar_expediente(exp, ruta_exp)
    base = ["evaluar", "--expediente", str(ruta_exp), "--tarea", "elegir_edicion", "--estrategia", "agente"]
    assert g.main(base) == 64                                        # falta --tope-eur
    assert g.main([*base, "--tope-eur", "0"]) == 64
    monkeypatch.setattr(g, "_ajustes_de_la_instalacion", lambda: _ajustes(ia_enabled=False))

    async def sin_red(*a, **k):
        return None
    monkeypatch.setattr(g, "_recargar_ajustes", sin_red)
    assert g.main([*base, "--tope-eur", "1"]) == 69
    assert "Ajustes" in capsys.readouterr().err


# --- I29: secuencial con el cerrojo de producción y parada si está ocupado ------------------------


@pytest.mark.asyncio
async def test_g0b_secuencial_con_el_cerrojo_de_produccion_y_parada_si_esta_ocupado(g, tmp_path):
    exp = _expediente_sellado(g, tmp_path)
    cerrojos: list[_Cerrojo] = []

    def cerrojo():
        c = _Cerrojo()
        cerrojos.append(c)
        return c

    crear = _creador(fuentes=("gcd",), cerrojo=cerrojo, llamar=_Proveedor(PROPUESTA, PROPUESTA, PROPUESTA))
    await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear, recargar_ajustes=_nada)
    assert [(c.tomas, c.sueltas) for c in cerrojos] == [(1, 1)] * 3    # uno tras otro, cada uno soltado

    crear = _creador(cerrojo=lambda: _Cerrojo(libre=False), llamar=_Proveedor())
    with pytest.raises(g.ParadaEvaluacionError) as e:
        await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear, recargar_ajustes=_nada)
    assert e.value.codigo == 75 and e.value.motivo == "otra_investigacion_en_curso"


# --- Topes y paradas con 75 (I33 en G) ------------------------------------------------------------


@pytest.mark.asyncio
async def test_g0b_agente_para_con_75_y_no_guarda_si_el_tope_de_la_ejecucion_no_deja_reservar(g, tmp_path):
    exp = _expediente_sellado(g, tmp_path)
    crear = _creador(llamar=_Proveedor(PROPUESTA, PROPUESTA, PROPUESTA))
    with pytest.raises(g.ParadaEvaluacionError) as e:
        await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("0.0001"), crear_contexto=crear, recargar_ajustes=_nada)
    assert (e.value.codigo, e.value.motivo) == (75, "tope_ejecucion")
    assert exp["tareas"]["elegir_edicion"]["propuestas"] == {}


@pytest.mark.asyncio
async def test_g0b_agente_para_con_75_si_un_real_supera_la_reserva(g, tmp_path):
    exp = _expediente_sellado(g, tmp_path)
    crear = _creador(llamar=_Proveedor(PROPUESTA, PROPUESTA, PROPUESTA, tokens=(10_000_000, 10_000)))
    with pytest.raises(g.ParadaEvaluacionError) as e:
        await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1000"), crear_contexto=crear, recargar_ajustes=_nada)
    assert (e.value.codigo, e.value.motivo) == (75, "excedida")
    assert len(crear.creados) == 1                                   # para tras ese caso


@pytest.mark.parametrize("libro", [lambda: _Libro(agotado=True), lambda: _Libro(falla_ajuste=True)])
@pytest.mark.asyncio
async def test_g0b_agente_para_con_75_sin_presupuesto_mensual_o_sin_apuntar_el_gasto(g, tmp_path, libro):
    exp = _expediente_sellado(g, tmp_path)
    crear = _creador(libro=libro, llamar=_Proveedor(PROPUESTA, PROPUESTA, PROPUESTA))
    with pytest.raises(g.ParadaEvaluacionError) as e:
        await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear, recargar_ajustes=_nada)
    assert e.value.codigo == 75 and e.value.motivo in ("presupuesto_mensual", "gasto_no_apuntado")


@pytest.mark.asyncio
async def test_g0b_agente_recarga_los_ajustes_antes_de_cada_caso(g, tmp_path):
    exp = _expediente_sellado(g, tmp_path)
    recargas = []

    async def recargar():
        recargas.append(1)

    crear = _creador(llamar=_Proveedor(PROPUESTA, PROPUESTA, PROPUESTA))
    await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear, recargar_ajustes=recargar)
    assert len(recargas) == 3


@pytest.mark.asyncio
async def test_libro_con_tope_cuenta_lo_reservado_y_lo_ajustado(g):
    libro = g.LibroConTope(Decimal("0.0030"))
    libro.libro = _Libro()
    est = ia_coste.Estimacion(Decimal("0.0020"), 1, "por_uso", Decimal("1"), Decimal("1"))
    r = await libro.reservar(est, mes=datetime(2091, 1, 1).date(), tope_eur=Decimal("5"), tope_peticiones=None)
    assert r is not None and libro.acumulado == Decimal("0.0020")
    await libro.ajustar(r, Decimal("0.0005"))
    assert libro.acumulado == Decimal("0.0005") and not libro.excedida
    assert await libro.reservar(est, mes=r.mes, tope_eur=Decimal("5"), tope_peticiones=None) is not None
    assert await libro.reservar(est, mes=r.mes, tope_eur=Decimal("5"), tope_peticiones=None) is None
    assert libro.tope_superado and len(libro.libro.reservas) == 2
    await libro.ajustar(r, Decimal("0.0100"))
    assert libro.excedida


def test_informe_publica_el_gasto_del_agente(g, tmp_path):
    exp = _expediente_sellado(g, tmp_path, n=1)
    t = exp["tareas"]["elegir_edicion"]
    for e in ("boton", "agente"):
        t["propuestas"][e] = {c: {"edicion": f"catalogo:{S_B}", "numero": None, "motivo": None} for c in t["muestra"]}
        t["huella_propuestas"][e] = g.huella_de(t["propuestas"][e])
    t["gasto"] = {"agente": "0.0123"}
    ruta = tmp_path / "a.csv"
    salida = g.informe_tarea(exp, "elegir_edicion", ruta)
    assert salida["gasto_agente_eur"] == "0.0123"


# --- I26: Postgres real; la única escritura es ia_gasto ------------------------------------------

URL = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")
@pytest.mark.asyncio
async def test_g0b_reserva_en_ia_gasto_con_tope_mensual_y_por_ejecucion_y_solo_escribe_el_libro(g, tmp_path):
    from tests._pg import url_asyncpg

    url = url_asyncpg(URL)
    motor = create_async_engine(url, poolclass=NullPool)
    fab = async_sessionmaker(motor, expire_on_commit=False)
    escrituras: list[str] = []

    @event.listens_for(motor.sync_engine, "before_cursor_execute")
    def anotar(_c, _cur, sentencia, *_a):
        primera = sentencia.lstrip().split(None, 1)[0].upper()
        if primera in ("INSERT", "UPDATE", "DELETE"):
            escrituras.append(sentencia)

    reloj = lambda: datetime(2092, 5, 10, 12).astimezone()  # noqa: E731
    ajustes = _ajustes(ia_presupuesto_mensual_eur="0.02")

    def crear():
        ctx = ip.ContextoIA(vigentes=lambda: ajustes, fuentes=("gcd",), buscar=_Fuentes(),
                            libro=ia_coste.LibroGastoPostgres(fab), cerrojo=ip.CerrojoPostgres(url),
                            valores=frozenset(), reloj=reloj, llamar=_Proveedor(PROPUESTA, tokens=(None, None)))
        return ctx

    async def limpiar():
        async with fab() as s:
            await s.execute(text("DELETE FROM ia_gasto WHERE mes = '2092-05-01'"))
            await s.commit()

    await limpiar()
    try:
        exp = _expediente_sellado(g, tmp_path)
        nuevo = await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear, recargar_ajustes=_nada)
        assert len(nuevo["tareas"]["elegir_edicion"]["propuestas"]["agente"]) == 3
        assert escrituras and all("ia_gasto" in s for s in escrituras)
        gastado = (await ia_coste.LibroGastoPostgres(fab).estado(datetime(2092, 5, 1).date())).reservado_eur
        assert gastado > 0

        # Reiniciar conserva el gasto: con el presupuesto mensual casi lleno, la siguiente para con 75.
        ajustes.ia_presupuesto_mensual_eur = str(gastado)
        with pytest.raises(g.ParadaEvaluacionError) as e:
            await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear, recargar_ajustes=_nada)
        assert (e.value.codigo, e.value.motivo) == (75, "presupuesto_mensual")
        # Y el tope de la ejecución para antes de llamar, sin tocar la base.
        ajustes.ia_presupuesto_mensual_eur = "5"
        antes = len(escrituras)
        with pytest.raises(g.ParadaEvaluacionError) as e:
            await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("0.0001"), crear_contexto=crear, recargar_ajustes=_nada)
        assert e.value.motivo == "tope_ejecucion" and len(escrituras) == antes
    finally:
        await limpiar()
        await motor.dispose()


# --- Casos cuya carpeta no usa el agente (§8.1) ---------------------------------------------------


def _con_botón(g, exp):
    t = exp["tareas"]["elegir_edicion"]
    t["propuestas"]["boton"] = {c: {"edicion": None, "numero": None, "motivo": None} for c in t["muestra"]}
    t["huella_propuestas"]["boton"] = g.huella_de(t["propuestas"]["boton"])
    return exp


@pytest.mark.asyncio
async def test_g0b_agente_anota_los_casos_cuya_carpeta_no_usa_y_el_informe_los_lee_aparte(g, tmp_path):
    exp = _con_botón(g, _expediente_sellado(g, tmp_path))
    foto = exp["tareas"]["elegir_edicion"]["foto"]
    foto["x001"]["carpeta"] = "biblioteca-privada"            # un valor de la instalación
    exp["tareas"]["elegir_edicion"]["huella_foto"] = g.huella_de(foto)

    def crear():
        ctx = _contexto(fuentes=("gcd",), llamar=_Proveedor(PROPUESTA))
        ctx.valores = frozenset({"biblioteca-privada"})
        return ctx

    nuevo = await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear,
                                   recargar_ajustes=_nada)
    t = nuevo["tareas"]["elegir_edicion"]
    assert t["casos_sin_carpeta"] == ["x001"]
    salida = g.informe_tarea(nuevo, "elegir_edicion", tmp_path / "a.csv")
    desglose = salida["carpeta_no_usada"]
    assert desglose["casos"] == 1
    assert (desglose["afectados"]["n"], desglose["resto"]["n"]) == (1, 2)
    assert desglose["afectados"]["agente"]["aciertos"] == 1 and desglose["resto"]["agente"]["aciertos"] == 2
    assert desglose["resto"]["boton"]["abstenciones"] == 2 and desglose["resto"]["mejora_pp"] == 100.0
    assert salida["n"] == 3 and salida["agente"]["aciertos"] == 3      # el total y su veredicto no cambian
    assert "biblioteca-privada" not in str(salida) and "x001" not in str(salida)


def test_g0b_informe_sin_lista_de_carpetas_o_sin_afectados(g, tmp_path):
    exp = _con_botón(g, _expediente_sellado(g, tmp_path, n=1))
    t = exp["tareas"]["elegir_edicion"]
    t["propuestas"]["agente"] = dict(t["propuestas"]["boton"])
    t["huella_propuestas"]["agente"] = g.huella_de(t["propuestas"]["agente"])
    assert g.informe_tarea(exp, "elegir_edicion", tmp_path / "a.csv")["carpeta_no_usada"] is None
    t["casos_sin_carpeta"] = []
    desglose = g.informe_tarea(exp, "elegir_edicion", tmp_path / "a.csv")["carpeta_no_usada"]
    assert desglose["casos"] == 0 and desglose["afectados"] is None and desglose["resto"]["n"] == 1
