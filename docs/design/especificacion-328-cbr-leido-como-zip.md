# Especificación #328: decir en Duplicados qué `.cbr` se leen como un `.cbz`

**Estado:** aprobada por el PO el 2027-01-01, con las cuatro propuestas de §2.3 y §2.4.
**Contrato del que parte:** [formato por contenido](contrato-307-formato-por-contenido.md), §7 y §12.5.

## 1. Problema

Algunos `.cbr` y `.cb7` son por dentro un ZIP. ZascArr los lee sin problema desde #325, pero no lo
dice en ningún sitio. Quien lo descubre con otro programa puede creer que el archivo está mal.

## 2. Qué cambia

La revisión de la biblioteca («Duplicados», `/ui/auditoria`) añade una sección informativa.

### 2.1 Qué archivos entran

Un archivo entra si cumple todo:

1. Su extensión es `.cbr` o `.cb7`, en mayúsculas o minúsculas.
2. `tratamiento(ext, firma)` da `LEER_COMO_ZIP`.
3. `clasificar_zip` da `ClaseZip.TEBEO`.

No entran los RAR y 7z reales, los `.cbz`, los ZIP con otros comprimidos dentro, con contraseña,
vacíos, dañados, fuera de límite o que no parecen un tebeo, ni los archivos ilegibles. Ninguno cambia
de aviso. Tampoco entran los archivos ocultos ni los de `.zascarr`, como hoy en «no reconocidos».

### 2.2 Datos

- `AuditReport.leidos_como_zip: list[str]`, con las rutas ordenadas.
- En `import_runs.details`: `leidos_como_zip` (200 rutas como máximo, como las demás listas) y
  `total_leidos_como_zip` (el total). No hay migración: `details` es JSONB.
- No cuenta en `hay_hallazgos` ni en `truncado`, porque no pide ninguna decisión.
- Un informe guardado antes de este cambio no tiene esas claves: la sección no aparece hasta la
  siguiente revisión.

### 2.3 Textos visibles

| Sitio | Texto |
|---|---|
| Título | «Se leen bien con otro nombre», con el total al lado |
| Etiqueta neutra | «Solo informa» |
| Explicación | «Se leen como un .cbz aunque se llamen .cbr o .cb7. Todo bien: no hace falta hacer nada.» |
| Desplegable | «Ver el archivo» / «Ver los N archivos» / «Ver los primeros 200 de N» |

La explicación sustituye al texto de `INFO_CBR_ES_ZIP`, que solo hablaba de `.cbr` y sería falso para
un `.cb7`. Va una vez, no en cada archivo.

### 2.4 Presentación

- Sección propia, plegada, detrás de «Archivos que ZascArr no reconoce» y delante de «El mismo número,
  en dos ediciones», que sigue la última (BL-UX31).
- Etiqueta con `ui.chip("neutro", …)`: con texto, sin depender del color. Sin `role="alert"`.
- Sin botones ni enlaces: no se ofrece renombrar ni convertir.
- «Tu biblioteca está limpia» se sigue mostrando si esta sección es lo único que hay.
- Las rutas pasan por `ruta_visible`, como las demás.

## 3. Coste

El recorrido y la lectura de 512 bytes por archivo ya existen. Se añade leer el índice interno de los
`.cbr`/`.cb7` que son ZIP, con los límites actuales (2.000 entradas, 1 MiB). No se descomprime nada.
El análisis ya corre en un hilo aparte.

## 4. Límites

- Mira el índice, no las páginas: un archivo con una página dañada también sale en la lista.
- No cambia el importador, el relleno, las portadas ni la decisión de formato.
- Sin dependencias, red, migraciones ni escritura en los originales.

## 5. Pruebas

| # | Criterio de #328 | Prueba |
|---|---|---|
| P1 | 1 | `.cbr`, `.cb7` y `.CBR` con un ZIP de tebeo salen en `leidos_como_zip` y no en `no_reconocidos` |
| P2 | 2 | RAR, 7z, `.cbz`, anidados, cifrado, vacío, dañado, fuera de límite, no tebeo e ilegible no salen |
| P3 | 2 | `no_reconocidos` es el mismo con y sin un `.cbr` ZIP al lado |
| P4 | 1 | `.zascarr` y los ocultos no salen |
| P5 | 1 | Se guardan 200 rutas y el total real; `truncado` y `hay_hallazgos` no cambian |
| P6 | 3, 4 | La página muestra título, total, etiqueta y explicación a la vista, y las rutas plegadas |
| P7 | 3 | La sección no tiene botones, enlaces ni `role="alert"`, y sus rutas son las del disco de la persona |
| P8 | 3 | Con solo esta sección se mantiene «Tu biblioteca está limpia» |
| P9 | 4 | Sin casos, o con un informe antiguo, la sección no aparece y la página carga |
| P10 | 3 | «El mismo número, en dos ediciones» sigue la última |
| P11 | 5 | El contenido y la fecha de los archivos no cambian tras la revisión |

**NOT RUN previsto:** archivos reales de la Pi y coste en su disco USB (fuera del alcance de #328).
