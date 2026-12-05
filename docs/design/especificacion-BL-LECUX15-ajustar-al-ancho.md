# Especificación — BL-LECUX15: «Ajustar al ancho» ajusta de verdad al ancho

> **Estado: APROBADA por el PO el 2026-12-05** con las propuestas D-1…D-5 de §5 (respuesta
> «Sí, apruébala», trasladada por la sesión que encargó la historia). Siguiente paso: pruebas en
> rojo (SDD + TDD, CLAUDE.md §9).
> **Base contrastada:** `origin/main` `fe6317e2` (2026-12-05), rama `feat/lecux15-ancho`.
> **Tarjeta:** [#1423](https://github.com/juanajok/zascarr/issues/1423). **Origen:** hallazgo F1
> del benchmark de Perfect Viewer (PR #1422, `benchmark-perfectviewer-2026-12-05.md` §2).

## 0. Resumen

«Ajustar al ancho» se pinta igual que «Ajustar a la pantalla»: con páginas de 800×1200, en
1280×800 la página mide 533×800 en ambos y en 844×390, 260×390 en ambos. Las reglas
`.lector-escena[data-modo="ancho"|"pantalla"] .lector-pagina` de `web.css` son equivalentes y
`.lector-lienzo` lleva `overflow: hidden` (regla introducida en `8fd5d70b`, BL-LECUX6). Se hace
que en «Ancho» la página ocupe el ancho del lienzo y se desplace en vertical.

## 1. Alcance

**Entra:** CSS del modo «Ancho» en la escena inmersiva, `lector.js` (posición de lectura,
teclado, toque durante la inercia), el texto de «Cómo leer» y las pruebas.
**No entra:** «Pantalla», «Doble», zoom, página de fin, precarga, guardado del progreso, recordar
la posición dentro de la página y las reglas antiguas `.lector[data-modo=…]` sin escena.

## 2. Contrato

### 2.1 Pintado (`web.css`, solo `.lector-escena[data-modo="ancho"]`)

- La **zona desplazable** es `#lector-paginas` (no el lienzo): `overflow-y: auto`,
  `overflow-x: hidden`, `overscroll-behavior: contain`, `touch-action: pan-y pinch-zoom`. Así las
  flechas, que cuelgan del lienzo, no se van con la página.
- La página mide el **ancho de la zona desplazable** (el del lienzo, menos la barra de
  desplazamiento si el navegador la reserva), sin tope de alto y con su proporción. Una imagen más
  estrecha se amplía.
- Si es más alta que el lienzo, empieza pegada arriba (nada queda inalcanzable por encima); si es
  más baja (apaisada), queda centrada en vertical.
- La flecha derecha no tapa la barra de desplazamiento.

### 2.2 Posición de lectura

Toda página que se muestra por un cambio (flechas, teclado, toque, deslizamiento, «Ir a la
página», Inicio/Fin, volver desde la página de fin, cambiar a «Ancho») **empieza arriba**.
Repintar la misma página (carga de la imagen, cambio de tamaño, zoom) no mueve la posición.

### 2.3 Rueda y panel táctil

Con zoom 1×, la rueda desplaza la zona de forma nativa; **nunca** cambia de página ni abre la
página de fin, tampoco al llegar arriba o abajo (como fija BL-LECUX11). Sobre las flechas
también desplaza. Ctrl/Meta + rueda sigue siendo zoom.

### 2.4 Teclado

Con el foco donde hoy valen las teclas de navegación (lienzo, zona desplazable, flechas o
cuerpo):

| Tecla | En «Ancho», zoom 1× |
|---|---|
| ↓ / ↑ | Desplaza un 15 % del alto visible. Nunca cambia de página |
| Espacio / AvPág | Si queda página por debajo, desplaza un 90 % del alto visible; si ya está abajo, avanza (en la última, abre la página de fin, como hoy) |
| Mayús + Espacio / RePág | Si queda página por encima, desplaza un 90 % hacia arriba; si ya está arriba, retrocede |
| ← / →, Inicio, Fin | Sin cambios: cambian de página (según el sentido) |

«Abajo»/«arriba» admite 2 px de holgura. Una página que cabe entera está a la vez arriba y abajo.
Con el foco en la barra, AvPág/RePág conservan su comportamiento de BL-LECUX8 con la tabla de
arriba; ↑/↓ y Espacio siguen siendo nativos del control. En la página de fin, nada cambia.
La zona desplazable no añade un comportamiento propio al foco: si el navegador la hace enfocable,
las teclas y atajos actúan igual que con el foco en el lienzo.

### 2.5 Dedo y toques

- Arrastrar en vertical desplaza la página y no cambia de página.
- El deslizamiento horizontal (≥ 50 px y > 2× el vertical) pasa página, como hoy.
- Las zonas de toque no cambian: 30 % laterales pasan página (aunque no se esté abajo), el centro
  alterna los controles y la franja superior de 44 px los revela.
- Un toque que solo **frena la inercia** (la zona se ha desplazado en los 150 ms anteriores al
  toque, o se desplaza mientras dura) no hace nada: ni pasa página ni alterna controles.

### 2.6 Zoom

Los controles y gestos de zoom no cambian. Ampliar en «Ancho» amplía **lo que se está viendo**
(la ventana desplazable entera), con el arrastre y los límites de hoy, y la rueda desplaza la
imagen ampliada, no la página. Al volver a 1× se está en la misma posición.

### 2.7 Texto

«Cómo leer» añade: «En «Ajustar al ancho», recorre la página con la rueda, el dedo o las teclas
↑ y ↓; el espacio avanza por la página y, al llegar al final, pasa a la siguiente.»

> **Cambio tras la aprobación (2026-12-05):** el texto aprobado decía «flechas arriba y abajo» y
> «al llegar abajo», que incumple la regla «Sin indicaciones de posición» del sistema de diseño
> (`test_g2_sin_indicaciones_de_posicion_en_lo_que_se_ve`). Mismo contenido, otras palabras.

## 3. Requisitos (EARS)

- **R-1** MIENTRAS el modo sea «Ancho», la página ocupará el ancho de la zona de lectura y podrá
  desplazarse en vertical.
- **R-2** CUANDO se muestre otra página o se entre en «Ancho», empezará arriba.
- **R-3** CUANDO en «Ancho» se pulse Espacio/AvPág (o Mayús+Espacio/RePág) sin haber llegado al
  borde, el lector desplazará en vez de cambiar de página; en el borde, cambiará.
- **R-4** CUANDO se pulse ↑/↓ en «Ancho», el lector desplazará.
- **R-5** CUANDO se deslice en horizontal o se toque una zona lateral, el lector pasará página
  como hoy; SI el toque solo frena la inercia, ENTONCES no hará nada.
- **R-6** «Pantalla», «Doble», zoom y página de fin se comportan como hoy.

## 4. Criterios de aceptación y pruebas

| CA | Criterio | Prueba |
|---|---|---|
| CA-1 | CSS: la página de «Ancho» no tiene tope de alto y la zona es desplazable | `test_ancho_css_ocupa_el_ancho_y_desplaza` (`test_lector_js.py`) |
| CA-2 | CSS: las reglas de «Pantalla» y «Doble» y el `overflow: hidden` del lienzo no cambian | `test_ancho_css_no_toca_pantalla_ni_doble` |
| CA-3 | Pasar página (flecha, toque lateral, deslizamiento, «Ir a la página») deja la zona arriba | `test_ancho_cada_pagina_empieza_arriba` |
| CA-4 | Cambiar a «Ancho» y volver de la página de fin dejan la zona arriba | `test_ancho_entrar_y_volver_del_fin_empieza_arriba` |
| CA-5 | Repintar la misma página (carga, zoom) no mueve la posición | `test_ancho_repintar_conserva_la_posicion` |
| CA-6 | La rueda sigue sin cancelarse ni cambiar de página, también abajo del todo | `test_rueda_en_ancho_es_nativa` (ya existe) y `test_ancho_rueda_abajo_del_todo_no_pasa` |
| CA-7 | Rueda sobre una flecha desplaza la zona | `test_ancho_rueda_sobre_la_flecha_desplaza` |
| CA-8 | ↓/↑ desplazan un 15 % y no cambian de página | `test_ancho_flechas_verticales_desplazan` |
| CA-9 | Espacio/AvPág desplazan un 90 % y solo abajo avanzan; en la última, abajo, abren el fin | `test_ancho_espacio_y_avpag_desplazan_y_luego_avanzan` |
| CA-10 | Mayús+Espacio/RePág: lo mismo hacia arriba | `test_ancho_retroceso_desplaza_y_luego_retrocede` |
| CA-11 | ← / →, Inicio y Fin cambian de página aunque no se esté abajo (también RTL) | `test_ancho_flechas_horizontales_cambian_de_pagina` |
| CA-12 | Deslizamiento horizontal y toque lateral pasan página; el vertical no | `test_ancho_gestos_pasan_pagina` |
| CA-13 | Un toque que frena la inercia no hace nada | `test_ancho_toque_que_frena_no_pasa` |
| CA-14 | «Pantalla» y «Doble»: Espacio/AvPág avanzan al momento y ↑/↓ no se interceptan | `test_pantalla_y_doble_teclado_sin_cambios` |
| CA-15 | Con zoom > 1×, ↑/↓ no se interceptan, Espacio sigue como hoy y la rueda desplaza la imagen | `test_ancho_con_zoom_como_hoy` |
| CA-16 | «Cómo leer» menciona el desplazamiento en «Ancho» | `test_ancho_ayuda_explica_el_desplazamiento` |
| CA-17 | Regresión: suite del lector en verde | CI |

**Rojo esperado:** CA-1, CA-3, CA-4, CA-7–CA-10, CA-13 y CA-16 fallan; CA-2, CA-5, CA-6, CA-11,
CA-12, CA-14 y CA-15 son guardas que ya pasan.

**Navegador (no automatizable en Node), con la app y páginas de 800×1200 y una apaisada:**
1280×800 → 1280 px de ancho (menos la barra de desplazamiento) y ~1920 de alto; 844×390 → 844 y
~1266; rueda, teclado y arrastre táctil emulado; zoom; página de fin; «Pantalla» y «Doble» con
las medidas de antes. Firefox, Safari, un móvil real y la Pi quedan sin verificar.

## 5. Decisiones para el PO

- **D-1 (propuesta: sí).** Espacio/AvPág bajan por la página y solo abajo pasan a la siguiente.
  Alternativa: pasan página al momento (como hoy) y solo desplazan ↑/↓.
- **D-2 (propuesta: arriba).** Al retroceder, la página anterior también empieza arriba.
  Alternativa: empezar abajo cuando se retrocede con Mayús+Espacio/RePág.
- **D-3 (propuesta: aceptar).** Con zoom en «Ancho» se amplía lo visible; para ver otra parte se
  vuelve a 1× y se baja. Alternativa (más JS): que el arrastre ampliado siga desplazando al
  llegar al límite.
- **D-4 (propuesta: como hoy).** Los toques laterales pasan página aunque se esté a media página.
- **D-5 (propuesta: P1).** Es un modo del menú que hoy no hace nada. 15 %, 90 % y 150 ms son
  valores provisionales.

## 6. Datos que toca

Ninguno nuevo; la posición dentro de la página no se guarda.

## 7. Seguridad

Sin superficie nueva. No toca §5.8.
