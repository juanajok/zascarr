# Benchmark BL-REC1 — Una importación que se corta a medias

> **Historia:** BL-REC1. **Fecha:** 2026-12-28. **Nivel 2** (mueve archivos y escribe en la base de datos).
> **ZascArr contrastado:** `b1867462`. Es insumo: **decide el PO**. Las referencias se han leído, no ejecutado, y no se ha copiado código.
> Los nombres son inventados. Especificación: [`especificacion-BL-REC1.md`](especificacion-BL-REC1.md).

## Conclusión

**Construir sobre lo propio, cambiando el orden.** Las cuatro referencias colocan el archivo y después lo registran, y si algo se corta se apoyan en volver a mirar la
carpeta. A ZascArr eso no le basta: al mirar la carpeta se pierde qué se había pedido.

ZascArr ya sabe arreglar el caso contrario, una ficha cuyo archivo no está. Si la ficha se guarda **antes** de que el archivo aparezca en la biblioteca y el original se
borra lo último, un corte deja siempre ese caso. No hacen falta tablas nuevas.

## Cómo lo resuelven

| Referencia | Orden | Si se corta después de mover |
|---|---|---|
| Sonarr `f8e9c8e` | Mueve (`ImportApprovedEpisodes.cs:136`) y luego registra (`:149`), archivo a archivo. Un fallo no para a los demás (`:200`) | Al repasar la carpeta de la serie, importa lo que no tiene ficha (`DiskScanService.cs:137-143`) |
| Kapowarr `c191dda` | Quita la descarga de la cola, mueve y registra (`post_processing.py:275-279`) | La descarga ya no está en la cola. Registrar es repasar la carpeta de la serie |
| Mylar3 `cdc94a4` | Mueve y después actualiza la base de datos (`PostProcessor.py:3294`, `:3331`) | Queda el archivo sin actualizar la base de datos |
| Suwayomi `c10e0a6` | Descarga en una carpeta temporal, escribe el tebeo, borra la temporal y lo marca (`ChaptersFilesProvider.kt:188-203`, `Downloader.kt:197`) | Repite la descarga desde la cola guardada. Si el tebeo ya está entero, lo reconoce y no lo baja otra vez (`:120-125`) |

- **Ninguna anota lo que está a punto de hacer.** Pueden permitírselo: Sonarr, Kapowarr y Suwayomi saben de qué serie es un archivo por la carpeta en la que está.
- **Sonarr deshace un movimiento a medias**, pero solo si el proceso sigue vivo (`DiskTransferService.cs:387`, `:470-476`).
- **Suwayomi escribe el tebeo directamente con su nombre final** (`ArchiveProvider.kt:73-76`): si se corta, queda uno incompleto. ZascArr ya evita eso con una copia oculta.

## Ensayos en local

Base desechable, archivos inventados y el código de `main` sin tocar. En la serie «Zorvak» falta el 11 y hay un deseo descargándose.

### Qué pasa hoy

| Ensayo | Resultado |
|---|---|
| **E1.** Falla el guardado final con 3 archivos | Los 3 quedan colocados y sin ficha. El siguiente ciclo no ve nada |
| … y después se actualiza la biblioteca | El 11 se registra **sin número y sin salir en «Por revisar»**. El deseo sigue en «Descargando…» |
| **E6.** … y el tebeo vuelve a descargarse | Se descarta como repetido y **el deseo sigue abierto** |
| **E2.** El proceso muere tras mover el segundo de 3 | Los 2 movidos quedan sin ficha; el tercero entra bien al reiniciar |
| **E11.** Se para el servicio con normalidad durante un movimiento | Igual que E2: el archivo termina de moverse y queda sin ficha |
| **E3.** La base de datos rechaza **un** archivo de 4 | **Se pierde el ciclo entero**: 2 quedan colocados sin ficha y los otros 2 ni se intentan |
| **E10.** El proceso muere tras colocar el archivo y antes de borrar el original | Se importa otra vez con otro nombre: «Zorvak #003 (1).cbz». El primero queda sin ficha |
| **E5.** El proceso muere a media copia entre discos | El original está intacto y se importa bien. Queda una copia oculta incompleta que nadie borra |
| **E12.** ZascArr puede leer el original, pero no borrarlo | **Cada ciclo deja otra copia** en la biblioteca, sin ficha: tres ciclos, tres archivos |
| **E7.** «Convertir CBR a CBZ al importar» encendido | En el ciclo normal **no convierte nunca**: choca con el cerrojo que tiene el propio ciclo |

E12 y E7 no se conocían. E12 repite la copia cada 15 minutos y, entre discos distintos, ocupa el tamaño entero cada vez.

### Qué pasaría con el orden nuevo

Se ha preparado a mano cada estado que puede dejar un corte y se ha ejecutado el importador de hoy:

| Estado tras el corte | Descargas y biblioteca | Resultado |
|---|---|---|
| **S2.** Ficha guardada, archivo sin colocar, original en descargas | Mismo disco | **El siguiente ciclo lo completa**: la misma ficha, un solo número 11 y el deseo cerrado. Otro ciclo no cambia nada |
| S2, y antes se actualiza la biblioteca | Mismo disco | Igual |
| **E14.** S2 | Otro disco | Se completa en el **segundo** ciclo. Si la biblioteca se comprueba al empezar el ciclo, en el **primero** |
| **S3.** Todo hecho, salvo borrar el original | Los dos casos | La biblioteca está bien y el deseo, cerrado. El original se queda en descargas como repetido |

## Qué se puede reutilizar

| Pieza | Qué aporta |
|---|---|
| `_triage_and_match` y `_reenlazar` (B7) | Si llega un archivo cuya ficha no tiene el suyo, recupera esa ficha con su número |
| `_comprobar_biblioteca` | Marca las fichas sin archivo, con sus frenos si falta el disco |
| `copiar_en_raiz` y `publicar_en_raiz` (ADR 0006) | Copia oculta comprobada y publicación que no pisa a nadie |
| Cerrojo de ciclo `(326, 2)` | Que no haya dos importaciones a la vez |

## Tres formas de hacerlo

| | A. La ficha antes que el archivo | B. Un diario de importaciones | C. Guardar archivo a archivo |
|---|---|---|---|
| **Idea** | Guardar la ficha, colocar el archivo y borrar el original al final | Anotar cada movimiento antes de hacerlo y repasar las notas al arrancar, como en la asignación | Lo que hacen Sonarr y Kapowarr |
| **Tras un corte** | Ficha sin archivo: ya se recupera sola | La nota dice qué falta | Archivo sin ficha, como hoy pero de uno en uno |
| **Coste** | Cambiar el orden | Una tabla, una migración y otro camino de recuperación | El menor |
| **Qué no cubre** | Que el original no se llegue a borrar (S3): queda como repetido | Nada de lo ensayado | El reinicio a mitad y conservar el deseo |

La nota de B se puede escribir en unos 2 ms desde otra conexión (E9), así que B también es viable. **Se recomienda A**: cubre lo que pide la historia con piezas ya probadas.

## Decisiones

| Idea | De | Decisión | Por qué |
|---|---|---|---|
| Guardar archivo a archivo, sin que un fallo pare a los demás | Sonarr | **Adoptar** | Hoy un error pierde el ciclo entero |
| Reconocer lo que ya se había hecho antes de repetirlo | Suwayomi | **Construir sobre lo propio** | ZascArr ya lo hace por contenido |
| Borrar lo temporal al final | Suwayomi | **Adaptar** | Lo último que se borra es el original |
| Mover primero y registrar después | Las cuatro | **Descartar** | Es lo que deja archivos sin ficha |
| Recuperar repasando la carpeta | Sonarr, Kapowarr | **Descartar** | Pierde el número y el deseo (E1) |
| Diario de importaciones | ADR 0006 | **Descartar por ahora** | Más piezas para el mismo resultado, salvo S3 |

**Licencias.** Kapowarr, Mylar3 y Sonarr son GPL-3.0; Suwayomi, MPL-2.0. Solo se toman ideas, no código.

## Límites

- Los cortes son muertes del proceso, no apagones: en un apagón puede perderse lo que el disco no había terminado de escribir.
- Los estados S2, S3 y E14 se han preparado a mano. El orden nuevo no está programado.
- No se ha mirado la Pi: no se sabe cuántas veces ha pasado allí.
