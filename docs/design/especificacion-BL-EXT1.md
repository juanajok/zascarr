# BL-EXT1 — Un tebeo con la extensión en mayúsculas también es un tebeo

**Estado:** aprobada por el PO el 2026-12-28, con D-1 (también Duplicados), D-2 (no se renombra) y D-3 (medir en la Pi antes de desplegar, con permiso aparte).
**Hecha el 2026-12-29:** PR #1660 (`189dcb0a`), medida antes en la Pi, desplegada y comprobada después (§8).

## 1. Problema

ZascArr busca los tebeos comparando el final del nombre **tal cual**: `.cbr` sí, `.CBR` o `.Cbr` no. Un archivo
así no se registra, no sale en «Por revisar» y, si llega por descargas, se queda allí sin aviso. El resto del
código ya compara en minúsculas (`triage`, portada, lector, conversión, exportación): el fallo está solo en
**buscar** los archivos.

Visto en la Pi el 2026-12-28, en el recuento de BL-REC1 (solo lectura): **17 de los 6.216** tebeos de la
biblioteca (286 MB) no tienen ficha, y los 17 llevan la extensión en mayúsculas o mezclada. El parser lee número
en los 17. **Sin medir:** cuántos hay en las carpetas de descargas.

Reproducido en local con archivos inventados (`81d927fe`):

| Dónde | Hoy, con `Zorvak 02.CBZ` y una carpeta que solo tiene `Quimera 01.Cbr` |
|---|---|
| `utils/fs.py::listar_comics` (descargas) | No los ve |
| `utils/fs.py::recorrer_comics` (registro y «Actualizar la biblioteca») | No los ve |
| `library_adopter.py::_primer_comic` (¿hay tebeos que registrar?) | Con solo mayúsculas, responde que no hay |
| `library_audit.py` (Duplicados) | No los cuenta, no detecta sus copias y da por **vacía** la carpeta que los contiene. Un `.RAR` no sale en «no reconocidos»; un `.rar`, sí |

## 2. Referencias

Comprobado en el código de cada proyecto. Se toma la idea; no se copia código.

| Proyecto (commit, licencia) | Qué hace | Aquí |
|---|---|---|
| Kapowarr `c191dda6`, GPL-3.0 | `backend/base/files.py::list_files` recorre una vez, exige que sea un archivo y compara `splitext(nombre)[1].lower()` | **Adoptar** |
| Komga `83356fe9`, MIT | `FileSystemScanner.kt`: `file.extension.lowercase()`, sin carpetas | **Adoptar** (coincide) |
| Sonarr `c018578e`, GPL-3.0 | `MediaFileExtensions.cs`: conjunto con `StringComparer.OrdinalIgnoreCase` | **Adoptar** (coincide) |
| Kavita `9e177701`, GPL-3.0 | `Parser.cs`: expresiones con `RegexOptions.IgnoreCase` | **Adoptar** (coincide) |
| Mylar3 `cdc94a44`, GPL-3.0 | Usa `lower()` al recorrer (`filechecker.py:1660`), pero no al decidir el tipo (`:262`), donde `.CBR` queda como «unknown» | **Descartar** repetir la comparación en cada sitio: es el mismo descuido que aquí |
| Al renombrar | Kapowarr pasa la extensión a minúsculas (`naming.py:797`); Sonarr la conserva (`EpisodeFileMovingService.cs`) | **Conservar** (D-2) |

## 3. Contrato

- **R1.** Un archivo es un tebeo si su **extensión**, sin distinguir mayúsculas, es una de las de siempre
  (`COMIC_EXTS`: `.cbz`, `.cbr`, `.cb7`, `.pdf`, `.epub`). No se añade ningún formato.
- **R2.** Lo decide **una sola función**, `utils/fs.py::tiene_extension(nombre, extensiones)`. La usan los cuatro
  recorridos del §1.
- **R3.** Los avisos de «no reconocido» de Duplicados (`.rar`, `.7z`, `.tar`, `.cbt`) usan la misma función.
- **R4.** Solo cuentan los **archivos**. Una carpeta llamada `algo.cbr` o un archivo que se llama solo `.cbr`
  dan hoy un error en cada ciclo de descargas; dejan de intentarse. Sin esta regla, R1 añadiría el mismo error
  para `algo.CBR`.
- **R5.** **No se renombra nada.** El archivo conserva su extensión como vino, también al entrar en su serie;
  en la ficha, el formato es el de siempre (`cbr`).
- **R6.** Lo demás no cambia: se sigue saltando `.zascarr`, el mismo archivo visto por dos rutas cuenta una vez y
  las carpetas que no se pueden leer se siguen contando aparte.
- **R7.** Cada búsqueda de tebeos recorre la carpeta **una vez**, no una por extensión (hoy, cinco veces en descargas y
  en Duplicados).

Sin textos nuevos, sin cambios en la base de datos, sin ajustes y sin dependencias.

## 4. Consecuencias que hay que aceptar

1. **Entran solos.** Tras desplegar, la siguiente actualización de la biblioteca (una al día por defecto, o a
   mano) registra los que haya sin moverlos, con las reglas de siempre: cada uno se vincula, queda **con serie
   sugerida** y sin número (se ve en «Pendientes por carpeta», todavía no en «Por revisar») o va a «Por
   revisar». Los de descargas se **importan** en el primer ciclo (cada 15 minutos por defecto): se mueven a la
   biblioteca como cualquier otro.
2. **Duplicados puede enseñar más copias** y menos carpetas vacías: antes no miraba esos archivos.
3. **Cambiar solo la extensión de caja** (`Zorvak 01.cbr` → `Zorvak 01.CBR`) deja de parecer una desaparición: la
   ficha sigue al archivo por su contenido, como en cualquier otro cambio de nombre.
4. **Convertir y deshacer.** Al deshacer la conversión de un `.CBR`, el archivo vuelve como `.cbr`
   (`conversion.py:712` y `:746`). No se toca: el contenido es el mismo.

## 5. Decisiones del PO (aprobadas las tres recomendaciones)

| | Pregunta | Recomendación |
|---|---|---|
| **D-1** | ¿Se arregla también Duplicados, además de la biblioteca y las descargas? | **Sí.** Es el mismo fallo, y hoy llama «vacía» a una carpeta con tebeos |
| **D-2** | ¿ZascArr pasa la extensión a minúsculas al poner nombre a un archivo? | **No.** Se conserva, como Sonarr. Cambiarla no arregla nada más y, en un disco que no distingue mayúsculas, el nombre nuevo chocaría con el propio archivo |
| **D-3** | ¿Se mide en la Pi antes de desplegar? | **Sí**, solo lectura y con permiso aparte: cuántos hay en descargas y dónde quedaría cada uno de los 17 (vinculado o «Por revisar»). Si algo se fuera a vincular mal, se ve antes |

## 6. Fuera de alcance

Formatos nuevos; abrir `.rar` o `.7z`; renombrar lo que ya está en la biblioteca; los archivos ocultos `._nombre`
que deja macOS (hoy se tratan igual, en minúsculas); y los guiones de `scripts/medicion`, que son mediciones ya
hechas.

## 7. Pruebas (una por criterio)

| Criterio | Prueba |
|---|---|
| R1: todas las extensiones, en mayúsculas y mezcladas, en descargas | `test_listar_comics_no_distingue_mayusculas` |
| R1: igual en la biblioteca | `test_recorrer_comics_no_distingue_mayusculas` |
| R1: no entra nada que no sea tebeo (`.TXT`, `.CBR.part`, `cbr` sin punto) | `test_lo_que_no_es_tebeo_sigue_fuera` |
| R1: con solo mayúsculas se ofrece el registro | `test_biblioteca_solo_con_mayusculas_ofrece_registrar` |
| R1 + R5: una descarga `.CBR` se importa, conserva su extensión y queda como `cbr` | `test_importa_una_descarga_con_la_extension_en_mayusculas` (Postgres) |
| R1 + R5: «Actualizar la biblioteca» la registra sin moverla ni renombrarla | `test_actualizar_registra_la_extension_en_mayusculas_en_su_sitio` (Postgres) |
| §4.3: cambiar solo la caja de la extensión conserva la ficha | `test_cambiar_la_caja_de_la_extension_conserva_la_ficha` (Postgres) |
| R1: Duplicados las cuenta y detecta sus copias | `test_duplicados_ve_la_extension_en_mayusculas` |
| R1: una carpeta con solo mayúsculas no está vacía | `test_carpeta_solo_con_mayusculas_no_esta_vacia` |
| R3: un `.RAR` o un `.7Z` sale como no reconocido | `test_contenedor_en_mayusculas_sale_como_no_reconocido` |
| R4: ni carpetas ni un archivo llamado solo `.cbr` | `test_ni_carpetas_ni_nombres_sin_extension` |
| R6: `.zascarr`, dos rutas al mismo archivo y carpetas ilegibles | pruebas existentes de `test_registro_incremental.py` y `test_library_audit.py` |
| R2: nadie vuelve a buscar por extensión con `rglob` | `test_nadie_busca_la_extension_tal_cual` (recorre `src/`) |
| R7: una sola pasada por carpeta | `test_cada_busqueda_recorre_una_vez_cada_carpeta` |
| §4.4: convertir y deshacer un `.CBR` | `test_convertir_y_deshacer_una_extension_en_mayusculas` |

## 8. Comprobación tras desplegar

Lanzar «Actualizar la biblioteca» y comprobar que no queda ningún tebeo sin ficha por su extensión (17 → 0) y que
las demás fichas no cambian. En el repositorio, solo cifras.

**Medido antes de desplegar (D-3, 2026-12-29, solo lectura y sin abrir archivos).** De los 17 de la biblioteca,
9 irán a «Por revisar» y 8 quedarán con serie sugerida y sin número; ninguno se vincula a un número y ninguno
tiene el mismo tamaño que un archivo ya registrado. En descargas no hay ninguno. Es una previsión hecha con el
nombre y la carpeta, que es lo que ZascArr usa para elegir serie en un `.cbr`.

**Comprobado tras desplegar (2026-12-29, solo lectura).** «Actualizar la biblioteca» revisó 6.216 tebeos y creó
17 fichas, las de los 17 previstos: 8 con serie sugerida y sin número y 9 en «Por revisar», cada uno donde decía
la medición. No queda ningún tebeo de la biblioteca sin ficha. Ninguna otra ficha se volvió a leer, se movió ni
se marcó como desaparecida, no se crearon series ni números y no hubo errores.
