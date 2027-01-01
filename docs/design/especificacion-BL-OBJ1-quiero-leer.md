# Especificación BL-OBJ1: «Quiero leer», objetivos de lectura

> **Estado: APROBADA por el PO el 2026-12-24** (D-1 a D-6, con la recomendación).
> **Referencia:** `main` en `0552d4b5`; datos de la Pi del 2026-12-24, en solo lectura.
> Sin IA y sin acciones automáticas. El ADR 0031 deja fuera los «objetivos persistentes» de un sistema de agentes; esto es una lista que la persona
> escribe y ZascArr solo muestra. Que ZascArr actúe por un objetivo exigiría otra decisión.

## 1. Historia

Como coleccionista, quiero apuntar las pocas series y sagas que me propongo leer y ver por dónde voy, para no perderlas entre las demás.

## 2. Qué se ha medido

La idea de partida eran objetivos «de colección»: completar o leer algo. Los datos separan las dos mitades.

**Completar: hoy no se puede medir bien.**

| Hecho | Dato |
|---|---|
| Series con los números que faltan calculables | 58 de 290 (22 son anuales) |
| Colecciones | 27; en «Batman y Gotham» se puede calcular en 7 de 30 series |
| Lo que ya existe | «Te faltan N» en la ficha, el filtro «Te faltan números» y «Buscar faltantes» por serie o por colección |

Un «64 % de Batman» se apoyaría en la cuarta parte de sus series. No aporta nada sobre lo que hay y engañaría.

**Leer: sí, y falta un sitio.**

| Hecho | Dato |
|---|---|
| Series empezadas / visibles en «Continuar leyendo» | 37 / 6, siempre las últimas leídas |
| Series sin empezar | 246: no hay forma de apuntar «esta quiero leerla» |
| Listas de lectura | 0: exigen elegir número a número |
| Números «Leyendo» que ya están en su última página | 58 de 114. Solo 16 constan como «Leído» |

**Consecuencia del último dato:** contar solo «Leído» daría 1 de 7 en *Forever Evil*, que está terminada entera, y 1 de 35 en *AIDP*, que lleva 18.

## 3. Referencias (§13)

| Referencia | Qué hace | Decisión |
|---|---|---|
| Kavita (GPL-3.0), `40032ff0`, `WantToReadController.cs` | «Want To Read»: lista de series que se añaden y quitan a mano, y filtro | **Adaptar**: mismo gesto, con progreso, sagas y pocas a la vez |
| Komga (MIT), `83356fe9`, `ReadList.kt` | Listas de lectura de números | **Descartar**: ya tenemos listas |
| ZascArr | `elegir_destino_de_serie`, `terminado_para_seguir` y `arcos._destino` ya saben qué toca leer | **Construir sobre lo propio** |

Solo se han leído esos ficheros. No se copia código.

## 4. Contrato

### R1. Apuntar y quitar
- En la ficha de una **serie** y de una **saga** con algo legible: botón neutro «Quiero leerla», que pasa a «Ya no quiero leerla». Funciona sin JavaScript.
- **Cinco a la vez** como mucho. Con cinco, el botón no guarda y dice: «Ya tienes cinco. Quita una de «Quiero leer» en el Inicio para añadir esta.»
- Repetir la acción no duplica ni da error. No pide el aviso legal: no busca ni descarga nada.

### R2. En el Inicio
Bloque «Quiero leer», justo detrás de los pasos y antes de «Tu tebeoteca ahora» (cambio del PO del 2026-12-25: detrás de «Continuar leyendo» había que bajar más de dos pantallas en el móvil), y solo si hay algo apuntado. De la más antigua a la más reciente, cada tarjeta lleva:
- portada y título;
- barra y texto «18 de 35 terminados»;
- «Empezar» o «Continuar», con lo que toca: «Continuar · #19». En una saga, nombra la serie y abre el lector dentro de la saga;
- «Quitar».

Los botones son neutros: el principal de la pantalla sigue siendo el de los pasos.

### R3. Qué cuenta
- El **total** son los números que puedes leer hoy, no los que publicó la editorial. En una saga, si faltan números: «y 5 que no tienes».
- **Terminado** es la regla de «Continuar leyendo» (`terminado_para_seguir`): «Leído», o en la última página de un total contado por el lector. No marca nada.
- Por eso el texto dice «terminados» y no «leídos»: la ficha de la saga cuenta solo los marcados y puede dar una cifra menor.
- Con todo terminado: «Terminada» y «Quitar». No se quita sola. Si llega un número nuevo, vuelve a tener algo por leer.
- Si no queda nada legible, la tarjeta sigue y dice «Ahora mismo no hay nada que leer».

### R4. Datos
Tabla nueva `reading_goals`: `id`, `series_id` o `story_arc_id` (exactamente uno, únicos, con borrado en cascada) y `created_at`. Una migración, con vuelta atrás.

No va en `Series.metadata`: el enriquecedor carga ese JSON y lo reescribe entero, y podría borrar lo apuntado mientras trabaja. El tope de cinco se
comprueba con un cerrojo de transacción, para que dos pestañas no metan seis.

### R5. Privacidad y límites
Todo es local: sin red, sin avisos, sin fechas límite ni rachas. No cambia «Qué buscar», Deseados, lecturas ni archivos.

## 5. Pruebas

| P | Comprueba | Prueba |
|---|---|---|
| P-1 | Apuntar y quitar serie y saga; repetir no duplica | `test_apuntar_y_quitar_es_idempotente` |
| P-2 | La sexta no entra, tampoco con dos peticiones a la vez | `test_no_mas_de_cinco` |
| P-3 | La última página cuenta como terminado y no marca nada | `test_terminado_como_en_continuar_leyendo` |
| P-4 | El total solo cuenta lo legible; la saga dice lo que falta | `test_total_de_lo_que_puedes_leer` |
| P-5 | Empezar, continuar, terminada y sin nada legible | `test_estados_de_la_tarjeta` |
| P-6 | Un número nuevo reabre una terminada | `test_un_numero_nuevo_la_reabre` |
| P-7 | Borrar la serie o la saga borra lo apuntado, no al revés | `test_borrado_en_cascada` |
| P-8 | Sin nada apuntado, el Inicio no cambia; si el bloque falla, el Inicio se pinta; «Quitar» vuelve al Inicio | `test_inicio_sin_bloque_o_con_fallo`, `test_inicio_ensena_y_quita` |
| P-9 | Un solo botón principal; botones con nombre propio para lector de pantalla | `test_accesibilidad_del_bloque` |
| P-10 | El número de consultas no crece con las tarjetas de serie | `test_consultas_acotadas` |
| P-11 | La migración sube y baja | `test_migracion_reading_goals` |
| P-12 | El bloque va entre los pasos y las cifras, también con lectura en curso | `test_quiero_leer_va_entre_los_pasos_y_las_cifras` |

Además: Chrome a 320, 360 y 1 280 px en los dos temas y con teclado, y la cifra de *AIDP* y *Forever Evil* con datos de la Pi en solo lectura.

## 6. Fuera de alcance
- **Objetivos de completar.** Se retoma cuando al menos la mitad de las series tengan recuento fiable (hoy, el 20 %).
- Apuntar colecciones: la mayor tiene 963 números; sería una meta que no se mueve.
- Fechas, rachas, estadísticas, avisos e IA.

## 7. Decisiones del PO (aprobadas con la recomendación)
- **D-1.** Hacer solo objetivos de **leer** y aparcar los de completar. *Recomendación: sí*, por §2.
- **D-2.** Series y sagas, no colecciones. *Recomendación: sí.*
- **D-3.** Cinco como máximo. *Recomendación: sí*; con más, vuelve a ser una lista larga.
- **D-4.** Contar como terminado lo que está en la última página. *Recomendación: sí*; si no, el progreso saldría falso.
- **D-5.** Tabla propia, con una migración. *Recomendación: sí.*
- **D-6.** Término «Quiero leer», que entra en el glosario (§14) y se distingue de «Deseados» (lo que quieres conseguir). *Recomendación: sí.*

**Alternativa de no hacer nada:** «Continuar leyendo» y «Redescubre tu estantería» ya cubren parte. Lo que añade esta historia es que **eliges tú** y que no se
cae de la pantalla al leer otras seis cosas. Si eso no te hace falta, es mejor no construirla.
