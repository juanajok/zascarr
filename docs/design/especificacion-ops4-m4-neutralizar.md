# Especificación propuesta — neutralizar la unidad fija y el socket (M4)

> **Estado: borrador, pendiente de SecOps y aprobación humana. No implementa el
> ejecutor de migración, no habilita y no despliega.** Es el bloque M4 del
> [contrato de migración segura](ops4-migracion-segura.md). Las pruebas son con
> un ejecutor falso; systemd real sigue **NOT RUN** hasta la VM.

## 1. Problema

La unidad fija heredada `zascarr-actualizar.service` y el socket
`zascarr-actualizar.socket` son vías de arranque que deben quedar impedidas
**antes** de sustituir componentes. Hoy el instalador las deja instaladas y no
hay ningún paso que las neutralice. `disable` no basta: la unidad fija no tiene
`[Install]`. El socket tiene `Accept=yes` e instancia el auxiliar por conexión.

## 2. Contrato

`neutralizar(ejecutar=ejecutar_systemctl, unidad=..., socket=...)` ejecuta, en
este orden, con `argv` fijo y sin shell:

1. `systemctl stop <socket>`; un `5` (no cargada) se acepta, otro error detiene.
2. `systemctl stop <unidad>`; igual.
3. `systemctl mask <unidad>`; debe devolver 0.
4. `systemctl daemon-reload`; debe devolver 0.
5. Verificar: `is-active --quiet <unidad>` no debe devolver 0 (se aceptan `3`
   inactiva y `4` no encontrada); `is-enabled <unidad>` debe imprimir `masked`;
   `is-active --quiet <socket>` no debe devolver 0 (`3` o `4`).
6. Cualquier fallo, salida inesperada o timeout devuelve `ERROR` con un motivo
   cerrado; no se continúa.

No borra el fichero de la unidad: la máscara conserva el shim y mantiene el
nombre lógico de B1. No hace `unmask`, no toca la plantilla de trabajo, no
escribe estado y no arranca la migración. `ejecutar` recibe una lista de
argumentos y devuelve `(codigo, salida)`; el ejecutor real usa `PATH` fijo,
`LC_ALL=C`, `stdin` cerrado, sin shell y plazo de 5 s.

## 3. Pruebas propuestas (con ejecutor falso)

| ID | Escenario | Resultado |
|---|---|---|
| M4-1 | Secuencia correcta | `OK`; llamadas en el orden esperado; `stop`/`mask`/`reload` y tres verificaciones |
| M4-2 | `mask` falla | `ERROR`; no se verifica ni se declara éxito |
| M4-3 | `daemon-reload` falla | `ERROR` |
| M4-4 | La unidad sigue activa | `ERROR` |
| M4-5 | `is-enabled` no dice `masked` | `ERROR` |
| M4-6 | El socket sigue activo | `ERROR` |
| M4-7 | `stop` devuelve 5 (no cargada) | Se acepta y se sigue con `mask` |
| M4-8 | Salida inesperada o timeout | `ERROR`; motivo cerrado |
| M4-9 | No hay shell | Ningún argumento contiene metacaracteres; el ejecutor recibe listas |

## 4. Criterios de aceptación

- **AC-1.** Las nueve pruebas pasan con un ejecutor falso; no se ejecuta
  systemd, Docker ni red.
- **AC-2.** El módulo no escribe estado ni toca la admisión; solo ejecuta
  systemctl con argv fijo.
- **AC-3.** Un fallo en cualquier paso devuelve `ERROR` y no se interpreta como
  neutralización correcta.
- **AC-4.** El cambio se limita al módulo nuevo y sus pruebas; no cablea la
  migración, no cambia unidades ni el instalador.
- **AC-5.** La prueba con systemd real en VM queda **NOT RUN** y es obligatoria
  antes de usar M4 en una migración.

## 5. Límites

Una máscara no cancela trabajos ya encolados ni garantiza que un `start`
externo no pueda producirse por otra vía; el cerrojo de operaciones y la
admisión son las barreras del contrato. `mask` puede fallar si el sistema de
ficheros de `/etc/systemd/system` es de solo lectura; entonces se aborta. Este
documento no autoriza ejecutar nada en la Pi.
