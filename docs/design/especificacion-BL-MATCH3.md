# BL-MATCH3 — Una serie no puede haber publicado un número antes de empezar

> **Estado:** **aprobada por el PO el 2026-12-26**, con D-1 a D-7 según las recomendaciones, y **hecha el 2026-12-27**: fusionada (PR #1637), desplegada en la Pi y aplicada a los registros que ya
> existían, cada paso con su propia autorización del PO (§5, «Validación humana y aplicación»). Dar de alta series y vincular siguen siendo decisiones de la persona.
> **Nombre:** se pidió como «BL-MATCH2», pero ese identificador ya es de otra historia (issue #1386, cerrada: patrón de nombre por carpeta).
> **Reabre** la decisión de [BL-MATCH1](especificacion-BL-MATCH1.md) §5, que descartó el año de la carpeta. **Contrastada con** `191f55f3`.
> Los nombres son inventados. Las series reales van como A, B y C, y las cifras de aciertos y errores son **dictámenes técnicos provisionales**, no validación humana, salvo la de los
> 75 archivos frenados.

## 1. Historia

*Como coleccionista, quiero que ZascArr no dé por buena una serie que empezó años después que mi tebeo, y que me diga que puede faltarme otra edición, para no
mezclar dos series con el mismo título.*

**Hoy**, `Saga/1998/01 - Zorvak #701.cbz` se asigna a «Zorvak Vol. 2» (2011) porque el título coincide. Como esa serie no tiene el número 701, el archivo queda sin
número **y sin aparecer en «Por revisar»**. Tampoco sale en «Series que faltan»: ZascArr cree que ya tienes la serie.

## 2. Por qué se reabre BL-MATCH1

BL-MATCH1 midió **vínculos ya hechos** y carpetas con el año **entre paréntesis**. Ahí el año no aportaba nada, y la medición nueva lo confirma (§4). Este fallo no
estaba en esa población: son archivos **sin vincular**, en carpetas cuyo nombre es **solo un año**, que hoy ningún módulo reconoce como tal.

Es una regla distinta del desempate por año (±1) que ya existe. Aquel elige entre candidatas parecidas; esta solo descarta, y en una sola dirección:

| Año de la carpeta | Comienzo de la serie | Resultado |
|---:|---:|---|
| 1998 | 2011 | **Incompatible** |
| 2010 | 2011 | Indeterminado: margen editorial |
| 2011 | 2011 | Compatible |
| 2020 | 2011 | Compatible: una serie puede durar décadas |
| 1998 | desconocido | Indeterminado |

«Compatible» no significa «correcta»: solo que el año no la contradice.

## 3. Benchmark complementario

| Referencia | Qué hace | Decisión |
|---|---|---|
| ComicTagger `fa11a345`, `issueidentifier.py:480-483` | Descarta toda serie que **empiece más de un año después** del año del número | **Adoptar** la regla y el margen. Es la misma asimetría, ya en uso en otro proyecto |
| Kapowarr `c191dda6`, `matching.py:62-92` | Acepta el año entre «comienzo − 1» y «fin + 1» | **Adaptar:** solo el límite inferior. El final de la serie casi nunca se conoce |
| Kapowarr, `file_extraction.py:416-431` | Busca el año en el nombre, luego en la carpeta y luego en la superior | **Adoptar** que el nombre manda sobre la carpeta (R5) |
| Kapowarr, ejecutado sin red con nombres inventados | De una carpeta «2007» no saca año: la lee como **volumen 2007** | **Mejorar:** reconocerla como año (R1) |
| Mylar3 `cdc94a44`, `search_filer.py:615-675` | Compara con el año del número y tolera ±1 por los cambios de año | **Adoptar** el margen de 1. Comparar con la fecha de cada número queda para BL-INT9 |
| beets `c7422d19`, `distance.py:487-503` | Separa el año de la edición del año original | **Adoptar** la distinción entre procedencias (R2) |
| Radarr `4de08363`, `ParsingService.cs:166` | Exige el año exacto | **Descartar:** una película tiene un año; una serie, muchos |

Se adoptan ideas; no se copia código.

## 4. Medición

En la Pi, el 2026-12-26, en dos pasadas de solo lectura, sin abrir tebeos ni consultar fuentes. Los recuentos de series, números, archivos y vínculos son idénticos antes y
después. De 6.202 archivos se leyeron 6.199.

**Efecto de la regla** (año de una carpeta que es solo un año), en archivos / carpetas / series:

| Población | Se puede evaluar | Margen 0 | **Margen 1** | Margen 2 |
|---|---:|---:|---:|---:|
| Vinculados, contra su serie | 16 / 3 / 1 | 0 | **0** | 0 |
| Los 161 pendientes analizados | 85 | 84 | **72** | 60 |
| Todos los archivos en carpetas de año (335) | 102 | 87 / 9 / 3 | **75 / 8 / 3** | 63 / 8 / 3 |
| · de ellos, serie A | | 82 / 9 / 1 | **70 / 8 / 1** | 58 / 7 / 1 |
| · de ellos, series B y C | | 5 / 4 / 2 | **5 / 4 / 2** | 5 / 4 / 2 |

De los otros 233 archivos en carpetas de año, 231 no tienen serie reconocida y 2 son de una serie sin año. Ninguno de los 75 tiene un número que la serie ya tenga.

**Otras procedencias del año, con margen 1:**

| Procedencia | Vinculados que se pueden evaluar | Vínculos correctos que rompería | Errores que encontraría |
|---|---:|---:|---:|
| «(año)» en la carpeta de la propia serie | 585 | 0 (57 con margen 0) | 0 |
| «(año)» en cualquier carpeta | 728 | 1 | 3 |
| Año en el nombre del archivo | 104 | 1, dudoso: un facsímil con el año del original | 0 |

**¿Se cumple la premisa?** De los 1.063 números del catálogo con fecha de publicación (37 series), **0** son más de un año anteriores al comienzo de su serie. Con margen 0
serían 2.

### Qué no demuestra

- **Las 10 carpetas de año están en un solo árbol**, una cronología del mismo personaje. Son 75 archivos, pero **una sola fuente independiente**, y la serie A es el 93 %.
- **«0 regresiones» es poca prueba:** de los 4.848 vínculos, solo 16 están en carpetas de año, y todos son de una misma serie.
- Las fechas y los comienzos de serie salen casi todos de la misma fuente: si se equivoca en los dos, no se nota.
- **Ningún contraejemplo real de recopilatorio:** en esas carpetas solo hay 2 archivos con marca de tomo y ninguno tiene serie reconocida. R5 se apoya solo en pruebas sintéticas.

Lo que sostiene la regla no es el número de aciertos, sino que la premisa se cumple en 1.063 números, que otro proyecto la usa y que **equivocarse solo cuesta una
revisión**: nunca vincula, mueve ni borra.

De los 92 casos con la serie equivocada, la regla resuelve **72**. Otros 12 quedan a un año exacto, 5 dicen otro volumen en el nombre frente a una serie sin volumen, y en 3
solo se parece el título. Esos 20 no se fuerzan.

## 5. Contrato

### La regla

| Id | Regla |
|---|---|
| **R1** | **Carpeta de año:** el nombre de la carpeta inmediata es exactamente un año de 1900 a 2099, o un intervalo («1987-1990», «1987-90»). En un intervalo cuenta el **último** año. Las carpetas superiores no se miran |
| **R2** | Se guarda de dónde sale el año: **carpeta de año** (cómo lo ordenó la persona), **«(año)» en la carpeta** (comienzo de la serie de esa carpeta), **nombre del archivo** o **ComicInfo** (edición u original). Solo la primera descarta |
| **R3** | **Incompatible** si `comienzo de la serie > año + 1`. En cualquier otro caso, o si falta un dato, la decisión es la de hoy |
| **R4** | Una serie incompatible no se acepta: el archivo va a «Por revisar» con su motivo. Se aplica junto a la guarda de volumen, después de elegir la serie, y también a los nombres aprendidos. **No elige otra edición**, tampoco si solo queda una compatible |
| **R5** | **No se aplica** si el nombre o ComicInfo traen su propio año, si el archivo es un paquete, o si el nombre del archivo o el título de la serie indican recopilatorio, tomo, reedición o facsímil |
| **R6** | Los vínculos existentes no se tocan ni se vuelven a decidir |

**Caso negativo obligatorio:** «1987/Zorvak - Integral 1.cbz» puede ser una recopilación de 2020 con historias de 1987. Con la serie «Zorvak Integral» (2020), la regla se
abstiene.

**Límite aceptado:** en una cronología ordenada por la época de la historia, una grapa de 2011 puede estar en «1987» sin ninguna marca. Irá a «Por revisar» con su
serie como candidata, y la persona podrá asignarla.

### Dónde acaba cada uno de los 113 que hoy no se ven en «Por revisar»

| Situación | Archivos | Destino |
|---|---:|---|
| Serie incompatible por el año | 72 | **«Por revisar»**, con el motivo |
| Serie correcta y número confirmado por la fuente | 25 | «Pendientes por carpeta» hasta BL-INT9, que creará «completar catálogo» |
| Serie probable, sin evidencia suficiente | 15 | «Pendientes por carpeta», como hoy |
| Historia complementaria, número con letra | 1 | «Pendientes por carpeta» hasta BL-INT9. Otros 20 ya están en «Por revisar» |

Las dos colas siguen separadas, como se decidió. No se mandan los 113 a «Por revisar».

### Los registros que ya existen

Corregir el matcher **no** cambia lo guardado. Hoy hay dos herramientas y ninguna sirve tal cual:

- `limpieza_calidad l3` devolvería a la cola los **117** ocultos sin distinguir. Descartada.
- `zascarr-reclasificar` vuelve a decidir, simula y deshace, pero solo mira los que **ya** están en «Por revisar».

| Id | Regla |
|---|---|
| **R7** | `zascarr-reclasificar` admite `--ocultos`: vuelve a decidir los que tienen serie sugerida y no están en la cola. **Solo** cambia los que hoy serían incompatibles por el año; los demás se cuentan y no se tocan |
| **R8** | Usa la misma marca, el mismo bloqueo y el mismo `--deshacer`, que restaura también `match_status`. Nunca vincula. Se simula antes de aplicar. `--deshacer --ocultos` deshace solo estos cambios, no las reclasificaciones anteriores |

En la Pi serían **75**: los 72 y otros 3 de la serie A. Ejecutarlo necesita autorización aparte.

### «Series que faltan» (BL-INT12)

`_comparar` pregunta solo por el título. Aplicando solo la regla, las series A y B (70 y 3 archivos) aparecerían en **«Títulos que ya tienes»**, con un botón para prepararlos
para la edición **equivocada**. Por eso la regla y este cambio se entregan juntos.

| Id | Situación | Qué se muestra |
|---|---|---|
| **R9** | **Sin candidata** o **parecida** | Como hoy |
| **R10** | **Otra etapa:** todas las series con ese título son incompatibles con 3 archivos o más del grupo | En la lista principal, con el aviso. Solo «Elegir la serie»; **sin** «Preparar los archivos» |
| **R11** | **Por confirmar:** mismo título, pero el año no confirma ni contradice la serie | En «Títulos que ya tienes», con el aviso y los enlaces de hoy |
| **R12** | **Compatible:** mismo título y algún archivo la apoya: su carpeta de año o su nombre dicen un año igual o posterior al comienzo, o el «(año)» de su carpeta coincide con él (±1) | Como hoy |

Si un título mezcla archivos incompatibles y otros que no lo son, los incompatibles forman su propia fila cuando son 3 o más. En la simulación, de los 17 títulos con serie del mismo
nombre, 2 son «otra etapa», 1 es compatible y 14 quedan por confirmar.

### Dar de alta la edición que falta no debe estropear la que ya tienes

Ensayado en local con el matcher actual: con «Zorvak Vol. 2» (2011) en la biblioteca, se crea «Zorvak» (1938). Desde ese momento **los seis archivos de prueba van a la de
1938**, incluidos los de «Zorvak Vol. 2 (2011)/» y «Zorvak #1 (2011).cbz». El título exacto oculta a sus hermanas con volumen.

| Id | Regla |
|---|---|
| **R13** | Una coincidencia exacta no oculta a las series del mismo título con volumen: todas compiten, y deciden el año, la carpeta o el número, como hoy. Si no hay evidencia, a «Por revisar». Si el título buscado ya dice su volumen («Zorvak Vol. 2»), no compite con las demás |
| **R14** | Cuando hay una coincidencia exacta, el volumen de una carpeta con el título de **otra** serie no elige entre ellas: en «Mirlena Vol. 1/Zorvak #9.cbz», el «Vol. 1» es de Mirlena. Sigue contando el de una carpeta sin título («Zorvak/Vol. 4/») o que contiene el de la serie («2001 Zorvak Vol 02»). Sin coincidencia exacta, nada cambia |

Con R13 en el mismo ensayo, los tres archivos que dicen 2011 o «Vol. 2» van a la serie de 2011, y los de las carpetas 1998 y 2010 quedan en revisión. **Límite:** un «Zorvak #1»
sin ninguna pista va a la de 2011 si la de 1938 aún no tiene números registrados. Es el desempate por número de BL-PARSE2; se resuelve con las listas de la fuente
(BL-INT9).

**R14 sale del ensayo.** Con una copia local del catálogo medido, R13 sola cambiaba 3 vínculos correctos: el volumen de la carpeta de un evento elegía entre dos
ediciones que antes no competían.

R13 toca todas las búsquedas de series y **no se ha medido** en la biblioteca, donde hoy solo hay una pareja así. Se medirá antes de fusionar el código; si cambia algún vínculo
correcto, se para.

### Ensayo local con el código real (2026-12-26)

Una copia temporal del catálogo medido: 290 series y 6.112 archivos, decididos uno a uno con `main` y con esta rama.

| Comprobación | Resultado |
|---|---|
| Vinculados que siguen llegando a su serie | 4.268 con `main` y **los mismos 4.268** con la rama |
| Frenados por el año | **75**, ninguno vinculado |
| Otros cambios | **3** pendientes, por R13: su nombre dice «v2», iban a la edición de otro volumen y ahora quedan en revisión |
| `--ocultos` | Simula y aplica 75, no toca los otros 91 de la copia (en la Pi serían 42 de 117), y al deshacer la tabla queda idéntica |
| «Series que faltan», después de aplicar | Aparece la serie A como otra etapa: 70 archivos en 8 carpetas, de 1987 a 2009 |
| Alta de la edición antigua de la serie A | Con `main`, 31 vinculados dejarían de llegar a su serie; con la rama, **1**: un facsímil cuyo nombre dice el año de la antigua |

**No sustituye a la medición en la Pi.** La copia solo reproduce la decisión de la Pi en 5.762 de los 6.112 archivos: no lleva los nombres aprendidos, el ComicInfo ni todos los
números, y deja fuera 87 vinculados sin número legible.

### Medición en la Pi con el código real (2026-12-26)

Solo lectura, autorizada por el PO. La versión instalada (`1138f54d`, con el mismo código que `main`) y esta rama (`a20a5eca`, cargada en memoria, sin instalarla) decidieron
los mismos 6.199 archivos. No se abrió ningún tebeo, y series, números, archivos y nombres aprendidos quedaron idénticos (misma huella antes y después).

| Comprobación | Resultado |
|---|---|
| Vinculados que llegan a su serie | 4.492 de 4.845 con la versión instalada y **los mismos** con la rama: 0 perdidos, 0 ganados |
| Vinculados que llegan a su número | 4.486 con las dos: 0 perdidos, 0 ganados |
| Frenados por el año | **75, los mismos previstos**: ninguno vinculado, todos fuera de «Por revisar» y en 13 grupos |
| Otros cambios de decisión | **3** pendientes que ya están en «Por revisar», por R13: su nombre dice «v2» y dejan de ir a una serie de otro volumen |
| `--ocultos`, simulado | Pasaría 75 a la cola y no tocaría los otros 42 de 117 |
| «Series que faltan», después de aplicarlo | Dos filas nuevas de otra etapa: 70 archivos en 8 carpetas (1987 a 2009) y 3 en 3 (1993 a 2008) |

**Lo que la medición no prueba:**

- **Nombres aprendidos:** los 13 que hay no están activos (12 propuestos y 1 desactivado), así que ninguno intervino. Que uno activo también se frene solo lo cubre P7.
- **ComicInfo:** se decidió por el nombre. Los 68 archivos cuya decisión vino del ComicInfo están vinculados, ninguno en una carpeta de año ni en una serie con ediciones hermanas.
- **Los 353 vinculados que no llegan a su serie por el nombre** son los mismos con las dos versiones: es una limitación anterior, no un efecto de esta historia.

### Validación humana y aplicación (2026-12-27)

El PO revisó en una hoja privada los 13 grupos (carpeta y serie) de los 75 archivos: **«no» en los 13**, ninguno era de la serie que ZascArr les daba.

- En **70** archivos lo decidió porque el número no cabe en la serie: una prueba distinta del año, que es lo único que mira la regla.
- En **2** lo decidió por el año de la carpeta, la misma señal que usa la regla: no la confirman por separado.
- En los otros **3** repitió el motivo de otra serie. El «no» es claro, el motivo no.
- La hoja no cita ningún catálogo ni tebeo abierto. Como comprobación técnica aparte, los 75 números son mayores que cualquiera de los que la biblioteca tiene de su serie.

Con otra autorización se aplicó `--ocultos` en la Pi, con la versión `63fbec99`. Antes de escribir se comprobó que los 75 archivos eran, uno a uno, los validados.

| Comprobación | Antes | Después |
|---|---:|---:|
| En «Por revisar» | 1.237 | 1.312 |
| Con serie sugerida y fuera de la cola | 117 | 42 |
| Vinculados | 4.848 | 4.848, los mismos |

Series, números y rutas quedaron idénticos. Al reponer sobre el papel el estado anterior de los 75, la huella de los 6.202 archivos es la de antes: no cambió ninguno más, y
`--deshacer --ocultos` los devolvería a ese estado mientras nadie los toque. «Series que faltan» muestra las dos filas previstas (70 y 3 archivos); los otros 2 no llegan al mínimo de 3 por título.

**Sin comprobar en vivo:** dar de alta en la Pi las ediciones que faltan y asignarles sus archivos (R13 se midió, pero con el catálogo de hoy).

## 6. Textos

| Dónde | Texto |
|---|---|
| «Por revisar», motivo | La carpeta dice 1998 y «Zorvak Vol. 2» empieza en 2011. Puede ser otra edición: comprueba la serie antes de organizar. |
| «Series que faltan», entrada | Títulos de tus archivos pendientes que no encontramos entre tus series, o que parecen de otra edición. |
| «Series que faltan», otra etapa | Tienes «Zorvak Vol. 2» (2011), pero estos archivos están en carpetas de 1987 a 2009. Puede faltarte una edición anterior. |
| «Series que faltan», por confirmar | Tienes «Zorvak» (2014). Por el año no se puede saber si es la misma edición: compruébalo. |

## 7. Pruebas

| Id | Prueba | Cubre |
|---|---|---|
| P1 | `test_tabla_asimetrica_del_anio` (las cinco filas de §2) | R3 |
| P2 | `test_carpeta_de_anio_exacta_e_intervalo` («1998», «1987-90»; no «Zorvak 1998» ni «Año 1998») | R1 |
| P3 | `test_carpeta_superior_de_anio_no_cuenta` | R1 |
| P4 | `test_anio_entre_parentesis_no_descarta` | R2 |
| P5 | `test_incompatible_va_a_por_revisar_con_motivo_y_candidata` | R4, §6 |
| P6 | `test_no_elige_la_otra_edicion_aunque_sea_la_unica_compatible` | R4 |
| P7 | `test_nombre_aprendido_tambien_se_frena` | R4 |
| P8 | `test_recopilatorio_en_carpeta_de_anio_antiguo_no_se_descarta` | R5, caso negativo |
| P9 | `test_facsimil_reedicion_y_anio_propio_no_se_descartan` | R5 |
| P10 | `test_grapa_mal_frenada_se_puede_asignar_a_mano` | Límite de §5 |
| P11 | `test_vinculados_no_cambian` | R6 |
| P12 | `test_reclasificar_ocultos_solo_mueve_los_incompatibles` | R7 |
| P13 | `test_reclasificar_ocultos_simula_y_deshace` | R8 |
| P14 | `test_otra_etapa_sin_boton_de_preparar` | R10 |
| P15 | `test_titulo_mezclado_se_parte_en_dos_filas` | R10 |
| P16 | `test_por_confirmar_y_compatible` | R11, R12 |
| P17 | `test_alta_de_la_edicion_antigua_no_se_lleva_los_de_la_nueva` | R13 |
| P17b | `test_el_volumen_de_la_carpeta_de_otra_serie_no_decide` | R14 |
| P18 | `test_recorrido_incompatible_alta_y_vinculo` | Recorrido entero |
| P19 | `test_nota_nueva_reconocida_como_contradiccion` (`core/interpretaciones.py`) | R4 |

## 8. Cuándo está hecho

1. Las 20 pruebas en verde, tras acreditar el rojo, y las suites afectadas también. Una sola PR con todo lo desplegable.
2. **Antes de fusionar**, medición de solo lectura con el código real: 0 vínculos correctos perdidos, y los 75 previstos. **Cumplida el 2026-12-26** (§5).
3. **Validación humana antes de aplicar `--ocultos`:** los 75 archivos se reducen a **13 grupos** (carpeta y serie). El PO dice en cada uno si la serie es la correcta.
   **Cumplida el 2026-12-27:** «no» en los 13 (§5).

## 9. Fuera de alcance

- **BL-INT9:** los 25 confirmados y los 23 probables, con las listas de números que ya se guardan. Distinguirá número en el catálogo local, confirmado por la fuente,
  incompatible con evidencia y de existencia desconocida.
- Crear series o vincular en automático; usar la fecha de cada número; cambiar el umbral de parecido o la guarda de volumen.

## 10. Decisiones del PO

Aprobadas el 2026-12-26.

| Id | Decisión | Recomendación |
|---|---|---|
| **D-1** | Margen | **1 año.** Con 0 se contradicen 57 vínculos correctos en carpetas «(año)». Con 2 se pierden 12 casos |
| **D-2** | Qué año descarta | **Solo la carpeta que es un año.** Las demás procedencias no encuentran errores o rompen algún vínculo |
| **D-3** | Recopilatorios y reediciones | **Abstenerse** ante cualquier indicio |
| **D-4** | R13 en esta historia | **Sí, con su medición previa.** Sin ella, dar de alta la edición que falta crea errores nuevos |
| **D-5** | Registros existentes | **Ampliar `zascarr-reclasificar`**, no usar `l3`. Aplicarlo, con autorización aparte |
| **D-6** | «Series que faltan» | **Las cuatro situaciones**, en la misma pantalla y con el mismo nombre |
| **D-7** | Los otros 41 de los 113 | **Se quedan en «Pendientes por carpeta»** hasta BL-INT9 |
