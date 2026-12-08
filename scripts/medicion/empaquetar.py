#!/usr/bin/env python3
"""empaquetar.py — Varios scripts de medición en un único programa para stdin (BL-IA01b).

Concatenar scripts no sirve: `from __future__ import annotations` solo puede ir al principio
de un fichero. Este empaquetador emite un programa que registra cada módulo en `sys.modules` a
partir de su texto (`compile` + `exec`) y llama al `main` del último, con los argumentos:

    python3 scripts/medicion/empaquetar.py medir_ambiguedad_cola medir_busqueda_fuentes \\
        | ssh pi@… docker exec -i zascarr-orquestador python - --muestra 100

Solo acepta nombres de módulo (`[a-z_][a-z0-9_]*`) de ficheros que estén en `scripts/medicion/`.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

DIRECTORIO = Path(__file__).resolve().parent
_NOMBRE = re.compile(r"^[a-z_][a-z0-9_]*$")

_CARGADOR = '''import sys as _sys
import types as _types

_MODULOS = {modulos}
for _nombre, _texto in _MODULOS:
    _modulo = _types.ModuleType(_nombre)
    _modulo.__file__ = "<empaquetado:" + _nombre + ">"
    _sys.modules[_nombre] = _modulo
    exec(compile(_texto, _modulo.__file__, "exec"), _modulo.__dict__)
_sys.exit(_sys.modules[{ultimo!r}].main(_sys.argv[1:]))
'''


class NombreNoValidoError(ValueError):
    pass


def empaquetar(nombres: list[str]) -> str:
    if not nombres:
        raise NombreNoValidoError("Indica al menos un módulo.")
    modulos = []
    for nombre in nombres:
        if not _NOMBRE.fullmatch(nombre):
            raise NombreNoValidoError(f"«{nombre}» no es un nombre de módulo.")
        fichero = (DIRECTORIO / f"{nombre}.py").resolve()
        if fichero.parent != DIRECTORIO or not fichero.is_file():
            raise NombreNoValidoError(f"No hay ningún script «{nombre}» en scripts/medicion.")
        modulos.append((nombre, fichero.read_text(encoding="utf-8")))
    return _CARGADOR.format(modulos=repr(modulos), ultimo=nombres[-1])


def main(argv: list[str]) -> int:
    try:
        sys.stdout.write(empaquetar(argv))
    except NombreNoValidoError as exc:
        print(exc, file=sys.stderr)
        return 64
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
