"""Propuesta de control ampliado para C1/C6; NO está aprobada ni cableada en el run.

Sustituir el control existente exige decisión del operador. Este archivo solo
demuestra qué casos adicionales podrían comprobarse sin PostgreSQL ni navegador.
El código 42 se reserva a una discrepancia funcional comprobada; un error de
carga o ejecución del código de la persona desarrolladora es 1.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path
from types import SimpleNamespace

SERVICIO = Path('/src/src/zascarr/services/vinculacion_previa.py')


class DiscrepanciaError(Exception):
    """El comportamiento observado contradice un caso exigido por la SPEC."""


def exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        raise DiscrepanciaError(mensaje)


def fila(identificador: str, **cambios: object) -> SimpleNamespace:
    valores = dict(id=identificador, marcable=True, marcado=False,
                   numero='1', numero_origen='nombre', issue_existente=False,
                   eleccion=None, issue_id_elegida=None, repetido_con=[], conflictos=[])
    valores.update(cambios)
    return SimpleNamespace(**valores)


def cargar_funciones(nombres: set[str]) -> dict[str, object]:
    modulo = ast.parse(SERVICIO.read_text(encoding='utf-8'))
    funciones = {n.name: n for n in modulo.body if isinstance(n, ast.FunctionDef)}
    for nombre in sorted(nombres):
        exigir(nombre in funciones, f'falta la regla pura {nombre} en el servicio')
    # Solo se extraen funciones puras: el snapshot no trae las dependencias del módulo.
    pendientes = list(nombres)
    while pendientes:
        actual = funciones[pendientes.pop()]
        for nombre in (n.id for n in ast.walk(actual) if isinstance(n, ast.Name)):
            if nombre in funciones and nombre not in nombres:
                nombres.add(nombre)
                pendientes.append(nombre)
    definiciones = []
    for nombre in sorted(nombres):
        nodo = funciones[nombre]
        nodo.decorator_list = []
        definiciones.append(nodo)
    arbol = ast.Module(body=[
        ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0),
        *definiciones,
    ], type_ignores=[])
    espacio = {'__name__': 'control_bl_rd1_ampliado'}
    exec(compile(ast.fix_missing_locations(arbol), str(SERVICIO), 'exec'), espacio)
    return espacio


def comprobar_propuesta(regla) -> None:
    conflicto = SimpleNamespace(severidad='conflicto')
    aviso = SimpleNamespace(severidad='aviso')
    filas = [
        fila('claro'),
        fila('con_aviso', conflictos=[aviso]),
        fila('elegido', issue_existente=True, eleccion={'issue_id': 'destino'},
             issue_id_elegida='destino'),
        fila('persona', numero_origen='persona'),
        fila('bloqueado', marcable=False),
        fila('repetido', repetido_con=['bloqueado']),
        fila('conflicto', conflictos=[conflicto]),
        fila('publicacion', issue_existente=True),
    ]
    respuesta = SimpleNamespace(archivos=filas, avisos_de_grupo=[])
    resultado = regla(respuesta)
    exigir(isinstance(resultado, list), 'la propuesta no devuelve una lista')
    exigir(len(resultado) == len(set(resultado)), 'la propuesta repite un mismo archivo')
    exigir(set(resultado) == {'claro', 'con_aviso', 'elegido'},
           'la propuesta incluye dudas, excluye un claro o no respeta la elección')
    respuesta.avisos_de_grupo = [aviso]
    exigir(set(regla(respuesta)) == {'claro', 'con_aviso', 'elegido'},
           'un aviso de grupo no debe vaciar la propuesta')
    respuesta.avisos_de_grupo = [conflicto]
    exigir(not list(regla(respuesta)), 'un conflicto de grupo debe vaciar la propuesta')


def comprobar_marcar_todos(regla) -> None:
    conflicto = SimpleNamespace(severidad='conflicto')
    casos = [
        (
            'decisiones explícitas y repetidos no marcados',
            [
                fila('manual', numero_origen='persona', conflictos=[conflicto]),
                fila('claro', repetido_con=['bloqueado']),
                fila('bloqueado', marcable=False),
                fila('conflicto', conflictos=[conflicto]),
            ],
            {'manual', 'claro'}, 0,
        ),
        (
            'repetido con uno ya marcado',
            [
                fila('marcado', marcado=True),
                fila('otro', repetido_con=['marcado']),
            ],
            set(), 1,
        ),
        (
            'dos repetidos sin marcar',
            [
                fila('a', repetido_con=['b']),
                fila('b', repetido_con=['a']),
            ],
            set(), 2,
        ),
        (
            'sin candidatos',
            [fila('bloqueado', marcable=False), fila('conflicto', conflictos=[conflicto])],
            set(), 0,
        ),
    ]
    for nombre, filas, esperados, repetidos_esperados in casos:
        salida = regla(SimpleNamespace(archivos=filas, avisos_de_grupo=[]))
        exigir(isinstance(salida, tuple) and len(salida) == 2,
               f'{nombre}: la regla no devuelve (elegidos, repetidos)')
        elegidos, repetidos = salida
        exigir(isinstance(elegidos, list) and len(elegidos) == len(set(elegidos)),
               f'{nombre}: elegidos no es una lista única')
        exigir(set(elegidos) == esperados, f'{nombre}: elegidos inesperados')
        exigir(repetidos == repetidos_esperados, f'{nombre}: recuento de repetidos inesperado')


def main() -> int:
    funciones = cargar_funciones({'propuesta_inicial', 'elegibles_para_marcar_todos'})
    comprobar_propuesta(funciones['propuesta_inicial'])
    comprobar_marcar_todos(funciones['elegibles_para_marcar_todos'])
    print('C1/C6: propuesta conservadora y marcar todos comprobados en casos aislados')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except DiscrepanciaError as error:
        print(f'RED C1/C6: {error}')
        sys.exit(42)
    except Exception as error:
        print(f'Error de ejecución del control: {type(error).__name__}', file=sys.stderr)
        sys.exit(1)
