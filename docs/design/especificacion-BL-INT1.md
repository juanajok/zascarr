# Especificación BL-INT1 — Piloto de interpretaciones de un nombre de archivo

> **Estado:** PROPUESTA, pendiente de aprobación del PO (SDD, CLAUDE.md §9). Sin código ni pruebas hasta entonces.
> **ID:** BL-INT1 es propuesto (libre en `docs/BACKLOG.md`); decide el PO (D1).
> **Base:** `origin/main` `ec46878b`. **Benchmark:** [benchmark-BL-INT1-interpretaciones.md](benchmark-BL-INT1-interpretaciones.md).
> **Datos:** todos los nombres de este documento son **sintéticos**. Ningún nombre, ruta ni título de la
> biblioteca real puede figurar en este documento, en las pruebas ni en el banco; de la real, solo cifras agregadas.

## 1. Problema y alcance

Hoy un nombre da **un** `ParsedComicName` y el matcher decide sobre él. Con esa forma no se distinguen: dos
copias del mismo número con etiqueta distinta (los corchetes se descartan), una edición española cuya serie en
fuentes es solo el original, un tomo recopilatorio `Volumen 1 (01-07)` (hoy: título «… Volumen», número «1»
inventado) y un hueco en una carpeta homogénea.

**Piloto (de extremo a extremo, solo lectura):** el parser conserva hasta **K = 3** interpretaciones plausibles;
el matcher las evalúa **sin modificar `decide()`** y emite un **veredicto** por archivo y un informe por carpeta.
**No vincula, no escribe, no abre archivos, no usa la red.** Fuera de alcance: aplicar vínculos, cambiar
`files`, el importador, la UI de «Por revisar», decidir la política de traducciones de aficionados.

## 2. Modelo de datos (en memoria; nada persistente, `files` intacta)

Módulo nuevo `core/interpretaciones.py` (puro, sin BD ni E/S). Reutiliza `parse_comic_filename`; no lo sustituye.

```text
Fragmento(texto, rol, origen)
  rol    ∈ TITULO | EDICION | NUMERO | RANGO | VOLUMEN | ANIO | ETIQUETA | SUBTITULO | RUIDO
  origen ∈ NOMBRE | CARPETA | CARPETA_SUPERIOR
Interpretacion
  tipo      ∈ NUMERADO | RECOPILATORIO | SIN_NUMERO | ILEGIBLE
  titulo, numero|None, rango(a,b)|None, volumen|None, anio|None
  edicion   (editorial|None)        # fragmento EDICION
  copia     ∈ ESCANEO | TRADUCCION_AFICIONADOS | SIN_ETIQUETA   (+ texto literal de la etiqueta, solo en memoria)
  fragmentos: tuple[Fragmento, ...]
  puntuacion: float 0..1            # propuesta, a medir (§5)
```

**Regla de origen.** El fragmento manda según de dónde sale: `NOMBRE` decide título, número, rango y etiqueta;
`CARPETA` (la inmediata) solo aporta `EDICION`, `ANIO` y `VOLUMEN` y **nunca crea ni sustituye un número**;
`CARPETA_SUPERIOR` solo aporta `EDICION`. Un fragmento de carpeta que contradice al del nombre no lo anula: baja
la puntuación y lo registra (coherente con BL-MATCH1 y con F2 del embudo: la carpeta es pista, no verdad).
**Edición (rol `EDICION`)** = paréntesis final del nombre de una carpeta (o del nombre) que coincide, normalizado,
con un `Publisher` del catálogo (dato, no lista fija; D4).

**Tipo de obra.** `NUMERADO`: un número entero o con sufijo claro (`#05`, `05`). `RECOPILATORIO`: marcador de
volumen/tomo/integral + rango `a-b` con 1 ≤ a < b y b − a ≤ 99, en paréntesis o a continuación; `numero=None`,
el «1» de «Volumen 1» es `VOLUMEN`, no número. `SIN_NUMERO`: ningún dígito que sea número, volumen, rango ni año
(obra única; hoy ~208 de 309 sin número, embudo 2026-12-02 §6.2). `ILEGIBLE`: hay dígitos que no se clasifican, o
dos lecturas numéricas con diferencia de puntuación < **0,15** (margen propuesto).

**Etiquetas.** Cada `[…]` se conserva como `ETIQUETA` (hoy se borra). Léxico cerrado, normalizado y sin acentos:
contiene `traduc`, `fansub`, `aficion` o `fan trad` ⇒ `TRADUCCION_AFICIONADOS`; cualquier otra ⇒ `ESCANEO`
(nombre de grupo). Sin corchetes ⇒ `SIN_ETIQUETA`. La etiqueta literal no sale de memoria salvo en el informe local.

## 3. Reglas de decisión

Entrada: una carpeta (lista de nombres + carpeta) y el catálogo (solo lectura). Para cada archivo:

- **R1 Interpretaciones.** Genera 1..K interpretaciones ordenadas por puntuación. Orden y desempates deterministas.
- **R2 Evaluación.** Cada interpretación `NUMERADO` se evalúa llamando a `SeriesMatcher.decide()` **tal cual**
  (mismos argumentos que el importador). No se toca `decide()` ni `_resolve`.
- **R3 Veredicto** (uno por archivo; ninguno vincula):

| Veredicto | Cuándo |
|---|---|
| `CANDIDATA` | La mejor interpretación es `NUMERADO`, `decide()` da serie y número del catálogo, y no se da R4–R6 |
| `COPIA_DISTINTA` | Dos o más archivos de la carpeta apuntan al **mismo** (serie, número) y se distinguen por `copia`/etiqueta: ambas `CANDIDATA`, no es conflicto (sustituye el «ya ocupado» solo en el informe, no en `decide()`) |
| `RETENIDA_TRADUCCION` | `copia = TRADUCCION_AFICIONADOS`. Nunca vinculable en el piloto. Política **sin decidir** (D2) |
| `EDICION_SIN_SERIE_PROPIA` | Hay `EDICION` y la serie candidata tiene `Publisher` conocido distinto (normalizado), o solo vínculo `obra_referencia`. No se ofrece la ficha del original como destino |
| `RECOPILATORIO` | Mejor interpretación `RECOPILATORIO`. Se ofrece como «publicación sin número» (camino de `is_pack`/ADR 0016), nunca como número suelto |
| `SIN_NUMERO` | Como hoy: se reconoce la serie, la persona elige |
| `ILEGIBLE` | No se ofrece nada; va a revisión con su motivo |
| `ABSTENCION` | `decide()` abstiene (guardas de volumen, colecciones mezcladas, empate…). Se conserva su motivo |

Precedencia: `RETENIDA_TRADUCCION` > `EDICION_SIN_SERIE_PROPIA` > `RECOPILATORIO` > `COPIA_DISTINTA` > `CANDIDATA`.

- **R4 Hueco por carpeta.** Con ≥ **5** archivos y ≥ **80 %** `NUMERADO` de la misma serie, números enteros
  min..max con (max−min+1) − n ≤ 3 **y** ≤ 20 % del rango: el informe lista «falta el N». **Nunca** se crea un
  `Issue` ni se rellena (umbrales propuestos, a medir).
- **R5 Caso base intacto.** Para todo nombre sin etiqueta, editorial ni rango, el veredicto `CANDIDATA`/`ABSTENCION`
  es **idéntico** al resultado actual de `decide()` (serie, número, estado). Esa igualdad es criterio de aceptación.
- **R6 Sin confianza del modelo, sin IA.** Todo es código determinista; nada del ADR 0031/0032.

## 4. Qué ve el coleccionista (piloto: solo informe de la orden de consola)

Sin pantalla nueva (D6). Frase de entrada ≤ 20 palabras; resumen antes que listado; vocabulario del glosario §14
(«número», «copia», «publicación sin número», «pendiente», «edición» = otra serie, «recopilatorio» no es término del
glosario: se dice «tomo que reúne los números 1 a 7»).

| Caso | Texto |
|---|---|
| Entrada | «Así se podrían leer los nombres de esta carpeta. No se ha cambiado nada.» |
| Copias | «Dos copias del número 5: las dos valen. Tú eliges cuál conservar.» |
| Aficionados | «Traducción de aficionados: no se organiza sola. Decídelo tú.» |
| Edición | «Esta edición (Panini) no está en tu catálogo; la ficha que hay es la del original.» |
| Tomo | «Tomo que reúne los números 1 a 7: no es un número suelto.» |
| Ilegible | «No se entiende el número de este nombre.» |
| Hueco | «Falta el número 11.» |
| Pie | «No se ha movido ni renombrado ningún archivo.» |

Prohibido en superficie: «interpretación», «token», «veredicto», códigos internos (A2/U20).

## 5. Errores y límites

| Situación | Comportamiento |
|---|---|
| Carpeta sin archivos / vacía | Informe «Nada que leer»; código de salida 0 |
| Más de K lecturas plausibles | Se conservan las K mejores; el resto se descarta (determinista) |
| Nombre vacío o solo extensión | `ILEGIBLE` |
| Catálogo inaccesible | Aborta con mensaje «No se pudo leer el catálogo»; no escribe nada |
| `--aplicar`, `--deshacer` | **No existen** en el piloto (rechazados por el analizador de argumentos) |
| Carpeta de > 5.000 nombres | Se procesa en lotes de 200; sin límite de tiempo propio, pero 1 consulta de catálogo por lote |

**Datos que toca:** lee `series`, `issues`, `publishers` (y alias) en **transacción `READ ONLY` terminada en
`ROLLBACK`**, como el embudo; **no escribe** en BD, disco, caché ni logs con nombres (logs solo con contadores).
Entrada: `zascarr-interpretar --banco <json>` (banco sintético; no toca disco de biblioteca) o `--carpeta <ruta>`
(lista nombres con `os.scandir`, **sin abrir ficheros**, solo en la máquina del PO).
Umbrales (K = 3, margen 0,15, rango ≤ 99, hueco 5/80 %/3/20 %) son **propuestos y provisionales**: se fijan con la medición de §6.

## 6. Plan de medición (calidad del motor y cobertura del catálogo, por separado)

**Banco sintético** `tests/fixtures/interpretaciones/banco.json` (generado con semilla fija por un script de
prueba; ≥ 300 nombres): títulos inventados; patrones de los 4 casos y negativos próximos (corchete que no es
copia, paréntesis con año, rango que no es tomo, volumen real de la serie, carpeta con editorial que sí tiene serie
propia). Cada fila lleva la verdad: `tipo`, `numero`, `copia`, `edicion`, `veredicto_esperado`. Se versiona y no
contiene nada de la biblioteca real.

- **Calidad del motor** = catálogo sintético **completo** (el oráculo siempre contiene la serie): exactitud de
  `tipo`, de número y de veredicto; **vínculos erróneos ofrecidos = 0** (condición dura); abstenciones; y no
  regresión R5 (igualdad con `decide()` actual en las filas del caso base).
- **Cobertura del catálogo** = **mismo banco**, catálogo vaciado al 100 / 75 / 50 / 25 % de las series (semilla
  fija): fracción que acaba `EDICION_SIN_SERIE_PROPIA`, `ABSTENCION` o sin serie, y **ninguna `CANDIDATA` a serie
  equivocada**. Se informa aparte: un mal motor y un catálogo corto no se confunden.
- **Biblioteca real (lo ejecuta el PO en la Pi, no esta sesión):** la misma orden en modo `--carpeta`, que imprime
  **solo contadores** por veredicto (sin nombres, rutas ni títulos), para comparar con el embudo del 2026-12-02.
  Si el PO pega cifras, son agregadas.

Criterio para pasar del piloto a una historia de aplicar algo: 0 errores en calidad del motor y cobertura medida;
decide el PO.

## 7. Criterios de aceptación y pruebas (una por criterio; rojo antes de programar)

| # | Criterio | Prueba (nombre) |
|---|---|---|
| C1 | Los corchetes se conservan como etiqueta y se clasifican | `test_etiqueta_entre_corchetes_se_conserva_y_se_clasifica` |
| C2 | Dos copias del mismo número con etiqueta distinta salen como `COPIA_DISTINTA`, no conflicto | `test_dos_copias_mismo_numero_son_copias_distintas_no_conflicto` |
| C3 | La traducción de aficionados queda `RETENIDA_TRADUCCION` y nunca vinculable | `test_traduccion_de_aficionados_queda_retenida` |
| C4 | Edición con `Publisher` distinto al de la serie ⇒ `EDICION_SIN_SERIE_PROPIA` | `test_edicion_espanola_no_asocia_ficha_del_original` |
| C5 | Edición cuyo `Publisher` coincide ⇒ no se frena | `test_edicion_con_serie_propia_sigue_candidata` |
| C6 | `Volumen 1 (01-07)` ⇒ `RECOPILATORIO`, sin número y título limpio | `test_tomo_con_rango_es_recopilatorio_sin_numero` |
| C7 | Rango inválido (a ≥ b o > 99) ⇒ `ILEGIBLE`, no recopilatorio | `test_rango_invalido_es_ilegible` |
| C8 | Recopilatorio nunca se ofrece como número suelto | `test_recopilatorio_no_se_ofrece_como_numero_suelto` |
| C9 | Obra sin dígitos ⇒ `SIN_NUMERO` (≠ `ILEGIBLE`) | `test_sin_numero_se_distingue_de_ilegible` |
| C10 | Dos lecturas numéricas a < 0,15 ⇒ `ILEGIBLE` | `test_empate_de_lecturas_numericas_es_ilegible` |
| C11 | La carpeta nunca crea ni sustituye un número | `test_carpeta_no_crea_numero` |
| C12 | Carpeta homogénea con falta el #11 ⇒ informa el hueco, no rellena | `test_hueco_se_informa_y_no_se_rellena` |
| C13 | Caso base: veredicto idéntico al resultado actual de `decide()` | `test_caso_base_identico_a_decide_actual` |
| C14 | Máximo K interpretaciones y orden determinista | `test_maximo_k_interpretaciones_orden_determinista` |
| C15 | El piloto no escribe (BD, disco, logs con nombres) y no abre ficheros | `test_piloto_no_escribe_ni_abre_ficheros` |
| C16 | `--aplicar`/`--deshacer` no existen | `test_orden_no_acepta_aplicar` |
| C17 | Textos visibles exactos de §4 y sin términos prohibidos | `test_textos_del_informe_y_vocabulario` |
| C18 | Banco sintético sin nombres de la biblioteca real y reproducible con semilla | `test_banco_es_sintetico_y_reproducible` |
| C19 | Calidad del motor: 0 vínculos erróneos ofrecidos en el banco | `test_banco_cero_errores_calidad_del_motor` |
| C20 | Cobertura del catálogo informada aparte (4 fracciones) y sin `CANDIDATA` equivocada | `test_banco_cobertura_aparte_sin_candidata_equivocada` |
| C21 | Informe real solo con contadores (sin nombres ni rutas) | `test_informe_agregado_sin_nombres` |

**Interfaz fijada por las pruebas (fase `test:`):** `interpretar(nombre, carpeta=None, editoriales=frozenset()) -> list[Interpretacion]`
(≤ K, ordenadas), `huecos_de_carpeta(list[Interpretacion]) -> list[int]`, constantes `K_MAXIMO`, enums `Tipo` y `Copia`, y
`cli/interpretar.py::construir_parser()`. **Tanda 1 (pura, sin BD):** C1, C6, C7, C9, C10, C11, C12, C14, C16.
**Tanda 2 (necesita matcher/BD simulada o el banco):** C2–C5, C8, C13, C15, C17–C21; sus pruebas están en `tests/test_interpretaciones_veredicto.py`.
Interfaz de la tanda 2: `evaluar(nombres, carpeta, decidir, publisher_de, editoriales) -> list[Veredicto]` (puro; `decidir` envuelve el
`decide()` real), enum `V` (los veredictos de §3), `Veredicto(nombre, veredicto, destino, ofrece, resultado)`, `TEXTOS[V]` (§4),
`informe_agregado(veredictos) -> dict[str, int]`. El auxiliar de pruebas `tests/_banco_interpretaciones.py`
(`generar_banco`, `catalogo_parcial`, `decidir_con`, `medir`, `PALABRAS_FICTICIAS`) se escribe en la fase de implementación; C18–C20 solo
pasan cuando existe. C2–C5 y C8 se afirman sobre `decidir` inyectado, no sobre una BD.

Orden de commits: `spec:` (esta PR) → `test:` rojo con el motivo en la PR → implementación mínima → `refactor:`.
Prueba de caracterización previa (fase `test:`): si `clave_de_coleccion` ya distingue las dos copias del caso 1
(NOT RUN hoy), C2 se reduce a documentarlo.

## 8. Decisiones del PO

| | Decisión | Propuesta |
|---|---|---|
| D1 | ID y sede | BL-INT1; código en `core/interpretaciones.py` nuevo (no ampliar `naming.py`, que ya tiene 1.065 líneas) |
| D2 | Política de traducciones de aficionados | **Retener siempre** en el piloto. **Aviso de conflicto:** `services/ia_mensaje.py` (punto 3 del mensaje de IA, BL-IA05) ya dice que para esa tarea la de aficionados equivale al original; no se toca y la política general sigue sin decidir |
| D3 | Conservar las etiquetas entre corchetes (hoy el parser las borra) | Sí, en la estructura nueva; `parse_comic_filename` no cambia de resultado |
| D4 | Editorial: ¿contra `Publisher` del catálogo o lista cerrada? | Catálogo (dato); si no hay `Publisher`, no se frena |
| D5 | Recopilatorio ofrecido como «publicación sin número» | Sí (ADR 0016) |
| D6 | ¿Pantalla en «Por revisar»? | No en el piloto: solo la orden de consola |
| D7 | Umbrales K = 3, margen 0,15, rango ≤ 99, hueco 5/80 %/3/20 % | Provisionales hasta medir §6 |
| D8 | Rol de la copia de aficionados como «edición propia» (ADR 0020) | Diferido: no se decide |
| D9 | Medición real en la Pi (solo contadores) | La lanza el PO tras el verde del banco sintético |
