# BL-SAGA1 — ficha corta de benchmark (nivel 1): leer una saga seguida

> **Historia:** [especificación](especificacion-BL-SAGA1-leer-una-saga.md) (D-7) · 2026-12-23 · código contrastado: `origin/main` `bc72a1c1`.
> **Método:** lectura del código público. **NOT RUN** sobre las aplicaciones. No se copia código.

**Problema observado.** La saga tiene orden y progreso, pero el lector sigue por la serie. Un número que solo está en un tomo sale como
«No disponible» y se pide. No se ha medido cuántos casos hay en la biblioteca real.

## Referencias

| Referencia | Commit | Licencia |
|---|---|---|
| Kavita: `ReadingListController.cs` (`GetNextChapter`) y `reading-list-detail.component.ts` (`read`, `continue`) | `40032ff0` | GPL-3.0 |
| Komga: `ReadListController.kt` (`books/{bookId}/next`) y `DivinaReader.vue` (contexto en la URL) | `83356fe9` | MIT |

## Resultado por idea

| Idea | Cómo lo resuelven | Decisión en ZascArr |
|---|---|---|
| Contexto de lectura | Ambas llevan el id de la lista en la URL del lector | **Construir sobre lo propio:** ya es así con `?lista=` (BL-LEC9) |
| Leer y continuar | Kavita separa «leer» (el primero) y «continuar» (el primero sin terminar) | **Adaptar:** un solo botón cuyo texto depende del progreso; prioriza lo que está a medias |
| Todo leído | `continue` de Kavita vuelve al primero | **Adoptar**, con el texto «Leer la saga de nuevo» |
| Localizar el siguiente | Ambas buscan el capítulo o libro actual en la lista | **Mejorar:** con un tomo que cubre varios puntos hace falta decir por cuál vas (`en`) |
| Elementos sin archivo | En los fragmentos leídos, los elementos son libros o capítulos existentes; no se ha comprobado cómo tratan los ausentes | **Construir sobre lo propio:** saltar y nombrar |

**Supuestos que no valen aquí.** Una lista de Kavita o Komga contiene elementos de su biblioteca. Una saga de ZascArr puede incluir números que no tienes.

**Invariantes.** Abrir una saga no escribe; un tomo leído no marca sus números en la base de datos; una marca de tomo obsoleta no cuenta.

**Casos previos a implementar:** CA-1 a CA-21 de la especificación. **Caduca:** 2027-02-21.
