# Especificación BL-UX20: las insignias del menú cuentan lo que exige acción (H4 + D9)

**Estado:** aprobada por el PO el 2026-12-22, con las decisiones A, B y C como se recomendaban. Origen: hallazgo H4 y decisión D9 (aceptada el 2026-12-17) de la
[revisión UX](revision-ux-coleccionista-2026-12-17.md), lote 14.

**Benchmark (§13 de CLAUDE.md):** no aplica. Es qué número enseña una insignia ya existente; sin modelo de datos, sin
ficheros del usuario ni seguridad. Los contadores siguen siendo dos `COUNT` baratos (`services/navegacion.py`).

## Problema (medido en la Pi, 2026-12-17)

- **Por revisar** enseña «999+» con 1 303 pendientes: un tope que oculta el avance real. Quien resuelve 50 pendientes
  sigue viendo «999+» y no percibe que la cifra baja.
- **Deseados** enseña «82»: el total de deseos activos (`WishlistService.count_active`), que incluye los que ZascArr
  está buscando o ya descargó y no piden nada. Nunca baja a cero, así que la insignia deja de decir algo.
- En el móvil, la barra inferior lleva las dos insignias encendidas en todas las pantallas.

La regla aceptada (D9): una insignia cuenta **lo que exige una acción de la persona y baja al hacerla**, no totales.

## Alcance

`services/navegacion.py` (qué cuenta cada contador), `services/wishlist.py` (un contador nuevo),
`web/templates/_nav_contadores.html` (la cifra y el texto para lectores de pantalla), `static/web.css` (que la cifra
real quepa en la barra del móvil) y las pruebas de `tests/test_web_navegacion.py` que fijaban «999+» y el total.
**Sin** ruta ni parámetro nuevos, sin modelo ni migración, sin JavaScript nuevo. El punto de «Estado» (`cnt-estado`) y
el de «Más» no cambian: ya significan «necesita atención».

## Decisiones propuestas para el PO (la recomendación va primero)

- **A. Deseados cuenta los deseos «Sin resultados»** (recomendada): los `failed`, que la pantalla muestra con
  «Reintentar» (`web/wishlist.py`, `puede_reintentar`). Es lo único que pide algo de la persona y baja al reintentar o
  retirar. A cero, la insignia se oculta. Alternativa: quitar la insignia de Deseados (sin cifra, como pedía la revisión);
  se pierde el aviso de que hay búsquedas atascadas.
- **B. Por revisar enseña la cifra real, sin «999+»** (recomendada): «1303», sin separador de miles (4 cifras: la RAE no
  lo pide y gana ancho en la barra). Solo a partir de 10 000 se muestra «9999+», un límite que ninguna biblioteca real
  alcanza hoy y que protege la maquetación. Alternativa: sustituir la cifra por un punto en el móvil; se pierde la
  sensación de avance.
- **C. El texto para lectores de pantalla dice qué es** (recomendada): «1303 por revisar» y «3 deseados sin resultados».
  Hoy el de Deseados dice solo «deseados», que sugiere el total.

## R1. Por revisar: cifra real

`#cnt-pendientes` muestra `count_pending()` tal cual hasta 9 999; con más, «9999+». Nunca «999+». Con 0, oculto.
El texto oculto sigue siendo «por revisar».

## R2. Deseados: solo lo que pide reintentar

`GET /ui/_nav/estado` calcula `deseados` con un contador nuevo `WishlistService.count_sin_resultados()`: deseos con
`status == FAILED`. Cuenta lo mismo que la pantalla marca con «Reintentar» (un solo criterio:
`WishlistStatus.FAILED`, sin repetir el literal). `count_active` se queda para el Inicio y para quien lo use.
Con 0, oculto. El texto oculto pasa de «deseados» a «deseados sin resultados».

## R3. La cifra cabe en la barra del móvil

A 375 px y a 320 px, con «1303» en Por revisar y «12» en Deseados, la cifra se lee entera, no tapa la etiqueta ni el
icono vecino, y no hay desborde horizontal. **Medido (2026-12-22):** a la derecha del icono «1303» sobresalía 20 px de
su celda (47 px de ancho a 14 px) y la celda vecina, pintada después, la recortaba («999»). Se coloca sobre la esquina
superior del icono (tapa 5 px de él), compacta y con `z-index: 1`; sobresale hasta 13 px (375 px) y 18 px (320 px) sobre la
celda vecina, sin tocar su icono. Con «9999+» a 320 px rozaría el icono vecino 6 px: solo ocurre con más de 10 000
pendientes y se acepta. La etiqueta de la barra no se acorta ni la cifra baja de 14 px (§6).

## R4. Lo que no cambia

Los ids `cnt-*`, el contrato de intercambio fuera de banda y de 204 ante cualquier fallo, la actualización tras asignar
o ignorar (`nav-recuento`), el punto de Estado y de Más, y el filtro de «Por revisar» (mismo criterio que la lista).

## Pruebas (una por criterio, escritas antes que el código)

| Criterio | Prueba |
|---|---|
| R1: 1 303 pendientes se muestran como «1303» | `test_ux20_por_revisar_enseña_la_cifra_real` |
| R1: desde 10 000 se muestra «9999+», nunca «999+» | `test_ux20_el_tope_es_9999_y_no_999` |
| R2: el contador cuenta solo los `FAILED` | `test_ux20_count_sin_resultados_solo_cuenta_los_fallidos` |
| R2: con 0 sin resultados, Deseados queda oculto aunque haya deseos activos | `test_ux20_deseados_sin_fallos_no_enseña_insignia` |
| R2/C: el texto oculto dice «deseados sin resultados» | `test_ux20_el_texto_para_lector_dice_que_cuenta` |
| R2: el fragmento usa el contador nuevo y no el total | `test_ux20_el_fragmento_pide_los_sin_resultados` |
| R3: la regla móvil no impide la cifra de 4 cifras (estática) y se midió en navegador a 375 y 320 px | `test_ux20_la_insignia_del_movil_cabe_con_cuatro_cifras` + medición en la PR |
| R4: los ids y el 204 ante fallo siguen igual | `test_web_navegacion` (existente) |

Pruebas existentes que **cambian** (se ajustan en el commit `test:` con su motivo): `test_mas_de_mil_se_muestra_999_mas`
(contrato de «999+», sustituido por R1) y `test_cada_contador_usa_el_mismo_numero_que_la_lista` (el segundo valor ya
no es el total). Es la decisión D9, no un conflicto nuevo.

## Resultado esperado (a medir, no prometido)

En la Pi: «1303» en Por revisar y, si no hay deseos sin resultados, ninguna insignia en Deseados. Se mide tras el
despliegue con el navegador de la Pi (solo lectura).

## Límites

- Por revisar **sigue siendo grande** (1 303): ahora se ve que baja, pero no desaparece por sí sola. Reducirla es
  trabajo de revisión, no de la insignia.
- «Sin resultados» no incluye los deseos descargados pero no importados ni los atascados en «buscando»: no los resuelve
  la persona desde Deseados. Si hacen falta, es otra historia con su propio criterio.
