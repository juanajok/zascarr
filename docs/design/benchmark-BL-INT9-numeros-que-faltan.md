# Benchmark BL-INT9 — Un archivo cuya serie está, pero su número no

> **Historia:** BL-INT9 (propuesta). **Fecha:** 2026-12-27. **Nivel 2** (escritura en la biblioteca e importación).
> **ZascArr contrastado:** `7df8cecc`. Es insumo: **decide el PO**. Las referencias se han leído, no ejecutado, y no se ha copiado código.
> Los nombres son inventados y las cifras, agregadas. Especificación: [`especificacion-BL-INT9.md`](especificacion-BL-INT9.md).

## Conclusión

**Adaptar una idea y reutilizar el resto.** Las tres referencias saben qué número pidieron cuando llega una descarga. ZascArr lo guarda en el deseo, pero al
importar no lo mira: el número pedido se queda en «Por revisar» y el deseo, abierto. Es lo que más conviene arreglar, porque se repite con cada descarga.

La lista de números de Comic Vine, que ya se guarda, sirve sobre todo para **avisar de lo que no cuadra**. No basta para vincular sola, y que un número no figure en ella no demuestra que no exista.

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

Casi todas las ediciones tienen los números 1 a 20: que el número **figure** dice poco. Que **no figure** pesa más y justifica no hacer nada solo, pero no demuestra que
no exista. [BL-IA08b](especificacion-BL-IA08b.md) ya fijó ese límite: solo una enumeración completa y vigente puede descartar, y `lista_vigente` no comprueba la fecha.

### Dos ediciones con el mismo título

Dos series «Zorvak», de 2011 y de 2018, y un deseo descargándose del número 11 de la de 2011. Llega `Zorvak #11.cbz`:

| Qué tiene la de 2018 | Resultado hoy |
|---|---|
| Ya tiene un 11 | **Se vincula a la de 2018**, porque es la única con ese número. El deseo sigue abierto |
| Tampoco lo tiene | «Por revisar», por empate |

### Qué queda si algo falla

Con una serie sin números, que recorre el mismo camino que recorrerá un número pedido, no quedan números huérfanos ni deseos cerrados en ningún caso. Si falla el guardado final
del ciclo, el archivo queda en la carpeta de la serie sin registrar. El siguiente ciclo no lo ve; al actualizar la biblioteca se registra, pero sin número.

## ¿Sirve `download_ref` para saber qué descarga es?

`Wishlist` guarda `download_ref` y `download_backend` al enviar. El importador recibe solo rutas de tres carpetas y lee el contenido de cada archivo.

| Prueba | ¿Se puede sin consultar nada? | Qué se ha comprobado |
|---|---|---|
| **Referencia de aMule** | **Sí** | Es la huella ed2k: MD4 del contenido por trozos. `hashlib` no ofrece MD4 en la imagen de la aplicación, pero el OpenSSL que ya lleva sí: 1 GB/s. En Python puro, 2 MB/s: unos 25 s por cada 50 MB en un PC, demasiado para la Pi |
| **Referencia de Transmission** | **No** | Identifica el torrent, no el archivo. Habría que preguntar a Transmission al importar, como ya hace «Deseados», o guardar al enviar el nombre que devuelve, que hoy se descarta. Esto último pide una migración |
| **Carpeta de llegada** | **Sí** | Cada cliente tiene la suya, y `download_backend` dice cuál toca. No distingue un archivo dejado a mano en esa misma carpeta |

Comprobado en un PC (amd64), en contenedores sin red y con datos inventados. Falta comprobar que la imagen de la Pi (arm64) lleva la misma pieza de OpenSSL.

**Que la referencia no coincida no descarta el archivo.** Si se envía un segundo candidato para el mismo deseo, `download_ref` sigue apuntando al primero
(`orchestrator.py:855-880`). Y **que coincida** prueba que es lo que se descargó, no que sea la edición correcta: se eligió por el nombre.

Donde sí aportaría es en lo que hoy se queda fuera: un candidato que eliges a mano, con un nombre dudoso, se reconocería al llegar.

## Decisiones

| Idea | De | Decisión | Por qué |
|---|---|---|---|
| Al importar, saber qué número se pidió | Las tres | **Adaptar** | Se usa el deseo, la carpeta del cliente y `es_seguro` con más restricciones |
| Reconocer la descarga por su identificador | Las tres | **Aplazar** | Viable con aMule, no con Transmission. Hoy no cambiaría ninguna decisión |
| Rechazar lo que no se pidió | Sonarr | **Adaptar** | No se rechaza: sigue yendo a «Por revisar», como hoy |
| Avisar si el número no figura en la fuente | Sonarr, Mylar3 | **Adaptar** | Se dice en el asistente y la persona puede seguir adelante |
| Crear todos los números de la fuente | Las tres | **Descartar** | BL-NUM1 ya da la cuenta de lo que falta sin crear miles de fichas vacías |
| Vincular solo porque el número está en la lista | Kapowarr | **Descartar** | Prueba poco y hay casos en contra |
| Pantalla «completar catálogo» | — | **Descartar** | Serviría hoy a 25 archivos de una serie, y el asistente ya llega a ellos |

**Licencias.** Kapowarr, Mylar3 y Sonarr son GPL-3.0. Solo se toman ideas, no código.
