# Benchmark BL-INT9 — Un archivo cuya serie está, pero su número no

> **Historia:** BL-INT9 (propuesta). **Fecha:** 2026-12-27. **Nivel 2** (escritura en la biblioteca e importación).
> **ZascArr contrastado:** `7df8cecc`. Es insumo: **decide el PO**. Las referencias se han leído, no ejecutado, y no se ha copiado código.
> Los nombres son inventados y las cifras, agregadas. Especificación: [`especificacion-BL-INT9.md`](especificacion-BL-INT9.md).

## Conclusión

**Adaptar una idea y reutilizar el resto.** Las tres referencias saben qué número pidieron cuando llega una descarga. ZascArr lo guarda en el deseo, pero al
importar no lo mira: el número pedido se queda en «Por revisar» y el deseo, abierto. Es lo que más conviene arreglar, porque se repite con cada descarga.

La lista de números de Comic Vine, que ya se guarda, sirve sobre todo para **avisar de lo que no cuadra**. No basta para vincular sola.

## Cómo lo resuelven

| Referencia | Números de la serie | Archivo sin número conocido | Descarga que pidió la propia aplicación |
|---|---|---|---|
| Kapowarr `c191dda` | Guarda todos los de Comic Vine al añadir la serie (`volumes.py:1209`, `:1498`) | No lo une a nada (`file_matching.scan_files`) | La descarga lleva su serie y su número (`post_processing.py:248-261`) |
| Mylar3 `cdc94a4` | Guarda todos los de Comic Vine | «No matching issues»: no hace nada (`librarysync.py:586-588`) | Consulta qué número pidió (`PostProcessor.py:584`, tablas `snatched` y `nzblog`) |
| Sonarr `f8e9c8e` | Guarda todos los episodios de su fuente | Rechaza el archivo (`ImportDecisionMaker.cs:126-138`) | Busca la descarga en su historial y **rechaza lo que no pidió** (`TrackedDownloadService.cs:140`, `MatchesGrabSpecification.cs:27-46`) |

Ninguna inventa un número a partir de un archivo.

## Qué hace ZascArr

| Pieza | Qué aporta |
|---|---|
| `services/numeros_fuente.py` (BL-NUM1) | La lista de números de Comic Vine de cada serie, sin crear fichas |
| `services/vinculacion_previa.py` y su asistente | Enseña los archivos de una carpeta y crea el número al confirmar. Se puede deshacer |
| «Marcar los N archivos de «T»» (BL-INT12) | Marca de una vez los del título |
| `core/identidad_descarga.py::es_seguro` (BL-CICLO1) | Dice si el nombre de una descarga es, sin duda, lo que pide un deseo |
| `Importer._crear_issue_de_serie_vacia` (B23) | Crea el número que trae el archivo, solo si la serie no tiene ninguno |
| `Orchestrator.check_completions` | Cierra el deseo cuando su número tiene archivo |

## Ensayos en local

### Descarga pedida por la aplicación

Base desechable, serie inventada con 10 números en la biblioteca, lista del 1 al 52 y un deseo por el número que llega:

| Archivo | «Crear el número al importar» | Vinculado | Deseo cerrado | Destino |
|---|---|---|---|---|
| `Zorvak #11.cbz` | No | **No** | **No** | `_Unsorted` |
| `Zorvak #11.cbz` | Sí | **No** | **No** | `_Unsorted` |
| `Zorvak #90.cbz` (fuera de la lista) | No y sí | No | No | `_Unsorted` |

El ajuste no cambia nada, porque solo actúa en series sin ningún número.

### Los archivos que ya están en la biblioteca

Medición de solo lectura del 2026-12-26 (161 archivos con serie y sin su número), repetida en local con las funciones reales:

| Qué dice la lista de la fuente | Archivos | Series |
|---|---:|---:|
| Tiene ese número | 25 | 1 |
| No tiene ese número | 5 | 2 |
| No hay lista: la serie no está enlazada con Comic Vine | 126 | 4 |
| No hay lista: enlazada, pero sin total | 5 | 3 |

- **Los 25 confirmados** son de una sola serie y están en 8 carpetas. Hoy el asistente no marca ninguno solo, pero «Marcar los N archivos de «T»» marca **17**
  con un clic por carpeta. Los otros 8 se marcan a mano: 7 están en una carpeta cuyo nombre añade algo que la serie no recoge y 1 está solo en la suya.
- **Si la lista contara como confirmación**, el asistente marcaría solo 18 de los 25. Ahorra un clic por carpeta.
- **Ese ahorro tiene riesgo.** Hay 12 vínculos hechos a mano en los que el título y el número apuntaban a una serie y la persona eligió otra, casi todos de
  un cruce entre series. No miden el porcentaje de error, porque solo se ven los casos en los que el número sigue sin existir, pero prueban que ocurre.
- **La lista se queda corta por falta de enlace.** Enlazar esas 4 series con Comic Vine, algo que ya se puede hacer desde su ficha, podría dar lista a los 126.

### Cuánto prueba la lista

Casi todas las ediciones tienen los números 1 a 20. Que la lista **tenga** el número prueba poco; que **no lo tenga** prueba mucho.

## Decisiones

| Idea | De | Decisión | Por qué |
|---|---|---|---|
| Al importar, saber qué número se pidió | Las tres | **Adaptar** | Se usa el deseo y `es_seguro`. No hace falta seguir el identificador de cada descarga |
| Rechazar lo que no se pidió | Sonarr | **Adaptar** | No se rechaza: sigue yendo a «Por revisar», como hoy |
| Avisar si la fuente no tiene el número | Sonarr, Mylar3 | **Adaptar** | Se dice en el asistente y la persona puede seguir adelante |
| Crear todos los números de la fuente | Las tres | **Descartar** | BL-NUM1 ya da la cuenta de lo que falta sin crear miles de fichas vacías |
| Vincular solo porque el número está en la lista | Kapowarr | **Descartar** | Prueba poco y hay casos en contra |
| Pantalla «completar catálogo» | — | **Descartar** | Serviría hoy a 25 archivos de una serie, y el asistente ya llega a ellos |

**Licencias.** Kapowarr, Mylar3 y Sonarr son GPL-3.0. Solo se toman ideas, no código.
