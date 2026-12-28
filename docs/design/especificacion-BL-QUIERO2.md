# Especificación BL-QUIERO2: ver lo que se apartó y elegirlo a mano

**Estado:** aprobada por el PO el 2026-12-28, con D1-A y D2-A. Referencia: `main` en `b1867462`.
Nivel de benchmark: 2 (ciclo de búsqueda y descarga). Se apoya en la ficha de
[«Lo quiero»](benchmark-recorrido-lo-quiero-2026-12-23.md) y la amplía en §2.

## Historia

Como coleccionista, quiero ver en «Buscar ahora» lo que ZascArr ha apartado y por qué, y poder elegirlo, para no
perder un tebeo que sí está en mis fuentes.

## 1. Problema

«Buscar ahora» descarta con los mismos filtros que el ciclo automático y enseña solo lo que queda. Lo demás no se
ve.

| Filtro (`services/orchestrator.py`) | ¿Hoy lo dice? |
|---|---|
| Pesa más de 500 MB | No |
| Torrent que nadie comparte | No |
| No lleva el nombre de la serie | Solo si cae todo: «con otro nombre de serie» |
| Otro número, sin número, tomo u otra serie | Solo si cae todo: «ninguno coincide con este número» |
| Cliente apagado | Solo si cae todo |

Con los dos primeros el motivo puede ser **falso**:

- «Action Comics Annual 3» da 9 resultados. Entre ellos está «Action Comics Annual v2 003 (2014)», que encaja y
  nadie comparte. El deseo dice «ninguno coincide con este número de esta serie».
- «Green Lantern New Guardians Annual 2» da 6 resultados, apartados todos porque nadie los comparte o por tamaño.
  El deseo dice «No se encontró nada en las fuentes activas».

### Medición en la Pi (2026-12-28)

Solo lectura, solo Prowlarr, sin enviar ni guardar nada. 88 deseos pendientes de 12 series.

- **30 deseos al azar:** 2 tenían un resultado que encaja y que nadie comparte; 1 tenía un paquete de más de 500 MB
  que no era lo pedido («New 52» se lee como el número 52); 12, resultados de otros números o series; 15, nada.
- **13 deseos, uno por serie y motivo:** 161 resultados apartados. 107 son de «Vision 5», casi todos libros y no
  tebeos. De los otros 54, 38 son torrents que nadie comparte (muchos de otros números) y 10 pesan más de 500 MB.

El foro **no se ha medido**: habría supuesto entrar con la cuenta del usuario desde un segundo proceso. El caso que
motivó la historia (la obra «Vision» entera en un archivo del foro) no está en estas cifras.

## 2. Referencias

Comprobado en el código el 2026-12-28. No se ha ejecutado ninguna de las dos aplicaciones.

| Idea | De | Resultado |
|---|---|---|
| Enseñar lo rechazado con su motivo | Sonarr `f8e9c8e` (`ReleaseStatusIcons.tsx:89`), Kapowarr `c191dda` (`view_volume.js:349`, `matching.py:428`) | **Adaptar:** por grupos, plegado, en español llano y con tope |
| Dejar forzar la descarga | Sonarr (`ReleaseActions.tsx:72`), Kapowarr (`view_volume.js:376`) | **Adoptar:** por el envío manual que ya existe |
| Tabla plana con todo | Ambas | **Descartar:** con «Vision» son cien filas de ruido |
| Mínimo de fuentes y tamaño máximo como ajustes | Sonarr | **Descartar:** dos ajustes técnicos más para el Coleccionista |

| Opción | Coleccionista (25) | Pi (20) | Seguridad (20) | Requisito (15) | Encaje (10) | Mant. (5) | Salida (5) | /100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A. Como hoy | 2 | 5 | 4 | 1 | 5 | 5 | 5 | 69 |
| B. Enseñar solo lo que encaja y está apartado | 4 | 5 | 4 | 3 | 4 | 5 | 5 | 83 |
| C. Enseñar todo, por grupos y con tope | 4 | 4 | 4 | 5 | 4 | 4 | 5 | 84 |

Notas a juicio de quien redacta. B y C casi empatan: es la decisión D1.

## 3. Requisitos

### R1. El ciclo automático envía lo mismo que hoy

Cada resultado recibe, en una sola función, el primer motivo por el que se aparta, en este orden: nombre de la
serie, serie y número, tamaño, nadie lo comparte. Pasan los que no tienen ninguno: el mismo conjunto y el mismo
orden que hoy. Lo apartado **nunca** se envía solo.

### R2. «Buscar ahora» enseña «Otros resultados»

1. Debajo de los resultados, o en su lugar si no hay ninguno, un desplegable cerrado: «Otros resultados (N)».
2. Dentro, por grupos y en este orden. Un grupo vacío no sale.

| Grupo | Título |
|---|---|
| Encaja, nadie lo comparte | «Encaja, pero nadie lo comparte ahora» |
| Encaja, pesa demasiado | «Encaja, pero pesa más de 500 MB» |
| Tomo u ómnibus | «Tomo o recopilatorio» |
| Otro número | «Otro número» |
| Sin número | «Sin número en el nombre» |
| Otra serie | «Otra serie» |
| Sin el nombre | «No lleva el nombre de la serie» |

3. Cada título lleva su cuenta. Se enseñan **5 por grupo** como mucho; si hay más: «y N más que no se enseñan».
4. Dentro del grupo, primero los que dicen `.cbz` o `.cbr` en el nombre; el resto, como llegan.
5. Cada fila dice lo mismo que hoy: nombre, origen, formato, tamaño y cuántos lo comparten.
   El botón queda debajo del nombre (al mirar la pantalla se vio que hoy estrecha el nombre y, en el móvil,
   sale encima; se corrige aquí).
6. Lo de un cliente apagado **no** se enseña, como hoy (blindaje legal: cada cliente se activa a propósito).
7. En «Buscar» por tandas sale el mismo desplegable en cada deseo.

### R3. Elegir uno apartado

Misma confirmación y mismo envío que hoy, con una línea más: «ZascArr lo había apartado: …» y el título de su
grupo. Si nadie lo comparte:
«Puede que no llegue a descargarse; si se queda parado, usa «Volver a buscar»». El aviso legal y el cliente
activado se exigen igual.

### R4. El motivo dice la verdad

| Caso | Motivo del deseo |
|---|---|
| Hay alguno que encaja, apartado por tamaño o porque nadie lo comparte | «Hay resultados que encajan, pero nadie los comparte o pesan más de 500 MB» |
| Hubo resultados de otros números o series, aunque además nadie los comparta | Los de hoy («ninguno coincide con este número» o «otro nombre de serie») |
| No hubo resultados | «No se encontró nada en las fuentes activas» |

El motivo nuevo lleva la etiqueta «Necesita que elijas» y: «No se ha descargado nada. Pulsa «Buscar ahora» y abre
«Otros resultados».» Va después del motivo de cliente apagado y antes del de otro número. El resto conserva su
orden.

### R5. Salir de una descarga que no avanza

En la Pi hay 3 deseos en «Descargando…»; el más antiguo se envió el 2026-11-23. Hoy solo se puede pulsar «Ya lo
tengo» o «Quitar». Se añade «Volver a buscar», con esta confirmación: «¿Volver a buscar «X»? La descarga actual no
se cancela: si llega, se importará.» El deseo pasa a «Por buscar». No se toca Transmission ni aMule.

### R6. La clave de Prowlarr no viaja al navegador

Las direcciones de descarga de Prowlarr llevan `apikey`. Hoy van dentro del botón «Descargar», firmadas pero **sin
cifrar**, así que quien vea la página puede leer la clave (Deseados, Mejoras y la ficha de serie usan el mismo
botón). Con R2 habría muchos más botones. El servidor cambiará la clave por una marca al crear el botón y la
repondrá al enviar.

## 4. Datos

Sin migración. Solo cambia el texto que puede guardarse en `wishlist.last_error`. No hay consultas nuevas a las
fuentes: se clasifica lo que ya se ha recibido.

## 5. Pruebas (una por criterio, en rojo antes de programar)

| Criterio | Prueba | Qué comprueba |
|---|---|---|
| R1 | `test_lo_que_pasa_y_su_orden_no_cambian` | Con una mezcla de resultados, lo mismo que hoy y en el mismo orden |
| R1 | `test_lo_apartado_nunca_se_envia_solo` | El ciclo no llama a ningún cliente por algo apartado |
| R2.2 | `test_cada_apartado_cae_en_su_grupo` | Los siete motivos y el orden de la tabla |
| R2.3, 2.4 | `test_tope_por_grupo_y_cbz_primero` | 5 filas, «y N más», y el orden dentro del grupo |
| R2.6 | `test_lo_de_un_cliente_apagado_no_se_ensena` | No sale ni se cuenta |
| R2.1, 2.7 | `test_otros_resultados_sale_cerrado` | Con y sin resultados normales, y por tandas |
| R3 | `test_la_confirmacion_dice_por_que_estaba_apartado` | La línea y el aviso de «nadie lo comparte» |
| R3 | `test_enviar_un_apartado_exige_el_aviso_legal` | 403 sin aceptarlo; con él, se envía |
| R4 | `test_el_motivo_no_dice_que_no_hay_nada_si_lo_hay` | Los tres casos de la tabla y la etiqueta |
| R5 | `test_volver_a_buscar_desde_descargando` | Sale el botón, pasa a «Por buscar» y no llama a ningún cliente |
| R6 | `test_el_boton_no_lleva_la_clave_de_prowlarr` | El botón no la tiene y el envío la repone |

## 6. Fuera de alcance

- Cambiar el tope de 500 MB o qué categorías se piden a Prowlarr (la de libros trae el ruido de «Vision»).
- Cerrar deseos con un archivo que reúne varios números: llega a «Por revisar», como hoy.
- Detectar descargas paradas o bloquear enlaces (lote 5 de la ficha).
- Corregir que «New 52» se lea como el número 52. No se envía solo (`es_seguro` lo rechaza), pero hoy ya puede
  salir en «Buscar ahora»; por eso los grupos dicen «Encaja» y no «Es este número».
- Corregir que «Green Lantern - New Guardians Annual 02» se lea como la serie «Green Lantern». Con esta historia
  se podrá elegir a mano desde «Otra serie».

## 7. Decisiones que hay que aprobar

### D1. Qué se enseña de lo apartado

- **A (recomendada):** los siete grupos, plegados y con tope. Cubre el caso «Vision» (un archivo sin número).
- **B:** solo los dos primeros («encaja, pero…»). Lista corta y sin ruido, pero «Vision» seguiría sin verse.

### D2. «Volver a buscar» en las descargas que no avanzan

- **A (recomendada):** incluirlo (R5). Sin él, elegir algo que nadie comparte puede dejar el deseo parado.
- **B:** dejarlo para más adelante y solo avisar en la confirmación.
