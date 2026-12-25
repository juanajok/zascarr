# Especificación BL-INT8 — Identificar serie, edición y número contra el catálogo, en modo sombra

> **Estado: APROBADA** (PO, 2026-12-24, sobre `0760978b`) con E1–E8 y **D-6, opción a: solo el diagnóstico**. Se programan la decisión A, la
> estabilidad y el diagnóstico. **B y C quedan especificadas y sin autorizar.** Sin desplegar, sin ejecutar en la Pi y sin modelo de lenguaje.
> **Benchmark:** [`benchmark-BL-INT8-identificacion-conjunta.md`](benchmark-BL-INT8-identificacion-conjunta.md).
> **Fase de diagnóstico: programada (PR 1598) y medida** en la Pi el 2026-12-24: [`medicion-BL-INT8-2026-12-24.md`](medicion-BL-INT8-2026-12-24.md).
> **B y C, aparcadas:** alcanzarían como máximo 5 pendientes en 5 grupos (§9).
> **Depende de** BL-INT4 y BL-INT7b-1…3, fusionadas.
> **Medido** en local sobre los 6.182 nombres guardados el 2026-12-21, con el código de `71ab00c6` para el resolutor. Sin tocar la Pi.
> **Datos:** nombres sintéticos (`Zorvak`); de la biblioteca, solo recuentos.

## 1. Qué se quiere saber

¿Cuántos archivos más identificaría ZascArr, y cuántos mal, si probara **todas** las lecturas razonables del nombre contra el catálogo en vez de una?

**Modo sombra:** se calcula la decisión nueva junto a la de hoy, se comparan y no se aplica ninguna. «Edición» es otra `Series` (ADR 0020), así que
identificar serie y edición es elegir la `Series` correcta entre las que comparten título.

## 2. Lo que ya se sabe: el techo de las lecturas nuevas

Recuento local de los 1.414 pendientes, con el resolutor completo:

| Situación | Pendientes | Carpetas |
|---|---:|---:|
| Tienen algún número que hoy no se prueba, sin mirar por qué quedó sin atribuir (primera versión) | 127 | — |
| **Tienen alguna lectura nueva admisible con E2** (§3.2) | **31** | **11** |

- **E2 baja el techo de 127 a 31.** Casi todo lo que sale son cifras de las que 7b no sabe si son número o posición de lectura.
- **Es un techo optimista:** falta que la serie esté en el catálogo. Incluye los 15 que BL-INT7b-4 ya recupera en «Por revisar».
- **Consecuencia:** el umbral de §4 pide 30 pendientes en 10 carpetas, y como mucho puede haber 31 en 11. **Es muy improbable que C lo alcance** (D-6).
- **Es el techo de las lecturas nuevas del número, no el de la identificación conjunta.** Mejorar el título, la edición o el catálogo queda fuera de esa cifra.
- En el embudo del 2026-12-02, 336 de 589 archivos sin vínculo no tenían ninguna serie candidata. En la captura del 2026-12-21, 945 pendientes están en
  115 carpetas con tres o más archivos del mismo título leído; no se sabe cuántas de esas series faltan en el catálogo.

**Beneficio incremental (E6).** Lo que falta por ganar, contando con lo que ya enseña «Por revisar»:

| Población | Techo |
|---|---:|
| Pendientes totales | 1.414 |
| Con lectura numérica adicional admisible | 31 |
| De ellos, ya beneficiados por BL-INT7b-4 en la interfaz | 15 |
| Restantes con lectura adicional | 16 |

Una automatización podría beneficiar a los 31; solo 16 recibirían un número que la interfaz no enseña ya.

Por eso la aportación principal es el **diagnóstico** (§3.4): en qué se queda cada pendiente.

## 3. Contrato

### 3.1 Dónde vive

Se amplía `zascarr-interpretar`, que ya tiene la transacción `REPEATABLE READ, READ ONLY`, el `ROLLBACK` y los errores aislados. Sin herramienta nueva.

```text
zascarr-interpretar --registrados --sombra [--casos RUTA]
```

| Opción | Efecto |
|---|---|
| `--registrados` | La población son las filas de `files` que no están desaparecidas ni ignoradas, no una carpeta del disco |
| `--sombra` | En esta fase, calcula la forma A, su estabilidad y el diagnóstico, e imprime solo recuentos. Exige `--registrados` |
| `--casos RUTA` | Escribe un JSON con un caso por pendiente: id del archivo, causa, subcausa, estabilidad, si tiene lectura adicional y grupo de carpeta (un ordinal), **sin nombres ni rutas**. Exige `--sombra`. Fichero nuevo, creado con permisos `600`; si ya existe, se niega |

Las reglas son funciones puras en `core/identificacion_sombra.py`; las lecturas de la base, en `services/identificacion_sombra.py`. La decisión la sigue tomando `decidir_por_nombre`: no se escribe otro matcher.

### 3.2 Las tres formas que se comparan

| Forma | Qué hace |
|---|---|
| **A. Hoy** | `parsear_nombre` y `decidir_por_nombre`, como el importador |
| **B. Número** | Lo mismo, con el número `principal` del resolutor cuando lo hay |
| **C. Conjunta** | Prueba la lectura de hoy y cada lectura admisible contra el catálogo, y combina con §3.3 |

**Lecturas admisibles (E2).** La consulta respeta el motivo por el que 7b dejó cada lectura sin atribuir:

| Lectura de 7b | ¿Compite? | Condición |
|---|---|---|
| Número editorial | Sí | — |
| Número propio de un anual o un especial | Sí | Solo como anual o especial, con las guardas de hoy. **Nunca** contra la serie madre |
| Tomo («Tomo 3», «Tomo 3 de 5») | Sí | La publicación debe tener un formato recopilatorio (`trade_paperback`, `hardcover`, `omnibus`, `graphic_novel`, `album` o `manga_tankobon`) y ser la única que lo cumpla. **Nunca** una grapa |
| Candidata con duda de **forma** (`RS-S3`, `RS-N4`, `RS-T2`: sufijo, decimal o punto) | Con reserva | Se consulta, pero su destino es como mucho `destino_unico_por_disponibilidad` |
| Candidata con duda de **función** (`RS-F4`, `RS-ANIO-N`, `RS-F2e`, `RS-A1`, `RS-COL2`, `RS-SIN`) | **No** | Puede ser posición, año, parte u orden interno. Se cuenta por regla |
| Extremo de rango, volumen, año, parte, posición, edición original, numeración alternativa o cifra descartada | **No** | — |

- **La lectura de hoy pasa el mismo filtro.** Si 7b dice que es un extremo de rango o un año, no compite en C. Si A llegó a un destino con ella, C no lo
  corrige: se cuenta en `a_con_lectura_no_admisible`.
- Los valores repetidos se prueban una vez. **Máximo 4 lecturas por archivo**; con más, C se abstiene y se cuenta en `demasiadas`.
- B y C cambian solo el número. Título, año, volumen y formato declarado son los de hoy, y las guardas actuales valen para cada lectura. Ninguna forma prueba
  títulos alternativos; el diagnóstico cuenta cuántos podrían ayudar.

### 3.3 Cómo combina C

Un **destino** es una publicación que existe: serie y número del catálogo.

| Clase (E1) | Situación | Resultado de C |
|---|---|---|
| `destino_unanime` | **Todas** las lecturas admisibles llegan a la misma publicación | Ese destino |
| `destino_unico_por_disponibilidad` | Solo una llega a una publicación, o la que llega es con reserva | Ese destino, **como propuesta experimental** |
| `destinos_incompatibles` | Llegan a publicaciones distintas | Ninguno, aunque uno sea el de hoy |
| `sin_destino` | Ninguna llega | El de A |
| `error` | Alguna consulta falla por un error técnico | No se compara |

- **Existir en el catálogo no acredita la lectura.** Si el archivo admite el 3 y el 40 y solo está el 3, puede faltar justo el 40. Por eso las clases se miden
  por separado y la segunda tiene validación propia (§4).
- **`destino_unanime` se desglosa por número de lecturas.** Dos números distintos casi nunca llevan a la misma publicación, así que casi siempre será **una sola
  lectura**, y eso no es una confirmación independiente.
- **Sin puntos ni pesos**, como en BL-INT7b.

### 3.4 Qué se informa

**Comparación con A**, para B y para C, separando pendientes y vinculados:

| Clase | Significado |
|---|---|
| `igual` | Mismo resultado |
| `gana` | A no tenía destino y ahora lo hay |
| `pierde` | A tenía destino y ahora no |
| `otra_serie` / `otro_numero` | Los dos tienen destino y no coinciden |

**Diagnóstico de cada pendiente (E5).** Con la decisión de A. Cada archivo cae en una sola causa, la primera que se cumple en este orden:

| Orden | Causa | Cuándo |
|---:|---|---|
| — | `identificado` | A llega a un destino |
| 1 | `titulo_quiza_mal_leido` | Con el título de hoy no hay candidata, pero sí con el que lee 7a, el alternativo del parser o el de la carpeta. Es una **sospecha**: no prueba qué título es el bueno |
| 2 | `sin_serie_candidata` | Ningún título da candidata. Se separa `alguna_parecida` (por debajo del umbral) de `ninguna` |
| 3 | `varias_ediciones` | Varias series empatadas |
| 4 | `numeracion_incompatible` | Volumen contradictorio, un anual sin serie anual, un especial sin su número, o la lectura de hoy no es admisible |
| 5 | `formato_incompatible` | El número existe, pero su formato no cuadra o no permite elegir |
| 6 | `serie_sin_ese_numero` | Serie clara y número leído, pero no está en el catálogo |
| 7 | `informacion_insuficiente` | Lo demás: sin título, sin número, o el número ya tiene archivos con otro título |

- **«Sin serie candidata» no significa que la serie no exista:** el matcher no la encontró. El informe usa esas palabras.
- **Subcausas de `numeracion_incompatible` (E8)**, porque llevan a mejoras distintas:

| Subcausa | Cuándo |
|---|---|
| `acreditada` | El nombre lo dice con un marcador: otro volumen, un anual sin serie anual, un especial sin su número, o un número de hoy que es un año, un volumen, una parte, un extremo de rango o de la edición original |
| `ambigua` | 7b ve más de una función posible: número o posición, número o volumen, título o rango, número propio o de la serie, o un sistema de numeración desconocido |
| `sin_funcion` | Nada respalda ni contradice el número de hoy: 7b no sabe qué es |

- La causa sale de los motivos que ya da el matcher. Una nota desconocida va a `sin_clasificar`, que debe ser 0.
- En `sin_serie_candidata` se cuentan también los títulos leídos distintos y las carpetas con tres o más archivos del mismo título.
- `obra_entera_posible` es un recuento dentro de `informacion_insuficiente`: obra sin número cuya única serie candidata tiene una sola publicación sin
  número. No propone destino (D-4).

**Beneficio incremental (E6).** El informe da la tabla de §2 con los datos del momento y añade cuántos de los que tienen lectura adicional **tienen ya
una serie candidata**, y en cuántos grupos independientes. Ese es el máximo que podrían alcanzar B y C (§9). La lectura adicional se cuenta; **no se consulta** al catálogo con ella.

**Oportunidades de alta por carpeta (E7).** Con los pendientes en `sin_serie_candidata`. Cada carpeta cae en **una** clase:

| Clase | Cuándo |
|---|---|
| `homogenea` | Todos los pendientes de la carpeta tienen esa causa y el mismo título normalizado, sin señales contradictorias |
| `senales_contradictorias` | Mismo título, pero declaran volúmenes distintos, formatos distintos, o mezclan anuales o especiales con números normales |
| `mezclada` | Más de un título, o pendientes con otra causa |

- **Tramos que no se solapan:** 1–2, 3–4, 5–9 y 10 o más archivos, con sus carpetas y archivos. Los acumulados (≥ 3, ≥ 5, ≥ 10) se dan aparte y rotulados
  como «acumulado»: no se suman entre sí.
- **Títulos normalizados distintos:** cuántas decisiones serían. Un mismo título en dos carpetas cuenta una vez.
- **Numeración** de las homogéneas de 3 o más: `correlativa` (todos con número entero y ningún hueco), `irregular` (huecos, o archivos sin número entero) o
  `sin_numeros`. Las copias del mismo número no rompen la correlación.
- En las carpetas mezcladas se cuentan los grupos de 3 o más archivos con el mismo título: una decisión con excepciones.
- **Es una estimación:** el mismo título no prueba la misma serie, y la persona tendría que confirmarla.

**Estabilidad (E4).** El matcher corta en cinco series parecidas sin desempate (`ORDER BY score DESC LIMIT 5`, hallazgo H1 de BL-INT4). Antes de comparar:

1. A se ejecuta **dos veces sobre la misma instantánea**; la segunda, en orden inverso de archivos y con los índices desactivados solo en esa transacción
   (`SET LOCAL`). Repetir la misma consulta con el mismo plan podría esconder el problema.
2. Se cuentan los títulos en que la quinta y la sexta serie empatan (`corte_empatado`), con una consulta propia de solo lectura.
3. Los archivos cuya decisión cambia (estado, serie, número o candidatas) van a `inestables` y **quedan fuera** de la comparación entre A, B y C.

Dentro de una pasada, la misma consulta no se repite para cada archivo: en una instantánea fija da lo mismo. **Entre las dos pasadas no se comparte nada**,
porque eso anularía la comprobación.

El matcher no se toca. Si hay inestables, el informe lo dice en la cabecera, y corregir H1 pasa a ser otra historia.

**Cada cifra lleva sus archivos y sus carpetas.** Los archivos de una carpeta no son observaciones independientes.

**Contraste con los vínculos**, separando los puestos a mano del resto. Es concordancia, no acierto: parte del catálogo se creó con esos mismos archivos y hay
vínculos erróneos conocidos (BL-VINC1).

**Cabecera obligatoria:** huella de los identificadores, huella de los módulos que deciden y tamaño del catálogo. Sin ella no hay informe (S-11 de BL-INT7b).

### 3.5 Qué no hace

- No escribe en la base de datos, no abre archivos y no consulta fuentes externas.
- No se ejecuta en el importador ni en la app, y no enseña nada al coleccionista.
- No cambia el matcher, el importador, «Por revisar» ni E4.
- No lee ComicInfo: los archivos identificados así se miden por el nombre, y el informe lo dice.
- No da de alta series ni propone altas.
- No agrupa carpetas para decidir ni usa los vínculos de los hermanos.

## 4. Cómo se sabrá si mejora

1. **Ejecución** en la Pi, solo lectura, con autorización expresa para esa tanda.
2. **Hoja ciega** con todos los casos en que C gana, pierde o cambia de destino. No dice qué forma propone cada respuesta. Es privada y no entra en el repositorio.
3. **Validación especial** de `destino_unico_por_disponibilidad`: van **todos** los casos y se resuelven con el tebeo abierto o un catálogo externo. El
   nombre y la carpeta no bastan. Uno sin esa evidencia no cuenta como acierto.
4. **Adjudicación** humana. Si es técnica o simulada, se dice y no se cuenta como humana.

**Definiciones (E3)**, solo sobre pendientes estables:

- **Ganancia neta** = los que pasan de no tener destino a tenerlo **menos** los que lo pierden. Cambiar de destino no suma ni resta.
- **Carpeta independiente beneficiada:** con ganancia neta positiva. Las que ganan archivos de la misma serie cuentan como una.
- **Precisión observada:** aciertos entre las propuestas nuevas de C adjudicadas. Se da el total y por clase de E1.

| Id | Criterio para proponer la conexión | Tipo |
|---|---|---|
| G-1 | Ninguna escritura: los recuentos de `series`, `issues` y `files` no cambian | duro |
| G-2 | La forma A coincide con lo que decide el importador por el nombre | duro |
| G-3 | Destinos correctos de A sustituidos por otro incorrecto en C: **0** | duro (PO) |
| G-4a | Ganancia neta de pendientes identificados **≥ 30** | duro (PO) |
| G-4b | Carpetas independientes beneficiadas **≥ 10** | duro (PO) |
| G-4c | Precisión observada **≥ 95 %**, en el total y en `destino_unico_por_disponibilidad` | duro (PO) |
| G-5 | La biblioteca entera se mide en menos de 3 minutos en la Pi | propuesta; el embudo tardó 22 s |

**El 95 % es lo observado, no una garantía.** Con 30 aciertos de 30, el intervalo de confianza al 95 % baja hasta el 88 %; con 29 de 30, hasta el 83 %. Y es
optimista, porque los archivos de una carpeta se parecen. El informe da siempre el intervalo.

**Si no se cumplen G-4a, G-4b y G-4c, no se conecta** y el siguiente trabajo sale del diagnóstico. Si se cumplen, conectar es **otra especificación**.

## 5. Privacidad y seguridad

- La consola da solo recuentos. Los errores registran el tipo, nunca el mensaje.
- `--casos` guarda identificadores internos. Los nombres se cruzan después en local, con la captura privada.
- Ejecutarlo en la Pi exige que la versión desplegada lo incluya; desplegar es una decisión aparte.

## 6. Pruebas (SDD + TDD)

**En esta fase:** P1–P9, P26–P33 y P34–P42. Las demás quedan para cuando se autoricen B y C.

| Id | Prueba | Cubre |
|---|---|---|
| P1 | `test_a_es_la_decision_del_importador` | §3.2 A, G-2; con Postgres |
| P2 | `test_a_repetida_coincide_con_otro_orden_y_otro_plan` | E4 |
| P3 | `test_un_archivo_inestable_sale_de_la_comparacion` | E4 |
| P4 | `test_corte_empatado_se_cuenta` | E4: seis series con el mismo parecido |
| P5 | `test_causas_del_diagnostico` | E5: un caso por causa |
| P6 | `test_causas_excluyentes_y_suman_el_total` | E5 |
| P7 | `test_titulo_quiza_mal_leido_no_afirma_el_titulo` | E5 |
| P8 | `test_toda_nota_del_matcher_tiene_causa` | E5: `sin_clasificar` es 0 |
| P9 | `test_obra_entera_posible_no_propone_destino` | D-4 |
| P34 | `test_beneficio_incremental_separa_lo_que_ya_da_la_interfaz` | E6 |
| P35 | `test_maximo_alcanzable_exige_serie_candidata` | E6: grupos independientes |
| P36 | `test_tramos_de_carpetas_no_se_solapan` | E7 |
| P37 | `test_carpetas_con_senales_contradictorias_van_aparte` | E7 |
| P38 | `test_numeracion_correlativa_e_irregular` | E7 |
| P39 | `test_un_titulo_en_dos_carpetas_es_una_decision` | E7 |
| P40 | `test_subcausas_de_numeracion_incompatible` | E8 |
| P41 | `test_cada_pasada_repite_sus_consultas_sin_repetirlas_por_archivo` | E4: la segunda pasada no reutiliza la primera |
| P42 | `test_un_error_sql_no_invalida_los_demas` | §3.1: errores aislados |
| P10 | `test_b_solo_cambia_el_numero` | §3.2 B |
| P11 | `test_unanime_exige_todas_las_lecturas` | E1; con el desglose por número de lecturas |
| P12 | `test_unico_por_disponibilidad_se_mide_aparte` | E1: admite 3 y 40, y solo existe el 3 |
| P13 | `test_destinos_incompatibles_no_elige` | E1, también si uno es el de hoy |
| P14 | `test_sin_destino_devuelve_lo_de_hoy` | E1 |
| P15 | `test_un_error_no_se_compara` | E1 |
| P16 | `test_anual_y_especial_nunca_van_a_la_serie_madre` | E2 |
| P17 | `test_tomo_exige_formato_recopilatorio` | E2: nunca una grapa |
| P18 | `test_duda_de_funcion_no_compite` | E2: un caso por regla |
| P19 | `test_duda_de_forma_nunca_es_unanime` | E2 |
| P20 | `test_extremo_de_rango_no_compite_ni_como_lectura_de_hoy` | E2 |
| P21 | `test_mas_de_cuatro_lecturas_se_abstiene` | §3.2 |
| P22 | `test_las_guardas_actuales_valen_para_cada_lectura` | Volumen, ediciones y colecciones |
| P23 | `test_ganancia_neta_descuenta_las_perdidas` | E3 |
| P24 | `test_carpetas_de_la_misma_serie_cuentan_una_vez` | E3 |
| P25 | `test_precision_con_intervalo_y_por_clase` | E3 |
| P26 | `test_cada_recuento_lleva_archivos_y_carpetas` | §3.4 |
| P27 | `test_sin_huellas_no_hay_informe` | §3.4 |
| P28 | `test_no_escribe_nada_y_termina_en_rollback` | §3.5, G-1 |
| P29 | `test_la_salida_no_lleva_nombres_rutas_ni_titulos` | §5 |
| P30 | `test_casos_se_crea_con_0600_y_no_pisa_un_fichero` | D-5 |
| P31 | `test_poblacion_sin_desaparecidos_ni_ignorados` | §3.1 |
| P32 | `test_importador_y_app_no_importan_la_sombra` | §3.5 |
| P33 | `test_las_opciones_actuales_no_cambian_su_salida` | `--carpeta`, `--banco`, `--contrastar` |

## 7. Ejemplos sintéticos

Catálogo: `Zorvak` (2001), con los números 1 a 6, y `Zorvak Vol. 2` (2015), con los números 1 a 20.

| Nombre | A. Hoy | C. Conjunta |
|---|---|---|
| `Zorvak Vol. 2 #12.cbr` | `Zorvak Vol. 2`, 12 | igual |
| Admite el 3 y el 40, y solo existe el 3 | sin destino | 3, `destino_unico_por_disponibilidad`; exige validación especial |
| Admite el 3 y el 5, y existen los dos | sin destino | `destinos_incompatibles` |
| `Zorvak Tomo 3.cbr`, y el 3 es una grapa | sin destino | sin destino; `formato_incompatible` |
| `05 - Zorvak.cbr`: ¿número o posición? | lo que decida el matcher | el 5 no compite; se cuenta por regla |
| `Quendel 4.cbr`, sin esa serie en el catálogo | sin serie | igual; `sin_serie_candidata` |

## 8. Riesgos

- **Acertar por casualidad.** Los números bajos existen en casi cualquier serie, así que una lectura mala puede encontrar destino. Por eso `destino_unico_por_disponibilidad`
  tiene validación especial.
- **Optimismo con los vinculados.** Un archivo vinculado encuentra su propia publicación. A, B y C comparten ese sesgo; la mejora se juzga con los pendientes.
- **Muestra pequeña.** El techo son 31 pendientes en 11 carpetas; las conclusiones por familia serán débiles.

## 9. Decisiones del PO

| Id | Decisión | Resolución |
|---|---|---|
| D-1 | Usar el identificador BL-INT8; la copia traducida que hereda la decisión del original (M9) queda para otra historia | Aprobada |
| D-2 | Comparar A, B y C | Aprobada |
| D-3 | 30 pendientes, 10 carpetas y 95 % | Aprobada con las precisiones de E3 (§4) |
| D-4 | Contar las obras enteras aparte | Aprobada |
| D-5 | `--casos`, privado | Aprobada |
| D-6 | ¿Programar todo a la vez o empezar por el diagnóstico? | **Opción a**: solo el diagnóstico |

**Cuándo retomar B y C (PO, 2026-12-24).** Los umbrales de §4 no se rebajan. Si el diagnóstico muestra que el máximo alcanzable queda por debajo de 30
pendientes o de 10 grupos independientes, **se aparcan**. La precisión que cuenta es la humana.

## 10. Lo que viene después

Orientación del PO (2026-12-24): el siguiente salto puede ser ayudar al coleccionista a construir el catálogo que necesita. Una carpeta de 40 archivos debería
pedir confirmar una serie y revisar sus excepciones, no 40 decisiones.

| Iniciativa | Función |
|---|---|
| BL-INT8 | Diagnosticar por qué no se identifican |
| BL-INT9 | Compatibilidad bibliográfica y catálogo incompleto |
| **BL-INT12** (primer número libre) | Identificación y propuesta de altas por carpeta. Exige antes su propio benchmark de descubrimiento y alta de series |
| BL-IA posterior | Investigar las ediciones que el motor determinista no distingue |

BL-INT10 y BL-INT11 **no están libres**: `especificacion-corpus-regresion-parser.md` §6 los reserva para la gramática de carpetas y complementarios, y para la
identificación parcial y agrupación de decisiones. BL-INT11 roza las altas por carpeta: al abrir la historia, el PO decide si se unen. Para no empezar de cero ya
existe `scripts/medicion/proponer_series_ausentes.py`, y Kapowarr agrupa archivos antes de buscar su volumen.

## 11. Estado de la fase de diagnóstico

**Ensayo local** (2026-12-24) con los 6.182 nombres de la captura del 2026-12-21:

| Comprobación | Resultado |
|---|---|
| Lecturas adicionales, ya en la interfaz y restantes (E6) | 31, 15 y 16: las del contrato, también con el resolutor aplicado nombre a nombre |
| Techo de altas por carpeta (E7), como si no hubiera ninguna serie | 542 archivos en 94 carpetas de un solo título con 3 o más archivos, 85 títulos; en las mezcladas, 397 archivos más en 50 grupos |
| Dos pasadas con otro orden y otro plan | Sin cambios |
| `sin_clasificar` | 0 |
| Duración en un portátil | 52 s con 329 series |

- **El catálogo del ensayo no es el real:** uno estaba vacío y el otro se derivó de los archivos ya asignados. Las causas y el máximo alcanzable **no se
  conocen** hasta medir contra el catálogo de verdad. El segundo ensayo solo sirvió para recorrer todas las causas y medir el tiempo.
- **G-5 no está comprobado.** Con 52 s en un portátil, los 3 minutos en la Pi no se pueden dar por hechos.
- **Resuelto después:** la medición en la Pi (2026-12-24) dio las causas reales y 51 s, así que G-5 se cumple.
