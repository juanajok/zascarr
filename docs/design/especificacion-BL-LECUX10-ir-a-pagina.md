# Especificación — BL-LECUX10: ir a una página por su número

> **Estado: APROBADA por el PO el 2026-12-03** con todas las propuestas de §6 (tanda 1 del
> benchmark de YACReader). Siguiente paso: pruebas en rojo (SDD + TDD, CLAUDE.md §9).
> **Revisión R1 (2026-12-03), aprobada por el PO el mismo día:** en la verificación con la app real
> el aviso de valor no válido solo llegaba a `#lector-resultado` (`.sr`, invisible). Ahora se ve:
> sustituye el texto de ayuda del campo y el campo lleva `aria-invalid="true"` (§2, R-2, CA-3, CA-7).
> **Base contrastada:** `origin/main` `d9a0d030` (2026-12-03), rama `feat/lecux10-ir-a-pagina`.
> **Tarjeta:** [#1378](https://github.com/juanajok/zascarr/issues/1378). **Origen:** idea V4 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §4.2.

## 0. Resumen

Hoy solo se puede pasar página de una en una o saltar al principio y al final (Inicio/Fin).
En un tomo de 200 páginas, volver a la 137 es inviable. Se añade un campo «Ir a la página» en
«Opciones». La tira de miniaturas de YACReader se descarta: obliga a extraer y escalar todas las
páginas (coste en la Pi, ficha BL-LEC L6).

## 1. Alcance

**Entra:** `lector.html` (un formulario en el menú «Opciones»), `lector.js` (envío del
formulario), `web.css` (maquetación mínima con tokens existentes), pruebas.
**No entra:** miniaturas, marcadores, endpoints y BD (el salto usa `ir()`, que ya guarda el
progreso).

## 2. Contrato de interfaz

En «Opciones», después del grupo de modos:

```html
<form class="lector-ir" id="lector-ir" novalidate>
  <label for="lector-ir-numero">Ir a la página</label>
  <input type="number" id="lector-ir-numero" inputmode="numeric" min="1" max="{{ total }}"
         step="1" value="{{ pagina_actual }}" aria-describedby="lector-ir-ayuda">
  <button type="submit" class="btn ghost sm">Ir</button>
  <p class="caption" id="lector-ir-ayuda">De 1 a {{ total }}.</p>
</form>
```

- Textos visibles: «Ir a la página», «Ir», «De 1 a N.» y, si el valor no vale,
  «Escribe un número de página entre 1 y N.» (en `#lector-resultado`, que ya es `aria-live`).
- Al enviar con un entero entre 1 y `total`: `ir(n)` (en «Doble», la vista que contiene `n`,
  BL-LECUX7), se cierra el menú y el foco vuelve a la zona de lectura.
- Valor vacío, no entero o fuera de rango: no se cambia de página, el menú sigue abierto, el
  foco sigue en el campo y se anuncia el mensaje de error. No se corrige el valor en silencio.
- **R1:** el mismo mensaje se **ve**: sustituye el texto de `#lector-ir-ayuda` y el campo lleva
  `aria-invalid="true"` (la ayuda ya está en su `aria-describedby`). Al volver a escribir en el
  campo, o tras un salto válido, la ayuda vuelve a «De 1 a N.» y se quita `aria-invalid`.
- Al abrir «Opciones», el campo muestra la página actual (la primera de la vista en «Doble»).
- Teclado: el campo es `input`, así que flechas, Inicio y Fin son suyos (UATP-09, BL-LECUX8);
  Intro envía el formulario.
- Con la página de fin abierta, el formulario no actúa (como `ir()` hoy).

## 3. Requisitos (EARS)

- **R-1** CUANDO se envía un entero entre 1 y `total`, el lector irá a esa página, cerrará el
  menú y devolverá el foco a la zona de lectura.
- **R-2** SI el valor no es un entero entre 1 y `total`, ENTONCES no cambia de página, se
  anuncia «Escribe un número de página entre 1 y N.» y ese mismo texto se ve en la ayuda del
  campo, que queda marcado `aria-invalid="true"` (R1).
- **R-6** CUANDO se vuelve a escribir en el campo, la ayuda vuelve a «De 1 a N.» y se quita
  `aria-invalid` (R1).
- **R-3** CUANDO se abre «Opciones», el campo mostrará la página actual.
- **R-4** El envío no recarga la página (`preventDefault`) ni hace peticiones salvo el
  guardado de progreso de `ir()`.
- **R-5** En «Doble», ir a `n` muestra la vista que contiene `n`.

## 4. Criterios de aceptación

| CA | Dado | Cuando | Entonces |
|---|---|---|---|
| CA-1 | «Pantalla», pág. 3 de 20 | Escribe 15 e Intro | Pág. 15, menú cerrado, foco en el lienzo, un `POST` de progreso con 15 |
| CA-2 | «Doble», portada en la 1, sin apaisadas | Va a la 7 | Vista 6+7 |
| CA-3 | Pág. 3 | Envía 0, 21, «abc» o vacío | Sigue en la 3, menú abierto, mensaje de error anunciado **y visible en la ayuda**, campo `aria-invalid="true"` |
| CA-4 | Pág. 9 | Abre «Opciones» | El campo vale 9 |
| CA-5 | Pág. 3 | Envía 3 | Sin cambio ni `POST`; el menú se cierra |
| CA-6 | La plantilla | Se pinta | Etiqueta asociada al campo, `min`/`max` correctos, textos de §2 |
| CA-7 | Tras un error | Vuelve a escribir en el campo | Ayuda «De 1 a N.», sin `aria-invalid` (R1) |
| CA-8 | Regresión | Suite del lector | Verde |

## 5. Pruebas

| Prueba | Fichero | CA |
|---|---|---|
| `test_ir_a_pagina_salta_y_cierra_el_menu` | `test_lector_js.py` | CA-1 |
| `test_ir_a_pagina_en_doble_muestra_la_vista_que_la_contiene` | `test_lector_js.py` | CA-2 |
| `test_ir_a_pagina_rechaza_valores_fuera_de_rango` | `test_lector_js.py` | CA-3 |
| `test_ir_a_pagina_muestra_la_actual_al_abrir_opciones` | `test_lector_js.py` | CA-4 |
| `test_ir_a_la_misma_pagina_no_guarda` | `test_lector_js.py` | CA-5 |
| `test_lector_tiene_el_formulario_ir_a_pagina` | `test_lector.py` | CA-6 |
| `test_ir_a_pagina_error_visible_se_limpia_al_escribir` (R1) | `test_lector_js.py` | CA-3, CA-7 |

**Rojo esperado:** todas fallan hoy (no existe el formulario). CSS: el texto de ayuda usa
`.caption` (14 px, `test_web_css_contraste`).

## 6. Decisiones para el PO

- **D-1 (propuesta: en «Opciones»).** El campo va dentro del menú, no en la barra: la barra ya
  está llena en móvil (U16, 320 px).
- **D-2 (propuesta: cerrar el menú al saltar).** Tras un salto válido se cierra «Opciones» para
  ver la página; con un error, sigue abierto.
- **D-3 (propuesta: sin miniaturas).** Descartada la tira de miniaturas por coste en la Pi.
- **D-4 (propuesta: P2).**

## 7. Datos que toca

Ninguno nuevo; el progreso se guarda como en cualquier `ir()`.

## 8. Seguridad

Entrada solo en el cliente, validada a entero acotado antes de usarla; no se envía al servidor
salvo como la página del progreso, que el endpoint ya valida. No toca §5.8.
