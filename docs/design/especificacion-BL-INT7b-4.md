# Especificación BL-INT7b-4 — Conectar la lectura del número a «Por revisar»

> **Estado: APROBADA por el PO (2026-12-24), sobre `db00c605`**, con las enmiendas E1–E4, la decisión D-5 y dos precisiones (`num` en N1b y el
> contenido de la caché). Implementada, medida (§10) y **fusionada** el 2026-12-24 (PR 1596, `79a19033`), con la validación
> humana de los 15 pendientes aplazada como excepción expresa del PO; **hecha el 2026-12-25** (final de §10). No autoriza ninguna integración automática.
> **Depende de** BL-INT7b-1…3, fusionadas. Validación humana de 38 archivos: `especificacion-BL-INT7b-3.md` §11 (PR 1595).
> **Medido** en local sobre los 6.182 nombres guardados el 2026-12-21, con el código de `54effaea`. Sin tocar la Pi.
> **Datos:** nombres sintéticos (`Zorvak`, `Quendel`); de la biblioteca, solo recuentos.

## 1. Problema

En «Por revisar», algunos nombres llevan un número claro que ZascArr no lee, o lee mal:

| Nombre | Hoy | Debería |
|---|---|---|
| `Zorvak #04 de 6.cbr` | sin número | 4 |
| `Zorvak - Integral 1 de 2.cbr` | sin número | 1 |
| `Autor - Zorvak - 03 - Quendel - 2021.cbr` | 2021 | 3 |

El tercer caso es el más dañino: el asistente propone vincular varios archivos distintos al «número 2021».

## 2. Qué cambia al conectar, medido

| Lectura del módulo frente a la actual | Archivos | Pendientes |
|---|---:|---:|
| `unica`, distinta o donde hoy no hay número | 16 | **15**, en 4 carpetas |
| `preferida`, distinta (solo `RS-COL1`) | 3 | 0 |
| Igual que hoy | 5.276 | 943 |
| `indeterminada` | 887 | 456 |

- **Las reglas de carpeta `RS-D1`…`RS-D7` no cambian ningún número**: coinciden siempre con la lectura actual. Conectarlas hoy solo añadiría riesgo y coste.
- **La lectura por el nombre basta:** da los mismos 16 cambios que con la carpeta delante.
- **`indeterminada` no puede borrar el número actual:** en la muestra adjudicada, la lectura actual acierta en 13 de esos 17 casos con dictamen.
- **Evidencia de los 16:** 7 están en la muestra adjudicada, y ahí el módulo acierta 7 y la lectura actual, ninguno. Es una adjudicación técnica sobre
  la muestra de desarrollo. **Los otros 9 no tienen dictamen.** Los 38 archivos de la validación humana no incluyen ninguno de los 16.
- **Coste:** unos 590 µs por nombre en el equipo de desarrollo, por encima del presupuesto provisional S-9 (400 µs). En la Pi no está medido.

## 3. Contrato

Una función pura, `numero_para_revisar(nombre, parsed)`, en `core/numero_para_revisar.py`. Devuelve el número que se enseña y su **procedencia**:
`nombre` (la lectura actual), `recuperado` (la del módulo) o `ninguno`.

| Regla | Condición | Resultado |
|---|---|---|
| **N1** | La lectura actual da un número sin forma de año (19xx o 20xx) | el actual; **no se llama al módulo** |
| **N1b** (E3) | Tiene forma de año, pero lleva delante un marcador editorial: `#`, `nº`, `n.`, `no.`, `num` (con o sin tilde y punto), `número`, `issue`, `tomo` o `T` | el actual; no se llama al módulo |
| **N2** | No hay número, o tiene forma de año sin marcador, y el módulo da `unica` | el del módulo, sin ceros a la izquierda (`04` → `4`), como la lectura actual; `recuperado` |
| **N3** | Lo mismo, pero el módulo da `preferida` o `indeterminada` | el actual, o ninguno si no lo había |
| **N4** | Anual, especial o pack | el actual; no se llama al módulo |
| **N5** | El módulo falla | el actual; se registra solo el tipo de error, sin el nombre |

N1 y N1b limitan las llamadas a 550 de 6.182 archivos (370 pendientes) sin perder ninguno de los 16 cambios. De esos 550, 27 tienen forma de año y
ninguno lleva marcador: N1b no cambia nada en esta biblioteca, protege otras.

> **Cambio al implementar (2026-12-24, a revisar por el PO):** el contrato aprobado decía «con su literal (`04`, no `4`)». Era un error: la lectura actual
> quita los ceros, y un `04` no encontraría el número `4` ya existente y propondría crearlo otra vez.

El **formato** (recopilatorio, tomo, grapa) sigue saliendo de la lectura actual. Un integral con número recuperado conserva su formato y nunca puede
vincularse a una grapa con el mismo número.

**Dónde se usa:** la tarjeta y la lista de sueltos (`web/pendientes.py`; la de ignorados no enseña número), la sugerencia por carpeta (`services/sugerencia_carpeta.py`) y el
asistente (`services/vinculacion_previa.py`).

### 3.1 Un número recuperado no decide nada (E1)

`numero_origen` gana el valor `recuperado`. Hoy `propuesta_inicial()` marca sola los archivos cuyo origen es `nombre`; con el valor nuevo quedan fuera.

| Comportamiento | Cómo |
|---|---|
| Se muestra y se puede corregir | En la tarjeta y en el asistente, con el texto «Leído del nombre: compruébalo» |
| No se preselecciona | Ni en `propuesta_inicial()` ni al firmar la propuesta automática |
| No abre «crear y vincular» | Ver §3.1 bis (E5) |
| La corrección manual prevalece | Lo que escribe la persona pasa a `persona`, también si deja el campo vacío |

«Marcar todos» sí los incluye, porque es una acción expresa de la persona (D-5), y respeta los conflictos y duplicados de siempre. El aviso sigue visible,
también en el resumen, hasta que la persona cambia el número. Volver del resumen conserva la procedencia.

### 3.1 bis Los atajos del alta (E5, PO, 2026-12-24)

**Defecto encontrado en la revisión del PO:** `numero_acreditado_de_un_archivo` miraba solo la lectura actual. Con un año como número, la daba por buena y
«Crear y vincular» ofrecía el 2021, mientras el asistente enseñaba el 3. Y sin número en la lectura actual, el alta ofrecía vincularlo como tomo sin número.

| Regla | Contrato |
|---|---|
| **E5-1** | Un archivo con número recuperado no está acreditado, tampoco si sustituye a un año: la vista previa del alta no ofrece «Crear la serie y vincular el archivo» |
| **E5-2** | Tampoco se ofrece como obra entera ni como tomo suelto sin número, ni en la vista previa, ni tras crear la serie, ni al volver a ella |
| **E5-3** | Tras crear o elegir la serie, se ofrece «Revisar el vínculo de este archivo», que abre el asistente con el número recuperado, su aviso y **sin marcar** |
| **E5-4** | El servidor lo comprueba también: una página abierta antes o una petición directa a «crear y vincular» o a «sin número» se rechaza **sin crear ni vincular nada** |

Mensaje de E5-4 en «crear y vincular»: «Hay que comprobar el número de este archivo: repite la vista previa, crea la serie y revisa después el vínculo. No se ha
creado ni vinculado nada.»

### 3.2 La serie sugerida no cambia (E2)

Hoy la sugerencia por carpeta manda sobre la guardada por el matcher. **Solo para números recuperados** se invierte:

| Sugerencia guardada | Sugerencia por carpeta | Se enseña |
|---|---|---|
| Serie A | Serie B | **Serie A** |
| Serie A | Serie A | Serie A, con el motivo «Por la carpeta» |
| Ninguna | Serie B | Serie B, como sugerencia que hay que confirmar |

**Medido sobre los 15 pendientes:**

| Efecto | Archivos |
|---|---:|
| Reciben solo un número nuevo | **15** |
| Reciben una sugerencia de serie nueva | **0** |
| Cambian de serie sugerida | **0** |

La sugerencia por carpeta exige 3 hermanos vinculados, y en sus 4 carpetas no hay ninguno. La foto es del 2026-12-21: si después se vinculan hermanos,
pueden aparecer sugerencias, y entonces rige la tabla de arriba.

### 3.3 Rendimiento (E4)

Medido en el equipo de desarrollo; solo el cálculo, sin base de datos ni HTML:

| Caso | Archivos | Llamadas al módulo | Lectura actual, una pasada | Módulo |
|---|---:|---:|---:|---:|
| Página de 50, peor caso | 50 | 50 | 6,8 ms | 27,3 ms |
| Página de 50, orden de los datos guardados | 50 | mediana 11, máximo 31 | — | — |
| Carpeta con más pendientes | 61 | 6 | 4,9 ms | 3,1 ms |
| Carpeta con más llamadas | 53 | 37 | 4,7 ms | 14,6 ms |

**Cálculos repetidos detectados:** en una tarjeta, el número se usaría en tres sitios (detectado, campo y sugerencia por carpeta). El asistente evalúa la
carpeta dos veces cuando propone archivos o se pulsa «Marcar todos». Sin cuidado serían hasta 3 llamadas por archivo.

**Contrato:** como mucho **una llamada por nombre**, con una caché en memoria acotada (`lru_cache`, 512 nombres), compartida por la tarjeta, la sugerencia y
el asistente. **La caché guarda solo el resultado puro del resolutor para un nombre**; nunca lo que escribe la persona ni nada del catálogo. Al implementar se mide, antes y después y con Postgres de pruebas, la preparación completa de una página de 50 y de una carpeta de 61.
**Límite propuesto: 50 ms adicionales** en el equipo de desarrollo, en el peor caso. La Pi solo se mide con autorización expresa.

## 4. Qué no cambia

- **Nada se vincula, se crea, se mueve ni se renombra solo.** La persona sigue confirmando y puede corregir el número.
- **El matcher y el importador siguen con la lectura actual**, igual que el rescan y los vínculos dudosos. Los 4 archivos ya vinculados no se tocan.
- `parse_comic_filename` no se modifica. E4 sigue sin conectar. Sin migración, sin escrituras nuevas, sin red y sin dependencias.
- Un solo texto nuevo: «Leído del nombre: compruébalo».

## 5. Benchmark

Se aplica lo ya leído en `especificacion-BL-INT7b.md` §1 y `especificacion-BL-INT7b-3.md` §3.4:

| Idea | Decisión |
|---|---|
| Probar otra lectura solo si la primera no da número (comicfn2dict, la cifra inicial en último lugar) | **Adaptar** en N1 y N2 |
| No decidir si el patrón no es claro (beets) | **Adaptar** en N3 |
| Elegir siempre un número (Kapowarr) | **Descartar** |
| Confirmación de la persona antes de vincular (B12 y BL-PARSE3) | **Construir sobre lo propio** |

## 6. Decisiones del PO

| | Decisión | Estado |
|---|---|---|
| **D-1** | Conectar solo en «Por revisar» | aprobada (2026-12-24) |
| **D-2** | Solo lecturas `unica`, sin reglas de carpeta | aprobada (2026-12-24) |
| **D-3** | Revisar los 15 pendientes antes de fusionar el código | aprobada (2026-12-24); aplazada para fusionar y **hecha el 2026-12-25** |
| **D-4** | Aplazar los umbrales de precisión S-7 y S-8 | aprobada **en parte**: el rendimiento (S-9) se sustituye por el control de §3.3 |
| **D-5** | «Marcar todos» incluye los números recuperados | aprobada (2026-12-24) |

## 7. Pruebas (una por criterio)

| | Prueba | Criterio |
|---|---|---|
| P1 | `test_numero_actual_no_llama_al_modulo` | N1 |
| P2 | `test_sin_numero_usa_la_lectura_unica` | N2 (`Zorvak #04 de 6`) |
| P3 | `test_anio_como_numero_se_corrige_con_lectura_unica` | N2 (el 2021 pasa a 3) |
| P4 | `test_indeterminada_o_preferida_conserva_lo_actual` | N3 |
| P5 | `test_anual_especial_y_pack_no_cambian` | N4 |
| P6 | `test_fallo_del_modulo_conserva_lo_actual_y_no_registra_el_nombre` | N5 |
| P7 | `test_marcador_editorial_protege_un_numero_con_forma_de_anio` | N1b: `#1999`, `#2000`, `#2021`, `nº 2000`, `num 2000 - 02 de 04` |
| P8 | `test_recopilatorio_recuperado_conserva_su_formato` | §3 |
| P9 | `test_numero_recuperado_se_muestra_y_se_puede_corregir` | E1 |
| P10 | `test_numero_recuperado_no_se_preselecciona` | E1 |
| P11 | `test_numero_recuperado_no_abre_crear_y_vincular` | E1 |
| P12 | `test_correccion_manual_prevalece_sobre_el_recuperado` | E1, también con el campo vacío |
| P13 | `test_marcar_todos_incluye_recuperados_y_respeta_conflictos_y_duplicados` | D-5 |
| P14 | `test_serie_guardada_prevalece_si_la_carpeta_discrepa` | E2 |
| P15 | `test_sin_serie_guardada_la_carpeta_sugiere` | E2 |
| P16 | `test_numero_no_recuperado_conserva_la_prioridad_de_la_carpeta` | E2: sin cambios para el resto |
| P17 | `test_tarjeta_y_asistente_proponen_el_mismo_numero` | §3 |
| P18 | `test_una_sola_llamada_por_nombre` | E4 |
| P19 | `test_matcher_e_importador_no_importan_la_lectura_nueva` | §4 |
| P20 | `test_volver_del_resumen_conserva_la_procedencia` | D-5 |
| P21 | `test_la_cache_solo_guarda_el_resultado_del_resolutor` | E4 |
| P22 | `test_vista_previa_no_ofrece_ningun_atajo` | E5-1 y E5-2; con año y sin número |
| P23 | `test_tras_crear_la_serie_se_pasa_por_la_revision` | E5-2 y E5-3; recorrido entero, también al volver al resultado |
| P24 | `test_crear_y_vincular_directo_se_rechaza_sin_crear_nada` | E5-4, con y sin `que` |
| P25 | `test_sin_numero_directo_se_rechaza` | E5-4 |

Antes de fusionar se repite la medición: deben cambiar exactamente los 16 archivos de §2 y ninguno más.

## 8. Riesgos y límites

- **El beneficio es pequeño:** 15 de 1.414 pendientes. El valor está en no proponer un año como número.
- **Una serie mal leída sigue mal leída:** en el tercer ejemplo de §1 mejora el número, pero el título detectado sigue siendo el del autor.
- **Un número que de verdad es un año, sin marcador** (`Zorvak 2021 - 02 de 04`), sí puede cambiar. Se ve en pantalla con su aviso y se puede corregir.
- **La hoja de 15 no es una muestra independiente:** son los propios archivos que cambian. Sirve para comprobarlos, no para estimar el acierto general.
- **Volver atrás** es retirar las llamadas a una función: no se guarda nada.

## 9. Después de esta historia

Orientación del PO (2026-12-24): **no dedicar más historias a pequeñas mejoras con expresiones regulares**. Lo siguiente a priorizar es conectar el resolutor
con el catálogo en modo sombra y medir cuánto mejora la identificación conjunta de serie, edición y número. Requiere su propia especificación.

## 10. Resultados (2026-12-24)

**Rojo:** faltaba el módulo y fallaban 6 de las 10 pruebas del recorrido; las otras 4 eran salvaguardas que ya se cumplían. **Verde:** 40 pruebas nuevas.

**Los 6.182 nombres:** cambian exactamente los **16** previstos (15 pendientes) y ninguno más. Hay 516 llamadas al resolutor en total.

**Pantallas completas**, con Postgres de pruebas, en el equipo de desarrollo. Mediana de 9 repeticiones; «en frío» vacía la caché antes de cada petición:

| Pantalla | Archivos | Antes | En frío | En caliente | Añadido en frío | Llamadas |
|---|---:|---:|---:|---:|---:|---:|
| «Por revisar», peor página | 50 | 75–81 ms | 102–111 ms | 76–81 ms | **27–32 ms** | 44 |
| «Por revisar», carpeta mayor | 61 | 118 ms | 126 ms | 109 ms | 9 ms | 4 |
| «Por revisar», más llamadas | 53 | 89 ms | 111 ms | 90 ms | 21 ms | 32 |
| Asistente, carpeta mayor | 61 | 69 ms | 62 ms | 76 ms | 6 ms | 6 |
| Asistente, más llamadas | 53 | 50 ms | 67 ms | 55 ms | 16 ms | 34 |

- **Dentro del límite de 50 ms**, con ninguna llamada repetida por archivo. La página tiene como máximo 50 tarjetas, así que las dos carpetas grandes no
  caben enteras.
- La primera medida de la peor página dio 54 ms, con otro proceso ocupando el equipo. Las 27–32 ms son tres repeticiones a solas; las otras cuatro filas
  proceden de aquella primera pasada, así que son cotas pesimistas.
- **La Pi no se ha medido.** Será más lenta.

**En el navegador**, con archivos sintéticos: solo se prepara el archivo de lectura normal; «Marcar todos» añade los recuperados y deja fuera el que tiene un
conflicto; la corrección manual pasa a «Escrito por ti» y se conserva al ir y volver del resumen.

**Corregido durante la comprobación:** en el resumen, el aviso quedaba dentro de una lista plegada. Ahora la lista sale abierta si hay algún número recuperado.

**Enmienda E5.** Rojo: 12 fallos (atajos ofrecidos y peticiones directas aceptadas). Verde: 12 pruebas de recorrido nuevas y las 40 anteriores. Los 6.182
nombres dan el mismo resultado: 16 cambios, 15 pendientes. Los tiempos de pantalla no se han vuelto a medir: E5 no toca «Por revisar» ni el asistente de vinculación.

**Cruce técnico de los 15 pendientes:** 15 de 15 números coinciden (7 números y 8 tomos). Es una adjudicación **técnica**, hecha con los nombres y las carpetas
y conociendo los ejemplos de la PR; **no es validación humana**. Cuatro son provisionales, por si el impreso distingue número y parte.

**Validación humana de los 15 pendientes** (2026-12-25). El PO rellenó la hoja sin ver la clave. Se compara el valor, sin ceros a la izquierda.

- **A ciegas coinciden 14 de 15.** En el otro, el PO escribió un número distinto del que lleva el nombre. Al preguntarle confirmó el que propone ZascArr:
  es una segunda mirada, no ciega, y se cuenta aparte.
- El PO reconoce 7 números y 8 tomos, el mismo reparto que el cruce técnico. En los cuatro que este dejó provisionales, eligió número.
- **Límite:** en los 15 se basó en el nombre del archivo, no en un catálogo ni en el tebeo abierto. Confirma que ZascArr lee el nombre como una persona, no que
  el nombre sea correcto.
- Salda la deuda de D-3. **No autoriza** conectar el matcher ni el importador: eso pide su propia especificación y decisión del PO.
