# Etapa 0 — Diseño de la medición para «contenido parcial» (0A y 0B)

> **Estado:** **diseño corregido tras la resolución Q7 del PO** (2026-12-13). **No se ejecuta aquí**: sin
> herramienta, sin medición de la biblioteca, sin tocar la Pi, sin vinculaciones. Si el PO aprueba el diseño,
> la herramienta se especifica y se hace con SDD + TDD en su propia historia (CLAUDE.md §9).
> **Propuesta madre:** [propuesta-contenido-parcial.md](propuesta-contenido-parcial.md) · **Benchmark:**
> [benchmark-contenido-parcial.md](benchmark-contenido-parcial.md) · **Código contrastado:** `origin/main` = `d9546cb7`.

## 1. Objetivo y corrección metodológica

**Objetivo (aprobado):** reunir evidencia para decidir el modelo (B, C, C-bis-1, C-bis-2) y dimensionar el
problema.

**Corrección del PO.** La versión anterior convertía **patrones de nombres en conclusiones sobre el contenido**.
Eso es un error de método: un patrón de nombre es un **hecho sobre el nombre**, no sobre lo que hay dentro.

| Patrón de nombre | Qué es **realmente** (un hecho) | Qué **no** es (aún) |
|---|---|---|
| `38` y `38b` en la misma carpeta | coincidencia numérica con sufijo | una complementaria |
| `38a` y `38b` | letras consecutivas | una parte dividida |
| `1`–`24` sin huecos | secuencia continua (una colección ordinaria de doce grapas también lo cumple) | una serie de episodios |
| mismo número, hashes distintos | bytes diferentes | versiones del mismo contenido |
| sufijo ya vinculado | vínculo que podría merecer revisión | un vínculo erróneo |

**Ninguna forma de nombre determina por sí sola el modelo.** Por eso la etapa se divide: **0A cuenta
patrones; 0B averigua qué significan.** Y se eliminan dos reglas anteriores: (a) «una carpeta de numeración
corrida sin total apoya C-bis» y (b) «con menos de diez casos, abandonar la iniciativa» (un problema infrecuente
puede justificar soporte si **corrompe semánticamente** el catálogo).

## 2. Reglas duras (0A y 0B)

1. **No se ejecuta aquí** ni se implementa la herramienta.
2. **Sin datos reales en el repo.** Informes anonimizados y fuera del repo; tests con corpus sintético.
3. **Sin inferir significado** en 0A. Las etiquetas son de **patrón**, nunca de contenido.
4. **No toca la Pi** sin autorización por tanda del PO.
5. **Abrir archivos queda fuera de la etapa 0** (Q6): capacidad independiente, a estudiar después con su
   propia autorización y su dictamen de seguridad si procede (BL-INT1 C15).

## 3. Etapa 0A — Inventario automático de patrones

**Qué es:** un recuento. **Solo lectura estricta:**
- Una transacción `READ ONLY`; **no escribe nada, ni siquiera en `ImportRun`** (a diferencia de BL-VINC1, que
  guarda su informe: aquí no). El resultado se devuelve y, si el PO lo decide, lo guarda **una persona**.
- **No abre ningún archivo**; solo lee lo que ya está en `files` y `issues`: ruta, nombre, `issue_id`,
  `sha256_hash`, `file_size_bytes`, `issue_number`/`number_key`, `series_id`.
- No cambia vínculos ni toca disco.

### 3.1 Tres unidades de análisis, separadas

| Unidad | Qué se cuenta |
|---|---|
| **Patrón de archivo** | forma del nombre de **un** archivo: `N`, `Nx` (sufijo), rango `N-M`, número con año, sin número… |
| **Grupo** | varios archivos que se relacionan por nombre: mismo `N` con y sin sufijo; letras consecutivas; mismo `N` y distinto hash |
| **Carpeta** | propiedades de una carpeta: tamaño, % con el mismo patrón, secuencia continua |

Se informa **cada una por separado** y **sus solapamientos** (un archivo puede ser `Nx` *y* estar en una
secuencia continua *y* tener hermano): la herramienta cuenta coincidencias **sin asignar** cada archivo a una
sola categoría, y da la matriz de solapamientos.

### 3.2 Umbrales de exploración (no determinan el modelo)

Solo sirven para decidir **qué se muestrea en 0B**; no concluyen nada:

| Umbral | Valor |
|---|---|
| Secuencia continua candidata | **≥ 6 archivos** |
| Carpeta homogénea | **≥ 80 %** de los archivos con el mismo patrón |
| Carpeta candidata a decisión colectiva (BL-INT11) | **≥ 3 archivos** |
| Muestra de validación de 0B | **hasta 10 casos**, de **carpetas distintas** |
| Hash desconocido (`sha256_hash` nulo) | **excluido** de la comparación de versiones; se cuenta aparte |

### 3.3 Salida (esquema, anonimizado)

```json
{
  "kind": "contenido_parcial_0a", "version": 1,
  "totales": {"archivos": 0, "vinculados": 0, "pendientes": 0, "ignorados": 0},
  "patrones_de_archivo": {"N": 0, "N_con_sufijo": 0, "rango": 0, "sin_numero": 0, "otro": 0},
  "grupos": {
    "N_y_N_con_sufijo_misma_carpeta": 0,
    "N_con_sufijo_sin_N": 0,
    "letras_consecutivas": 0,
    "mismo_numero_hash_distinto": 0,
    "hash_desconocido_excluido": 0
  },
  "carpetas": {
    "con_secuencia_continua_ge6": 0,
    "homogeneas_ge80": 0,
    "candidatas_decision_colectiva_ge3": 0,
    "histograma_tamano": {"1-2": 0, "3-5": 0, "6-20": 0, ">20": 0}
  },
  "solapamientos": {"sufijo_y_secuencia": 0, "sufijo_y_hash_distinto": 0},
  "sufijo_ya_vinculado": 0
}
```

Sin rutas, nombres ni títulos. `sufijo_ya_vinculado` cuenta archivos con sufijo **ya vinculados** a un número:
es una **señal de revisión**, no una conclusión de error (Q5: los vínculos existentes se conservan).

## 4. Etapa 0B — Validación semántica

**Qué es:** averiguar qué **significan** los patrones que 0A contó. Es trabajo **humano**.

1. **Muestra representativa por patrón** (no por carpeta grande): hasta **10 casos** por patrón, de **carpetas
   distintas**, elegidos con un criterio fijado antes y registrado (p. ej. un caso por carpeta al azar con
   semilla anotada).
2. **Clasificación humana** de cada caso con la pregunta previa de la propuesta §1.3: *¿qué representa este
   archivo?* (publicación completa, historia principal, complementaria, episodio, recopilación, parte
   dividida) **o «desconocido»**.
3. **Registro explícito de desconocidos:** un caso que la persona no sabe clasificar **cuenta como desconocido**
   y no se reasigna a la categoría más probable.
4. **Falsos positivos por familia:** para cada patrón, cuántos de los casos muestreados **no** eran lo que el
   patrón sugería (p. ej. `Nx` que no era complementaria). Es el dato que dice si el patrón sirve como
   *propuesta* de clasificación o solo como *pista*.
5. **Casos de partida:** se **aprovecha lo ya comprobado** por el PO en dos carpetas reales (sobre una serie
   de grapas con sufijo `b` y otra de numeración corrida), registrados **anonimizados** (forma del patrón y
   veredicto, sin nombres), como los dos primeros casos de la muestra. No se re-abre nada para ello.
6. **Abrir archivos:** si clasificar exige abrir un archivo (contar páginas, ver créditos), 0B **no lo hace**
   sin **autorización independiente** del PO para esa capacidad (Q6); mientras tanto, el caso queda
   «desconocido» o se clasifica por lo que la persona ya sabe.

### 4.1 Salida de 0B (anonimizada, fuera del repo)

Por patrón: nº de casos muestreados, distribución de veredictos (incluido «desconocido»), falsos positivos,
y observaciones sobre solapamientos. Nada de rutas ni títulos.

## 5. Qué decide la etapa 0 y qué no

- **No decide el modelo por sí sola.** Aporta: tamaño de cada patrón (0A) y su significado y tasa de falso
  positivo (0B).
- La elección se hace con el **análisis de impacto de C-bis-2** (propuesta §2.6) y el ADR. Reglas de decisión
  **sustituidas** (la anterior tabla desaparece): ninguna forma de nombre elige un modelo.
- Un patrón con **alta tasa de falso positivo** no sirve para proponer clasificación automática; solo para
  enseñar una lista a la persona.
- Un problema **infrecuente** no se descarta por ser infrecuente: se pondera el daño semántico (p. ej. un
  falso «poseído») frente a la frecuencia.

## 6. Pruebas de la futura herramienta 0A (puras, corpus sintético)

| Criterio | Prueba |
|---|---|
| `38` y `38b` en la misma carpeta se cuentan como coincidencia con sufijo, **sin** etiquetarse complementaria | `test_sufijo_con_hermano_cuenta_coincidencia_no_significado` |
| `38a`/`38b` se cuentan como letras consecutivas | `test_letras_consecutivas_se_cuentan_aparte` |
| Una secuencia de 12 grapas ordinarias se cuenta como secuencia continua **sin** concluir episodios | `test_secuencia_continua_no_concluye_episodios` |
| Secuencia < 6 no se marca candidata; ≥ 6 sí | `test_umbral_secuencia_continua_6` |
| Carpeta homogénea solo a partir del 80 % | `test_umbral_carpeta_homogenea_80` |
| Decisión colectiva solo con ≥ 3 archivos | `test_umbral_decision_colectiva_3` |
| Hash nulo se excluye de versiones y se cuenta aparte | `test_hash_desconocido_excluido_de_versiones` |
| Un archivo con varios patrones aparece en cada recuento y en la matriz de solapamientos | `test_solapamientos_no_asignan_una_sola_categoría` |
| La herramienta no escribe (ni `ImportRun`) | `test_0a_no_escribe_nada` |
| La consulta es `READ ONLY` | `test_0a_transaccion_solo_lectura` |
| No abre archivos | `test_0a_no_abre_archivos` |
| El informe no contiene rutas ni nombres | `test_informe_anonimizado` |
| Sufijo vinculado se cuenta como señal de revisión | `test_sufijo_ya_vinculado_es_senal_no_error` |

## 7. Plan

1. **PO aprueba** este diseño (objetivo, 0A/0B, umbrales de exploración).
2. Historia de la herramienta 0A (SDD + TDD), sin ejecutar sobre datos reales.
3. **Ejecución de 0A autorizada** por el PO (dónde y cuándo); informe anonimizado fuera del repo.
4. **0B** con la muestra; veredictos de la persona.
5. Análisis de impacto de C-bis-2 (propuesta §2.6) y **ADR definitivo** (pendiente hasta tener la medición).

## 8. Fuera de alcance

Implementar la herramienta; ejecutar 0A o 0B; abrir archivos o contar páginas; vincular, mover o renombrar;
decidir qué es cada «b»; cambiar el parser.
