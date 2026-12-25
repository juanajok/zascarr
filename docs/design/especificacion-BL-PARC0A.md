# Especificación BL-PARC0A — Herramienta de inventario 0A para «contenido parcial»

> **Estado:** **D1–D6 aprobadas por el PO; enmiendas A–E incorporadas (2026-12-13), pendiente de revisión del SHA definitivo.**
> **ID: BL-PARC0A.**
> **Esta PR es solo la especificación: no hay código, ni pruebas ejecutables, ni ejecución sobre datos reales, ni Pi.**
> **Continúa:** [propuesta-contenido-parcial.md](propuesta-contenido-parcial.md) (fusionada, `261bbaa4`) y
> [etapa0-contenido-parcial.md](etapa0-contenido-parcial.md) (0A y 0B aprobados con los umbrales de exploración).
> **Código verificado en:** `origin/main` = `b458a43426bed8a6caa4839a023c4c4f32e0eebf` (`git grep` sobre ese SHA; las líneas citadas son de él).
> **Datos:** sintéticos. Nada de la biblioteca real en el repo.

## 0. Qué es y qué no

**Es:** una herramienta de **operador** (línea de órdenes, no pantalla) que, sobre una **instantánea** del catálogo,
**cuenta patrones de nombre** de archivos, grupos y carpetas y entrega un informe **anonimizado**, reproducible y
comparable (etapa 0, §3). Opcionalmente prepara el **marco de muestreo** de 0B (§2.6).

**Dos productos de naturaleza distinta (enmienda E):**

| Producto | Contenido | Naturaleza | Permisos |
|---|---|---|---|
| **Informe agregado** | solo recuentos, parámetros y huellas | **anonimizado** | los del `--salida`, fuera del repo |
| **Marco de muestreo** | ids de `files` y claves de carpeta/contexto | **SEUDONIMIZADO**: los identificadores **permiten localizar el archivo en la BD** | **`0600`**, fuera del repo |

«Anonimizado» se dice **solo** del informe; el marco **nunca** se llama anonimizado.

**0A sigue siendo un inventario:** no decide qué es cada archivo y no se convierte en otro matcher. La normalización
de títulos del contexto (§1.4) **es la del matcher**, no una nueva.

**No es:**
- No concluye nada sobre el **contenido** (una coincidencia numérica con sufijo **no** es una complementaria;
  etapa 0 §1). Todas las etiquetas son de **patrón**.
- **No escribe en la base de datos** (ni vínculos, **ni `ImportRun`**, a diferencia de `vinculos_dudosos.ejecutar`,
  `services/vinculos_dudosos.py:505-515`) **ni en el árbol de la biblioteca**. Lo **único** que escribe son los ficheros
  de salida que el operador pide (`--salida`, `--marco`), **fuera del repositorio** (§3.3).
- No abre ningún archivo de la biblioteca (BL-INT1 C15; Q6).
- No decide el modelo ni sustituye a 0B.

**R0 — Qué NO se toca:** `parse_comic_filename` (`utils/naming.py:640`), `core/matcher.py`, `services/importer.py`,
el esquema, las migraciones; sin dependencias nuevas.

## 1. Entradas y población

### 1.1 Fuente de datos (solo `SELECT`)
Una transacción única, la **primera sentencia** `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY`
(patrón de BL-INT4 R14 y de `scripts/medicion/g0b.py:948-962`), terminada en `ROLLBACK`. Columnas leídas:

| Tabla | Columnas |
|---|---|
| `files` | `id`, `file_path`, `file_name`, `issue_id`, `sha256_hash`, `is_missing`, `review_dismissed` |
| `issues` | `id`, `series_id` (solo para saber si el vínculo existe) |

No lee `file_size_bytes` ni nada de disco.

### 1.2 Población (denominadores explícitos, R-DEN)
Se distinguen **cuatro unidades**, cada una con su denominador; **ningún porcentaje se da sin su denominador**:

| Unidad | Definición | Denominador |
|---|---|---|
| **Archivo** | una fila de `files` | `archivos_analizados` |
| **Grupo** | archivos de un mismo contexto con la misma base numérica (§1.4) | `grupos` |
| **Carpeta** | directorio padre de `file_path` | `carpetas` |
| **Contexto independiente** | par (carpeta, serie parseada normalizada): evita mezclar series distintas que comparten carpeta | `contextos` |

**Universo y exclusiones:** `archivos_totales` = todas las filas. Se **excluyen del análisis** (y se cuentan aparte) las de
`is_missing = true` (`models/__init__.py:955`): no hay archivo que nombrar. Los `review_dismissed = true`
(`models/__init__.py:948`) **sí se analizan** (el ignorado sigue en disco) y se cuentan en `ignorados`.
`archivos_analizados = archivos_totales − ausentes`.

### 1.3 Clasificación de **patrón de archivo** (por archivo, exhaustiva y excluyente)
Se usa `parse_comic_filename(file_name)` y se examina su `issue_number` normalizado (minúsculas, sin ceros a la
izquierda, como `f_number_key`): **solo** patrones de nombre, nunca significado.

| Patrón | Regla |
|---|---|
| `rango` | `is_pack` verdadero, o número con forma `N-M` |
| `N` | `^\d+$` |
| `N_sufijo` | `^\d+[a-z]$` (exactamente una letra) |
| `numero_otro` | cualquier otra forma no vacía (decimal, varias letras, etc.) |
| `sin_numero` | `issue_number` vacío |
| `error_de_lectura` | el parser lanza excepción (se cuenta; ver §3.2) |

Exhaustivo: `Σ patrones = archivos_analizados`.

### 1.4 Contexto y base numérica (enmienda D)

**Contexto** = (carpeta, `normalize_title(series_parseada)`), donde `normalize_title(title: str) -> str` es la función
de `core/matcher.py:183` en `b458a434` (verificada: existe, firma `str -> str`; minúsculas, sin acentos, sin artículo
inicial ni pospuesto, sin puntuación). **No se usa `_base_title`** (`matcher.py:128`) ni se quita volumen o edición
adicionalmente: el volumen y la edición **no** entran en la clave.

**Base numérica** = el entero de un `N` o `N_sufijo`.

Casos definidos expresamente:

| Caso | Tratamiento |
|---|---|
| **Serie vacía** devuelta por el parser (`series == ""` o `normalize_title` vacío) | el archivo va a un contexto **`(carpeta, "")` marcado `sin_serie`**; participa en patrones y grupos pero se cuenta aparte (`contextos_sin_serie`, `archivos_sin_serie`) y **no** entra en el marco de muestreo |
| **Dos volúmenes** de la misma serie en una carpeta | **comparten contexto** (el volumen no está en la clave). Las bases pueden coincidir entre volúmenes; el informe cuenta `contextos_con_volumenes_mixtos` (≥ 2 `volume` parseados distintos) y `grupos_en_contextos_con_volumenes_mixtos`, para que 0B sepa que esos grupos son menos fiables. No se separan por volumen |
| **Excepción del parser** | el archivo cuenta `error_de_lectura`; **no** pertenece a ningún contexto ni grupo; informe `completo=false`, salida 2 |
| **Varios archivos con el mismo número** | cuentan **una** base numérica. `1,2,2,3,4,5` son **cinco bases distintas, no una secuencia de seis**: no es tramo candidato (§2.2). Se cuenta `bases_con_varios_archivos` |

## 2. Contrato de cálculo (todo por patrón de nombre)

### 2.1 Grupos (R-GRP)
Dentro de cada contexto, agrupar por base numérica. Cada grupo recibe **banderas independientes** (no categorías
excluyentes):

| Bandera | Cuándo |
|---|---|
| `g_plano_y_sufijo` | hay un `N` y al menos un `N_sufijo` de la misma base |
| `g_sufijo_sin_plano` | hay `N_sufijo` y **no** `N` |
| `g_letras_consecutivas` | hay dos `N_sufijo` con letras consecutivas (a-b, b-c…) |
| `g_hash_distinto` | **≥ 2** archivos con **≥ 2** `sha256_hash` **distintos y no nulos** en la misma base **y** mismo sufijo (o ambos sin sufijo) |

`hash_desconocido` (`sha256_hash` nulo): el archivo **se excluye de la comparación de versiones** y se cuenta en
`hash_desconocido_excluido`. Dos archivos con el **mismo** hash no son versiones (son el mismo contenido).

### 2.2 Secuencia continua (R-SEC)
En cada contexto, tomar las **bases distintas** con patrón `N` y formar **tramos** maximales de enteros consecutivos
presentes. La **longitud de un tramo es el número de bases distintas**, no de archivos (`1,2,2,3,4,5` → longitud 5).
Un tramo es **candidato** si su longitud es **≥ 6** (umbral de exploración, parámetro `--min-tramo`, por defecto 6).
Se cuentan: `tramos_candidatos`, `archivos_en_tramo_candidato` (todos los archivos de esas bases), `contextos_con_tramo`. **Una colección de grapas
ordinaria también lo cumple**: el informe lo dice y **no** etiqueta el tramo como «episodios».

### 2.3 Carpetas (R-CAR)
Por carpeta, sobre sus archivos analizados:
- `homogenea[patron]` si **≥ 80 %** (`--homogeneidad`, defecto 0.80) comparte el mismo patrón;
- `candidata_decision_colectiva` si tiene **≥ 3** archivos `N_sufijo` (`--min-colectiva`, defecto 3);
- histograma de tamaño de carpeta: `1–2`, `3–5`, `6–20`, `>20`.

### 2.4 Vinculación como señal (R-VIN)
Un archivo es `vinculado` si `issue_id IS NOT NULL`. Se cuenta `sufijo_vinculado` = `N_sufijo` ∧ vinculado: es una
**señal de revisión**, no un error (Q5). No se usa el vínculo para clasificar el patrón.

### 2.5 Solapamientos (R-SOL)
Cada archivo lleva las banderas: `N_sufijo`, `en_tramo_candidato`, `en_grupo_plano_y_sufijo`,
`en_grupo_letras_consecutivas`, `en_grupo_hash_distinto`, `vinculado`. El informe da **todos los recuentos pares**
(matriz simétrica) y el recuento de archivos **sin ninguna** bandera. La herramienta **no** asigna cada archivo a
una sola categoría.

### 2.6 Marco de muestreo para 0B (opcional, `--marco RUTA`; **seudonimizado**)

Para que el agente prepare la muestra de 0B sin revisar nombres a mano. **Sesgo que se evita (enmienda A):** ordenar
todos los archivos por hash y tomar el primero de cada carpeta favorece a las carpetas grandes (más candidatos ⇒
hash mínimo más probable). Por eso el sorteo es **en dos pasos**:

1. **Carpetas.** Para cada patrón/bandera elegible, las **carpetas elegibles** (con ≥ 1 candidato fuera de los
   contextos excluidos). Se ordenan por `sha256(semilla ‖ "carpeta" ‖ patrón ‖ clave_de_carpeta)` y se toman las
   **primeras `--muestra`** (defecto 10). Cada carpeta pesa **igual**, sea cual sea su tamaño.
2. **Candidato dentro de cada carpeta elegida.** Entre **los candidatos de esa carpeta** se ordena por
   `sha256(semilla ‖ "candidato" ‖ patrón ‖ id_de_archivo)` y se toma **uno**. No se ordena el conjunto global.

Misma instantánea + parámetros + semilla ⇒ **misma selección**.

**Casos de referencia (enmienda B).** `--conocidos RUTA` es un fichero de ids de archivo (uno por línea). Se excluye
de la muestra independiente su **contexto completo** (§1.4): la carpeta **y** la serie normalizada. No basta con quitar
los ids: **no puede salir `39b` del contexto de un `38b` conocido**. Los conocidos **siguen** en el inventario 0A y en
el conjunto de regresión; el informe cuenta `contextos_de_referencia_excluidos` y `archivos_de_referencia_excluidos`.
Un id de `--conocidos` que no esté en la población analizada se cuenta en `conocidos_no_encontrados`: la exclusión
sería incompleta, así que el informe sale `completo=false` y el código 2.

**Cupo corto.** Si un patrón tiene menos carpetas elegibles que `--muestra`, se toman **todas** y se informa
`cupo_incompleto[patron] = n` (no se rellena con otras).

El marco es **seudonimizado**: contiene ids de `files` y claves de carpeta/contexto que permiten localizar el
archivo en la BD; se escribe con permisos **`0600`**, **fuera del repo** y **fuera del informe**. Las **respuestas**
de 0B las registra el agente **fuera del repo**; la herramienta no las toca.

## 3. Salida, errores y operación

### 3.1 Informe (consola y JSON, **solo agregados**)

```json
{
  "encabezado": {
    "herramienta": "contenido_parcial_0a", "version_algoritmo": 1,
    "huella_parser": "<sha256 del código fuente de utils/naming.py>",
    "huella_normalizador": "<sha256 de normalize_title y sus patrones>",
    "huella_poblacion": "<sha256 de la representación canónica de las entradas, antes del parseo>",
    "sha_version": "<SHA de la versión ejecutada, o «desconocida»>",
    "poblacion": {"archivos_totales": 0, "ausentes": 0, "archivos_analizados": 0, "ignorados": 0,
                  "grupos": 0, "carpetas": 0, "contextos": 0},
    "parametros": {"min_tramo": 6, "homogeneidad": 0.8, "min_colectiva": 3, "semilla": null, "muestra": 10}
  },
  "resultados": {
    "patrones_de_archivo": {"N": 0, "N_sufijo": 0, "rango": 0, "numero_otro": 0, "sin_numero": 0, "error_de_lectura": 0},
    "grupos": {"g_plano_y_sufijo": 0, "g_sufijo_sin_plano": 0, "g_letras_consecutivas": 0, "g_hash_distinto": 0},
    "hash_desconocido_excluido": 0,
    "contexto": {"contextos_sin_serie": 0, "archivos_sin_serie": 0, "contextos_con_volumenes_mixtos": 0,
                 "grupos_en_contextos_con_volumenes_mixtos": 0, "bases_con_varios_archivos": 0},
    "referencia": {"contextos_de_referencia_excluidos": 0, "archivos_de_referencia_excluidos": 0,
                   "conocidos_no_encontrados": 0, "cupo_incompleto": {}},
    "secuencias": {"tramos_candidatos": 0, "archivos_en_tramo_candidato": 0, "contextos_con_tramo": 0},
    "carpetas": {"homogeneas_por_patron": {}, "candidatas_decision_colectiva": 0,
                 "histograma_tamano": {"1-2": 0, "3-5": 0, "6-20": 0, ">20": 0}},
    "sufijo_vinculado": 0,
    "solapamientos": {"pares": {}, "sin_ninguna_bandera": 0}
  },
  "huella_resultados": "<sha256 del bloque «resultados» y «encabezado.parametros» canónicos>",
  "meta": {"ejecutado_en": "<UTC>", "completo": true}
}
```

- **Reproducibilidad (R-REP):** misma instantánea + mismos parámetros + misma semilla ⇒ **misma `huella_resultados`**.
  La hora vive solo en `meta`, fuera de la huella.
- **Comparabilidad y trazabilidad (R-COM, enmienda C):** el encabezado lleva, **solo como agregados**:
  - `huella_parser`: sha256 del fichero `utils/naming.py` (D5).
  - `huella_normalizador`: sha256 del código fuente de `normalize_title` más el `pattern` y `flags` de `_ABBREV`,
    `_ARTICLE_LEADING`, `_ARTICLE_TRAILING`, `_PUNCT` y `_WS` (`core/matcher.py:111-116`, `183`): identifica la versión
    del código que normaliza títulos.
  - `huella_poblacion`: sha256 de una **representación canónica de las entradas relevantes ANTES del parseo**: por cada
    fila no ausente, la tupla (`carpeta`, `file_name`, `sha256_hash` o vacío, `vinculado` sí/no, `review_dismissed`),
    ordenadas lexicográficamente y serializadas con separadores fijos. Excluye ids: dos instantáneas iguales en
    contenido dan la misma huella aunque cambien los UUID.
  - `sha_version`: el SHA de la versión que ejecuta (`settings.build_sha`, validado como 40 hex como en
    `api/health.py:477`); si no consta, `"desconocida"`.
  - tamaño de población y `version_algoritmo`.
  Las huellas son agregados: **no** contienen ni permiten reconstruir nombres ni ids. Sirven para repetir la
  medición tras BL-INT6/BL-INT7 y saber si una diferencia viene del parser, del normalizador, del código o del catálogo.
- **Anonimizado (R-ANO), solo el informe:** ni rutas, ni nombres, ni títulos, ni ids; solo recuentos y parámetros. Una celda con
  recuento ≤ 2 se informa tal cual (la población es de una sola biblioteca privada; el informe **no** se publica en
  el repo).

### 3.2 Errores (R-ERR)
| Situación | Efecto | Salida |
|---|---|---|
| Éxito | informe completo | 0 |
| Excepción del parser en N archivos | se cuentan `error_de_lectura`; informe con `"completo": false` y aviso | **2** |
| Error de base de datos / transacción | sin informe; mensaje sin ruta ni credencial | 1 |
| Parámetro inválido o ruta de salida dentro del repo | no se ejecuta | 64 |
| `--conocidos` ilegible | no se ejecuta | 64 |
| `--conocidos` con ids ausentes de la población | informe con `completo=false` y `conocidos_no_encontrados` | **2** |
| Fichero de salida ya existente o permisos no aplicables | no se ejecuta | 64 |

Un fallo **nunca** produce un informe que parezca completo.

### 3.3 Reglas de operación
1. **Solo lectura estricta de la BD:** ninguna sentencia que no sea `SELECT` y `SET TRANSACTION`; sin `commit`; sin `ImportRun`.
2. **Sin abrir archivos:** no importa ni usa `zipfile`, `rarfile`, `PIL`, ni `Path.stat/open/exists` sobre rutas de la biblioteca.
3. **Salida fuera del repo:** `--salida` y `--marco` deben resolver fuera del árbol del repositorio y **no se sobrescribe** un fichero existente (salida 64). El marco se crea con permisos `0600` desde el primer instante (`os.open(..., 0o600)`). Son lo único que la herramienta escribe; nada dentro de la biblioteca.
4. **Ejecución:** la autoriza el PO por tanda (dónde y cuándo); **esta especificación no ejecuta nada** y no toca la Pi.
5. **Cortesía:** sin red, sin fuentes externas.

### 3.4 Ubicación propuesta (a confirmar)
Núcleo **puro** en `src/zascarr/core/inventario_parcial.py` (funciones sobre listas de registros, sin BD) y
entrada de operador en `scripts/medicion/contenido_parcial_0a.py`. Las pruebas del núcleo no necesitan BD.

## 4. Criterios de aceptación y pruebas (una prueba con nombre por criterio)

| # | Criterio | Prueba |
|---|---|---|
| C1 | Un `N` y un `N_sufijo` de igual base en el mismo contexto activan `g_plano_y_sufijo` y **no** se llaman «complementaria» en ninguna salida | `test_sufijo_con_hermano_es_bandera_de_patron_no_significado` |
| C2 | `N_sufijo` sin `N` activa `g_sufijo_sin_plano` | `test_sufijo_sin_plano` |
| C3 | `38a` y `38b` activan `g_letras_consecutivas`; `38a` y `38c` no | `test_letras_consecutivas_solo_si_son_consecutivas` |
| C4 | Un tramo de 12 enteros consecutivos es candidato y el informe no dice «episodios» | `test_tramo_continuo_no_se_etiqueta_episodios` |
| C5 | Tramo de 5 no es candidato; de 6 sí; `--min-tramo` lo cambia | `test_umbral_tramo_6_y_parametro` |
| C6 | Un hueco parte el tramo en dos | `test_hueco_parte_el_tramo` |
| C7 | Carpeta homogénea solo con ≥ 80 % del mismo patrón (79 % no; 80 % sí) | `test_umbral_homogeneidad_80` |
| C8 | Decisión colectiva solo con ≥ 3 `N_sufijo` en la carpeta | `test_umbral_decision_colectiva_3` |
| C9 | Dos archivos con hashes distintos y no nulos, misma base y mismo sufijo, activan `g_hash_distinto` | `test_hash_distinto_misma_base_activa_bandera` |
| C10 | Mismo hash no activa versiones | `test_mismo_hash_no_es_version` |
| C11 | Hash nulo se excluye de versiones y se cuenta en `hash_desconocido_excluido` | `test_hash_nulo_excluido_de_versiones` |
| C12 | Los patrones de archivo suman `archivos_analizados` | `test_patrones_son_exhaustivos_y_excluyentes` |
| C13 | Una fila `is_missing` no se analiza y se cuenta en `ausentes`; `review_dismissed` sí se analiza y se cuenta | `test_ausentes_excluidos_ignorados_incluidos` |
| C14 | Dos series distintas en una carpeta forman dos contextos; las banderas no se cruzan | `test_contextos_independientes_en_misma_carpeta` |
| C15 | Cada recuento se acompaña de su denominador en el informe | `test_el_informe_incluye_denominadores` |
| C16 | `sufijo_vinculado` cuenta `N_sufijo` con `issue_id` y no altera el patrón | `test_sufijo_vinculado_es_senal_no_cambia_patron` |
| C17 | La matriz de solapamientos cuenta cada par y los archivos sin bandera; ningún archivo se asigna a una sola categoría | `test_solapamientos_pares_y_sin_bandera` |
| C18 | Misma entrada, parámetros y semilla ⇒ misma `huella_resultados`; cambiar un parámetro la cambia | `test_reproducible_misma_huella` |
| C19 | La hora no entra en la huella | `test_hora_fuera_de_la_huella` |
| C20 | El encabezado trae `version_algoritmo`, `huella_parser`, `huella_normalizador`, `huella_poblacion`, `sha_version` y tamaños de población | `test_encabezado_comparable` |
| C21 | `huella_parser` cambia si cambia el código de `utils/naming.py` | `test_huella_parser_cambia_con_el_codigo` |
| C22 | El informe no contiene ruta, nombre ni título de la entrada sintética (centinelas) | `test_informe_anonimizado_sin_centinelas` |
| C23 | Una excepción del parser se cuenta como `error_de_lectura`, el informe sale `completo=false` y el código de salida es 2 | `test_error_del_parser_marca_incompleto_y_sale_2` |
| C24 | Un error de BD no produce informe y sale 1 sin ruta ni credencial | `test_error_de_bd_sale_1_sin_secretos` |
| C25 | La primera sentencia es `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` y termina en `ROLLBACK` | `test_transaccion_repeatable_read_solo_lectura` |
| C26 | No hay `INSERT/UPDATE/DELETE`, `commit` ni `ImportRun` en el módulo (análisis estático) | `test_0a_no_escribe_nada_estatico` |
| C27 | No importa `zipfile`/`rarfile`/`PIL` ni llama a `open`/`stat` sobre rutas de la biblioteca | `test_0a_no_abre_archivos` |
| C28 | `--salida` o `--marco` dentro del repo se rechaza con 64 | `test_salida_dentro_del_repo_se_rechaza` |
| C29 | El marco toma hasta 10 casos por patrón/bandera, de carpetas distintas | `test_marco_hasta_10_de_carpetas_distintas` |
| C30 | **La misma semilla reproduce exactamente la selección.** Un conjunto prefijado de semillas produce **diversidad** de selecciones cuando existen alternativas suficientes. Se admiten coincidencias entre semillas individuales | `test_marco_reproducible_y_semillas_prefijadas_dan_diversidad` |
| C31 | El contexto completo (carpeta y serie) de un caso de referencia queda fuera de la muestra independiente: con `38b` conocido no sale `39b` de ese contexto; sigue en el inventario | `test_contexto_de_referencia_excluido_de_la_muestra` |
| C32 | El marco contiene ids y claves seudónimas y ninguna ruta ni nombre; el marco se llama **seudonimizado**, nunca anonimizado | `test_marco_sin_nombres_ni_rutas_y_es_seudonimizado` |
| C33 | Un parámetro inválido (negativo, homogeneidad > 1) sale 64 sin ejecutar | `test_parametros_invalidos_sale_64` |
| C34 | Con Postgres real: sobre una BD de prueba con filas sintéticas el informe coincide con el del núcleo puro, y **no** modifica `files` | `test_0a_con_postgres_real_coincide_y_no_escribe` |
| C35 | **Ausencia de sesgo por tamaño.** Con una carpeta grande (100 candidatos) y nueve pequeñas (1 candidato) y el cupo predeterminado de 10 saldrían siempre las diez y la prueba no detectaría nada; por eso se usa **`--muestra 1`**, un conjunto **prefijado** de semillas (p. ej. 2000, fijado en la prueba) y una **tolerancia explícita** (la frecuencia de la carpeta grande debe estar en 1/10 ± 0,03). Con el muestreo por hash global del archivo (el defecto original) la grande saldría con una frecuencia cercana a 100/109 y la prueba **falla** | `test_muestreo_en_dos_pasos_no_favorece_carpetas_grandes` |
| C36 | El candidato se elige **dentro** de la carpeta ya elegida | `test_candidato_se_elige_dentro_de_la_carpeta` |
| C37 | Cupo corto: se toman todas las carpetas elegibles y se informa `cupo_incompleto`, sin rellenar | `test_cupo_corto_se_informa_y_no_se_rellena` |
| C38 | Un id de `--conocidos` ausente de la población marca `conocidos_no_encontrados`, `completo=false` y salida 2 | `test_conocido_no_encontrado_marca_incompleto` |
| C39 | `huella_poblacion` se calcula **antes del parseo** y no cambia con otros UUID; cambia si cambia un nombre | `test_huella_poblacion_antes_del_parseo_sin_ids` |
| C40 | `huella_normalizador` cambia si cambia el código o un patrón de `normalize_title` | `test_huella_normalizador_cambia_con_el_codigo` |
| C41 | `sha_version` toma `build_sha` válido (40 hex) y, si no, `"desconocida"` | `test_sha_version_valida_o_desconocida` |
| C42 | El contexto usa `normalize_title` tal cual: títulos que difieren solo en acentos o artículo forman un contexto; «Serie Vol 2» y «Serie» **no** se unen quitando el volumen | `test_contexto_usa_normalize_title_sin_quitar_volumen` |
| C43 | Serie vacía ⇒ contexto `sin_serie`, contado aparte y fuera del marco | `test_serie_vacia_va_a_contexto_sin_serie` |
| C44 | Dos volúmenes en una carpeta comparten contexto y se cuentan `contextos_con_volumenes_mixtos` | `test_dos_volumenes_comparten_contexto_y_se_cuentan` |
| C45 | `1,2,2,3,4,5` son cinco bases: no es tramo candidato; se cuenta `bases_con_varios_archivos` | `test_numeros_repetidos_no_alargan_el_tramo` |
| C46 | El marco se crea con permisos `0600` y no se sobrescribe uno existente | `test_marco_con_permisos_0600_y_sin_sobrescribir` |
| C47 | Lo único que se escribe son `--salida` y `--marco` (nada en la BD ni bajo la raíz de la biblioteca) | `test_solo_se_escriben_los_ficheros_de_salida_pedidos` |
| C48 | **URL de la BD sin `--url`.** Se resuelve con la misma regla que la aplicación (`utils/credenciales.py::resolver_url_bd`, que `database.py` también usa): (1) `--url`, si se da; (2) con `ZASCARR_DB_PASSWORD` definida y sin `DATABASE_URL`, la URL de Compose (`url_bd_compose`); (3) en otro caso `Settings.database_url`. Si la URL resultante no es válida (`problema_de_credenciales`: valor de relleno `INVALID`, contraseña conocida o ausente), sale 1 con el mensaje genérico «No se pudo leer la base de datos.», sin conectar y sin imprimir la URL ni la contraseña. `--url` no se valida (decisión del operador) | `test_url_sin_url_usa_compose_con_password`, `test_url_database_url_explicita_gana_a_compose`, `test_url_argumento_manda`, `test_url_sin_credencial_valida_sale_1_sin_filtrar` |

C34 usa `TEST_DATABASE_URL` (CLAUDE.md §8) y `tests._pg`; el resto, pruebas puras.

## 5. Pruebas que NO prueban esto (límites)

La herramienta no valida que la clasificación de patrones sea **correcta**: eso es 0B. Los casos «conocidos» sirven
de **regresión del instrumento**, no de verdad semántica.

## 6. Decisiones del PO (D1–D6 aprobadas; enmiendas A–E incorporadas)

| # | Decisión | Propuesta |
|---|---|---|
| D1 | ID de la historia | BL-PARC0A (aprobada) |
| D2 | Población: ¿se excluyen `is_missing` y se analizan los ignorados (§1.2)? | Sí |
| D3 | Contexto = (carpeta, serie parseada); ¿o solo carpeta? | (carpeta, serie), con denominador de carpetas aparte |
| D4 | Ubicación: núcleo puro en `core/` + script en `scripts/medicion/` | Sí |
| D5 | ¿Se acepta `huella_parser` como hash del fichero `utils/naming.py` (cambia con cualquier edición, aunque no cambie el comportamiento)? | Sí: conservador |
| D6 | Formato del fichero de `--conocidos` (ids de archivo, uno por línea) y quién lo prepara | Lo prepara quien opere, fuera del repo |

## 7. Fuera de alcance

Implementar; ejecutar sobre la biblioteca real o la Pi; abrir archivos (Q6, historia aparte tras 0B); 0B y sus
veredictos; elegir modelo; ADR (espera a la medición); análisis de impacto de C-bis-2.

## 8. Cómo se trabaja: SDD + TDD

1. **`spec:`** esta especificación, aprobada antes de programar.
2. **`test:`** C1–C48 en rojo, con el rojo acreditado en la PR de implementación.
3. Implementación mínima hasta el verde, sin comportamiento fuera de este contrato.
4. **`refactor:`** con todo en verde.
Si código y especificación divergen, se cambia primero la especificación.
