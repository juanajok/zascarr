# Especificación propuesta — verificación final de la migración (M6)

> **Estado: borrador, pendiente de SecOps y aprobación humana. No cablea la
> migración, no escribe estado y no despliega.** Es el bloque M6 del
> [contrato de migración segura](ops4-migracion-segura.md). Las pruebas usan un
> ejecutor falso y archivos temporales; la VM con systemd real sigue **NOT RUN**.

## 1. Problema

Después de neutralizar la unidad fija y sustituir los archivos, la migración
debe comprobar el estado efectivo antes de publicar y reabrir la admisión. Una
comprobación que solo mire el código de retorno de `mask` o el SHA calculado
antes de escribir no basta: hay que leer el estado de systemd y los archivos
instalados.

## 2. Contrato

`verificar(ejecutar=ejecutar_systemctl, unidad_fija=..., socket=...,
hashes={ruta: sha256_hex}) -> Informe(ok, motivo)`:

1. `systemctl is-active --quiet <unidad_fija>`: debe devolver `3` (inactiva) o
   `4` (no encontrada); `0` o cualquier otro código es fallo.
2. `systemctl is-enabled <unidad_fija>`: la salida debe ser `masked`.
3. `systemctl is-active --quiet <socket>`: `3` o `4`.
4. `systemctl list-jobs --no-legend --no-pager`: ninguna línea puede contener
   `zascarr-actualizar`; un fallo de la consulta o una salida no interpretable
   es fallo.
5. Para cada `ruta` de `hashes`: abrir con `O_NOFOLLOW | O_CLOEXEC`, exigir
   fichero regular, leer como máximo 1 MiB, calcular SHA-256 y comparar. Una
   ruta relativa, un enlace, un fichero ausente, demasiado grande o un hash
   distinto es fallo.

Devuelve `Informe(True, "ok")` solo si todo pasa; en cualquier otro caso
`Informe(False, motivo)` con un motivo cerrado. No escribe, no recarga systemd,
no toca la admisión y no decide por sí solo publicar o reabrir: eso queda en el
ejecutor y en los gates humanos.

## 3. Pruebas propuestas

| ID | Escenario | Resultado |
|---|---|---|
| M6-1 | Todo correcto | `OK` |
| M6-2 | Unidad fija activa | `ERROR` |
| M6-3 | Unidad no enmascarada | `ERROR` |
| M6-4 | Socket activo | `ERROR` |
| M6-5 | Trabajo OPS4 en `list-jobs` | `ERROR` |
| M6-6 | Hash distinto, ausente, enlace o ruta relativa | `ERROR` |
| M6-7 | Fichero mayor de 1 MiB | `ERROR` |
| M6-8 | `systemctl` falla o salida no interpretable | `ERROR` |

## 4. Criterios de aceptación

- **AC-1.** Las ocho pruebas pasan con directorios temporales y ejecutor falso;
  no se ejecuta systemd, Docker ni red.
- **AC-2.** Cualquier fallo devuelve `ERROR`; no se interpreta como verificación
  correcta.
- **AC-3.** El módulo es de solo lectura: no escribe archivos ni estado.
- **AC-4.** El cambio se limita al módulo y sus pruebas; no cablea M6.
- **AC-5.** La verificación con systemd real y archivos reales queda **NOT RUN**.

## 5. Límites

Un hash correcto no demuestra que el servicio arranque sano ni que la base de
datos migró; eso pertenece al ejecutor y a las pruebas de VM. La lista de
trabajos es una foto: con el cerrojo de operaciones y la admisión cerrada, un
trabajo nuevo que respeta el protocolo no debería aparecer, pero un escritor
externo queda fuera del modelo.
