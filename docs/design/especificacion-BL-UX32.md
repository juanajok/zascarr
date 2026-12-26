# Especificación BL-UX32: Estado dice la verdad y la ficha de número dice de qué serie es

**Estado:** **aprobada por el PO el 2026-12-25**, con D1 a D3 según lo recomendado; **hecha y comprobada en la Pi**. Sale de los hallazgos E2 a E7 de la
[revisión UX](revision-ux-coleccionista-2026-12-17.md) y de E10, encontrado al preparar esta especificación.

**Historia.** Como coleccionista, quiero que Estado me enseñe primero si algo falla, sin avisos falsos ni éxitos viejos, y
que la ficha de un número me diga de qué serie es y de qué trata, para no tener que buscarlo.

## Problema

Medido el 2026-12-25 en una copia local de `6e94cb55`, con una actualización y una restauración de hace 20 días como las de
la Pi. Las posiciones son píxeles desde arriba.

| # | Qué pasa hoy | A 1280 px | A 375 px |
|---|---|---|---|
| E3 | La tabla de piezas, que es lo que promete la página, va casi al final | 1.893 | 2.575 |
| E3 | Los avisos, justo antes | 1.632 | 2.203 |
| E4 | El nombre de la serie en la ficha de un número | 999 | 1.260 |
| E4 | La sinopsis del número, detrás del formulario de lectura | 1.195 | 1.589 |

- **E2.** «ZascArr no ha hecho nada por su cuenta» sale en rojo siempre que falte una sinopsis. En la Pi es falso: hay fuentes
  encendidas y las rellena sola. Tampoco es un fallo, así que el rojo sobra.
- **E5.** «ZascArr no lee el archivo» es falso desde que hay lector: en la Pi, 111 números tienen guardada la página.
- **E6.** Dos éxitos del 5 de diciembre salen en verde como si fueran de hoy. Uno dice «se ha actualizado a la versión más
  reciente», aunque después ha habido más versiones. El otro pide «Entra con tu contraseña de siempre».
- **E7.** Títulos del mismo nivel con dos letras y tres tamaños, y cajas de 579 y 989 px. «Tu biblioteca en disco» incumple
  además la regla de los títulos de más de 3 palabras.
- **E10.** Al abrir «Detalle técnico» en un aviso, **se cierra solo a los 10 segundos**: la página lo repinta todo en cada
  comprobación, aunque nada haya cambiado.

## Benchmark (§13 de CLAUDE.md)

| Referencia | Qué hace | Decisión |
|---|---|---|
| Sonarr `f8e9c8e6`, `System/Status/Status.tsx` (GPL-3.0) | Orden: salud, disco, versión y enlaces | **Adoptar** la idea: primero lo que falla |
| Sonarr, `Health.tsx` | Sin problemas, una sola línea; con problemas, una lista | **Ya lo tenemos** con el resumen y los avisos |
| Kavita `40032ff0`, `chapter-detail.component.html` (GPL-3.0) | Título, la serie; subtítulo, el número; el resumen va antes que las pestañas de detalle | **Adaptar:** la serie encima y el número como título |

Solo se toman ideas; no se copia código.

**Decisiones previas que siguen en pie:** el bloque de versión va después del resumen (P-1 de
[OPS4](especificacion-ops4-progreso.md)); no exige que vaya justo detrás, y su motivo era que el diagnóstico fuera antes que
la acción delicada. La cabecera, las acciones y el formulario de lectura de la ficha no cambian (PO, 2026-11-20).

## Contrato

### 1. Estado

1. **Orden.** Resumen → **Piezas** → **Avisos** → Versión, y el resto como está. «Avisos» solo se ve si hay alguno.
2. **Sin saltos.** Las siete filas de «Piezas» llegan ya pintadas con «Comprobando…», con los mismos nombres y en el mismo
   orden que después.
3. **Lo que no cambia no se repinta** (E10). Si la respuesta es igual que la anterior, solo se actualiza la hora de la
   última comprobación. Lo que se haya abierto sigue abierto, también si cambia otra cosa.
4. **La frase de los 10 segundos** pasa del subtítulo a «Piezas», porque el resto de la página no se actualiza sola.
5. **Datos que faltan** (E2). Deja de ser un aviso rojo y pasa a texto normal, según lo que esté encendido:

   | Fuentes que traen estos datos | Texto |
   |---|---|
   | Ninguna encendida | «Ninguna fuente de datos está encendida. Puedes leer la información de tus archivos o encender una fuente.», con el enlace «Elegir fuentes» |
   | Solo fuentes que no traen sinopsis (GCD, Tebeosfera) | «Las fuentes que tienes encendidas no traen sinopsis. Puedes leer la información de tus archivos o encender otra fuente.», con el enlace «Elegir fuentes» |
   | Solo Comic Vine y sin clave | «Comic Vine está encendida, pero le falta la clave gratuita.», con el enlace «Añadir la clave» |
   | Solo Metron y sin token | «Metron está encendido, pero le falta el token.», con el enlace «Añadir el token» |
   | Alguna que se puede consultar | «ZascArr va completando estos datos con Comic Vine y AniList, unas pocas series en cada ciclo.» (las que estén) |
   | No falta ninguna sinopsis | Nada, como hoy |

   Cuentan las que el enriquecedor consulta y traen sinopsis: Comic Vine con clave, AniList, Metron con token, Open
   Library y Fandom. GCD y Tebeosfera no traen sinopsis y no se nombran. *Precisado al programar (2026-12-25):* las filas
   de GCD, Tebeosfera y Metron sin token no estaban en la propuesta aprobada; sin ellas, «Ninguna fuente de datos está
   encendida» sería falso.
6. **Éxitos antiguos** (E6). Un éxito va en verde durante 24 horas. Después pasa a texto normal:

   | Qué | Pasadas 24 horas |
   |---|---|
   | Actualización | «Última actualización desde esta página: el 05/12/2026 a las 12:47.» |
   | Actualización sin nada nuevo | «Última revisión desde esta página: el 05/12/2026 a las 12:47. No había nada nuevo.» |
   | Restauración | «Última restauración: el 5 de diciembre a las 17:01.», con el enlace al resumen que ya existe |

   Los avisos de fallo o de duda **no caducan**. La copia de seguridad deja el verde cuando la fila «Copias de seguridad» la
   da por atrasada: usa el mismo límite, no otro.
7. **Una letra y un ancho** (E7). Todos los títulos de sección van en Archivo y con el mismo tamaño. «Avisos» y «Descargar
   tebeoteca y deseados» ocupan el mismo ancho que los demás bloques.

### 2. Ficha de un número

8. **La serie, encima del título** (E4): «Flashpoint (2011)», en Archivo y con enlace a su ficha; sin año si no lo hay o si
   el título ya lo lleva (en la Pi, «Forever Evil (2013)»). El título sigue siendo «Número 5».
9. **«Todo lo que ZascArr sabe de este número.»** deja su sitio a la fecha y las páginas: «31 de agosto de 2011 · 43 páginas».
   Si falta una, sale la otra; si faltan las dos, no se pinta nada.
10. **La sinopsis, justo después de la cabecera**, si la hay. El aviso de Fandom, cuando toca, la acompaña y sale una sola vez.
    Sin sinopsis, su frase se queda donde está hoy.
11. **«Colecciones»**, detrás de «Archivos» y solo si el número está en alguna. Hoy ocupa el primer sitio para decir que no
    está en ninguna. Lo demás conserva su orden.
12. **Tu lectura** (E5): «El lector guarda por dónde vas. Márcalo como leído cuando lo termines.» Si el número no tiene un
    archivo que se pueda leer: «Márcalo cuando lo termines.»

### 3. Lo que no cambia

Ni `/api/health`, ni el formulario de actualizar, ni la base de datos, ni `LEGAL.md`, ni los ajustes. No hay consultas nuevas. No
toca los ficheros de seguridad de la regla 8 del §5 de CLAUDE.md.

## Decisiones del PO

| # | Pregunta | Recomendación |
|---|---|---|
| D1 | ¿Cuánto dura en verde un éxito? | **24 horas**: da tiempo a verlo al día siguiente. Alternativa: 7 días |
| D2 | ¿Qué va primero en la ficha de número? | **La sinopsis, y luego «Tu lectura».** En la Pi la tienen 1.480 de 4.605 números; en los demás, «Tu lectura» sigue siendo lo primero. Alternativa: dejar «Tu lectura» delante |
| D3 | ¿Se quita la frase «Todo lo que ZascArr sabe de este número.»? | **Sí, por la fecha y las páginas.** Es una excepción a la regla de una frase de entrada por pantalla (§6 de CLAUDE.md): en una ficha, los datos dicen más. Alternativa: dejar la frase y añadir la línea |

## Fuera de esta historia

- E8 (la flecha del lector en la primera página) y E9 (la ayuda de «Añadir números del disco»): son otras pantallas.
- Pasar Estado a la retícula de la plantilla P3, que sigue sin adoptarse, y reordenar los demás bloques.
- Explicar por qué el resumen dice «Todo bien» cuando solo falta el dato de la VPN: está decidido así.

## Pruebas

Cada una se escribe antes que el código y tiene que fallar por su motivo.

| Contrato | Prueba |
|---|---|
| 1, 2 | `test_estado_ux32.py::test_las_piezas_y_los_avisos_van_tras_el_resumen`, `::test_las_filas_llegan_pintadas_con_los_nombres_del_sondeo` |
| 3 | `test_estado_ux32.cjs`: con la misma respuesta el nodo y el desplegable abierto se conservan; con otra, se repinta |
| 4 | `::test_solo_las_piezas_dicen_que_se_comprueban_cada_10_segundos` |
| 5 | `::test_texto_de_los_datos_que_faltan` (un caso por fila y por fuente), `::test_no_es_un_aviso_rojo` |
| 6 | `::test_un_exito_de_mas_de_24_horas_no_va_en_verde` (actualización, sin cambios y restauración; a las 23 y a las 25 horas), `::test_un_fallo_antiguo_sigue_en_rojo`, `::test_la_copia_atrasada_no_va_en_verde` |
| 7 | `::test_los_titulos_de_estado_son_todos_iguales`, `::test_ningun_bloque_de_estado_va_en_caja_estrecha` |
| 8, 9 | `test_ficha_numero_ux32.py::test_la_serie_va_encima_y_enlaza`, `::test_el_ano_no_se_repite`, `::test_fecha_y_paginas_en_la_cabecera` (las cuatro combinaciones) |
| 10 | `::test_con_sinopsis_va_tras_la_cabecera`, `::test_sin_sinopsis_se_queda_en_su_sitio`, `::test_el_aviso_de_fandom_acompana_a_la_sinopsis_una_vez` |
| 11 | `::test_colecciones_al_final_y_solo_si_hay` |
| 12 | `::test_la_ayuda_de_lectura_segun_haya_archivo_legible` |

**En el navegador**, a 1280 y 375 px y en los dos temas: «Piezas» empieza antes de 300 y de 450 px; la sinopsis, antes de 350 y de
500; sin desplazamiento horizontal con «Flashpoint: Frankenstein and the Creatures of the Unknown», el título más largo de la
Pi; y «Detalle técnico» sigue abierto pasados 12 segundos.

**Pruebas actuales que cambian a propósito:** las que fijan un texto sustituido o usan un éxito con fecha antigua:
`test_cobertura_pg`, `test_ops4_progreso`, `test_web_estado_actualizacion_intento` y `test_restauracion_estado`.

## Aceptación en la Pi

Solo lectura, tras desplegar: Estado sin rojo ni verde de más con las fuentes encendidas; las piezas a la vista sin bajar; la
ficha del #5 de Flashpoint con su serie, su fecha y su sinopsis arriba.

**Vuelta atrás:** revertir la PR. No hay datos que deshacer.
