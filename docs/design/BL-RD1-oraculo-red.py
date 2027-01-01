"""Control RED acotado de C1/C6, para ejecutar sobre el snapshot del pipeline.

No sustituye las pruebas de integración, PostgreSQL ni navegador de la SPEC.
El código 42 solo representa una discrepancia comprobada en esta regla; un
error al cargar o ejecutar el código de la persona desarrolladora es 1.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path
from types import SimpleNamespace

SERVICIO = Path('/src/src/zascarr/services/vinculacion_previa.py')


def archivo(identificador: str, **cambios: object) -> SimpleNamespace:
    """Construye los atributos de salida relevantes de una fila de la página."""
    valores = dict(id=identificador, marcable=True, marcado=False,
                   numero='1', numero_origen='nombre', issue_existente=False,
                   eleccion=None, issue_id_elegida=None, repetido_con=[], conflictos=[])
    valores.update(cambios)
    return SimpleNamespace(**valores)


def main() -> int:
    modulo = ast.parse(SERVICIO.read_text(encoding='utf-8'))
    funciones = {n.name: n for n in modulo.body if isinstance(n, ast.FunctionDef)}
    if 'propuesta_inicial' not in funciones:
        print('RED C1: falta la regla pura propuesta_inicial en el servicio')
        return 42

    # Se cargan las funciones puras del módulo, sin ejecutar su código de E/S ni
    # importar la aplicación: el snapshot aislado no contiene sus dependencias.
    nombres = {'propuesta_inicial'}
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
    arbol = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0),
                             *definiciones], type_ignores=[])
    espacio = {'__name__': 'control_bl_rd1'}
    exec(compile(ast.fix_missing_locations(arbol), str(SERVICIO), 'exec'), espacio)
    regla = espacio['propuesta_inicial']
    conflicto = SimpleNamespace(severidad='conflicto')
    aviso = SimpleNamespace(severidad='aviso')
    filas = [archivo('claro'), archivo('con_aviso', conflictos=[aviso]),
             archivo('elegido', issue_existente=True, eleccion={'issue_id': 'destino'},
                     issue_id_elegida='destino'),
             archivo('persona', numero_origen='persona'),
             archivo('bloqueado', marcable=False), archivo('repetido', repetido_con=['bloqueado']),
             archivo('conflicto', conflictos=[conflicto]),
             archivo('publicacion', issue_existente=True)]
    respuesta = SimpleNamespace(archivos=filas, avisos_de_grupo=[])
    resultado = regla(respuesta)
    if set(resultado) != {'claro', 'con_aviso', 'elegido'}:
        print('RED C1: la propuesta incluye dudas o excluye el archivo claro')
        return 42
    respuesta.avisos_de_grupo = [conflicto]
    if list(regla(respuesta)):
        print('RED C1: un conflicto de grupo no vacía la propuesta')
        return 42
    print('C1: propuesta conservadora comprobada en casos aislados')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print(f'Error de ejecución del control: {type(error).__name__}', file=sys.stderr)
        sys.exit(1)
