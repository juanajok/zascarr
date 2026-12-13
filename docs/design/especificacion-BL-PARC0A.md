# Especificación BL-PARC0A — Herramienta de inventario 0A para «contenido parcial»

> **Estado:** **PROPUESTA para aprobación del PO** (2026-12-13). **ID provisional: BL-PARC0A** (lo fija el PO).
> **Esta PR es solo la especificación: no hay código, ni pruebas ejecutables, ni ejecución sobre datos reales, ni Pi.**
> **Continúa:** [propuesta-contenido-parcial.md](propuesta-contenido-parcial.md) (fusionada, `261bbaa4`) y
> [etapa0-contenido-parcial.md](etapa0-contenido-parcial.md) (0A y 0B aprobados con los umbrales de exploración).
> **Código verificado en:** `origin/main` = `b458a434` (`git grep` sobre ese SHA; las líneas citadas son de él).
> **Datos:** sintéticos. Nada de la biblioteca real en el repo.

## 0. Qué es y qué no

**Es:** una herramienta de **operador** (línea de órdenes, no pantalla) que, sobre una **instantánea** del catálogo,
**cuenta patrones de nombre** de archivos, grupos y carpetas y entrega un informe **anonimizado**, reproducible y
comparable (etapa 0, §3). Opcionalmente prepara el **marco de muestreo** de 0B (§2.6).

**No es:**
- No concluye nada sobre el **contenido** (una coincidencia numérica con sufijo **no** es una complementaria;
  etapa 0 §1). Todas las etiquetas son de **patrón**.
- No escribe: ni vínculos, ni disco, **ni `ImportRun`** (a diferencia de `vinculos_dudosos.ejecutar`, que guarda su
  informe; `services/vinculos_dudosos.py:505-515`).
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

### 1.4 Contexto y base numérica
**Contexto** = (carpeta, `series` parseada, normalizada con las funciones de normalización que ya usa el matcher;
la especificación de implementación fija cuál, sin crear una nueva). **Base numérica** = el entero de `N` o `N_sufijo`.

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
En cada contexto, ordenar las bases con patrón `N` y formar **tramos** maximales de enteros consecutivos presentes.
Un tramo es **candidato** si su longitud es **≥ 6** (umbral de exploración, parámetro `--min-tramo`, por defecto 6).
Se cuentan: `tramos_candidatos`, `archivos_en_tramo_candidato`, `contextos_con_tramo`. **Una colección de grapas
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

### 2.6 Marco de muestreo para 0B (opcional, `--marco RUTA`)
Para que el agente prepare la muestra de 0B sin revisar nombres a mano:
- Para cada patrón/bandera elegible, selecciona **hasta 10 casos de carpetas distintas** (`--muestra`, defecto 10) con
  una función **determinista**: se ordenan los candidatos por `sha256(semilla ‖ id_de_archivo)` y se toma el primero
  de cada carpeta hasta completar el cupo. Misma instantánea + parámetros + `--semilla` ⇒ **misma selección**.
- `--conocidos RUTA` (opcional): fichero con ids de archivo de los **casos de referencia** (regresión; R2 del PO).
  Un conocido que salga en el sorteo **no** entra en la muestra independiente: se **identifica e informa aparte**
  (`conocidos_en_sorteo`) y el sorteo continúa con el siguiente candidato.
- El marco se escribe **fuera del repo y fuera del informe**: contiene **ids opacos** de `files` (no nombres ni
  rutas). La herramienta **rechaza** una ruta de salida dentro del repositorio (§3.3).
- Las **respuestas** de 0B (veredictos humanos) las registra el agente **fuera del repo**; la herramienta no las toca.

## 3. Salida, errores y operación

### 3.1 Informe (consola y JSON, **solo agregados**)

```json
{
  "encabezado": {
    "herramienta": "contenido_parcial_0a", "version_algoritmo": 1,
    "huella_parser": "<sha256 del código fuente de utils/naming.py>",
    "poblacion": {"archivos_totales": 0, "ausentes": 0, "archivos_analizados": 0, "ignorados": 0,
                  "grupos": 0, "carpetas": 0, "contextos": 0},
    "parametros": {"min_tramo": 6, "homogeneidad": 0.8, "min_colectiva": 3, "semilla": null, "muestra": 10}
  },
  "resultados": {
    "patrones_de_archivo": {"N": 0, "N_sufijo": 0, "rango": 0, "numero_otro": 0, "sin_numero": 0, "error_de_lectura": 0},
    "grupos": {"g_plano_y_sufijo": 0, "g_sufijo_sin_plano": 0, "g_letras_consecutivas": 0, "g_hash_distinto": 0},
    "hash_desconocido_excluido": 0,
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
- **Comparabilidad (R-COM):** el encabezado lleva `version_algoritmo`, `huella_parser` y el tamaño de población, para
  repetir la medición tras BL-INT6/BL-INT7 y saber si una diferencia viene del parser o del catálogo.
- **Anonimizado (R-ANO):** ni rutas, ni nombres, ni títulos, ni ids; solo recuentos y parámetros. Una celda con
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

Un fallo **nunca** produce un informe que parezca completo.

### 3.3 Reglas de operación
1. **Solo lectura estricta:** ninguna sentencia que no sea `SELECT` y `SET TRANSACTION`; sin `commit`; sin `ImportRun`.
2. **Sin abrir archivos:** no importa ni usa `zipfile`, `rarfile`, `PIL`, ni `Path.stat/open/exists` sobre rutas de la biblioteca.
3. **Salida fuera del repo:** `--salida` y `--marco` deben resolver fuera del árbol del repositorio.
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
| C20 | El encabezado trae `version_algoritmo`, `huella_parser` y tamaños de población | `test_encabezado_comparable` |
| C21 | `huella_parser` cambia si cambia el código de `utils/naming.py` | `test_huella_parser_cambia_con_el_codigo` |
| C22 | El informe no contiene ruta, nombre ni título de la entrada sintética (centinelas) | `test_informe_anonimizado_sin_centinelas` |
| C23 | Una excepción del parser se cuenta como `error_de_lectura`, el informe sale `completo=false` y el código de salida es 2 | `test_error_del_parser_marca_incompleto_y_sale_2` |
| C24 | Un error de BD no produce informe y sale 1 sin ruta ni credencial | `test_error_de_bd_sale_1_sin_secretos` |
| C25 | La primera sentencia es `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` y termina en `ROLLBACK` | `test_transaccion_repeatable_read_solo_lectura` |
| C26 | No hay `INSERT/UPDATE/DELETE`, `commit` ni `ImportRun` en el módulo (análisis estático) | `test_0a_no_escribe_nada_estatico` |
| C27 | No importa `zipfile`/`rarfile`/`PIL` ni llama a `open`/`stat` sobre rutas de la biblioteca | `test_0a_no_abre_archivos` |
| C28 | `--salida` o `--marco` dentro del repo se rechaza con 64 | `test_salida_dentro_del_repo_se_rechaza` |
| C29 | El marco toma hasta 10 casos por patrón/bandera, de carpetas distintas | `test_marco_hasta_10_de_carpetas_distintas` |
| C30 | Misma semilla ⇒ mismo marco; otra semilla ⇒ marco distinto | `test_marco_reproducible_con_semilla` |
| C31 | Un conocido que sale en el sorteo no entra en la muestra independiente, se informa en `conocidos_en_sorteo` y el sorteo sigue | `test_conocido_en_sorteo_se_informa_aparte` |
| C32 | El marco contiene ids opacos y ninguna ruta ni nombre | `test_marco_sin_nombres_ni_rutas` |
| C33 | Un parámetro inválido (negativo, homogeneidad > 1) sale 64 sin ejecutar | `test_parametros_invalidos_sale_64` |
| C34 | Con Postgres real: sobre una BD de prueba con filas sintéticas el informe coincide con el del núcleo puro, y **no** modifica `files` | `test_0a_con_postgres_real_coincide_y_no_escribe` |

C34 usa `TEST_DATABASE_URL` (CLAUDE.md §8) y `tests._pg`; el resto, pruebas puras.

## 5. Pruebas que NO prueban esto (límites)

La herramienta no valida que la clasificación de patrones sea **correcta**: eso es 0B. Los casos «conocidos» sirven
de **regresión del instrumento**, no de verdad semántica.

## 6. Decisiones que necesita el PO

| # | Decisión | Propuesta |
|---|---|---|
| D1 | ID de la historia | BL-PARC0A |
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
2. **`test:`** C1–C34 en rojo, con el rojo acreditado en la PR de implementación.
3. Implementación mínima hasta el verde, sin comportamiento fuera de este contrato.
4. **`refactor:`** con todo en verde.
Si código y especificación divergen, se cambia primero la especificación.
