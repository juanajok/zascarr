# Especificación propuesta — neutralizar la unidad fija y el socket (M4)

> **Estado: borrador corregido tras revisión, pendiente de SecOps y aprobación
> humana. No cablea la migración, no habilita y no despliega.** Es el bloque M4
> del [contrato de migración segura](ops4-migracion-segura.md). Las pruebas usan
> un ejecutor falso; systemd real sigue **NOT RUN**.

## 1. Problema y corrección de diseño

La unidad fija heredada `zascarr-actualizar.service` y el socket
`zascarr-actualizar.socket` son vías de arranque que deben quedar impedidas
**antes** de sustituir. La primera versión de esta especificación proponía
`systemctl mask`, pero **no funciona en la instalación real**: el instalador
copia la unidad como fichero regular en `/etc/systemd/system`, y `mask` falla
si ya existe un fichero local con ese nombre (crea un enlace a `/dev/null` en
esa misma ruta). Enmascarar no es una opción para este layout.

La decisión D1 es conservar la unidad fija como *shim* fail-closed. Por eso M4
no la enmascara ni la borra: **detiene** el socket y la unidad y **verifica por
hash** que el fichero instalado es el shim esperado. Un hash distinto (una
generación antigua que ejecute `update.sh`, o un fichero manipulado) detiene la
migración antes de cualquier sustitución.

## 2. Contrato

`neutralizar(ejecutar=..., unidad=..., socket=..., ruta_unidad=...,
hash_esperado=...) -> Informe(ok, motivo)`:

1. `systemctl stop <socket>`: `0` o `5` (no cargada) se aceptan; otro código es
   `ERROR`.
2. `systemctl stop <unidad>`: igual.
3. Calcular SHA-256 de `ruta_unidad` (fichero regular, sin enlaces, tope 1 MiB).
   `hash_esperado` es el del shim **renderizado** con los valores de la
   instalación; si no coincide, `ERROR` con motivo `identidad`; no se sigue.
4. `systemctl is-active --quiet <unidad>`: `3`/`4` inactiva; `0` es
   `unidad_activa`; otro código es `estado_unidad`.
5. `systemctl is-active --quiet <socket>`: `3`/`4`; `0` es `socket_activo`;
   otro código es `estado_socket`.

No ejecuta `mask`, `unmask`, `daemon-reload` ni `enable`; no escribe estado, no
toca la admisión y no arranca la migración. `hash_esperado` lo fija el
operador/ejecutor desde el shim del repositorio, nunca desde una petición web.
El shim no tiene `[Install]`, así que `is-enabled` no es una garantía de
inactividad; la verificación real es el hash y `is-active`.

## 3. Pruebas propuestas

| ID | Escenario | Resultado |
|---|---|---|
| M4-1 | Secuencia correcta | `OK`; `stop` socket, `stop` unidad, dos `is-active`; hash verificado |
| M4-2 | Hash distinto o unidad ausente | `ERROR` `identidad`; no se sigue |
| M4-3 | Unidad activa | `ERROR` `unidad_activa` |
| M4-4 | Socket activo | `ERROR` `socket_activo` |
| M4-5 | `is-active` devuelve un código inesperado | `ERROR` `estado_unidad`/`estado_socket` |
| M4-6 | `stop` devuelve 5 | Se acepta y se sigue |
| M4-7 | Ejecutor roto o salida malformada | `ERROR`; motivo cerrado |
| M4-8 | Sin shell | Las llamadas son listas de argumentos; no hay metacaracteres |

## 4. Criterios de aceptación

- **AC-1.** Las ocho pruebas pasan con ejecutor falso y archivo temporal; no se
  ejecuta systemd, Docker ni red.
- **AC-2.** Un hash distinto detiene antes de tocar nada más; no se interpreta
  como neutralización correcta.
- **AC-3.** El módulo no escribe estado ni toca la admisión.
- **AC-4.** El cambio se limita al módulo, el ejecutor compartido y las pruebas;
  no cablea la migración, no cambia unidades ni el instalador.
- **AC-5.** La prueba con systemd real y la unidad real queda **NOT RUN** y es
  obligatoria antes de usar M4.

## 5. Límites

Un `stop` no cancela trabajos ya encolados ni un `start` externo; el cerrojo de
operaciones y la admisión son las barreras del contrato. El shim sigue
instalado y el nombre lógico de B1 no cambia. Si D1 cambiara a retirada, M4
necesitaría otra variante y M6 otro estado esperado; hoy no se implementan.
La migración no debe ejecutarse bajo una unidad del prefijo
`zascarr-actualizar*`: se detendría a sí misma y M6 la vería como trabajo
propio. Se invoca desde una unidad propia fuera de ese prefijo.
